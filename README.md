# SửToon — dựng phim hoạt hình lịch sử từ kịch bản

Bạn viết kịch bản, tool tách thành các shot rồi dựng từng shot thành video. Dựng xong, bạn có thể **chọn bất kỳ tài nguyên nào trong một shot** (bối cảnh, nhân vật, đạo cụ) và **thay bằng tài nguyên khác trong kho**. Tool chỉ dựng lại đúng shot đó.

Nhân vật theo phong cách **chibi**: đầu tròn to, thân trụ, không tay chân, viền đen dày, màu phẳng, nét bút lông. Nói = gật đầu, đi = trượt. Kho dựng sẵn chỉ có 4 nhân vật mẫu Tam Quốc; nhân vật, bối cảnh, đạo cụ của từng phim do Claude vẽ riêng cho dự án (nút **✨ Tài nguyên riêng cho dự án**), chủ đề **phong kiến Việt Nam và Trung Quốc**.

## Chạy

Nháy đúp **`SuToon-Desktop-Portable.exe`**. App mở thành một cửa sổ Windows riêng, không cần trình duyệt và không cần cài gì thêm.

- App tự chạy bộ dựng (Python portable trong `runtime\python`, ffmpeg trong `runtime\ffmpeg`) ở chế độ ẩn. Đóng cửa sổ thì bộ dựng cũng dừng. Nếu đang dựng dở, app sẽ hỏi lại trước khi đóng.
- App cần **Microsoft Edge WebView2 Runtime**, có sẵn trên Windows 10/11. Nếu máy thiếu, app sẽ báo kèm link cài.
- Muốn mang sang máy khác: chép **cả thư mục** (exe, các file `*.dll`, `sutoon\`, `assets\`, `runtime\`, `config.yaml`). Dự án của bạn nằm trong `projects\`.
- Lần đầu mở app cần **đăng nhập tài khoản 24Media** (email + mật khẩu do quản trị viên cấp, cùng hệ tài khoản với 24Media SRT Translator, quản lý trong *24Media Account Manager*). Tài khoản phải được bật quyền (`app_access`) và chỉ dùng trên một PC; PC đã liên kết với tài khoản ở SRT Translator thì dùng được SửToon luôn. Tick *Ghi nhớ đăng nhập* để lần sau tự vào (mã hoá bằng Windows DPAPI tại `%LOCALAPPDATA%\SuToon\login.dat`, không lưu mật khẩu). App kiểm tra lại quyền khoảng 5 phút một lần; bị thu hồi thì khoá ngay. Đăng xuất ở tab **Tài khoản & Cài đặt**. Cấu hình Firebase nằm ở `sutoon\auth_config.json` (không đưa lên repo công khai, chỉ đi trong gói build).
- Chia sẻ cho người khác: chạy `runtime\python\python.exe -X utf8 tools\build_portable.py`. Lệnh tạo `dist\SuToon-Portable-<phiên bản>.zip`, là bản đầy đủ: giải nén là chạy, không kèm dự án, cài đặt, nhật ký, hồ sơ WebView hay tài nguyên Claude tạo trên máy bạn.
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
3. Bấm **✨ Chuyển thể bằng ChatGPT**. GPT chuyển thể kịch bản thành phim: chia shot, viết lời thoại, giảm lời dẫn, rồi chọn động tác, biểu cảm, đồ cầm tay; nhân vật / bối cảnh chỉ gắn khi kho có đúng người / nơi đó, còn lại để trống chờ tạo riêng cho dự án. Cần đăng nhập ChatGPT trước.
   - **Kịch bản phân cảnh** được nhận ra tự động. Dấu hiệu là có `## CẢNH 01: …` cùng các mục `**DIỄN BIẾN:**`, `**LỜI DẪN CHUYỆN:**`, `**LỜI THOẠI – TÊN:**`, `**ÂM THANH:**`, `**KẾT CẢNH:**`. Khi đó:
     - Mỗi CẢNH là một đoạn, và shot đầu mỗi CẢNH có thẻ tiêu đề.
     - Lời dẫn và lời thoại giữ **nguyên văn**, mỗi câu một shot, và nhân vật không được thêm thoại.
     - DIỄN BIẾN thành hình ảnh. Chỉ dẫn máy quay ("tiến dần", "lùi xa", "dừng ở gương mặt") thành chuyển động máy và khung hình.
     - ÂM THANH thành hiệu ứng và nhạc nền. "Màn hình tối dần" thành hiệu ứng tối dần, "Chữ hiện lên" thành thẻ chữ.
     - Phần đầu (tên tập, thể loại, bối cảnh) là ngữ cảnh chung, không thành shot. Phụ lục `# PHẦN 2…` như bảng đối chiếu được bỏ qua. Mục **Quy ước chuyển thể** được GPT làm theo.
   - Kịch bản ngắn (dưới khoảng 3.000 ký tự) được chuyển thể trong một lượt, mất khoảng 1–3 phút.
   - Kịch bản dài được làm theo đoạn, và **shot hiện dần**:
     - GPT đọc cả kịch bản để lập danh sách nhân vật và cảnh (khoảng 1–2 phút). Nhờ vậy mọi đoạn gọi tên thống nhất.
     - Kịch bản được cắt thành các đoạn khoảng 2.000 ký tự, ưu tiên cắt ở tiêu đề Hồi/Chương/Cảnh. 3 đoạn được chuyển thể cùng lúc; đoạn nào xong thì shot của đoạn đó hiện ngay ở tab **Shot** và dựng được luôn.
     - Đoạn lỗi được tự thử lại một lần. Nếu vẫn lỗi, danh sách đoạn dưới ô kịch bản hiện lý do và nút **↻ Phân tích lại** cho riêng đoạn đó. Đoạn đã xong mà chưa ưng cũng chuyển thể lại riêng được.
     - Các đoạn khác, cùng chỉnh sửa và bản dựng của chúng, giữ nguyên. Shot đặt tên theo đoạn: `s0305` là shot 5 của đoạn 3.
4. Ở tab **Lồng tiếng**, xem từng nhân vật đã được chia giọng nào, đổi giọng và bấm **▶ Nghe thử**. Đổi giọng xong, các shot liên quan chuyển sang *cần dựng lại*.
5. Ở tab **Shot**, bấm **Dựng các shot chưa dựng**. Danh sách bên trái hiện mỗi shot một dòng. Bấm một shot để mở khung bên phải: video (có tiếng) và các tài nguyên trong shot. Mỗi tài nguyên có nút **Đổi** để chọn tài nguyên khác trong kho, áp dụng cho *Chỉ shot này* hoặc *Mọi shot*.
   - Với nhân vật, có thể chỉnh động tác, biểu cảm, hướng, vị trí và đồ cầm tay.
   - **Mọi chỉnh sửa trong shot tự lưu ngay** (khung hình, máy quay, nhân vật, đạo cụ, đồ trong cảnh, lời đọc, thẻ, âm thanh, tài nguyên đổi từ kho hoặc Claude vẽ) nhưng **chưa dựng lại**: shot chuyển sang “cần dựng lại”. Sửa xong một loạt shot, bấm **Dựng … shot mới / đã sửa** ở thanh trên để dựng lại tất cả một thể; muốn xem ngay một shot thì bấm **🎬 Dựng lại shot này**.
   - Hộp **Âm thanh** của shot có thanh kéo **Âm lượng tiếng nền** và **Âm lượng hiệu ứng** riêng cho shot đó (0–200%, nhân với mức chung ở tab Cài đặt; 0% = tắt).
6. Bấm **Xuất phim** để ghép các shot và tiếng thành `projects/<dự án>/final.mp4`. Sau đó bấm **Xem phim** hoặc **Lưu phim ra…**.

**Thẻ trên shot:** mỗi shot có khung **Thẻ trên shot**, gồm thẻ tiêu đề cảnh, thẻ địa điểm và thẻ tên nhân vật.
- Sửa chữ, **🚫 Ẩn**/**👁 Hiện** hoặc thêm thẻ mới (+ Tiêu đề cảnh, + Địa điểm, + Tên nhân vật), chỉnh sửa tự lưu.
- Thẻ có nhãn *tự động* do máy đặt. Thẻ đã sửa hoặc đã ẩn được giữ theo ý bạn, máy không đặt lại ở shot khác. Nút **↺ Để máy tự đặt** bỏ các chỉnh tay đó.
- Thẻ địa điểm tự động chỉ đặt ở **bối cảnh quan trọng**: nơi mở đầu phim và những nơi dùng từ 5 shot trở lên (cùng nơi khác giờ như "Cung riêng ban đêm / ban ngày" tính là một nơi), đặt ở lần đầu nơi đó xuất hiện. Cả phim tối đa khoảng 1 thẻ cho mỗi 30 shot (không quá 6), nơi dùng nhiều shot được ưu tiên. Thẻ ghi tên nơi, thời điểm ở dòng phụ (vd "Cung riêng" · "Đêm"). Thẻ bạn tự thêm hoặc đã ẩn được giữ nguyên.

**Thẻ tên nhân vật:** chỉ nhân vật chính và vai quan trọng có thẻ tên (tên + danh xưng ngắn), hiện một lần ở shot đầu tiên thấy rõ mặt, tối đa 2 thẻ mỗi shot. Khi phân tích bằng ChatGPT, GPT đánh dấu mức độ quan trọng của từng vai. Người hầu, lính vô danh và đám đông không có thẻ tên.

**Cảnh quân đội, đám đông:** vai đám đông (tên bắt đầu bằng *Quân*, *Lính*, *Binh*, *Dân*, *Bá quan*…, ví dụ "Quân Nam Hán") chỉ cần đặt một lần trong shot. Tool tự nhân lên thành đội hình nhiều hàng người đồng phục, không mặt, cùng động tác, đứng sau nhân vật chính, nhỏ và tối dần về phía xa. Cảnh toàn có 3 hàng, cảnh trung 2 hàng, cảnh cận 1 hàng.

Chỉnh đám đông trong khung **Đặt vị trí** của shot:
- Bấm chọn vai đám đông. Thanh trên cùng có ô **Đám đông**: bấm − / + hoặc gõ số người (0–60). Bấm **Tự động** để máy tự chọn số người theo cỡ cảnh như cũ.
- Mỗi người trong đội hình có một khung viền xanh nhỏ, đánh số. Kéo khung để đổi chỗ người đó. Người càng xa (kéo lên cao) càng nhỏ.
- **↺ Về chỗ cũ** trả một người về chỗ máy tự xếp; **↺ Xếp lại đám đông** trả cả đám đông về chỗ cũ.
- Người trong đám đông luôn đứng sau các nhân vật chính.

Khi bạn chia shot lại, các nhân vật đã đổi tài nguyên ở mức *mọi shot* và các giọng đã chọn vẫn được giữ, theo tên nhân vật. Tool chỉ dựng lại những shot có thay đổi.

### Phim nhiều tập

- Đang mở một dự án, bấm **+ Tập mới**: dự án đó thành *Tập 1* của bộ phim cùng tên, và tool tạo *Tập 2* (tên `<bộ phim> - Tập 2`). Bấm tiếp để có Tập 3, 4… Ô chọn dự án gom các tập theo bộ phim.
- Mọi tập **dùng chung nhân vật** (ngoại hình, giọng, giới tính) **và bối cảnh**, ghi trong sổ chung `projects/_series/<bộ phim>.json`:
  - Khi chuyển thể kịch bản một tập, ChatGPT được đưa danh sách nhân vật và cảnh đã có để dùng đúng tên. Tool ép đúng asset và giọng theo sổ, kể cả khi GPT chọn khác.
  - Đổi ngoại hình (chọn *Mọi shot*) hay giọng một nhân vật, hoặc đổi bối cảnh ở tập nào, thì các tập khác tự đổi theo. Các shot liên quan chuyển sang *cần dựng lại*.
  - Tài nguyên Claude tạo cho một tập dùng được ở mọi tập, và tài nguyên mới giữ cùng phong cách với cả bộ phim.
- Nút **📚 Tập n/m** mở sổ chung: danh sách tập, nhân vật và bối cảnh dùng chung, nút **Đồng bộ các tập theo tập này**, nút **×** để thôi đồng bộ một mục, và nút tách dự án khỏi bộ phim. Dự án có sẵn cũng đưa vào được một bộ phim từ hộp này.
- Đổi riêng một shot (*Chỉ shot này*) thì không ảnh hưởng tập khác. **Âm thanh không đồng bộ**: mỗi tập tự chọn nhạc và tiếng nền.

## Đăng nhập ChatGPT

Vào tab **Tài khoản & Cài đặt** và bấm **Đăng nhập ChatGPT**. Trình duyệt sẽ mở trang đăng nhập chính thức của OpenAI; đăng nhập xong thì quay lại app.

- SửToon dùng bộ kết nối **Codex CLI chính thức của OpenAI** (`runtime\codex`), giống StoryToon. Phiên đăng nhập do Codex lưu và tự làm mới trong `%LOCALAPPDATA%\SuToon\chatgpt-account`. App không đọc mật khẩu hay token, chỉ hiển thị email và gói tài khoản.
- Lượt dùng tính vào tài khoản ChatGPT của bạn. Có thể nhập tên mô hình riêng; để trống thì dùng mô hình mặc định của tài khoản.
- Kết quả gần nhất GPT trả về được lưu ở `projects/<dự án>/gpt_response.json`. Nếu GPT chọn mã không có trong kho hoặc xếp hai người trùng vị trí, app tự sửa lại.

## Video mẫu: học nhịp dựng của một kênh

Tab **Video mẫu** đo cách một kênh dựng phim để ChatGPT chia shot theo đúng nhịp đó. App chỉ học **cách dựng**: không giữ hình, nhân vật hay nội dung của video mẫu.

1. Bấm **+ Hồ sơ kênh mẫu** và đặt tên.
2. Bấm **＋ Thêm video mẫu…** và chọn 2–5 video tiêu biểu đã tải về máy (mp4, mkv, mov, webm…). Mỗi phút phim đo mất khoảng 5–10 giây. Xong thì app chỉ giữ số đo và hai ảnh tổng hợp; video gốc không được lưu lại.
3. App đo:
   - số cảnh và độ dài từng cảnh;
   - máy quay từng cảnh: đẩy vào, lùi ra, lia trái/phải, rung hay đứng yên, nhanh hay chậm;
   - chuyển cảnh: cắt thẳng, mờ qua đen, lóe trắng;
   - màu và độ sáng;
   - khoảng lặng của lời đọc, và tỉ lệ điểm cắt rơi đúng chỗ ngắt lời.
4. (Tuỳ chọn) Bấm **✨ Claude xem & nhận xét**. Claude xem ảnh tổng hợp các cảnh, viết ghi chú phong cách (khung hình, cách minh hoạ lời kể, chữ trên hình, cao trào…) và ước lượng tỉ lệ cảnh toàn / trung / cận. Ghi chú sửa tay được.
5. Bật **Dùng khi chuyển thể kịch bản**. Từ lần chuyển thể sau, ChatGPT nhận khung **ChatGPT sẽ nhận** để:
   - giữ số từ mỗi shot để shot dài đúng như cảnh mẫu, câu dài thì tách thành nhiều shot;
   - phân bổ chuyển động máy quay và chuyển cảnh theo tỉ lệ của kênh mẫu.

   Shot không lời cũng lấy độ dài theo cảnh ngắn của kênh mẫu (mặc định là 2,5 giây). Mỗi lúc chỉ một hồ sơ được bật, và áp dụng cho mọi dự án. Các shot đã chia trước đó không đổi.

Dữ liệu nằm ở `style_refs/`. Ý tưởng đo theo `video-clone` của [reelmimic](https://github.com/edenfunf/reelmimic) (MIT), viết lại chỉ bằng numpy + ffmpeg.

## Lồng tiếng

- Có hai bộ đọc, giống StoryToon: **CapCut TTS** (32 giọng tiếng Việt Bắc/Nam, module Node trong `sutoon\vendor\capcut_tts`) và **Microsoft Edge TTS**. Cả hai đều cần mạng khi dựng. Nếu CapCut lỗi, app tạm dùng giọng Edge cùng giới để việc dựng không dừng giữa chừng.
- Vào **Tài khoản & Cài đặt** để chọn giọng người kể, giọng nam và nữ mặc định, và tốc độ đọc. Nhân vật mới được tự chia giọng khác nhau theo giới tính và tuổi.
- Nhân vật nhép miệng theo tiếng bằng **Rhubarb Lip Sync** (`runtime\rhubarb`). Độ dài mỗi shot tự khớp với độ dài câu đọc.
- Giọng đã tạo được lưu đệm ở `cache\tts`, nên dựng lại cùng câu sẽ không gọi mạng lại.

Mã của từng tài nguyên: xem tab **Kho tài nguyên**, rê chuột lên một ô để thấy mã.

## Âm thanh: hiệu ứng, tiếng nền, nhạc nền

- **Hiệu ứng** (trống trận, cồng chiêng, chuông chùa, mõ, tù và, vó ngựa, tên bay, mưa tên, kiếm chạm, rút kiếm, sấm, quân hô…): ChatGPT chọn cho từng shot khi chuyển thể kịch bản. Tiếng vung kiếm, bước chân, sột soạt áo khi vái được máy tự thêm theo động tác.
- **Tiếng nền** (sông nước, gió đồng, làng quê, mưa đêm, lửa trại, chiến trường, trong điện): mỗi bối cảnh một tiếng nền, tự chọn theo tên cảnh. Shot có mưa thì dùng tiếng mưa.
- **Nhạc nền** theo tâm trạng (hùng tráng, căng thẳng, thanh bình, bi thương, trang nghiêm, huyền bí): chỉ trộn khi xuất phim. Các shot liền nhau cùng tâm trạng nối thành một đoạn nhạc, chuyển mềm giữa các đoạn, và nhạc tự nhỏ lại khi có lời.
- Chỉnh từng shot ở khung **Âm thanh** trong chi tiết shot: thêm hoặc bỏ hiệu ứng (có thể đặt giây, ví dụ `mo_go@2.5`), đổi tiếng nền, đổi tâm trạng nhạc, bấm ▶ để nghe thử.
- **🎵 Âm thanh dự án**: chọn bản nhạc cho từng tâm trạng và tiếng nền cho từng bối cảnh của dự án (tập) đang mở. Mỗi tập tự do; muốn dùng lại lựa chọn của tập khác thì bấm **Chép từ dự án** (tiếng nền khớp theo tên bối cảnh).
- Bật/tắt và chỉnh âm lượng từng lớp ở **Tài khoản & Cài đặt → Âm thanh**.
- Nguồn âm: các gói **CC0** trên OpenGameArt và âm SửToon tự tổng hợp bằng mã (`sutoon/gen/hist_audio.py`). Danh sách nguồn: `assets/sfx/CREDITS.md`. Dựng lại kho: `runtime\python\python.exe -X utf8 tools\build_audio.py --src <thư mục gói CC0>` (không có `--src` thì chỉ dựng phần tự tổng hợp).

## Tạo tài nguyên còn thiếu bằng Claude

Hai tài khoản có hai việc riêng: **ChatGPT** chỉ chuyển thể kịch bản và chia shot; **Claude** tạo nhân vật, bối cảnh và đạo cụ mới.

**Đăng nhập Claude ngay trong app.** Vào **Tài khoản & Cài đặt → Tài khoản Claude**:

- Máy chưa có Claude Code: bấm **Cài Claude Code**. App chạy trình cài đặt chính thức của Anthropic (`claude.ai/install.ps1`), mất khoảng 1–2 phút.
- Bấm **Đăng nhập Claude**. Trình duyệt mở trang đăng nhập chính thức của Claude; đăng nhập xong thì quay lại app. Nếu trình duyệt không tự mở, bấm *Mở lại trang đăng nhập*. Phiên đăng nhập do Claude Code lưu và dùng chung với Claude Code trên máy; SửToon không đọc mật khẩu hay token. Nếu máy đã đăng nhập Claude Code từ trước, app dùng luôn.
- Chọn mô hình (Sonnet/Opus/Haiku) và mức suy luận ngay trong thẻ này. App tự tìm `claude.exe` (PATH, bản cài native, npm, extension VS Code/Cursor), hoặc bạn chỉ đường dẫn.
- Claude Code được gọi ở chế độ không công cụ (`claude -p --tools ""`): không đọc, ghi tệp hay chạy lệnh, không dùng MCP, chỉ trả JSON. Lượt dùng tính vào tài khoản Claude của bạn.

**Tài nguyên riêng cho dự án.** Ở tab **Shot**, bấm **✨ Tài nguyên riêng cho dự án**. Claude đọc kịch bản, danh sách nhân vật, bối cảnh và kho hiện có, rồi đề xuất 3–10 tài nguyên nên tạo riêng cho phim: nhân vật chính đang mượn hình chung, nơi chốn chưa khớp truyện, đạo cụ then chốt. Mỗi đề xuất kèm lý do và mô tả sửa được. Bỏ chọn mục không cần rồi bấm **Tạo**. App tạo lần lượt, gắn vào mọi shot liên quan (bối cảnh có đúng biến thể ngày/đêm mà cảnh cần), rồi dựng lại các shot thay đổi. Mỗi tài nguyên mới được tạo kèm đoạn kịch bản và các tài nguyên đã làm cho dự án, nên cả phim giữ cùng bảng màu và khí chất.

Nếu kho chưa có nhân vật, bối cảnh hay đạo cụ bạn cần, bấm **✨ Tạo bằng Claude** ở tab **Kho tài nguyên**. Bạn cũng có thể bấm **✨ Tạo mới bằng Claude** trong hộp chọn tài nguyên khi đổi tài nguyên của một shot; app tự điền sẵn mô tả lấy từ kịch bản. Viết mô tả rồi bấm **Tạo**. Sau khoảng 1–3 phút, app hiện ảnh xem trước. Bạn có thể **Dùng tài nguyên này**, **Làm lại** (kèm góp ý) hoặc **Xoá**.

- Claude **không viết code**. Nó chỉ trả về một công thức JSON: chọn bộ phận, trang phục, mũ và màu cho nhân vật, hoặc bố cục các phần tử vẽ sẵn (nhà mái cong, cây đa, tre, núi, đèn lồng…) cho bối cảnh. App vẽ công thức đó bằng chính bộ vẽ của kho, nên tài nguyên mới cùng phong cách, và không có mã nào do AI viết được chạy.
- Tài nguyên tạo ra có mã `ai_…` và gắn nhãn **AI** trong kho. Bấm vào một tài nguyên AI ở tab Kho để làm lại hoặc xoá. Công thức được lưu trong tệp JSON của tài nguyên. Khi cập nhật app, các tài nguyên này được giữ nguyên.

**Tạo lại cho từng shot.** Chưa ưng bối cảnh, đạo cụ hay nhân vật trong một shot? Mở shot đó và bấm **✨ Tạo lại** ngay cạnh tài nguyên, hoặc **✨ Tạo lại bằng Claude…** rồi chọn phần cần tạo lại: bối cảnh, một nhân vật, hoặc một **đạo cụ nhân vật đang cầm** (kiếm, giáo, cờ, hốt…). Tạo xong, app tự thay vào **riêng shot đó** và dựng lại. Các shot khác không đổi.

**Tâm khung (góc máy lấy nhân vật làm trung tâm).** Cạnh **Khung hình** và **Máy quay** của shot có ô **Tâm khung**: *(tự động)* hoặc tên một nhân vật trong shot. Chọn một người thì máy quay đặt người đó giữa khung (trung cảnh, cận cảnh); toàn cảnh thu hẹp lại một chút để lấy người đó làm tâm. Lia / zoom chạy quanh người đó. Người đứng sát mép bối cảnh thì khung chỉ lệch được tới mép ảnh nền. Chọn tâm khung sẽ bỏ khung máy quay đã khoá bằng **📍 Đặt vị trí**.

**Tư thế nằm.** Ô **Động tác** của nhân vật có thêm **Nằm (mở mắt)**, **Ngủ (nằm nhắm mắt, trên giường)** và **Bị thương nằm (rên)**, bên cạnh **Tử trận (nằm)**. Người nằm vẫn thở, chớp mắt (trừ ngủ và tử trận). **Ngủ** tự vẽ giường có chăn nếu bối cảnh không có chỗ nằm; các tư thế khác nằm trên đất, trừ khi lời kể nói giường, chiếu, ốm, bệnh.

**Xoay đạo cụ.** Mỗi đạo cụ có thanh **Xoay** (-180° – 180°). Đồ cầm tay xoay quanh bàn tay (dương = nghiêng về phía nhân vật nhìn): kiếm chĩa ngang, giáo nghiêng, cờ ngả... Đồ trong bối cảnh xoay quanh tâm rồi tự hạ cho chạm đất: bàn lật nghiêng, chum đổ, bình nằm. Tự lưu khi thả chuột.

**Cỡ đạo cụ.** Mỗi đạo cụ trong mục **Đạo cụ** của shot có ô **Cỡ** (50% – 250%, 100% là cỡ chuẩn): cả đồ nhân vật cầm tay (kiếm, cờ, quạt…) lẫn đồ đặt trong bối cảnh (bàn, chum, bát hương…). Đồ cầm tay phóng quanh bàn tay; gậy, giáo, cờ vẫn chống xuống đất. Đồ trong bối cảnh còn chỉnh được bằng lăn chuột trong khung **📍 Đặt vị trí**. Tự lưu, dựng lại cùng các shot đã sửa.

**Đặt vị trí bằng chuột.** Ô **Vị trí** của nhân vật và của đồ vật trong bối cảnh là nút **📍**. Bấm vào thì hiện khung giống video của shot, mỗi nhân vật và đồ vật có một khung viền.
- **Kéo** một món đến chỗ muốn đặt. **Phóng to / thu nhỏ** cả nhân vật lẫn đạo cụ: bấm chọn món đó rồi **lăn chuột ở bất kỳ đâu trong khung** (lăn ngay trên món khác thì chuyển sang món đó), hoặc bấm **−** / **+**. Tên món đang chọn, cỡ (%), nút **−** / **+** và **↺ Máy tự đặt** nằm trên thanh tiêu đề của khung để không che ảnh; trên ảnh mỗi món chỉ có nhãn tên nhỏ. Kéo lên / xuống chỉ đổi chỗ, **cỡ giữ nguyên** (không tự nhỏ đi khi đưa ra xa); muốn đổi cỡ thì lăn chuột hoặc bấm − / +. Món che nhau: bấm **▲ Lên lớp** để vẽ đè lên món khác, **▼ Xuống lớp** để nằm dưới (số lớp hiện cạnh nút; cùng lớp thì như cũ: người ở xa vẽ trước, bàn ghế che đầu gối người ngồi). Đoàn quân nền luôn nằm dưới cùng. Người nằm có khung chọn nằm ngang theo thân.
- Khi đã đặt bằng chuột, **khung máy quay giữ nguyên như ảnh trong khung này**, máy không tự bám theo nhân vật nữa. Lia, zoom vẫn chạy quanh khung đó.
- Món nằm ngoài khung hiện sát mép (viền đỏ) để kéo vào được.
- Nút **↺** cạnh tên bỏ vị trí đặt tay của món đó. **↺ Để máy tự đặt tất cả** bỏ hết và cho máy quay tự bám lại. Đổi cỡ khung hình (toàn / trung / cận) cũng bỏ khung máy quay đã khoá.
- Vị trí tự lưu, shot chuyển sang "cần dựng lại" như mọi chỉnh sửa khác.

**Thú cưỡi (voi, ngựa).** Mỗi nhân vật trong shot có ô **Cưỡi**: *(đi bộ)*, **Voi chiến**, **Voi trắng**, **Ngựa nâu**, **Ngựa trắng**, **Ngựa ô**.
- Nhân vật ngồi trên lưng thú, chân buông hai bên sườn. Người và thú được thu nhỏ một chút (như đứng lùi ra sau) cho vừa khung.
- Động tác **đi** hoặc **chạy**: con thú bước đi hoặc phi (chân, vòi, đuôi chuyển động), người nhún theo nhịp. Động tác thân trên (chỉ tay, giơ tay, cầm vũ khí, nói…) thì thú đứng yên, vẫy tai, đung đưa vòi hoặc đuôi, còn người làm động tác đó trên lưng thú.
- Khi kịch bản nói rõ cưỡi voi, cưỡi ngựa, ChatGPT tự gắn thú cưỡi lúc chuyển thể.
- Vai đám đông (quân lính) không cưỡi được: ô Cưỡi của vai này không có tác dụng.

**Lời đọc của shot.** Dưới video có hộp **Lời đọc**: sửa từng câu, đổi người đọc (người kể hoặc nhân vật trong shot), thêm hoặc bỏ câu. Phụ đề đi theo lời mới. Khi dựng lại, chỉ những câu có sửa được đọc lại (câu cũ dùng lại giọng đã có). Nút **🎙 Lồng lại tiếng** lưu lời (nếu có sửa) rồi đọc lại **mọi** câu của shot từ đầu, kể cả câu không sửa, và dựng lại shot.

- **Ẩn phụ đề:** tích ô này ở một câu thì câu đó vẫn được đọc nhưng không hiện chữ trên hình, hợp với các câu như "Tập 1".
- **Độ dài shot** (dưới các nút của hộp Lời đọc):
  - **Tự động:** như trước, theo lời đọc nhưng ít nhất 2.5 giây.
  - **Vừa khít lời đọc:** đọc xong câu cuối là sang shot sau. Shot không có lời vẫn dài 2.5 giây.
  - **Tự đặt:** đúng số giây bạn nhập; ngắn hơn lời đọc thì app cảnh báo vì tiếng sẽ bị cắt.
  - Cạnh ô có ghi độ dài của bản đã dựng và giây kết thúc lời đọc.

**Tài nguyên riêng cho dự án.** Nút **✨ Tài nguyên riêng cho dự án** rà từng shot của tập và lập danh sách:
- nhân vật, bối cảnh, đồ cầm tay **còn thiếu** trong kho (phim mới thường thiếu gần hết — đây là bước bắt buộc trước khi dựng);
- những vai **khác nhau** đang dùng chung một hình (ví dụ hai ông vua, hai đội quân khác phe) và những nơi khác nhau đang dùng chung một bối cảnh. Claude phân định ai / nơi nào thật sự là một: cùng một nơi khác giờ ("Cung riêng ban đêm" / "ban ngày", "… một năm sau") vẫn dùng chung, còn lại được tạo riêng;
- vai / nơi đã có tài nguyên ở **tập khác của bộ phim** được dùng lại đúng tài nguyên đó (đồng bộ cả bộ).

Máy kiểm tra lại danh sách của Claude: không sót mục thiếu nào, và không để hai vai / hai nơi khác nhau giữ chung một tài nguyên. Duyệt danh sách (sửa mô tả, bỏ chọn mục không cần) rồi bấm Tạo: tài nguyên mới được gắn vào mọi shot liên quan. Mỗi lượt tối đa 40 mục; nhiều hơn thì tạo xong bấm **↻ Rà lại** để làm tiếp.

**Ẩn phụ đề.** Công tắc **Ẩn phụ đề** trên thanh công cụ của tab Shot ẩn toàn bộ phụ đề trên video của dự án; lời thoại vẫn được đọc. Đổi công tắc thì các shot có phụ đề cần dựng lại. Muốn ẩn phụ đề từng câu, dùng ô ẩn phụ đề ở câu đó.

**Danh sách xếp theo bảng chữ cái.** Mọi danh sách chọn (nhân vật, bối cảnh, đạo cụ, giọng đọc, âm thanh, biểu cảm, phông chữ, dự án…) xếp theo bảng chữ cái tiếng Việt. Danh sách có thứ tự riêng như hướng nhìn, cỡ cảnh, chuyển động máy và danh sách shot giữ nguyên thứ tự.

**Chuyển động mượt.** Công tắc **Chuyển động mượt** nằm trên thanh công cụ của tab Shot. Khi bật:

- Động tác uốn mượt qua các tư thế trung gian, không khựng lại ở từng tư thế.
- Bắp tay, cẳng tay và đầu chuyển động có độ trễ: khâu xa thân theo sau một nhịp và vung quá rất nhẹ rồi dừng.
- Trong shot có nhiều người, các nhân vật bắt đầu cử động lệch nhau 0,1–0,4 giây. Người đầu tiên, người đang đi hoặc chạy, và người cưỡi ngựa thì không bị lệch.
- Nếu shot liền trước có cùng nhân vật làm cùng động tác, động tác chạy tiếp từ chỗ đang dở thay vì bắt đầu lại.

Công tắc bật sẵn cho mọi dự án, kể cả dự án cũ. Vì vậy, sau khi cập nhật lên bản 1.0.19, các shot có nhân vật của dự án cũ chuyển thành "cần dựng lại"; bấm **Dựng** khi sẵn sàng. Bấm công tắc để bật hoặc tắt ngay, không có hộp hỏi lại. Mỗi lần đổi, các shot có nhân vật lại cần dựng lại.

**Tay liền, uốn ở vai và khuỷu.** Mỗi cánh tay của nhân vật, gồm cả tay áo và phần vai phồng, là một ảnh liền từ vai tới cổ tay. Khi dựng, ảnh được chia thành lưới và uốn cong mềm ở vai và ở khuỷu theo xương, nên tay áo cong tự nhiên, không còn đường nối ở vai hay giữa bắp tay và cẳng tay. Phần này luôn bật, không phụ thuộc công tắc Chuyển động mượt.

**Quần áo theo dáng người.** Thân áo uốn mềm ở eo khi nhân vật cúi hoặc ngả người. Vạt áo dài và váy kéo giãn theo hai chân khi đi, ngồi, quỳ, thay vì đứng cứng như một tấm ván.

- Nhân vật mới tạo (kể cả nhân vật Claude vẽ) có sẵn tay liền.
- Nhân vật cũ được nâng cấp tự động khi mở app, hoặc lần đầu được dựng: tay được vẽ lại từ bộ tham số gốc của nhân vật, các bộ phận khác giữ nguyên. Ảnh xem trước trong kho cũng được vẽ lại. Nếu tay mới lệch hình so với tay cũ (trùng dưới 85%), app giữ tay cũ cho nhân vật đó.
- Vì ảnh nhân vật thay đổi, các shot có nhân vật sẽ cần dựng lại.

**Động tác khóc (che mặt):** mỗi bàn tay úp lên đúng mắt bên mình, khuỷu tay dạt ra hai bên. Hai tay không còn bắt chéo che kín cả mặt; vẫn thấy miệng mếu và nước mắt.

**Tài nguyên trong shot.** Bảng bên phải luôn có đủ 3 mục: **Bối cảnh · Nhân vật · Đạo cụ**. Mục nào trống vẫn hiện, kèm nút thêm. Nhân vật: thêm người đã có trong phim, chọn từ kho, hoặc **✨ Claude vẽ nhân vật mới**; máy tự đặt vào chỗ trống và quay mặt vào giữa cảnh, nút ✕ Bỏ để bớt người (người đang nói thoại thì không bỏ được). Đạo cụ: chọn người cầm rồi chọn đạo cụ trong kho, hoặc **✨ Claude vẽ đạo cụ** để tự gắn vào tay. Mỗi lần thêm hay bỏ, shot được dựng lại; nếu dự án đang dựng dở thì shot được dựng ngay sau khi việc đó xong.

**Tạo lại cả shot.** Bấm **✨ Tạo lại cả shot** ở chi tiết shot (hoặc chọn mục **Cả shot** đầu danh sách trong hộp tạo lại). Hộp thoại liệt kê mọi thành phần của shot: bối cảnh, từng nhân vật, từng đạo cụ đang cầm, tất cả đều được chọn sẵn. Bỏ chọn phần muốn giữ rồi bấm tạo: Claude làm lần lượt từng phần, xong phần nào app tự gắn ngay vào riêng shot đó (bối cảnh lấy đúng biến thể ngày/đêm của cảnh), shot chờ dựng lại cùng các shot đã sửa. Mỗi phần hiện trạng thái chờ / đang tạo / đã gắn / lỗi; phần lỗi không làm dừng các phần còn lại.

**Tạo lại đạo cụ.** Nhân vật nào đang cầm đồ thì có thêm nút **✨ Đạo cụ**. Claude vẽ lại đúng đạo cụ đó cho riêng shot đang mở; đạo cụ của các nhân vật khác trong shot giữ nguyên. Đạo cụ mới nằm trong kho (tab **Kho tài nguyên → Đạo cụ cầm tay**, mã `ai_…`) và có trong danh sách **Cầm** của mọi shot. Các phương án đã tạo hiện dưới hộp thoại, bấm để dùng lại.

- Mỗi lần bấm **↻ Tạo phương án khác** sẽ ra một phương án mới, không lặp lại: app gửi kèm các phương án đã có của shot để Claude tránh, và mỗi lần chọn một hướng biến tấu khác (bảng màu, bố cục, mùa, trang phục…). Bạn có thể ghi góp ý cho lần sau.
- Mọi phương án, kể cả phương án bạn chưa ưng, đều được **giữ trong kho trên máy**. Chúng hiện thành dải ảnh nhỏ trong hộp thoại; bấm một ảnh để dùng lại phương án đó cho shot. Lịch sử nằm ở `projects/<dự án>/ai_history.json`.
- Tài nguyên AI chỉ nằm trên máy bạn: không lên GitHub, không có trong gói cập nhật.

## Thumbnail YouTube

Tab **Thumbnail** ghép ảnh bìa 1280×720 từ bối cảnh và nhân vật của phim, kèm chữ tiếng Việt.

- **Lần đầu mở tab:** app tự xếp bối cảnh kịch tính nhất (⭐), hai nhân vật chính ở bên phải và tên phim bên trái. Bấm **↺ Xếp lại từ gợi ý** để làm lại từ đầu.
- **Nền:** bấm ô bối cảnh để mở hộp chọn giống ở shot (cả kho bối cảnh, tìm kiếm, lọc triều đại; bối cảnh có trong phim đánh dấu ⭐ và xếp lên đầu); chỉnh phóng to, độ sáng, tương phản, độ rực màu, làm mờ, tối 4 góc, phủ màu, lật ngang. Bấm vào chỗ trống trên ảnh rồi kéo để dời nền.
- **Nhân vật:** bấm **+ Thêm nhân vật…** để mở hộp chọn giống ở shot (cả kho nhân vật; nhân vật của phim đánh dấu ⭐ và xếp lên đầu, giữ tên trong phim). Thêm cùng một người nhiều lần cũng được; nút **⇄ Đổi nhân vật…** thay người đang chọn mà giữ động tác, vị trí, cỡ. Khi chọn một nhân vật, đổi được động tác (kể cả nằm, tử trận), biểu cảm, thú cưỡi, đồ cầm tay. Hiệu ứng: viền màu như hình dán, bóng mờ phía sau, bóng đen (ẩn mặt).
- **Chữ:** **+ Thêm chữ** hoặc bấm một **mẫu chữ** (vàng viền đen, trắng viền đỏ, hai lớp viền, nền đỏ, vàng kim cổ, sử thi, thư pháp, lửa…). Mẫu áp vào chữ đang chọn, chưa chọn chữ thì thêm chữ mới. Chỉnh được:
  - nội dung nhiều dòng; bọc từ trong dấu sao, vd `*Quang Trung*`, để tô màu nhấn;
  - **37 font có dấu tiếng Việt** chia 3 nhóm: đậm nổi bật, cổ điển lịch sử, viết tay. Font có nhiều độ đậm thì chọn được độ đậm;
  - cỡ chữ, VIẾT HOA, nghiêng, căn lề, giãn chữ, giãn dòng;
  - màu chữ hoặc chuyển màu hai tông, màu nhấn;
  - hai lớp viền (màu và độ dày riêng), bóng đổ (màu, độ nhoè, độ lệch), nền sau chữ (màu, độ trong, lề, bo góc).
- **+ Ảnh từ máy:** thêm logo, chân dung hay hoạ tiết (JPG, PNG, WEBP).
- **Trên khung:**
  - bấm để chọn một lớp, kéo để di chuyển (tự hít vào giữa khung), lăn chuột để phóng to hoặc thu nhỏ;
  - phím mũi tên dời từng chút, Delete xoá, Ctrl+D nhân bản, bấm đúp vào chữ để sửa nội dung;
  - thanh trên khung có ▲ Lên lớp / ▼ Xuống lớp, ⇋ Lật, ↔ Ra giữa, ⧉ Nhân bản, 🗑 Xoá.
- Ô **Cỡ điện thoại** cho xem thumbnail ở cỡ nhỏ như trên YouTube. Ô thời lượng **12:34** ở góc phải dưới chỉ để canh, không lưu vào ảnh.
- **💾 Lưu thumbnail:** lưu `projects/<dự án>/thumbnail.jpg` (dưới 2 MB theo giới hạn YouTube). **Lưu bản sao…** chép ra thư mục khác, **📂 Mở thư mục** mở nơi chứa ảnh. Bố cục được tự lưu (`thumbnail/state.json`), mở lại tab vẫn chỉnh tiếp được.
- Font nằm ở `assets/thumb_fonts/`. Tất cả là font mã nguồn mở (SIL Open Font License) lấy từ Google Fonts; giấy phép của từng font nằm trong `licenses/`. Font chỉ dùng cho thumbnail, không ảnh hưởng chữ trong phim.

## Kho tài nguyên (vẽ sẵn)

| Loại | Nội dung |
|---|---|
| Nhân vật mẫu (4) | Tam Quốc: Lữ Bố, Quan Vũ, Trương Phi, Gia Cát Lượng. Nhân vật khác: Claude vẽ riêng cho từng dự án |
| Động tác (24) | đứng, nói (gật gù), đi / chạy (trượt, nảy), chỉ, gật, lắc đầu, vái, ôm quyền, quỳ, quỳ tâu, khấu đầu, hô xung trận, chém kiếm, cầm vũ khí, suy nghĩ, giận (rung), sợ (run lùi), ngồi (hạ thấp), khóc, nằm, ngủ, bị thương nằm, tử trận (ngã nằm) |
| Biểu cảm | đổi mắt / mày + má đỏ, mồ hôi, nước mắt, gân giận |
| Đồ cầm tay | kiếm, giáo, cuộn chiếu, quạt lông, cờ, đuốc, hốt, đèn dầu, gậy… |

Sinh lại nhân vật mẫu và động tác (sau khi sửa `sutoon/render/chibi.py` / `sutoon/gen/`):

```
runtime\python\python.exe -X utf8 tools\build_assets.py --sheet
```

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
  gen/             nhân vật mẫu (chibi_cast), động tác, code vẽ bối cảnh
  render/chibi.py  bộ vẽ nhân vật chibi theo công thức
  web/             giao diện hiển thị trong cửa sổ app
assets/            kho tài nguyên đã sinh (sfx/, music/: kho âm thanh)
projects/<tên>/    script.txt, storyboard.json, shots/*.mp4, final.mp4
style_refs/<mã>/   hồ sơ video mẫu: profile.json, mỗi video một thư mục (report.json, ảnh tổng hợp)
tools/             build_desktop.py, build_assets.py, build_audio.py, make_icon.py, render_job.py
logs/render.log    nhật ký dựng (xem khi gặp lỗi)
```
