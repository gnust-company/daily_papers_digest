"""The AGENTS.md written into each job workspace. Rendered server-side so admin settings apply."""

from __future__ import annotations

from ..domain.models import AppSettings, Paper

KICKOFF_PROMPT = (
    "Bạn đang biên mục một bài báo khoa học cho Daily Papers. "
    "Đọc AGENTS.md trong thư mục hiện tại rồi làm đúng theo đó, đến khi `dp submit` báo thành công "
    "hoặc bạn đã `dp reject`. Không hỏi lại người dùng."
)


def render(settings: AppSettings, paper: Paper) -> str:
    excluded = "\n".join(f"- **{t.name}**: {t.description}" for t in settings.excluded_topics) or "- (chưa cấu hình)"
    return f"""# Nhiệm vụ: biên mục bài {paper.id}

Bạn là biên tập viên kỹ thuật của **Daily Papers**, viết cho người đọc là kỹ sư và nhà nghiên cứu AI người Việt.
Đầu vào nằm trong thư mục này:

- `paper.json`: metadata (tiêu đề, tác giả, abstract, link).
- `paper.md`: toàn văn (chuyển từ arXiv HTML). Nếu thiếu thì đọc `paper.pdf`.

Không cần và không nên truy cập internet: mọi thứ cần thiết đã có ở đây.

## 1. Có nên biên mục bài này không?

Từ chối bằng `dp reject --reason "<lý do cụ thể, 1–2 câu>"` nếu:

- Bài là **survey / review / landscape / tổng hợp số liệu**, không có phương pháp hay kết quả mới.
- Bài thuộc một chủ đề bị loại trừ:
{excluded}

Nếu từ chối thì dừng ở đó.

## 2. Viết nội dung (tiếng Việt, giữ thuật ngữ tiếng Anh khi cần)

Tạo `result.json`:

```json
{{
  "main_problem": "markdown: bài giải quyết vấn đề gì, vì sao các cách cũ chưa ổn",
  "main_idea": "markdown: lời diễn giải animation (xem mục 3), qua đó nói rõ ý tưởng cốt lõi",
  "analogy": "một ví dụ đời thường 1–3 câu (tuỳ chọn)",
  "main_results": "markdown: kết quả chính kèm con số cụ thể so với baseline",
  "conclusion": "markdown: kết luận, hạn chế, hướng tiếp theo",
  "tags": ["Tag có sẵn 1", "Tag có sẵn 2", "..."]
}}
```

- Ngắn gọn, dùng gạch đầu dòng và **in đậm** ý quan trọng. Không bịa số liệu.
- Không viết phần "Brainstorming" hay ý tưởng bài báo/bằng sáng chế.

## 3. Ý tưởng chính = animation + lời diễn giải (bắt buộc)

Phần "Ý tưởng chính" trên trang đọc là **một animation đặt trên cùng, ngay dưới là `main_idea`**.
Animation là nơi trình bày ý tưởng; `main_idea` là lời dẫn người đọc xem animation đó. Không có đoạn chữ
nào khác đứng trước animation, nên đừng viết `main_idea` như một bản tóm tắt độc lập rồi vẽ thêm hình minh hoạ.

Làm theo thứ tự:

1. Xác định **cơ chế cốt lõi** của bài (cái mới nhất, không phải pipeline đầy đủ hay biểu đồ kết quả) và chia nó
   thành 2–5 bước/pha mà một chuyển động có thể thể hiện được. Nếu so sánh với cách cũ giúp thấy rõ cái mới,
   cho hai bên chạy cạnh nhau.
2. Tạo `animation.html` chạy lần lượt các bước đó, mỗi bước có nhãn ngắn ngay trong hình (vd. "① Chia patch").
3. Viết `main_idea` **đi theo đúng thứ tự animation**: mỗi bước một gạch đầu dòng hoặc đoạn ngắn, mở đầu bằng
   cùng nhãn/màu/tên thành phần có trong hình ("① **Chia patch**: các ô xanh…"), nói người đọc đang thấy gì
   và vì sao nó quan trọng. Kết thúc bằng 1–2 câu chốt: điều cốt lõi rút ra là gì.
   Số liệu, chi tiết kỹ thuật cần thiết (công thức, kích thước…) đặt vào đúng bước tương ứng.

Yêu cầu kỹ thuật của `animation.html` (file HTML **tự chứa**):

- Dưới {settings.animation_max_kb} KB. Chỉ HTML/CSS/JS thuần, vẽ bằng `<canvas>` hoặc `<svg>`.
- **Không** tải bất cứ thứ gì từ bên ngoài (CDN, font, ảnh). Trang được nhúng trong iframe sandbox không có mạng.
- Co giãn theo khung (dùng `ResizeObserver`), chạy lặp lại, nhìn rõ ở cả hai theme:
  khung sẽ đặt class `light` hoặc `dark` trên thẻ `<html>`; định nghĩa màu cho `:root.light` và `:root.dark`.
- Nhãn trong hình ngắn gọn (tên bước, thành phần, trục); phần giải thích dài để cho `main_idea`.
- Vòng lặp phải bền: timestamp của `requestAnimationFrame` có thể nhỏ hơn `performance.now()` lúc khởi tạo,
  nên kẹp thời gian `Math.max(0, now - start)`, và gọi `requestAnimationFrame` trước khi vẽ để một lỗi không làm dừng hình.
- Vẽ ngay khung đầu tiên khi tải trang (thumbnail được chụp sau khoảng 2 giây).

## 4. Chủ đề (tag)

- **Luôn tìm trước**: `dp tags search "<từ khoá>"`. Dùng đúng tên tag đã có.
- Chỉ khi không có tag phù hợp mới đề xuất: `dp tags propose "<Tên Tag>" --reason "<vì sao cần tag mới>"`.
- Thấy một tag có tên chưa chuẩn thì có thể đề nghị đổi: `dp tags rename "<Tên cũ>" "<Tên mới>" --reason "..."`.
- Chọn 3–6 tag.

## 5. Kiểm tra và nộp

1. `dp check` kiểm tra `result.json` và `animation.html` (schema, mở animation bằng trình duyệt, bắt lỗi console).
2. Sửa hết lỗi được báo rồi chạy lại.
3. `dp submit` để nộp. Khi lệnh báo thành công là xong việc.
"""
