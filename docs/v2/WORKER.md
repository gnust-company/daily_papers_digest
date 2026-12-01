# Worker & runner — thiết kế

Cập nhật 2026-11-29: đã triển khai (`worker/`). Giai đoạn này **chỉ hỗ trợ Kimi Code và Claude Code**; Codex và Gemini để sau. Phần này trả lời: worker gọi agent như thế nào, hỗ trợ những CLI nào, đăng nhập ra sao khi chạy trong Docker, và cấu hình ở đâu.

## 1. Nguyên tắc

1. **Worker không parse câu trả lời của agent.** Agent nộp kết quả bằng cách tự gọi lệnh `dp submit result.json` trong shell. Server validate theo schema và trả lỗi ngay để agent sửa trong cùng phiên. Output của CLI (stream-json) chỉ dùng để hiển thị log trong Admin. Nhờ vậy CLI nào chạy được lệnh shell thì dùng được, không phụ thuộc định dạng output riêng của từng CLI.
2. **Mỗi CLI là một adapter nhỏ** khoảng 50 dòng: dò binary, kiểm tra đăng nhập, dựng lệnh, đọc log. Muốn thêm CLI mới thì chỉ cần viết thêm một adapter.
3. **Agent không cần internet để đọc paper.** Worker tải sẵn arXiv HTML (chuyển sang `paper.md`) và PDF vào workspace. Agent chỉ cần mạng để gọi API của model và lệnh `dp`.
4. **Container mới là sandbox thật.** Cờ phân quyền của CLI chỉ là lớp bảo vệ thứ hai.

## 2. Hai cách chạy worker (cùng một code)

| | A. Trong `docker-compose.yml` của server (mặc định) | B. Chạy trực tiếp trên máy bạn |
| --- | --- | --- |
| Lệnh | `docker compose up -d` (có sẵn service `worker`) | `uvx dp-worker start --server http://<server-ip>:18088` |
| Đăng nhập CLI | Đăng nhập **một lần** bên trong container (xem mục 3) | **Dùng luôn login có sẵn** trong terminal của bạn |
| Khi nào dùng | Server chạy 24/7, không phụ thuộc máy cá nhân | Muốn dùng gói subscription trên laptop/desktop, hoặc server yếu |

Cả hai chỉ cần kết nối **chiều ra** tới server (poll HTTP), không mở port nào. Có thể chạy cùng lúc: server tự chia job theo ai claim trước.

## 3. Đăng nhập — "ở máy tôi chỉ cần vào terminal login"

Trong container cũng làm đúng như vậy. Container có một **volume riêng `agent-home`** gắn vào `/home/agent`, nơi các CLI lưu thông tin đăng nhập (`~/.kimi`, `~/.claude`, `~/.codex`, `~/.gemini`). Bạn chỉ cần mở terminal **vào trong container** và login một lần:

```bash
docker compose exec -it worker kimi login          # device code: in ra URL + mã, mở trên điện thoại/laptop nào cũng được
docker compose exec -it worker claude              # gõ /login, dán URL vào trình duyệt, dán mã lại vào terminal
docker compose exec -it worker codex login --device-auth
docker compose exec -it worker gemini              # chọn "Login with Google", đặt NO_BROWSER=true để CLI in URL ra
```

- Volume giữ lại khi rebuild hay update image, nên **không phải login lại**. CLI tự refresh token vì volume ghi được.
- Server không cần có trình duyệt: device code / dán URL chạy được trên terminal SSH thuần.
- Không muốn login trong container thì dùng **token dài hạn hoặc API key** đặt trong `.env` của server:

| Runner | Login trong container | Thay thế bằng biến môi trường |
| --- | --- | --- |
| Kimi Code | `kimi login` (device code, `--region global` hoặc `mainland-cn`) | Provider có API key qua `kimi provider add` (sẽ kiểm tra ở giai đoạn 2) |
| Claude Code | `claude` → `/login` | `CLAUDE_CODE_OAUTH_TOKEN` (tạo bằng `claude setup-token` **trên máy bạn**, dùng gói subscription) hoặc `ANTHROPIC_API_KEY` |
| Codex | `codex login --device-auth` | `OPENAI_API_KEY` |
| Gemini CLI | `gemini` → Login with Google | `GEMINI_API_KEY` |

- **Admin hiện trạng thái đăng nhập** của từng runner trên từng worker. Worker kiểm tra định kỳ bằng lệnh nhẹ như `claude auth status` / `kimi doctor` / một prompt `ping`. Khi token hết hạn, Admin báo đỏ kèm đúng lệnh cần chạy, nên không phải đợi job lỗi mới biết.
- Có thể làm thêm sau (không bắt buộc ở giai đoạn 2): bấm "Đăng nhập" trên Admin. Worker chạy `kimi login` hoặc `codex login --device-auth`, bắt URL và mã rồi hiện trên web để bạn bấm. Cách này chỉ áp dụng được với CLI dùng device code.

