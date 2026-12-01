# Daily Papers v2 — kế hoạch

Bản nháp ngày 2026-11-28. Hệ thống cũ (pipeline LangGraph + Docusaurus) đã ngừng hỗ trợ. v2 chuyển sang mô hình **server + worker chạy coding CLI** và một web có đủ BE/FE. Tất cả chạy bằng **một file `docker-compose.yml`**.

Mockup UI: `frontend/`. Chạy `npm --prefix frontend run mock` một lần (sinh dữ liệu từ `summaries/`), sau đó `npm --prefix frontend run dev`.

## 1. Kiến trúc

```
                ┌──────────────── docker-compose.yml (server) ────────────────┐
 Internet ──443─┤ web (Caddy) ── /      → FE tĩnh (React build)               │
                │              └─ /api/* → api (FastAPI + APScheduler)        │
                │                              │                              │
                │                              └── db (Postgres 16, pg_trgm)  │
                │ worker (xN, --scale)  ──HTTP poll──► api                     │
                └─────────────────────────────────────────────────────────────┘
   Máy khác (tuỳ chọn): docker run dp-worker  ──HTTPS poll──► api (chỉ cần kết nối chiều ra)
```

| Service | Vai trò | Mở port ra ngoài |
| --- | --- | --- |
| `db` | Postgres 16 + `pg_trgm`; là hàng đợi job luôn (`FOR UPDATE SKIP LOCKED`) | Không |
| `api` | FastAPI, Alembic migration, APScheduler (lịch hằng ngày), REST cho FE, worker và CLI `dp` | Không (qua `web`) |
| `web` | Caddy (HTTP thường): phục vụ FE build và Admin, chuyển tiếp `/api` | `HTTP_PORT` (18088) |
| `worker` | Daemon Python + coding CLI (Kimi CLI, Claude Code…) + Chromium (Playwright) | Không |

Không dùng Redis và MinIO. Animation là HTML nhỏ (≤ 300 KB) nên lưu trong DB, thumbnail lưu ở volume `media`.

## 2. Luồng hằng ngày

Cache và chạy lại (đã chốt 2026-11-29):
- Bài được lưu một lần theo arXiv ID (dự phòng: tiêu đề chuẩn hoá). Khi bài xuất hiện lại, **chỉ cập nhật upvote**, nội dung không đổi và không tốn lượt agent.
- Bài lặp ở một ngày khác mặc định không chiếm chỗ (trạng thái `repeat`), ngày đó lấy bài kế tiếp. Có thể bật "Cho bài đã biên mục chiếm chỗ ở ngày mới" trong Cài đặt.
- **Chạy lại ngày:** Admin → Tổng quan → "Chạy lại ngày" (chọn các ngày còn thiếu trong 30 ngày, hoặc một khoảng ngày), hoặc `dp-admin backfill 2026-11-20..2026-11-25`. Mỗi lượt theo lịch cũng tự chạy bù các ngày bị lỡ trong `catch_up_days` (mặc định 3). Chạy lại là idempotent.


1. **10:00 (giờ VN):** `api` gọi HF `daily_papers` cho ngày D-1, lọc theo upvote tối thiểu, xếp hạng theo upvote, lưu vào `candidates`.
2. **Cache:** bài đã có `paper_contents` (khớp arXiv ID, dự phòng bằng tiêu đề đã chuẩn hoá) được tính là đã nhận, không tạo job.
3. **Lọc sơ bộ:** tiêu đề chứa từ khoá loại trừ (survey, review, landscape…) thì đánh dấu `rejected` ngay. Admin có thể bỏ loại.
4. **Tạo job** cho các ứng viên còn lại, đến khi `accepted + đang chạy = N` (mặc định 10).
5. **Worker** chiếm job, chạy CLI, sau đó submit hoặc reject.
   - `reject` (survey, topic không quan tâm): `api` tạo job cho ứng viên kế tiếp.
   - Lỗi: thử lại tối đa 2 lần, sau đó coi như bỏ qua và lấy ứng viên kế tiếp.
   - Hết ứng viên thì `daily_run` kết thúc với số bài hiện có, không chạy bù.

