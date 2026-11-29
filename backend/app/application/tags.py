"""Tag curation: search, propose (pending), rename requests, admin decisions."""

from __future__ import annotations

from ..domain import rules
from ..domain.errors import Conflict, NotFound, ValidationFailed
from ..domain.models import (
    Tag,
    TagRequest,
    TagRequestKind,
    TagRequestStatus,
    TagStatus,
)
from .digest import UowFactory

MIN_REASON = 10


def _reason(text: str) -> str:
    text = (text or "").strip()
    if len(text) < MIN_REASON:
        raise ValidationFailed([f"Cần ghi lý do cụ thể (≥ {MIN_REASON} ký tự)."])
    return text


def _name(text: str) -> str:
    text = " ".join((text or "").split())
    if not 2 <= len(text) <= 60:
        raise ValidationFailed(["Tên tag dài 2–60 ký tự."])
    return text


class TagService:
    def __init__(self, uow: UowFactory):
        self._uow = uow

    def search(self, query: str, limit: int = 15) -> list[Tag]:
        with self._uow() as uow:
            return uow.tags.search(query.strip(), limit)

    def propose(self, name: str, reason: str, requested_by: str, paper_id: str | None = None) -> Tag:
        """New tag, attached immediately as `pending` so the paper never waits for review."""
        name, reason = _name(name), _reason(reason)
        with self._uow() as uow:
            existing = uow.tags.by_key(rules.tag_key(name))
            if existing:
                raise Conflict(f"Đã có tag “{existing.name}”: hãy dùng tag đó.")
            tag = uow.tags.add(Tag(name=name, status=TagStatus.PENDING))
            uow.tag_requests.add(
                TagRequest(TagRequestKind.NEW, name, reason, tag_id=tag.id, requested_by=requested_by, paper_id=paper_id)
            )
            uow.commit()
            return tag

    def request_rename(self, current: str, new_name: str, reason: str, requested_by: str) -> TagRequest:
        new_name, reason = _name(new_name), _reason(reason)
        with self._uow() as uow:
            tag = uow.tags.by_key(rules.tag_key(current))
            if tag is None:
                raise NotFound(f"Không có tag “{current}”.")
            if tag.name == new_name:
                raise ValidationFailed(["Tên mới trùng tên hiện tại."])
            req = uow.tag_requests.add(
                TagRequest(TagRequestKind.RENAME, new_name, reason, tag_id=tag.id, requested_by=requested_by)
            )
            uow.commit()
            return req

    def requests(self, status: TagRequestStatus | None = TagRequestStatus.OPEN) -> list[TagRequest]:
        with self._uow() as uow:
            return uow.tag_requests.list(status)

    def decide(self, req_id: int, action: str, reason: str = "", target: str | None = None) -> TagRequest:
        """
        action: approve | merge | reject.
        - new + approve: the pending tag becomes approved.
        - new + merge:   papers move to `target`; the proposed name becomes an alias.
        - rename + approve: tag takes the new name; the old one becomes an alias.
        - reject: requires a reason; a rejected new tag is removed from its papers.
        """
        with self._uow() as uow:
            req = uow.tag_requests.get(req_id)
            if req is None:
                raise NotFound("Không có đề xuất này")
            if req.status != TagRequestStatus.OPEN:
                raise Conflict("Đề xuất đã được xử lý")
            tag = uow.tags.get(req.tag_id) if req.tag_id else None
            if tag is None:
                raise NotFound("Tag liên quan không còn")
            affected = uow.search.papers_with_tag(tag.id)  # before a merge/drop moves them

            if action == "reject":
                req.decision_reason = _reason(reason)
                req.status = TagRequestStatus.REJECTED
                if req.kind == TagRequestKind.NEW:
                    uow.tags.merge(tag.id, None)
            elif action == "approve":
                if req.kind == TagRequestKind.NEW:
                    tag.status = TagStatus.APPROVED
                    uow.tags.save(tag)
                else:
                    clash = uow.tags.by_key(rules.tag_key(req.name))
                    if clash and clash.id != tag.id:
                        raise Conflict(f"Đã có tag “{clash.name}”: hãy gộp thay vì đổi tên.")
                    old = tag.name
                    tag.name = req.name
                    uow.tags.save(tag)
                    uow.tags.add_alias(tag.id, old)
                req.status, req.decision_reason = TagRequestStatus.APPROVED, reason.strip()
            elif action == "merge":
                dest = uow.tags.by_key(rules.tag_key(target or ""))
                if dest is None or dest.id == tag.id:
                    raise ValidationFailed(["Chọn một tag đích hợp lệ để gộp vào."])
                uow.tags.merge(tag.id, dest.id)
                req.status, req.decision_reason = TagRequestStatus.MERGED, reason.strip() or f"Gộp vào {dest.name}"
            else:
                raise ValidationFailed(["action phải là approve, merge hoặc reject"])
            uow.tag_requests.save(req)
            uow.search.refresh(affected)
            uow.commit()
            return req

    def all(self) -> list[Tag]:
        with self._uow() as uow:
            return uow.tags.all()