> Lưu ý: dùng gói subscription (Kimi, Claude Pro/Max, ChatGPT) để chạy tự động cần xem điều khoản của từng nhà cung cấp. Nếu cần chắc chắn thì dùng API key.

## 4. Runner hỗ trợ

| Runner | Ưu tiên | Lệnh chạy không tương tác | File hướng dẫn CLI tự đọc |
| --- | --- | --- | --- |
| **Kimi Code** (`kimi`) | Mặc định | `kimi -p "$PROMPT" --output-format stream-json --skills-dir skills [-m <model>]` | `AGENTS.md` (workspace được `git init` để Kimi coi là project root) + skill `dp` |
| **Claude Code** (`claude`) | Hỗ trợ | `claude -p "$PROMPT" --output-format stream-json --verbose --model <model> --allowedTools "Bash(dp:*)" Read Write Edit Glob Grep` | `CLAUDE.md` (symlink tới `AGENTS.md`) |
| Codex (`codex`) | Sau | `codex exec --json --skip-git-repo-check -m <model> --sandbox workspace-write -c sandbox_workspace_write.network_access=true "$PROMPT"` | `AGENTS.md` |
| Gemini CLI (`gemini`) | Sau | `gemini -p "$PROMPT" -o stream-json --approval-mode yolo -m <model>` | `GEMINI.md` (symlink) |
| Copilot CLI, OpenCode | Sau | Viết adapter khi cần | |

Các cờ trên lấy từ `--help` của CLI đang cài trên máy (Kimi Code 2.5.3, Claude Code 2.1.332, Gemini CLI 0.56.0). Codex chưa chạy được trên máy hiện tại (gói npm thiếu binary nền tảng), nên cờ của Codex lấy theo tài liệu và sẽ kiểm tra lại ở giai đoạn 2.

**Giới hạn công cụ của agent:**
- Claude dùng `--allowedTools`: chỉ được chạy `dp` và đọc/ghi file. Mọi lệnh shell khác bị từ chối vì `-p` không hỏi lại.
- Kimi ở chế độ `-p` tự duyệt mọi lệnh (tài liệu Kimi: `-p` **không được** kết hợp với `--auto`/`--yolo`, CLI sẽ thoát ngay), nên dựa vào container: user không phải root, `no-new-privileges`, chỉ thấy thư mục job, mạng ra ngoài giới hạn ở API server, arXiv và nhà cung cấp model.
- Codex dùng sandbox riêng. Nếu sandbox của Codex không chạy được trong Docker (landlock/seccomp) thì tắt đi và cũng dựa vào container.

## 5. Vòng đời một job

```
claim ──► chuẩn bị workspace ──► chạy CLI ──► agent gọi dp ──► kết thúc
                                    │            ├─ dp submit  → server validate → OK: job xong
                                    │            ├─ dp reject  → server lấy ứng viên kế tiếp
                                    │            └─ CLI thoát mà chưa submit → fail (thử lại)
                                    └─ log stream-json → job_events (Admin xem trực tiếp)
```

1. **Claim:** `POST /api/worker/claim` trả về job, `job_token` (chỉ dùng được cho job này), runner và model được chọn.
2. **Workspace** `/work/<job_id>/` (xoá sau khi xong):
   - `AGENTS.md`: quy tắc, schema output, topic loại trừ, ràng buộc của "tờ giấy" animation (tỉ lệ `dp-aspect` 4:3–2:1, co giãn theo khung, chữ ≥ 10px ở 320px, theo theme `.light` / `.dark`, ≤300 KB, không tải gì từ ngoài). Ý tưởng hình vẽ để agent tự do.
   - Symlink `CLAUDE.md` và `GEMINI.md` trỏ tới `AGENTS.md`.
   - `paper.json`: metadata và link. `paper.md`: arXiv HTML đã chuyển sang markdown. `paper.pdf`: dự phòng khi không có bản HTML.
   - `skills/dp/SKILL.md`: hướng dẫn dùng `dp` (cho runner nào hỗ trợ skill).
   - Biến môi trường: `DP_SERVER`, `DP_JOB_TOKEN`, `HOME=/home/agent` (để CLI thấy thông tin đăng nhập), `TMPDIR=/work/<job_id>/tmp`.
3. **Chạy CLI** với prompt ngắn, phần còn lại nằm trong `AGENTS.md`:
   > Bạn đang biên mục một paper. Đọc AGENTS.md, paper.json, paper.md. Tìm tag bằng `dp tags search`. Viết result.json và animation.html, kiểm tra bằng `dp check`, rồi nộp bằng `dp submit result.json`. Nếu bài là survey hoặc thuộc topic bị loại trừ thì dùng `dp reject --reason "..."`.