## 3. Giao thức worker (tham khảo daemon của Multica, bản đơn giản hơn)

Chi tiết về runner, đăng nhập CLI trong container và cấu hình: xem [`WORKER.md`](WORKER.md).


- **Đăng ký:** admin tạo worker trong UI và nhận token `dpw_…`, hiện một lần, server chỉ lưu bản băm. Worker khởi động thì báo về danh sách CLI dò được trên `PATH` cùng phiên bản.
- **Cấu hình:** CLI, model, tham số thêm, số job song song, timeout. Lưu ở server, worker đọc lại sau mỗi heartbeat.
- **Nhận việc:** `POST /api/worker/claim` mỗi 30 giây (long-poll được). Job có thời hạn (lease) 20 phút, gia hạn bằng heartbeat mỗi 15 giây. Hết hạn thì job tự về hàng đợi.
- **Thực thi:** mỗi job có một thư mục riêng (`TMPDIR` riêng) gồm:
  - `AGENTS.md`: quy tắc, schema output, danh sách topic loại trừ, ràng buộc animation
  - `paper.json`: metadata, link arXiv HTML/PDF
  - CLI `dp` cùng một **token chỉ có hiệu lực cho đúng job đó**: `dp tags search`, `dp tags propose --reason`, `dp reject --reason`, `dp submit result.json`
- **Validate:** `dp submit` được kiểm tra bằng Pydantic ở server; sai thì trả lỗi để agent tự sửa trong cùng phiên. Trước khi submit, worker mở animation bằng Chromium: phải không có lỗi console, sau đó chụp thumbnail.
- **Log:** stream từng dòng về `job_events` để admin xem trong UI.

## 4. Đối tượng paper (v2)

| Trường | Ghi chú |
| --- | --- |
| `id` | arXiv ID (khoá chính) |
| `title`, `title_norm`, `authors[]`, `published_at`, `digest_date`, `upvotes`, `links{}` | metadata |
| `main_problem` | markdown |
| `idea_animation` | HTML tự chứa, bắt buộc, đặt đầu mục "Ý tưởng chính". Agent tự chọn cách thể hiện; ràng buộc chỉ áp lên "tờ giấy": tỉ lệ khai báo bằng `<meta name="dp-aspect">` (4:3 đến 2:1), co giãn theo khung, chữ ≥ 10px ở chiều rộng 320px, theo theme |
| `main_idea` | markdown: lời dẫn người đọc xem animation, gọi tên các thành phần như trong hình, đặt ngay dưới animation |
| `animation_caption` | không dùng nữa (giữ cột cho tương thích) |
| `analogy` | ví dụ đời thường (tuỳ chọn) |
| `main_results`, `conclusion` | markdown |
| `tags[]` | qua bảng `paper_tags`, có trạng thái `approved` hoặc `pending` |
| `cli`, `model`, `worker_id`, `created_at`, `legacy` | nguồn gốc |

Bỏ phần Brainstorming. Dữ liệu cũ (khoảng 2.969 bài) được chuyển sang với `legacy = true` và không có animation.

## 5. Bảng dữ liệu

`papers`, `paper_contents`, `tags`, `tag_aliases`, `paper_tags`, `tag_requests`, `daily_runs`, `candidates`, `jobs`, `job_events`, `workers`, `settings`, `users`.

**Quy tắc cho tag:**
- Agent phải gọi `dp tags search` trước. Không có tag phù hợp thì mới được `propose` kèm lý do.
- Tag đề xuất được gắn ngay vào bài ở trạng thái `pending`, nên bài không phải chờ duyệt.
- Đổi tên (do agent hoặc admin) tạo `tag_request` kèm lý do. Khi được duyệt, tên cũ chuyển thành `tag_alias` nên tìm kiếm theo tên cũ vẫn ra.
- Admin có ba lựa chọn: duyệt, gộp vào tag có sẵn (tên đề xuất thành alias), hoặc từ chối (bắt buộc ghi lý do).

