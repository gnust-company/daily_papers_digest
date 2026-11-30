"""Workers, settings and admin authentication."""

from __future__ import annotations

import hashlib
import hmac

from itsdangerous import BadSignature, URLSafeTimedSerializer

import re
from dataclasses import asdict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..domain.errors import Forbidden, NotFound, ValidationFailed
from ..domain.models import AppSettings, ExcludedTopic, RunnerConfig, RunnerReport, Worker, WorkerConfig
from ..domain.ports import Clock
from .digest import UowFactory
from .jobs import SUPPORTED_RUNNERS
from .tokens import hash_password, hash_token, new_token, verify_password

ADMIN = "admin"


def default_worker_config() -> WorkerConfig:
    return WorkerConfig(
        runners={
            "kimi": RunnerConfig(enabled=True, model=""),
            "claude": RunnerConfig(enabled=False, model="sonnet"),
        },
        order=["kimi", "claude"],
    )


class WorkerService:
    def __init__(self, uow: UowFactory, clock: Clock):
        self._uow = uow
        self._clock = clock

    def create(self, name: str) -> tuple[Worker, str]:
        name = name.strip()
        if not re.fullmatch(r"[\w.\-]{2,40}", name):
            raise ValidationFailed(["Tên worker 2–40 ký tự: chữ, số, dấu chấm, gạch."])
        token = new_token("dpw")
        with self._uow() as uow:
            worker = uow.workers.add(
                Worker(name=name, token_hash=hash_token(token), config=default_worker_config(), created_at=self._clock.now())
            )
            uow.commit()
            return worker, token

    def ensure(self, name: str, token: str) -> tuple[Worker, str]:
        """Register a worker with a token chosen outside (e.g. a deploy secret). Idempotent.

        Returns (worker, "created" | "rotated" | "unchanged"). Lets CI provision the worker
        without anyone copying a token out of the admin UI.
        """
        if not re.fullmatch(r"dpw_[A-Za-z0-9_\-]{32,}", token):
            raise ValidationFailed(["DP_WORKER_TOKEN phải có dạng dpw_ + ít nhất 32 ký tự ngẫu nhiên."])
        h = hash_token(token)
        with self._uow() as uow:
            current = next((w for w in uow.workers.list() if w.name == name), None)
            if current is None:
                if not re.fullmatch(r"[\w.\-]{2,40}", name):
                    raise ValidationFailed(["Tên worker 2–40 ký tự: chữ, số, dấu chấm, gạch."])
                worker = uow.workers.add(
                    Worker(name=name, token_hash=h, config=default_worker_config(), created_at=self._clock.now())
                )
                uow.commit()
                return worker, "created"
            elif current.token_hash == h and not current.revoked:
                return current, "unchanged"
            else:
                status = "rotated"
            current.token_hash, current.revoked = h, False
            uow.workers.save(current)
            uow.commit()
            return current, status

    def authenticate(self, token: str) -> Worker:
        with self._uow() as uow:
            worker = uow.workers.by_token(hash_token(token))
            if worker is None or worker.revoked:
                raise Forbidden("Token worker không hợp lệ")
            return worker

    def heartbeat(self, worker: Worker, reports: dict[str, RunnerReport]) -> WorkerConfig:
        with self._uow() as uow:
            w = uow.workers.get(worker.id)
            assert w is not None
            w.runners = {k: v for k, v in reports.items() if k in SUPPORTED_RUNNERS}
            w.last_seen = self._clock.now()
            uow.workers.save(w)
            uow.commit()
            return w.config

    def update_config(self, worker_id: int, config: WorkerConfig) -> Worker:
        if not 1 <= config.concurrency <= 8:
            raise ValidationFailed(["Số job song song 1–8."])
        if not 5 <= config.timeout_min <= 120:
            raise ValidationFailed(["Timeout 5–120 phút."])
        unknown = [r for r in [*config.runners, *config.order] if r not in SUPPORTED_RUNNERS]
        if unknown:
            raise ValidationFailed([f"Runner chưa hỗ trợ: {', '.join(sorted(set(unknown)))}. Hiện có: kimi, claude."])
        with self._uow() as uow:
            w = uow.workers.get(worker_id)
            if w is None:
                raise NotFound("Không có worker này")
            w.config = config
            uow.workers.save(w)
            uow.commit()
            return w

    def revoke(self, worker_id: int) -> None:
        with self._uow() as uow:
            w = uow.workers.get(worker_id)
            if w is None:
                raise NotFound("Không có worker này")
            w.revoked = True
            uow.workers.save(w)
            uow.commit()

    def list(self) -> list[Worker]:
        with self._uow() as uow:
            return uow.workers.list()


