# Daily Papers v2 — vận hành

## Cấu trúc code

```
backend/   FastAPI + Postgres. Clean architecture:
  app/domain/          entity, rule thuần (không framework), port (interface)
  app/application/     use case: digest (chạy ngày, cache, chạy lại), jobs, tags, admin
  app/infrastructure/  Postgres (SQLAlchemy), Hugging Face, scheduler, import dữ liệu cũ
  app/interfaces/http/ route mỏng: parse → gọi một use case → trả kết quả
  app/container.py     composition root (nơi duy nhất nối mọi thứ lại)
worker/    dp-worker (daemon) + lệnh dp (agent dùng) + adapter Kimi Code / Claude Code
frontend/  React SPA, Caddyfile
docker-compose.yml     db, api, web, worker, backup
```

Domain và application không import SQLAlchemy, FastAPI hay httpx; muốn thay Postgres, nguồn bài hay giao diện HTTP chỉ cần viết lại lớp infrastructure/interfaces.

## Deploy (GitHub Actions + self-hosted runner)

```
GitHub Pages  https://gnust-company.github.io/daily_papers_digest/   trang đọc (không có Admin)
      │  GET /api/... (CORS chỉ cho phép đọc)
      ▼
116.118.44.79 (runner-79)  docker compose -p daily-papers
  web (Caddy, TLS cho API_DOMAIN)
    /api/*                → api (FastAPI) → db (Postgres 16 + FTS)
    /<ADMIN_PATH>/admin   → Admin (chỉ bạn biết đường dẫn này)
    mọi đường dẫn khác    → chuyển về trang Pages
  worker (Kimi Code / Claude Code)   backup (pg_dump hằng đêm)
```

- `.github/workflows/deploy.yml`: push lên `main` (đổi backend/worker/frontend/compose) hoặc chạy tay.
  - Job `server` chạy trên `runner-79`, gồm các bước:
    1. Ghi `.env` từ secrets.
    2. `docker compose build`.
    3. Bật `db` và `api` (container tự chạy migration Alembic).
    4. `dp-admin ensure-worker server` (đăng ký `DP_WORKER_TOKEN`).
    5. Bật `web`, `worker`, `backup`.
    6. Kiểm tra HTTPS.
  - Job `pages-*` build SPA với `VITE_BASE=/daily_papers_digest/` và `VITE_API_BASE=https://$API_DOMAIN`, rồi publish lên Pages.
- `.github/workflows/migrate-legacy.yml`: chạy tay **một lần** sau lần deploy đầu.
  - Kéo toàn bộ digest v1 từ MinIO (dùng các secret `MINIO_*` có sẵn), parse rồi nhập vào Postgres và dựng chỉ mục tìm kiếm.
  - Chạy lại không sao: bài đã có thì bỏ qua.
- **Secrets** cần có: `POSTGRES_PASSWORD`, `SECRET_KEY`, `ADMIN_PASSWORD`, `DP_WORKER_TOKEN`, `ADMIN_PATH`. `CLAUDE_CODE_OAUTH_TOKEN` là tuỳ chọn.
- **Admin** ở `https://<API_DOMAIN>/<ADMIN_PATH>/admin`, ví dụ `https://116-118-44-79.sslip.io/<ADMIN_PATH>/admin`.
  - Bản build Pages (`VITE_ADMIN=false`) không chứa route hay bất kỳ dòng code Admin nào; workflow kiểm tra điều này mỗi lần build.
  - CORS chỉ cho phép trang Pages gọi `GET` không kèm header, nên trang Pages không gửi được token tới API Admin.
  - Đường dẫn bí mật chỉ là một lớp che thêm; Admin vẫn bắt đăng nhập bằng mật khẩu.
  - Đổi `ADMIN_PATH` rồi chạy lại Deploy thì đường dẫn cũ hết dùng được.
