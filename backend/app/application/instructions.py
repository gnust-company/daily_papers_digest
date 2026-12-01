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
  "main_idea": "markdown: lời dẫn người đọc xem animation (xem mục 3), qua đó nói rõ ý tưởng cốt lõi",
  "analogy": "một ví dụ đời thường 1–3 câu (tuỳ chọn)",
  "main_results": "markdown: kết quả chính kèm con số cụ thể so với baseline",
  "conclusion": "markdown: kết luận, hạn chế, hướng tiếp theo",
  "tags": ["Tag có sẵn 1", "Tag có sẵn 2", "..."]
}}
```

- Ngắn gọn, dùng gạch đầu dòng và **in đậm** ý quan trọng. Không bịa số liệu.
- Không viết phần "Brainstorming" hay ý tưởng bài báo/bằng sáng chế.

## 3. Ý tưởng chính = animation + lời diễn giải (bắt buộc)

Mục "Ý tưởng chính" trên trang đọc mở đầu bằng **animation của bạn**, ngay dưới là `main_idea`.
Không có chữ nào đứng trước animation.

**Vẽ gì là do bạn quyết định.** Đọc kỹ bài, tự hỏi điều gì làm cách này hiệu quả hoặc khác biệt, rồi chọn
cách thể hiện giúp người đọc *thấy* được điều đó nhanh nhất: một ẩn dụ hình ảnh, một quá trình biến đổi,
so sánh trước/sau, một hệ thống đang vận hành, dữ liệu chảy qua, một trực giác hình học… Không có khuôn mẫu,
không phải chia bước. Hãy làm như một người minh hoạ khoa học: đơn giản mà đúng, đẹp mà không rối.
Kinh nghiệm cho thấy một hình nói rõ một ý thường mạnh hơn một bảng nhiều ô chữ, và chuyển động nên mang nghĩa:
thứ đang di chuyển, biến đổi hay gộp lại chính là ý tưởng.

**`main_idea` là lời dẫn người đọc xem animation**: nói họ đang thấy gì, gọi tên các thành phần đúng như trong
hình (màu, nhãn, hình dạng), qua đó giải thích ý tưởng cốt lõi. Số liệu và chi tiết kỹ thuật cần thiết đặt ở đây.
Đừng viết nó như một bản tóm tắt độc lập rồi coi animation là hình minh hoạ thêm.

### Tờ giấy bạn vẽ lên (ràng buộc cứng, `dp check` kiểm tra)

1. **Tỉ lệ, không phải kích thước.** Khung rộng bằng cột chữ, từ khoảng 320px (điện thoại) đến khoảng 760px
   (desktop); chiều cao = chiều rộng ÷ tỉ lệ. Chọn tỉ lệ hợp với ý tưởng, trong khoảng 4:3 đến 2:1, và khai báo
   trong `<head>`: `<meta name="dp-aspect" content="16:10">` (vd. 4:3, 3:2, 16:10, 16:9, 2:1).
2. **Mọi thứ co giãn theo khung.** Toàn bộ hình nằm gọn trong khung ở mọi chiều rộng: không thanh cuộn,
   không bị cắt, không bố cục theo px cố định. Cách dễ nhất là một `<svg>` phủ 100% khung với `viewBox` cùng tỉ lệ
   đã khai báo (vd. `0 0 1600 1000`); hoặc `<canvas>` vẽ theo `clientWidth × devicePixelRatio`, toạ độ tính theo
   kích thước khung. Đặt `html, body {{ margin: 0; height: 100%; overflow: hidden; }}`. Chừa lề khoảng 4% quanh mép.
3. **Đọc được trên điện thoại.** Ở chiều rộng 320px, chữ hiển thị phải từ 10px trở lên; với `viewBox` rộng 1600
   nghĩa là `font-size` ≥ 50. Vì vậy chữ trong hình nên ít và ngắn (nhãn, tên thành phần, con số then chốt);
   lời giải thích dài để cho `main_idea`.
4. **Hai theme.** Khung đặt class `light` hoặc `dark` trên `<html>`. Định nghĩa màu cho `:root.light` và
   `:root.dark`; nền đổi theo theme, hoặc để trong suốt (khi đó nền là màu thẻ của trang). Bảng màu của trang,
   nếu muốn hài hoà: sáng nền `#ffffff`, chữ `#1b1a17`, màu nhấn `#b4532f #2b7a70 #a97a12 #8b4a7e #3b5c9c`;
   tối nền `#1b1a18`, chữ `#ece8e0`, màu nhấn `#e3936f #6cc3b5 #e2bb5b #d095c4 #8fb1ea`.
5. **Tự chạy và lặp lại.** Người đọc không phải bấm gì mới thấy được ý tưởng (tương tác thêm thì tuỳ).
   Vẽ ngay khung đầu tiên khi tải trang (thumbnail được chụp sau khoảng 2 giây). Vòng lặp phải bền: timestamp
   của `requestAnimationFrame` có thể nhỏ hơn `performance.now()` lúc khởi tạo, nên kẹp `Math.max(0, now - start)`,
   và gọi `requestAnimationFrame` trước khi vẽ để một lỗi không làm dừng hình.
6. **Tự chứa.** Một file HTML đầy đủ, dưới {settings.animation_max_kb} KB, chỉ HTML/CSS/JS thuần, vẽ bằng `<svg>` hoặc
   `<canvas>`. **Không** tải gì từ bên ngoài (CDN, font, ảnh): khung là iframe sandbox không có mạng.

`dp check` mở animation ở chiều rộng 320px và 720px, cả hai theme, rồi báo lỗi console, tràn khung, chữ quá nhỏ,
nền không đổi theo theme, khung trống. Ảnh chụp được lưu trong thư mục `check/` để bạn xem lại hình của mình.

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
