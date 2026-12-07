# SửToon — dựng phim hoạt hình lịch sử từ kịch bản

Bạn viết kịch bản, tool tách thành các shot rồi dựng từng shot thành video. Dựng xong, bạn có thể **chọn bất kỳ tài nguyên nào trong một shot** (bối cảnh, nhân vật, ảnh chèn) và **thay bằng tài nguyên khác trong kho**. Tool chỉ dựng lại đúng shot đó.

Engine dựng (rối giấy 2D, skia) lấy từ dự án `Animation`. Toàn bộ kho tài nguyên là bộ mới, vẽ bằng code theo cùng phong cách, chủ đề **phong kiến Việt Nam và Trung Quốc**. Tool không chép asset nào của dự án gốc.

## Chạy

Nháy đúp **`SuToon-Desktop-Portable.exe`**. App mở thành một cửa sổ Windows riêng, không cần trình duyệt và không cần cài gì thêm.

- App tự chạy bộ dựng (Python portable trong `runtime\python`, ffmpeg trong `runtime\ffmpeg`) ở chế độ ẩn. Đóng cửa sổ thì bộ dựng cũng dừng. Nếu đang dựng dở, app sẽ hỏi lại trước khi đóng.
- App cần **Microsoft Edge WebView2 Runtime**, có sẵn trên Windows 10/11. Nếu máy thiếu, app sẽ báo kèm link cài.
- Muốn mang sang máy khác: chép **cả thư mục** (exe, các file `*.dll`, `sutoon\`, `assets\`, `runtime\`, `config.yaml`). Dự án của bạn nằm trong `projects\`.
- Thanh trên cùng có các nút *Thư mục dữ liệu*, *Thư mục dự án* và *Tải lại*. Nhật ký nằm trong `logs\desktop.log` và `logs\render.log`.

Build lại file exe (sau khi sửa `desktop\SuToon.cs`):

```
runtime\python\python.exe -X utf8 tools\build_desktop.py
```

## Cập nhật

App tự kiểm tra bản mới khi mở và mỗi 4 giờ. Khi có bản mới, app hiện hộp thoại kèm nội dung thay đổi. Bạn cũng có thể kiểm tra bất cứ lúc nào: bấm nút **Cập nhật** trên thanh trên cùng, hoặc vào tab **Tài khoản & Cài đặt**, mục **Cập nhật SửToon**.

Khi bấm **Cập nhật ngay**, app tự tải gói, kiểm tra mã SHA-256, cài đặt, rồi khởi động lại vào bản mới. Bạn không cần giải nén hay mở lại thủ công. Dự án (`projects\`), cài đặt (`settings.json`), cấu hình (`config.yaml`), tài khoản ChatGPT và `runtime\` được giữ nguyên.

Dành cho người phát hành: tăng `__version__` trong `sutoon\__init__.py`, build exe, viết nội dung thay đổi trong `docs\release_notes\<phiên bản>.md`, rồi chạy:

```
runtime\python\python.exe -X utf8 tools\prepare_update.py --notes docs\release_notes\1.0.0.md --publish
```

Lệnh này tạo `dist\SuToon-Update-<phiên bản>.zip` kèm `.sha256` và đăng GitHub Release `v<phiên bản>` (cần GitHub CLI `gh` đã đăng nhập). Mã nguồn trên GitHub không chứa `runtime\` (Python, ffmpeg, Node, Codex, Rhubarb) và các tệp `.exe`/`.dll`. Hai phần này đi kèm bản portable đầy đủ.

## Quy trình

1. Bấm **+ Dự án mới**, đặt tên.
2. Ở tab **Kịch bản**, dán kịch bản hoặc bấm **📂 Mở tệp kịch bản…** (.txt, .md, .srt, Word .docx). Truyện kể, văn xuôi hay kịch bản có thoại đều dùng được.
3. Chia shot theo một trong hai cách:
   - **✨ Phân tích bằng ChatGPT**: GPT đọc kịch bản, chia shot, giữ nguyên lời thoại và lời dẫn, rồi chọn nhân vật, bối cảnh, ảnh chèn, động tác, biểu cảm và đồ cầm tay **chỉ trong kho**. Mất khoảng 1–3 phút. Cần đăng nhập ChatGPT trước.
   - **Tách theo cú pháp**: không cần mạng; viết theo cú pháp ở phần dưới.
4. Ở tab **Lồng tiếng**, xem từng nhân vật đã được chia giọng nào, đổi giọng và bấm **▶ Nghe thử**. Đổi giọng xong, các shot liên quan chuyển sang *cần dựng lại*.
5. Ở tab **Shot**, bấm **Dựng các shot chưa dựng**. Danh sách bên trái hiện mỗi shot một dòng. Bấm một shot để mở khung bên phải: video (có tiếng) và các tài nguyên trong shot. Mỗi tài nguyên có nút **Đổi** để chọn tài nguyên khác trong kho, áp dụng cho *Chỉ shot này* hoặc *Mọi shot*. Tool tự dựng lại shot đó.
   - Bối cảnh có thể đổi sang **ảnh chèn** toàn khung, và ngược lại.
   - Với nhân vật, có thể chỉnh động tác, biểu cảm, hướng, vị trí và đồ cầm tay, rồi bấm *Lưu chỉnh sửa & dựng lại shot*.
6. Bấm **Xuất phim** để ghép các shot và tiếng thành `projects/<dự án>/final.mp4`. Sau đó bấm **Xem phim** hoặc **Lưu phim ra…**.

**Thẻ tên nhân vật:** chỉ nhân vật chính và vai quan trọng có thẻ tên (tên + danh xưng ngắn), hiện một lần ở shot đầu tiên thấy rõ mặt, tối đa 2 thẻ mỗi shot. Khi phân tích bằng ChatGPT, GPT đánh dấu mức độ quan trọng của từng vai. Người hầu, lính vô danh và đám đông không có thẻ tên.

**Cảnh quân đội, đám đông:** vai đám đông (tên bắt đầu bằng *Quân*, *Lính*, *Binh*, *Dân*, *Bá quan*…, ví dụ "Quân Nam Hán") chỉ cần đặt một lần trong shot. Tool tự nhân lên thành đội hình nhiều hàng người đồng phục, không mặt, cùng động tác, đứng sau nhân vật chính, nhỏ và tối dần về phía xa. Cảnh toàn có 3 hàng, cảnh trung 2 hàng, cảnh cận 1 hàng.

Khi bạn chia shot lại, các nhân vật đã đổi tài nguyên ở mức *mọi shot* và các giọng đã chọn vẫn được giữ, theo tên nhân vật. Tool chỉ dựng lại những shot có thay đổi.

## Đăng nhập ChatGPT

Vào tab **Tài khoản & Cài đặt** và bấm **Đăng nhập ChatGPT**. Trình duyệt sẽ mở trang đăng nhập chính thức của OpenAI; đăng nhập xong thì quay lại app.

- SửToon dùng bộ kết nối **Codex CLI chính thức của OpenAI** (`runtime\codex`), giống StoryToon. Phiên đăng nhập do Codex lưu và tự làm mới trong `%LOCALAPPDATA%\SuToon\chatgpt-account`. App không đọc mật khẩu hay token, chỉ hiển thị email và gói tài khoản.
- Lượt dùng tính vào tài khoản ChatGPT của bạn. Có thể nhập tên mô hình riêng; để trống thì dùng mô hình mặc định của tài khoản.
- Kết quả gần nhất GPT trả về được lưu ở `projects/<dự án>/gpt_response.json`. Nếu GPT chọn mã không có trong kho hoặc xếp hai người trùng vị trí, app tự sửa lại.

## Lồng tiếng

- Có hai bộ đọc, giống StoryToon: **CapCut TTS** (32 giọng tiếng Việt Bắc/Nam, module Node trong `sutoon\vendor\capcut_tts`) và **Microsoft Edge TTS**. Cả hai đều cần mạng khi dựng. Nếu CapCut lỗi, app tạm dùng giọng Edge cùng giới để việc dựng không dừng giữa chừng.
- Vào **Tài khoản & Cài đặt** để chọn giọng người kể, giọng nam và nữ mặc định, và tốc độ đọc. Nhân vật mới được tự chia giọng khác nhau theo giới tính và tuổi.
- Nhân vật nhép miệng theo tiếng bằng **Rhubarb Lip Sync** (`runtime
hubarb`). Độ dài mỗi shot tự khớp với độ dài câu đọc.
- Giọng đã tạo được lưu đệm ở `cache\tts`, nên dựng lại cùng câu sẽ không gọi mạng lại.

## Cú pháp kịch bản

```
# Trận Bạch Đằng năm 938          ← tên phim
## Hồi 1: Giặc phương Bắc          ← chương (hiện thẻ tiêu đề)

NHÂN VẬT: Ngô Quyền = tướng Việt @tuong_viet     ← @mã: chỉ định asset trong kho
NHÂN VẬT: Lưu Hoằng Tháo = thái tử Nam Hán, cầm quân

[CẢNH: Điện rồng Nam Hán | đêm]     ← tool tự chọn bối cảnh theo từ khoá; thời điểm: ngày/hoàng hôn/đêm/sương
[CẢNH: @cong_thanh__dusk]           ← chỉ định bối cảnh bằng mã
[CHÈN: bản đồ hành quân]            ← shot ảnh chèn toàn khung

(Ngô Quyền rút kiếm chỉ ra sông)    ← chỉ dẫn sân khấu: suy ra động tác / đồ cầm
Ngô Quyền (giận dữ): Cắm cọc xuống lòng sông!
Người kể: Năm 938, quân Nam Hán kéo sang…
```

Mã của từng tài nguyên: xem tab **Kho tài nguyên**, rê chuột lên một ô để thấy mã.

## Kho tài nguyên (vẽ sẵn)

| Loại | Nội dung |
|---|---|
| Nhân vật (16) | **Việt:** vua (xung thiên, hoàng bào), hoàng hậu, quan văn (mũ cánh chuồn, bổ tử), tướng, lính (nón dấu), nông dân (nón lá), thôn nữ (yếm, khăn mỏ quạ), nho sĩ, bà lão. **Trung:** hoàng đế (mũ miện), hoàng hậu (phượng quan), quan (ô sa), tướng, lính, quân sư (quạt lông), tiểu thư |
| Bối cảnh (9 cảnh, kèm biến thể ngày/hoàng hôn/đêm/sương) | điện rồng Việt, điện rồng Trung, cổng thành, làng quê, sông Bạch Đằng (bãi cọc, chiến thuyền), doanh trại, phố cổ, vườn phủ, chiến trường |
| Ảnh chèn (8) | ngọc tỷ, chiếu chỉ, bản đồ hành quân, kiếm báu, trống đồng, lệnh bài, bình rượu, bút nghiên |
| Động tác (21) | đứng, nói, đi, chạy, chỉ tay, gật, lắc đầu, vái, ôm quyền, quỳ, quỳ tâu, khấu đầu, giơ tay, chém kiếm, cầm vũ khí, suy nghĩ, giận, sợ, ngồi, khóc, ngã xuống |
| Đồ cầm tay | kiếm, giáo, cuộn chiếu, quạt lông, cờ, đuốc, hốt, đèn dầu, gậy… |

Sinh lại kho (sau khi sửa code vẽ trong `sutoon/gen/`):

```
runtime\python\python.exe -X utf8 tools\build_assets.py --only chars --sheet
runtime\python\python.exe -X utf8 tools\build_assets.py --only locs --locs pho_co
```

`--only` nhận `chars`, `locs`, `inserts`, `actions`. Bỏ `--only` thì tool sinh lại tất cả.

## Cấu hình

Cài đặt giọng đọc và GPT chỉnh trong app, lưu ở `settings.json`. Cấu hình kỹ thuật nằm trong `config.yaml`:


- `render`: độ phân giải, fps, bộ mã hoá (`auto` = NVENC nếu có card NVIDIA, không thì libx264), watermark.
- `output.video_dir`: thư mục chép thêm phim thành phẩm.

## Cấu trúc thư mục

```
SuToon-Desktop-Portable.exe   app (cửa sổ WinForms + WebView2)
desktop/           mã nguồn C# của app + biểu tượng
runtime/           Python portable, ffmpeg, node (CapCut TTS), codex (ChatGPT), rhubarb (nhép miệng)
sutoon/            engine dựng + bộ tách kịch bản + quản lý dự án + backend cục bộ
  gen/             code vẽ kho tài nguyên lịch sử (nhân vật, bối cảnh, ảnh chèn, động tác)
  web/             giao diện hiển thị trong cửa sổ app
assets/            kho tài nguyên đã sinh
projects/<tên>/    script.txt, storyboard.json, shots/*.mp4, final.mp4
tools/             build_desktop.py, build_assets.py, make_icon.py, render_job.py
logs/render.log    nhật ký dựng (xem khi gặp lỗi)
```