4. **Lệnh `dp`** (một file Python, cài sẵn trong image):

   | Lệnh | Việc |
   | --- | --- |
   | `dp tags search <q>` | Tìm tag có sẵn và alias |
   | `dp tags propose <name> --reason "..."` | Đề xuất tag mới (gắn trạng thái pending) |
   | `dp tags rename <old> <new> --reason "..."` | Đề nghị đổi tên tag |
   | `dp check result.json` | Validate schema ở server, mở `animation.html` bằng Chromium local ở 320px và 720px rộng (cao theo tỉ lệ khai báo), cả hai theme: lỗi console, request ra ngoài, tràn khung, chữ quá nhỏ, nền không đổi theo theme, khung trống. Lưu ảnh chụp vào `check/`, chụp thumbnail. Trả lỗi cụ thể để agent sửa |
   | `dp submit result.json` | `dp check`, sau đó nộp. Nộp được thì job xong |
   | `dp reject --reason "..."` | Từ chối bài |

5. **Timeout:** mặc định 20 phút. Heartbeat 15 giây một lần để gia hạn lease. Hết giờ thì kill cả nhóm tiến trình.
6. **Thử lại:** tối đa 2 lần. Có thể chuyển sang runner dự phòng, ví dụ Kimi lỗi thì lần sau dùng Claude.

## 6. Cấu hình

**a) Trên máy worker, chỉ cần 2 biến** (`.env` của compose hoặc tham số của `dp-worker`):

```env
DP_SERVER=https://papers.example.com
DP_WORKER_TOKEN=dpw_xxx         # tạo trong Admin → Workers → Thêm worker, chỉ hiện một lần
```

**b) Phần còn lại cấu hình trên Admin**, lưu ở server và worker đọc lại sau mỗi heartbeat:

```jsonc
{
  "concurrency": 1,                  // số job chạy song song trên worker này
  "timeout_min": 20,
  "runners": {
    "kimi":   { "enabled": true,  "model": "kimi-k2.5",  "extra_args": [] },
    "claude": { "enabled": true,  "model": "sonnet",     "extra_args": [] },
    "codex":  { "enabled": false, "model": "gpt-5-codex" },
    "gemini": { "enabled": false, "model": "gemini-2.5-pro" }
  },
  "order": ["kimi", "claude"]        // runner chính, sau đó là dự phòng khi thử lại
}
```

Worker báo về các runner **dò được** (binary và phiên bản) cùng **trạng thái đăng nhập**. Admin chỉ cho bật runner đã có trên worker đó.

**c) Cài đặt chung** (Admin → Cài đặt, đã có trong mockup): giờ chạy, N bài/ngày, upvote tối thiểu, số lần thử lại, từ khoá lọc sơ bộ, topic loại trừ, ràng buộc animation.

## 7. Image worker

```dockerfile
FROM python:3.12-slim
ARG RUNNERS="kimi,claude"              # chọn CLI cài vào image: kimi,claude,codex,gemini
# Node 22 cho claude/codex/gemini (npm), bộ cài chính thức cho kimi, Playwright Chromium cho dp check
RUN useradd -m -d /home/agent agent
USER agent
VOLUME /home/agent                     # nơi lưu login của các CLI → volume agent-home
```

```yaml
worker:
  build: { context: ./worker, args: { RUNNERS: "kimi,claude" } }
  env_file: .env
  volumes: [agent-home:/home/agent]
  security_opt: [no-new-privileges:true]
  restart: unless-stopped
  # không có ports
```

## 8. Đã kiểm chứng

- `kimi -p … --output-format stream-json` (Kimi Code 2.5.3): mỗi dòng là JSON với `role` = `assistant` (`content` hoặc `tool_calls`), `tool`, `meta` (`system.version`, `session.resume_hint`). Exit 0 khi xong, 1 khi chưa đăng nhập.
- Thông tin đăng nhập của Kimi Code nằm ở `KIMI_CODE_HOME` (mặc định `~/.kimi-code`); trong container là volume `agent-home`.
- Claude Code: `claude auth status --json` trả `loggedIn`; `--allowedTools` là tham số variadic nên luôn đặt cuối lệnh.
- `dp check` mở animation bằng Chromium đúng kích thước khung trên trang (320px và 720px rộng, cả hai theme), chặn mọi request ra ngoài, bắt lỗi console, tràn khung, chữ dưới 10px trên điện thoại (cả chữ vẽ trên canvas), nền không đổi theo theme và khung trống. Lần chạy thử đã bắt được một lỗi thật trong animation mẫu (timestamp `requestAnimationFrame` âm làm vòng lặp dừng hẳn); quy tắc này đã được thêm vào AGENTS.md.
