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
GitHub Pages  https://gnust-company.github.io/daily_papers_digest/   trang đọc TĨNH (không gọi server)
      ▲  publish-pages.yml: export JSON từ Postgres → build → deploy
116.118.44.79 (runner-79)  docker compose -p daily-papers
  db (Postgres 16 + FTS) · api (FastAPI) · web (Caddy, http://116.118.44.79:18088) · worker (Kimi Code / Claude Code) · backup
```

Trang đọc là site tĩnh. Mạng của người đọc chỉ cần vào được `github.io`, nên trang không gọi API nào. Server không dùng tên miền: Caddy nghe HTTP thường ở `ip:port`.

- **`.github/workflows/deploy.yml`**: chạy khi push lên `main` hoặc chạy tay.
  - Job `server` chạy trên `runner-79`: ghi `.env` từ secrets, build, bật stack, đăng ký worker.
  - Sau đó gọi `publish-pages.yml`.
  - Caddy publish cổng `HTTP_PORT` (mặc định 18088) trên mọi interface; nếu cổng đã bị chương trình khác giữ thì deploy dừng và báo lỗi.
- **`.github/workflows/publish-pages.yml`**: trên runner, chạy `dp-admin export-static` (chỉ các ngày digest trong `public_window_days`, mặc định 365), so hash với bản đang chạy trên Pages, khác thì build bản tĩnh và deploy. Được kích hoạt:
  - **Khi một ngày digest chạy xong**: API gửi `workflow_dispatch`. Cần secret `PAGES_DISPATCH_TOKEN`; các ngày xong gần nhau (chạy bù) được gộp thành một lần build.
  - Bằng `docker exec daily-papers-api-1 dp-admin publish`, hoặc nút *Run workflow*.
  - Lịch dự phòng 13:30 và 21:00 (giờ VN), phòng khi bị lỡ.
- **`.github/workflows/migrate-legacy.yml`**: chạy tay một lần để nhập toàn bộ digest v1 từ MinIO. Chạy lại cũng an toàn: bài đã có thì bỏ qua.
- **`.github/workflows/worker-model.yml`**: chạy tay để đổi model cho worker trên server. Workflow gửi một câu hỏi một dòng bằng model đó, nếu CLI trả lời được thì lưu vào cấu hình worker, giống Admin → Workers. Kimi Code nhận alias trong `config.toml`; sau `kimi login`, alias có dạng `kimi-code/<id>`, vd. `kimi-code/kimi-k2.7-code`. Workflow in danh sách alias đang có. Làm bằng tay thì dùng `docker exec daily-papers-api-1 dp-admin worker-model server kimi kimi-code/kimi-k2.7-code --primary`.
- **Cửa sổ:** đổi bằng `docker exec daily-papers-api-1 dp-admin set public_window_days 365`, hoặc trong Admin → Cài đặt.
  - Bài cũ hơn vẫn nằm trong DB và vẫn được dùng làm cache.
  - Link tới bài ngoài cửa sổ tự chuyển sang trang Hugging Face của bài.
- **Secrets:**
  - Bắt buộc: `POSTGRES_PASSWORD`, `SECRET_KEY`, `ADMIN_PASSWORD`, `DP_WORKER_TOKEN`.
  - Tuỳ chọn: `PAGES_DISPATCH_TOKEN` (fine-grained PAT, chỉ repo này, quyền *Actions: Read and write*), `CLAUDE_CODE_OAUTH_TOKEN`.
- **Variables:** `ADMIN_ENABLED` (`false` = tắt Admin), `HTTP_PORT` (mặc định 18088).
- **Admin**, khi `ADMIN_ENABLED=true`: http://116.118.44.79:18088/admin, đăng nhập bằng mật khẩu admin.
  HTTP thường nên mật khẩu đi dạng chưa mã hoá; muốn kín hơn thì vào qua SSH tunnel
  (`ssh -L 18088:127.0.0.1:18088 <user>@116.118.44.79`, rồi mở http://localhost:18088/admin).

Đăng nhập CLI cho worker, **một lần** qua SSH. Container chạy bằng user `agent` (HOME=`/home/agent`), và cả `/home/agent` là volume `daily-papers_agent-home`. Kimi Code ghi token OAuth thành file trong `~/.kimi-code` (không dùng keyring), Claude Code ghi vào `~/.claude` và `~/.claude.json`, nên deploy lại hay rebuild cũng không mất. Chỉ mất khi xoá volume (`docker compose down -v`, `docker volume rm`):

```bash
docker exec -it daily-papers-worker-1 kimi login     # device code: mở URL trên điện thoại/laptop
docker exec -it daily-papers-worker-1 claude         # (tuỳ chọn) gõ /login
```

Sau đó vào Admin → Workers: runner hiện xanh là xong. Cấu hình model, thứ tự runner, số job song song ngay trên đó.

Đổi mật khẩu admin: `ADMIN_PASSWORD` chỉ được dùng ở lần khởi động **đầu tiên**. Về sau đổi bằng
`docker exec -it daily-papers-api-1 dp-admin set-password`. Đổi xong thì mọi phiên đăng nhập cũ hết hiệu lực.

### Chạy tay không qua Actions

```bash
cp .env.copy .env            # điền POSTGRES_PASSWORD, SECRET_KEY, ADMIN_PASSWORD, HTTP_PORT, CORS_ORIGINS, DP_WORKER_TOKEN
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
DP_SERVER=http://116.118.44.79:18088 DP_WORKER_TOKEN=dpw_... .venv/bin/dp-worker start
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