class SettingsService:
    def __init__(self, uow: UowFactory):
        self._uow = uow

    def get(self) -> AppSettings:
        with self._uow() as uow:
            return uow.settings.get()

    def update(self, data: dict) -> AppSettings:
        current = asdict(self.get())
        current.update({k: v for k, v in data.items() if k in current})
        current["excluded_topics"] = [
            t if isinstance(t, ExcludedTopic) else ExcludedTopic(**t) for t in current["excluded_topics"]
        ]
        s = AppSettings(**current)
        problems = []
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", s.daily_time):
            problems.append("Giờ chạy dạng HH:MM.")
        try:
            ZoneInfo(s.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            problems.append("Múi giờ không hợp lệ.")
        if not 1 <= s.papers_per_day <= 30:
            problems.append("Số bài mỗi ngày 1–30.")
        if not 0 <= s.min_upvotes <= 1000:
            problems.append("Upvote tối thiểu 0–1000.")
        if not 1 <= s.max_attempts <= 5:
            problems.append("Số lần thử 1–5.")
        if not 0 <= s.catch_up_days <= 30:
            problems.append("Chạy bù tối đa 30 ngày.")
        if not 5 <= s.job_timeout_min <= 120:
            problems.append("Timeout 5–120 phút.")
        if not 50 <= s.animation_max_kb <= 1000:
            problems.append("Giới hạn animation 50–1000 KB.")
        if not 7 <= s.public_window_days <= 3650:
            problems.append("Cửa sổ trang công khai 7–3650 ngày.")
        for t in s.excluded_topics:
            if not t.name.strip() or len(t.description.strip()) < 10:
                problems.append("Mỗi topic loại trừ cần tên và mô tả (≥ 10 ký tự) để agent hiểu.")
                break
        if problems:
            raise ValidationFailed(problems)
        with self._uow() as uow:
            uow.settings.save(s)
            uow.commit()
        return s


class AuthService:
    """Admin login. Sessions are signed bearer tokens (`dpa_…`), not cookies: the reader UI is
    served from GitHub Pages, a different site than the API, where cookies are unreliable.
    A token embeds a fingerprint of the password hash, so changing the password revokes all."""

    TOKEN_TTL = 7 * 24 * 3600

    def __init__(self, uow: UowFactory, secret_key: str):
        self._uow = uow
        self._signer = URLSafeTimedSerializer(secret_key, salt="dp-admin")

    def ensure_admin(self, password: str | None) -> None:
        """Create the admin account from ADMIN_PASSWORD on first start (never overwrites)."""
        if not password:
            return
        with self._uow() as uow:
            if uow.users.password_hash(ADMIN) is None:
                uow.users.set_password(ADMIN, hash_password(password))
                uow.commit()

    def set_password(self, password: str) -> None:
        if len(password) < 10:
            raise ValidationFailed(["Mật khẩu tối thiểu 10 ký tự."])
        with self._uow() as uow:
            uow.users.set_password(ADMIN, hash_password(password))
            uow.commit()

    def login(self, username: str, password: str) -> str | None:
        """Returns an admin token, or None on a wrong password."""
        with self._uow() as uow:
            stored = uow.users.password_hash(username)
        if stored is None or not verify_password(password, stored):
            return None
        return "dpa_" + self._signer.dumps({"u": username, "f": _fingerprint(stored)})

    def verify(self, token: str) -> str | None:
        """Username for a valid, unexpired token whose password is still current; else None."""
        try:
            data = self._signer.loads(token.removeprefix("dpa_"), max_age=self.TOKEN_TTL)
        except BadSignature:  # includes SignatureExpired
            return None
        with self._uow() as uow:
            stored = uow.users.password_hash(data.get("u", ""))
        return data["u"] if stored and hmac.compare_digest(data.get("f", ""), _fingerprint(stored)) else None


def _fingerprint(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]