- **Variable** `API_DOMAIN`: mặc định là `116-118-44-79.sslip.io`. sslip.io là DNS công cộng trỏ tên đó về đúng IP; có tên miền riêng thì đặt tên đó vào biến này.
- Máy chủ cần: Docker và Compose v2 (user của runner thuộc nhóm `docker`), cổng **80 và 443 mở ra Internet** (Let's Encrypt và người đọc đều cần).

Đăng nhập CLI cho worker, **một lần** qua SSH. Thông tin được lưu trong volume `daily-papers_agent-home`, nên deploy lại hay rebuild cũng không mất:

```bash
docker exec -it daily-papers-worker-1 kimi login     # device code: mở URL trên điện thoại/laptop
docker exec -it daily-papers-worker-1 claude         # (tuỳ chọn) gõ /login
```

Sau đó vào Admin → Workers: runner hiện xanh là xong. Cấu hình model, thứ tự runner, số job song song ngay trên đó.

Đổi mật khẩu admin: `ADMIN_PASSWORD` chỉ được dùng ở lần khởi động **đầu tiên**. Về sau đổi bằng
`docker exec -it daily-papers-api-1 dp-admin set-password`. Đổi xong thì mọi phiên đăng nhập cũ hết hiệu lực.

### Chạy tay không qua Actions

```bash
cp .env.copy .env            # điền POSTGRES_PASSWORD, SECRET_KEY, ADMIN_PASSWORD, DOMAIN, CORS_ORIGINS, DP_WORKER_TOKEN
docker compose up -d --build
set -a; . ./.env; set +a
docker compose exec -e DP_WORKER_TOKEN api dp-admin ensure-worker server
```

## Tìm kiếm

`GET /api/search?q=&tag=&start=&end=&sort=relevance|newest|upvotes&limit=&offset=` dùng full-text search của Postgres:
- Mỗi bài có một tsvector trong bảng `paper_search`, đánh trọng số A (mã arXiv, tiêu đề, tag), B (vấn đề, ý tưởng), C (kết quả, kết luận, ví dụ, tác giả).
- Văn bản được bỏ dấu bằng `unaccent` và dùng cấu hình `simple`, nên "khuech tan" tìm ra "khuếch tán" và "LoRA" khớp với "lora".
- Mọi từ trong truy vấn đều phải khớp; từ đang gõ dở được khớp theo tiền tố.
- Chỉ mục được cập nhật trong cùng transaction với lúc nộp bài, đổi hoặc gộp tag, và nhập dữ liệu cũ.

## Việc hằng ngày

- Lịch chạy lúc `daily_time` (mặc định 10:00 giờ VN), lấy danh sách của ngày hôm trước, tự chạy bù các ngày bị lỡ trong `catch_up_days`.
- **Hệ thống tắt mấy ngày?** Admin → Tổng quan → *Chạy lại ngày*: tick các ngày còn thiếu (hoặc chọn khoảng ngày) → Chạy. Hoặc:
  ```bash
  docker exec daily-papers-api-1 dp-admin backfill 2026-11-20..2026-11-25
  ```
- Bài đã biên mục xuất hiện lại: chỉ cập nhật upvote, không tốn lượt agent.
- Theo dõi job và log trực tiếp: Admin → Hàng đợi. Job lỗi thử lại tối đa `max_attempts` lần (lần sau dùng runner dự phòng), rồi chuyển sang ứng viên kế tiếp.

## Chạy worker trên máy cá nhân (dùng login sẵn có)

```bash
cd worker && uv venv && uv pip install -e '.[browser]' && .venv/bin/playwright install chromium --only-shell
DP_SERVER=https://<DOMAIN> DP_WORKER_TOKEN=dpw_... .venv/bin/dp-worker start
.venv/bin/dp-worker doctor        # CLI nào đã cài / đã đăng nhập
```

## Phát triển

```bash
docker run -d --name dp-dev-pg -e POSTGRES_USER=dp -e POSTGRES_PASSWORD=dp -e POSTGRES_DB=dp -p 127.0.0.1:55432:5432 postgres:16-alpine
cd backend && uv venv && uv pip install -e '.[dev]'
DATABASE_URL=postgresql+psycopg://dp:dp@127.0.0.1:55432/dp ADMIN_PASSWORD=... SECRET_KEY=dev \
  .venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --reload
.venv/bin/pytest                    # cần Postgres ở 127.0.0.1:55432 (tạo DB dp_test riêng)
cd ../frontend && npm run dev       # /api được proxy sang :8000;  npm run dev:mock = không cần backend
cd ../worker && .venv/bin/pytest
```

## Backup

Service `backup` dump Postgres mỗi đêm vào volume `backups` (`dp-YYYY-MM-DD.dump`). Khôi phục:
`docker exec -i daily-papers-db-1 pg_restore -U dp -d dp --clean < dp-2026-11-29.dump`. Bản cũ không tự xoá.