## 6. API (phác)

| Nhóm | Endpoint |
| --- | --- |
| Public | `GET /api/days`, `GET /api/days/{date}`, `GET /api/papers/{id}`, `GET /api/papers/{id}/animation`, `GET /api/search?q=&tag=&from=&to=&sort=`, `GET /api/tags`, `GET /api/stats/tag-graph?from=&to=&top=&min=` |
| Worker | `POST /api/worker/register`, `/heartbeat`, `/claim`, `/jobs/{id}/events`, `/jobs/{id}/submit`, `/jobs/{id}/reject`, `/jobs/{id}/fail` |
| Job (`dp`) | `GET /api/job/tags/search`, `POST /api/job/tags/propose` |
| Admin | `runs`, `jobs` (chạy lại, huỷ, bỏ loại), `workers` (tạo, cấu hình, thu hồi token), `tag-requests` (duyệt, gộp, từ chối), `tags` (đề nghị đổi tên), `settings` |

Tìm kiếm dùng Postgres full-text kết hợp `pg_trgm` và `unaccent` (tìm không dấu). Thống kê graph tag được tính ở server theo khoảng thời gian.

## 7. Bảo mật

- Chỉ `web` publish port. `db` không publish ra ngoài. Lưu ý Docker bỏ qua `ufw`, nên nếu cần port thì phải bind `127.0.0.1`.
- Admin đăng nhập bằng session cookie (`HttpOnly`, `SameSite=Lax`), mật khẩu băm argon2, có rate limit cho trang đăng nhập. Muốn chắc hơn thì đặt `/admin` sau Cloudflare Access hoặc Tailscale.
- Token worker và token job đều chỉ lưu bản băm. Token job hết hạn khi job kết thúc và chỉ gọi được nhóm `/api/job/*` của đúng job đó.
- Nội dung PDF có thể chứa prompt injection, nên agent chỉ có công cụ hẹp: `dp` và đọc arXiv. Mọi output đều validate theo schema, markdown được sanitize khi hiển thị.
- Animation được hiển thị bằng `iframe srcdoc` với `sandbox="allow-scripts"` (origin mờ, không đọc được cookie hay DOM của trang). Trên server, khung hưởng CSP của trang (`connect-src 'self'`); GitHub Pages không đặt được header nên chưa có lớp chặn mạng bên trong khung (việc còn lại: chèn thẻ meta CSP vào srcdoc).
- Secrets đặt trong `.env` (`chmod 600`), không đưa vào image. Mỗi đêm `pg_dump` sang volume backup.

## 8. Các giai đoạn

| # | Nội dung | Kết quả |
| --- | --- | --- |
| 0 | Mockup UI ✅ | Chốt giao diện và luồng |
| 1 | `api` + `db` ✅: schema, migration, fetch HF, daily run, chạy bù / chạy lại theo ngày, hàng đợi, auth admin | Chạy lịch, tạo job |
| 2 | `worker` ✅: đăng ký, claim/lease/heartbeat, workspace, Kimi Code + Claude Code, `dp`, kiểm tra Chromium | 1 bài đi trọn luồng với Kimi |
| 3 | FE nối API thật ✅, `web` (Caddy) ✅, một compose ✅ | Deploy lên server (còn lại) |
| 4 | Biên mục chủ đề: request, duyệt, alias; script gộp tag cũ | Tag sạch |
| 5 | Chuyển dữ liệu cũ sang (`legacy`) ✅ (`dp-admin import-legacy`); graph tag và tìm kiếm phía server | Kho đầy đủ |

## 9. Còn cần chốt

- Đã chốt hướng: login một lần trong container, lưu ở volume `agent-home` (xem `WORKER.md`). Còn phải kiểm tra định dạng stream-json của Kimi Code ở giai đoạn 2.
- Trang đọc để public hay cần đăng nhập.
- Code mới đặt chung repo này (`backend/`, `worker/`, `frontend/`, code cũ chuyển vào `legacy/`) hay tách repo riêng.
