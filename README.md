# Wyckoff Scanner

Quét cổ phiếu Việt Nam theo phương pháp Wyckoff mỗi cuối ngày. Ứng dụng vẽ biểu đồ (nến, KL, vùng SC–AR, các mốc SC/AR/ST/Spring/SOS/LPS) và gửi tóm tắt tín hiệu qua Telegram.

- **Backend:** Python 3.12, FastAPI, SQLite (`backend/`)
- **Frontend:** Next.js 15, lightweight-charts (`frontend/`)
- **Dữ liệu:** giá ngày đã điều chỉnh từ VNDirect dchart (API không chính thức); VNDirect lỗi thì lấy phiên mới từ nguồn dự phòng DNSE (xem *Sức khỏe hệ thống*)
- **Phạm vi quét:** toàn bộ cổ phiếu niêm yết **HOSE + HNX** (khoảng 710 mã), cộng các nhóm theo dõi tự chọn (`universe.py`) và watchlist. Danh sách mã và ngành ICB cấp 2 tự cập nhật mỗi tuần từ VNDirect finfo. Tải dữ liệu song song 6 luồng, cả lần quét mất khoảng 40 giây. Tín hiệu chỉ báo cho mã có thanh khoản ≥ `MIN_LIQ_BIL`; riêng cảnh báo thì thêm mã trong watchlist và mã đang giữ.

> Bộ lọc tự động, cần xem lại biểu đồ trước khi quyết định. Không phải khuyến nghị đầu tư.

## Cài đặt lần đầu
```bat
cd D:\wyckoff-app\backend
"C:\Users\ADMIN\AppData\Local\Programs\Python\Python312\python.exe" -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd ..\frontend && npm install && npm run build
copy ..\.env.example ..\.env
```

## Kết nối Telegram
1. Trên Telegram, nhắn `@BotFather`, gõ `/newbot`, đặt tên, rồi copy **token** vào `TELEGRAM_BOT_TOKEN` trong `.env`.
2. Mở bot vừa tạo và nhắn `/start`.
3. Chạy `backend\.venv\Scripts\python -m app.telegram_setup` (trong thư mục `backend`) để lấy `TELEGRAM_CHAT_ID`, rồi điền vào `.env`.
4. Gửi thử: `python -m app.telegram_setup --test`.

## Dùng hằng ngày
| Việc | Lệnh |
|---|---|
| Mở web | `scripts\start.bat`, rồi vào http://localhost:3000 (chỉ mở được trên máy này) |
| Quét thủ công + gửi Telegram | `scripts\scan.bat` |
| Quét thử, không gửi | `scripts\scan.bat --dry-run` |
| Chỉ một số mã / ngành | `scripts\scan.bat --symbols TCH,DPG` · `--groups ck,bds` |
| Tự động: tự mua thử nghiệm 14:05–14:29 + quét 15:30 + kiểm tra hệ thống 16:30, thứ 2–6 (cảnh báo giá 5 phút/lần chỉ chạy khi gọi `intraday.bat --loop`). Mọi tác vụ chạy cả khi máy dùng pin | `powershell -ExecutionPolicy Bypass -File scripts\register-task.ps1` |
| Kiểm tra sức khỏe hệ thống (in ra màn hình; `--notify` gửi Telegram khi có lỗi) | `scripts\health.bat` |
| Cảnh báo trong phiên, chạy thử 1 lần | `scripts\intraday.bat --dry-run` |
| Tạo lại kết quả các phiên cũ (không tải dữ liệu, không gửi Telegram) | `scripts\scan.bat --from 2026-11-01 --to 2026-11-19` |

Log mỗi lần quét: `logs\scan-YYYYMMDD.log`. Quét xong, cửa sổ còn mở thêm khoảng 4 phút để lưu khớp lệnh của phiên (xem phần *Khớp lệnh hôm nay*); đóng lúc đó cũng được, phần đã lưu vẫn giữ.

**Ngày nghỉ lễ:** lần quét tự động thấy VNINDEX chưa có nến hôm nay thì thử lại sau 10 và 20 phút. Vẫn không có thì bỏ qua (không quét, không gửi tín hiệu) và gửi một tin ⚠️ trên Telegram. Nếu hôm đó thật ra có giao dịch (VNDirect cập nhật trễ), mở web bấm Quét lại.

**Sức khỏe hệ thống** (trang **Hệ thống**, chấm màu trên thanh điều hướng; `app/health.py`): mỗi mục ✅ / ⚠️ / ⛔ (trên web: mục cần xem nằm riêng một cột):
- quét cuối ngày đã có cho phiên gần nhất chưa (sau 16:00 ngày thường phải có phiên hôm nay; lần quét bị bỏ qua vì chưa có nến VNINDEX được coi là nghỉ lễ, chỉ ⚠️). Bấm Quét lại giữa phiên (trước 15:00) thì số liệu còn dở; sau 16:00 mà chưa quét lại thì ⛔;
- dữ liệu giá: nến VNINDEX mới nhất, các mã thanh khoản chưa có phiên đó; số mã lỗi tải trong lần quét cuối;
- **nguồn dữ liệu**: khi VNDirect lỗi hết lượt thử, app lấy nến ngày từ **DNSE** (cùng đơn vị giá). Chỉ dùng để **nối thêm phiên mới**: các phiên trùng phải khớp giá đóng cửa trong DB (lệch ≤ 0,5%, tránh trộn giá đã/chưa điều chỉnh), KL quy đổi theo tỷ lệ các phiên trùng (VNINDEX của DNSE tính KL cao hơn ~30%); không bao giờ tải lại toàn bộ lịch sử từ DNSE. Tin Telegram cuối ngày ghi rõ mã nào phải dùng nguồn dự phòng;
- khối ngoại, BCTC, bản sao lưu mới nhất, Telegram đã cấu hình chưa;
- task Windows "Wyckoff Scanner / Intraday / Weekly Review / Monthly Review / Watchdog" (lần chạy cuối, mã kết quả, lần chạy tới; đọc bằng PowerShell nên không phụ thuộc ngôn ngữ Windows), báo cáo xem lại tuần, hôm nay đã tự mua thử nghiệm chưa.
- Mỗi lần quét / tự mua / sao lưu được ghi vào bảng `job_runs` (cả lần lỗi). Task **"Wyckoff Watchdog"** (16:30 thứ 2–6) chạy `health --notify`: có mục ⛔ thì gửi Telegram, tối đa 1 lần/ngày. Chỉ đăng ký task trên máy chạy quét.

**Xem lại phiên cũ.** Mỗi lần quét lưu kết quả theo ngày phiên (ngày của nến VNINDEX cuối, không phải ngày bấm quét).
- Trang Tổng quan có ô **Phiên** để chọn các phiên đã quét. Khi xem phiên cũ thì nút Quét lại bị ẩn.
- Trang mã có ô **Ngày**: chọn ngày nào cũng được, app tính lại phân tích và kế hoạch chỉ với dữ liệu tới ngày đó. Khi xem ngày cũ thì phần ghi nhận lệnh mua bị ẩn.
- Máy tắt vài hôm: lần quét đầy đủ kế tiếp (tự động, `scan.bat` hoặc nút **Quét lại**) tự quét bù các phiên bị sót (kể cả phiên mới quét dở lúc chưa đóng cửa) trong 60 phiên gần nhất trước khi quét phiên mới nhất, không gửi Telegram cho phiên cũ.
- `--from/--to` tạo lại các phiên theo thứ tự tăng dần, để cờ 🆕 (tín hiệu mới so với phiên trước) đúng. Mỗi phiên mất khoảng 1,5 giây.
- Một phiên cần ít nhất 120 nến trước đó. Với dữ liệu tải sẵn (khoảng 600 ngày) thì phiên xa nhất tạo lại được là khoảng 6 tháng sau ngày đầu có dữ liệu. Muốn xa hơn thì chạy `app.backtest --backfill` trước.
- Watchlist và danh sách mã dùng bản hiện tại. Danh mục chỉ tính các lệnh đã mua tới phiên đó và chưa bán hết.

## Giao diện web
Màu và kiểu dáng nằm hết ở `frontend/app/globals.css` (đổi màu thì sửa các biến ở đầu file, có bản sáng và tối); thành phần dùng chung ở `frontend/components/ui.tsx`.
- **Thanh trên cùng**: đèn thị trường 3 bóng + VNINDEX thấy ở mọi trang, chấm màu Hệ thống, nút **sáng / tối** (mặc định theo Windows, chỉ nhớ khi chọn khác máy), chuông.
- **Tổng quan**: *bảng điện* (đèn, việc được làm, lý do, VNINDEX 6 tháng trong vùng SC–AR); ba ô số bấm được để xem tín hiệu, lọc mã trong vùng vào, lọc mã tiềm năng sớm. Tín hiệu gom theo loại, cạnh Ngành dẫn dắt. **Bảng mã** cuộn trong khung: tiêu đề cột và cột Mã đứng yên. Vùng vào nền xanh = giá đang trong vùng. Thước nhỏ ở cột So trần: phần đậm = vùng từ đáy SC tới trần AR, chấm = giá.
- **Trang mã**: đầu trang có pha A–E và các thông số chính; thanh nhảy nhanh tới từng phần dính ở trên. Thứ tự: Kiểm tra mua → Biểu đồ → Kế hoạch → Khớp lệnh → Cơ bản → Khối ngoại → Các mốc → Sơ đồ mẫu. **Thang giá** xếp mục tiêu, vùng vào, giá hiện tại, cắt lỗ từ cao xuống thấp.
- **Màu % theo bảng điện**: tím = trần, xanh lá = tăng, vàng = đứng giá, đỏ = giảm, xanh lơ = sàn.
- Chú thích dài gom vào nút **Cách đọc…** (bấm để mở). Bề rộng khung giữ 1320px; muốn xem đủ cột thì dùng nút phóng to toàn màn hình.

## Tín hiệu
| Tín hiệu | Điều kiện (rút gọn) |
|---|---|
| ✅ LPS | Đã có SOS, giá lùi về quanh trần cũ (−6% đến +25%), KL nhịp lùi < 0,8 lần nhịp lên, KL hôm nay < TB20, đáy LPS đã giữ ≥ 2 phiên (`LPS_HOLD`) |
| 🚀 SOS mới | Hôm nay đóng cửa trên trần AR với KL ≥ 1,5 lần TB20, hoặc đóng cửa giá trần (KL thấp vì hết người bán). Kèm cảnh báo *SOS yếu* nếu đóng cửa nửa dưới phiên (râu trên dài) hoặc biên độ < 0,8 lần TB 20 phiên (nỗ lực không kết quả); chỉ cảnh báo vì backtest lọc bỏ SOS yếu không giúp |
| 🌱 Spring/Test | Hôm nay là **lần test thứ 2** (Test) sau Spring/ST: đáy Spring/ST cách 3–15 phiên, sau đó đã bật ≥ 5% có phiên tăng KL ≥ TB20, nay lùi lại với đáy cao hơn, KL dưới TB20 **và dưới KL của Spring/ST**, đóng cửa nửa trên phiên. Không báo ngay ngày Spring/ST |
| 👀 D sớm | Bật ≥ 12% từ Spring/ST lên sát trần, KL ngày tăng > ngày giảm |
| ⚠️ / ⛔ | Rời Pha D, hoặc thủng mốc hỏng: mã trong watchlist, mã đang giữ, và mã ≥ `MIN_LIQ_BIL` vừa ở Pha D |
| ⛔ 💰 ⏱ 🔼 | Việc cần làm với lệnh đang giữ (xem *Danh mục*): cắt lỗ, chốt lời, hết thời gian, dời cắt lỗ. Luôn xếp đầu tin nhắn |
| 🔻 UTAD | Mã đang giữ/theo dõi: hôm nay giá đóng cửa lại dưới đỉnh BC sau khi vượt đỉnh (có thể đã đóng cửa trên đỉnh 1–4 phiên), ít nhất 15 phiên sau AR và sau một ST (Pha C; sớm hơn là UT của Pha B, không báo) → cân nhắc siết cắt lỗ |

**Phân phối** (`wyckoff.distribution`): PSY = đỉnh KL lớn trong 30 phiên trước BC; BC = đỉnh cục bộ sớm nhất trong 5% dưới đỉnh cao nhất, sau đợt tăng ≥ 30%; AR = đáy thấp nhất 30 phiên sau BC; ST quanh đỉnh; UT/UTAD = vượt đỉnh rồi đóng cửa lại dưới trong 5 phiên (giữ trên đỉnh +2% 5 phiên liền mới coi là tăng tiếp và bỏ vùng); Ice = đáy Pha B cao nhất trong 8% trên đáy AR; SOW = đóng cửa thủng đáy AR với KL ≥ 1,5 lần TB20; LPSY = nhịp hồi sau SOW không vượt lại đáy AR. Hiện trên biểu đồ (mũi tên đỏ) và trang mã; bỏ qua nếu giá đã tạo vùng tích lũy mới sau đó. Kiểm chứng 2019–2026 (lợi nhuận 10 phiên sau so với trung bình mọi phiên): UTAD kém 0,5–0,9 điểm % ở cả hai giai đoạn, SOW/LPSY không khác trung bình, nên chỉ UTAD được báo.

Chỉ báo tín hiệu mua cho mã thỏa cả ba điều kiện:
- thanh khoản ≥ `MIN_LIQ_BIL` (mặc định 10 tỷ/ngày)
- có đợt giảm trước đó ≥ 20%
- **điểm sẵn sàng ≥ 60** (`READY_BUY`). Lý do: trong backtest 2019–2026, nhóm điểm < 60 có R TB −0,34; hầu hết Spring rơi vào nhóm này.

**Ẩn tín hiệu mua theo màu đèn** (`signals.HIDE`): đèn đỏ ẩn mọi tín hiệu mua; đèn vàng ẩn LPS và D sớm. Tin nhắn chỉ liệt kê tên mã bị ẩn. Luật được chọn trên backtest 2019–2023 và kiểm tra lại trên 2024–2026: tổng R của 2024–26 từ −19 lên +5 (R TB −0,04 → +0,01). Cảnh báo và việc với danh mục vẫn báo bình thường.

Mã đóng cửa dưới đáy vùng (SC) gắn nhãn **Dưới hỗ trợ** và không có kế hoạch mua cho tới khi đóng cửa trở lại trên hỗ trợ (Spring).

Không báo mua khi: hôm nay đóng cửa **giá sàn**; mã đang trong vùng **phân phối** đã rõ (UTAD/SOW/LPSY/Markdown). Vùng đi ngang ngay sau đợt tăng ≥ 30% mà chưa rõ tích lũy hay phân phối vẫn báo (chỉ ghi chú trên web): chặn nhóm này làm backtest kém đi ở cả hai giai đoạn.

**Nhận diện tích lũy** (`wyckoff.analyse`):
- PS = đáy KL lớn trong 30 phiên trước SC. SC = đáy cục bộ sớm nhất trong 8% trên đáy thấp nhất; ghi *cao trào* khi KL hoặc biên độ ≥ 1,5 lần TB20 (không có thì ghi chú "lực bán có thể chưa cạn").
- AR = đỉnh cao nhất 45 phiên sau SC. Đã thử lấy đỉnh **nhịp hồi đầu tiên** (đúng sách hơn, để cú phá vỡ trong 45 phiên đầu thành SOS chứ không bị gộp vào trần): backtest kém đi ở cả hai giai đoạn, vì phá vỡ khi Pha B còn quá ngắn (Nhân chưa đủ) phần lớn là phá vỡ giả. Nên cửa sổ 45 phiên được giữ như bộ lọc "Nhân tối thiểu"; cú phá vỡ bị gộp được gắn sự kiện **Phá vỡ sớm** và ghi chú trên trang mã.
- ST ghi kèm KL so với SC (`vsc`); chỉ ST có KL thấp hơn SC mới mở Pha B. UT = vượt trần rồi đóng cửa lại dưới trong 5 phiên (Pha B). Creek = đỉnh hồi cao nhất trong 8% dưới trần (vẽ đường chấm trên biểu đồ).
- Spring ghi độ sâu và loại: 3 = thủng ≤ 3%, KL thấp; 1 = thủng > 7% hoặc KL ≥ 1,5 lần TB20; 2 = ở giữa. Test = lần test thứ 2 sau Spring/ST (như tín hiệu 🌱). Spring cũ hơn 40 phiên mà chưa có SOS thì không còn tính là Pha C.
- Phiên cuối được đọc nỗ lực – kết quả: *Sàn*, *Trần*, *Nỗ lực không kết quả*, *Không cung*, *Không cầu* (ghi trong phần sơ đồ của trang mã).

**Biên độ trần/sàn** (`core/limits.py`, HOSE ±7%, HNX ±10%, UPCoM ±15% so với giá đóng cửa phiên trước): phiên đóng cửa giá sàn có KL thấp vì hết người mua, không phải cạn cung, nên không bao giờ được đọc là ST/Test KL thấp; được tính là phiên bán mạnh (chặn mua, chờ 2 phiên lùi KL thấp) và là dấu hiệu cung ("Chốt lời?"). Phiên đóng cửa giá trần được tính là SOS dù KL thấp (hết người bán). Backtest và cảnh báo danh mục: phiên sàn trắng (cả phiên đứng giá sàn) không bán được, lệnh bán dời sang phiên sau; phiên trần trắng không mua được.

**KL điều chỉnh theo chia cổ phiếu** (`core/corpact.py`): VNDirect trả giá đã điều chỉnh nhưng KL thì chưa (kiểm tra 99 đợt chia ≥ 20%: KL trung vị sau ngày GDKHQ cao hơn trước 22%, ngày ngẫu nhiên ~0%). App tải sự kiện cổ tức cổ phiếu/thưởng (STOCKDIV, KINDDIV) từ VNDirect mỗi tuần và khi giá điều chỉnh đổi, rồi nhân KL các phiên trước ngày GDKHQ với (1 + tỷ lệ) lúc đọc dữ liệu. KL lưu trong DB vẫn là KL gốc. Phát hành quyền mua chưa tính.

**Giá đã lưu cũng đổi theo cổ tức / chia cổ phiếu** (`core/data.py`, `_rescale`): tới ngày GDKHQ, VNDirect tính lại toàn bộ giá quá khứ. Khi quét 15h30 (hoặc `--backfill`) tải lại giá, app nhân cùng hệ số cho giá vốn, cắt lỗ và mục tiêu trong Danh mục và Sổ lệnh thử nghiệm, nên không báo nhầm thủng cắt lỗ. Trang web ghi kèm giá thật lúc mua; lãi/lỗ (đ) của lần bán trước ngày GDKHQ giữ nguyên. Trước 15h30 của ngày đó, tự mua 14h10, bảng Kiểm tra trước khi mua và cảnh báo trong phiên tự quy đổi lúc tính. Số cp không tự tăng khi được chia cổ phiếu; tin Telegram cuối ngày nhắc nếu là mã đang giữ.

**Đèn VNINDEX** lấy màu thận trọng nhất trong ba cách:
- xu hướng: đỏ khi dưới MA200 và MA50 < MA200; xanh khi trên MA50 và MA50 > MA200
- độ rộng (% mã thanh khoản trên MA50): đỏ < 30%, vàng < 50%
- hai ngưỡng `VNI_RED`/`VNI_GREEN` trong `.env`

Câu mô tả đèn ghi rõ lý do. Hôm đèn đổi màu, tin Telegram 15:30 có thêm dòng 🔔 (màu cũ → màu mới).

## Kế hoạch giao dịch (`core/plan.py`)
| Phần | Cách tính |
|---|---|
| **Điểm sẵn sàng 0–100** | Cung cạn (KL 10 phiên so với KL quanh SC) · đáy nâng / Spring KL thấp · vị trí trong vùng · RS20/RS60 dương · độ dài Nhân (số phiên từ SC). 🔭 *Tiềm năng sớm* = Pha B/C, điểm ≥ 70, cách trần ≤ 8% |
| **Spring / ST** | *Spring*: đáy thấp hơn đáy thấp nhất trước đó của vùng và đóng cửa lại trên đáy vùng trong 2 phiên · *ST*: chạm lại đáy cũ · *Thủng đáy*: đóng cửa vẫn dưới đáy · *SOW*: thủng đáy với KL ≥ 1,5 lần TB20. Spring KL lớn mà đóng cửa nửa dưới phiên được ghi chú "cần Test xác nhận" |
| **Đỉnh hạ** | Trong vùng chưa SOS: ≥ 2 đỉnh hồi sau AR thấp dần (đỉnh = cao nhất ±5 phiên) mà giá chưa đóng cửa vượt đỉnh gần nhất. Đánh dấu đỏ trên biểu đồ, ghi ở Ghi chú, cảnh báo kèm tín hiệu Spring. Chỉ để tham khảo: backtest 2019–2026 chỉ 14/1.326 lệnh mua rơi vào trường hợp này (điểm sẵn sàng đã loại phần lớn), quá ít để kết luận |
| **Vùng vào** | *LPS*: đáy LPS (≥ trần −6%) → trần +3% · *Backup* (sau SOS): trần → trần +3% · *Phá trần*: đóng cửa vượt trần với KL ≥ 1,5 lần TB20 · *Spring/Test*: đáy → +4%, tỷ trọng nhỏ · *LPS mới* (vượt trần hỏng): nền = đáy 7 phiên trước phiên đầu tiên của đợt đóng cửa trên trần · *LPS sâu*: đã thủng cả nền → đáy nâng gần nhất trong vùng tới MA50, không bao giờ quay lại phá trần · *Chờ (Pha B)*: B/C còn cách trần > 8% và không test đáy 15 phiên → chưa có vùng vào |
| **Cắt lỗ** | Theo cấu trúc: dưới đáy LPS / Spring / trần cũ −5–6%, trừ thêm 1–2%. Theo thời gian: 20 phiên chưa chạm T1 thì thoát. Cảnh báo nếu cắt lỗ xa hơn 8% |
| **Mục tiêu** | T kháng cự: đỉnh cũ gần nhất, chốt lời một phần · **Nhân–Quả**: đếm ngang Point & Figure (giá đóng cửa, đảo 3 ô) từ SC tới LPS. *Thận trọng* = đáy + số cột × ô × 3, *mở rộng* = đường đếm + số cột × ô × 3 ⭐ |
| **Lời/lỗ** | Tính tới mục tiêu Nhân–Quả gần nhất (Spring/Test và LPS sâu: tới trần vùng, vì giá phải vượt trần trước; Nhân–Quả lùi thành T3); dưới 2 lần thì ghi chú "chưa hấp dẫn" |
| **Bán** | Chạm T1: bán 1/3 và dời cắt lỗ về giá vốn. T2: bán thêm 1/3. Phần còn lại dời cắt lỗ lên đáy thấp nhất 10 phiên, bán hết ở mục tiêu cuối. 💰 *Chốt lời?* khi KL ≥ 2 lần TB20 mà giá đóng ở 40% dưới của biên độ phiên |
| **Bước giá** | Vùng vào, cắt lỗ, mục tiêu làm tròn theo sàn: HOSE dưới 10.000đ bước 10đ, dưới 50.000đ bước 50đ, còn lại 100đ; HNX/UPCoM 100đ. Cắt lỗ và mục tiêu làm tròn xuống |

Trang chi tiết mã có thêm **máy tính khối lượng**: nhập vốn và % rủi ro mỗi lệnh, app ra số cổ phiếu (làm tròn lô 100).

## Cảnh báo trong phiên (`app/intraday.py`)
9:15–11:30 và 13:00–14:45, mỗi 5 phút, app lấy giá đang chạy của các mã trong Danh mục và watchlist rồi gửi Telegram khi:
- ⛔ mã đang giữ chạm cắt lỗ hiện tại · 💰 chạm mục tiêu kế tiếp
- 🎯 mã watchlist đi vào vùng mua của kế hoạch (theo lần quét cuối ngày gần nhất)

Mỗi cảnh báo gửi tối đa 1 lần/ngày. Đây chỉ là **chú ý**: luật bán vẫn theo giá đóng cửa, vì thủng cắt lỗ trong phiên rồi đóng cửa lại trên là chuyện thường.

### Kiểm tra trước khi mua (thẻ trên trang mã, dùng lúc 14h15–14h29, cả trên điện thoại)
Thẻ đầu trang mã (khi kế hoạch có vùng mua và đang xem phiên mới nhất). App lấy nến hôm nay đang chạy của mã và VNINDEX, phân tích lại như lúc tự mua thử nghiệm, rồi hiện từng điều kiện của **kịch bản mua đẹp** với ✓ / ✗ / ⚠ (tham khảo); điều kiện không áp dụng cho loại kế hoạch đó gom vào dòng *Không xét*. Bên phải là thang giá: giá đang ở đâu so với T1, vùng mua, cắt lỗ. Các điều kiện:
- có điểm mua · giá trong vùng mua (vượt cận trên = không mua đuổi) · lời/lỗ ≥ 2 nếu mua ở giá hiện tại · giá ở nửa trên biên độ phiên · phiên quay đầu (LPS, Backup) · giữ đáy nhịp lùi ≥ 2 phiên (LPS, Backup) · *tham khảo, không chặn:* phiên quay đầu có KL nhích lên so với hôm qua (LPS, Backup) và LPS lùi ≤ 50% nhịp SOS (từ đáy 20 phiên trước SOS lên đỉnh sau SOS); backtest 13/12/2026 không cải thiện / kém hơn nên chỉ hiện để xem · Spring/Test chỉ ở lần test thứ 2 (sau nhịp bật ≥ 5% có phiên KL ≥ TB20) · KL đã khớp < 0,85 lần TB20 (Phá trần: trên trần và KL ≥ 0,85 × 1,5 lần) · đủ 2 phiên lùi liên tiếp KL thấp nếu có phiên bán mạnh chưa cạn cung (trong 10 phiên, không tự hết hạn sau 3 phiên).
- **Khớp lệnh không bị xả** (chỉ bảng kiểm tra, khi xem phiên hôm nay; `intraday.tape_item`): đọc thẻ *Khớp lệnh hôm nay*, chưa đạt khi mua chủ động < 40% **hoặc** lệnh lớn (≥ 500 triệu) bán ròng quá 15% tổng KL khớp → kết luận thành *Chờ*. **Chưa kiểm chứng** (nguồn khớp lệnh chỉ có hôm nay nên không backtest được), không vào `good_setup` / sổ thử nghiệm; nguồn lỗi thì mục này nằm ở dòng *Không xét* và không chặn kết luận.
- **Kết luận**: Nên vào (bước 1 = 1/3) · Nên vào với ½ rủi ro (đèn vàng) · Đạt nhưng đèn đỏ: không mở lệnh mới · Chờ (lý do đầu tiên chưa đạt) · Không vào (không có điểm mua, lời/lỗ < 2, đã vượt cận trên).
- **Khối lượng gợi ý** theo vốn, % rủi ro/lệnh (thẻ Rủi ro danh mục) × hệ số đèn, khoảng cắt lỗ, lô 100; bước 1 = 1/3; tổng rủi ro danh mục sau khi mua đủ so với ngưỡng.
- Tự kiểm tra lại mỗi phút trong giờ giao dịch; có nút **Kiểm tra lại**. Ngoài giờ thì theo nến ngày gần nhất (để chuẩn bị cho phiên tới) và so **KL cả ngày** với 1 lần TB20 (Phá trần 1,5 lần), tương đương ngưỡng 0,85 lần lúc 14h20. Trong phiên, KL so với TB20 chỉ chuẩn trong 14h10–14h29.
- Cùng một nguồn luật với sổ lệnh thử nghiệm (`intraday.checklist`, `good_setup` gọi lại nó), API `GET /api/symbols/{mã}/check`.

### Chuông 🔔 trên web (`components/Bell.tsx`, `GET /api/bell`)
Nút 🔔 ở góc phải thanh trên cùng: các mã đạt **kịch bản mua đẹp** hôm nay, có mã mới thì hiện số. Bấm 🔔 → **Bật thông báo trên máy tính** (chỉ một lần): từ đó trình duyệt hiện thông báo có tiếng, kể cả khi bạn đang ở tab hay chương trình khác. Bấm vào thông báo để mở trang mã.
- Reo theo các lượt quét 14h10–14h29 của sổ thử nghiệm (phần dưới); trang web hỏi máy chủ mỗi 30 giây (tab bị che lâu thì Chrome giãn ra khoảng 1 phút). Không quét cả ngày, vì điều kiện KL so với TB20 chỉ đúng khi gần hết phiên. Việc quét không dùng AI nên không tốn token.
- Mã sổ thử nghiệm đang giữ vẫn báo, ghi "sổ thử nghiệm đang giữ". Đèn đỏ vẫn báo, màu đèn nằm ngay ở tiêu đề thông báo.
- Mở trang khi đã có tin thì chỉ hiện số, không reo lại tin cũ.
- Cần: task "Wyckoff Intraday" chạy tới khoảng 14h31 (đừng đóng cửa sổ đen của nó), máy chủ đang bật và trang web đang mở. Đóng trình duyệt thì chuông không reo, vẫn còn tin Telegram.
- Chuông đổi thành 🔕 khi không hỏi được máy chủ, hoặc từ 14h20 mà việc quét không chạy (chưa quét lượt nào, hay cửa sổ bị đóng sớm). Trước 14h29 có thể mở lại bằng `scripts\intraday.bat --loop --only-auto`.
- Không thấy thông báo: bấm **Thử chuông**. Vẫn không hiện thì kiểm tra Focus assist và Settings → System → Notifications của Windows.

### Khớp lệnh hôm nay (thẻ trên trang mã, `GET /api/symbols/{mã}/trades`)
Từng lệnh khớp trong ngày (mới nhất trước), **mua / bán chủ động** (% và KL), **delta**, nút lọc **lệnh lớn** (giá trị ≥ 500 triệu đồng) và tổng mua/bán của lệnh lớn. Tự tải lại mỗi phút trong giờ giao dịch khi tab đang mở. Dùng để đọc lực cung cầu theo Wyckoff: giá giảm mà toàn lệnh nhỏ là cung yếu, lệnh bán lớn dồn dập là đang xả.
Nguồn VPS (`bgapidatafeed.vps.com.vn`, API không chính thức, KL tính theo 10 cp nên app nhân 10); chỉ có dữ liệu hôm nay nên **chỉ để xem**, không dùng cho luật mua hay backtest; app tự lưu lại số tổng của mỗi phiên (xem dưới). Lệnh ATO/ATC không có chiều mua/bán nên không tính vào chủ động. Nguồn lỗi thì thẻ báo lỗi, phần khác của trang không ảnh hưởng.
**Đánh giá riêng phiên hôm nay** (`core/tape.py`, `review`, hiện sau 15h): so bên chủ động (mua chủ động ≥ 60% / ≤ 40%) với kết quả giá (±0,5%) và KL so với TB 20 phiên (lớn ≥ 1,2 / nhỏ ≤ 0,8). Ví dụ: bán nhiều mà giá không giảm = *có lực đỡ*; mua nhiều mà giá không lên = *có lực chặn*; giảm với KL lớn = *cung áp đảo*; đóng cửa giá sàn thì KL thấp không đọc là cung cạn. Kèm biên độ ngày, sáng so với chiều, lệnh lớn. Chưa kiểm chứng được (nguồn không có lịch sử), không vào luật mua. Khi trái với ô 10 phiên thì ưu tiên ô 10 phiên.

**Cung cầu 10 phiên gần nhất** (`core/tape.py`, `span`; luôn hiện, cả trong giờ giao dịch): tính từ nến ngày của 10 phiên đã đóng cửa. Sau 15h có ngay phiên hôm nay, không phải chờ lần quét 15:30. So KL dồn vào phiên tăng (≥ 60%) hay phiên giảm (≤ 40% nằm ở phiên tăng) với giá sau 10 phiên (±2%), ra cùng các kết luận như trên (*bên mua thắng*, *có lực đỡ*, *có lực chặn*…). Kèm 10 cột KL, vị trí giá trong biên độ 10 phiên, và câu kể lại lịch sử của đúng kết luận đó. Chỉ để hiểu tình hình, không vào luật mua.

**Vì sao 10 phiên?** Đo trên mọi mã đủ thanh khoản, 06/2019–12/2026 (`.venv\Scripts\python -m app.tape_bt`, dưới 1 phút, chỉ in ra). Hai cột cuối: giá 10 phiên sau hơn / kém trung bình các mã đủ thanh khoản cùng ngày bao nhiêu %, 2019–23 / 2024–26, chưa trừ phí.

| Gộp mấy phiên | Kết luận đổi ngay hôm sau | Sau "bên mua thắng" | Sau "bên bán thắng" |
|---|---|---|---|
| 1 | 65% | +0,03 / −0,12 | −0,06 / −0,01 |
| 3 | 53% | +0,15 / −0,02 | −0,10 / −0,07 |
| 5 | 47% | +0,31 / +0,10 | −0,28 / −0,12 |
| 8 | 41% | +0,41 / +0,18 | −0,48 / −0,16 |
| **10** | 37% | **+0,44 / +0,20** | **−0,44 / −0,20** |
| 15 | 32% | +0,41 / +0,21 | −0,27 / −0,19 |
| 20 | 28% | +0,35 / +0,30 | −0,17 / −0,13 |
| 30 | 22% | +0,28 / +0,34 | −0,03 / −0,04 |

- Một phiên thì chưa nói được gì: bên nào thắng, giá sau đó cũng như nhau. Gộp 8–10 phiên thì hai bên tách nhau rõ nhất, lâu hơn thì yếu dần.
- Gộp 10 phiên vẫn **không đủ để đoán từng mã**: sau "bên mua thắng" chỉ 50,4% số lần giá hơn mã trung vị cùng ngày, sau "bên bán thắng" là 48,8%. Các kết luận *có lực đỡ*, *có lực chặn*, *cân bằng* không hơn kém rõ ràng, thẻ ghi đúng như vậy.
- Số trong câu lịch sử nằm ở `tape.PAST`; chạy lại `app.tape_bt` mà số đổi nhiều thì sửa ở đó.

**Lưu khớp lệnh mỗi phiên** (bảng `tape_daily`, từ 22/12/2026): KL mua / bán chủ động và lệnh lớn của phiên đã đóng cửa. Lưu ở cuối mỗi lần quét đầy đủ bằng `scan.bat` hoặc task 15:30 (mã theo dõi và mã GT TB20 ≥ 10 tỷ, sau khi đã gửi Telegram và sao lưu), và khi mở trang mã sau 15h. Nút **Quét lại** trên web không lưu. Có từ 5/10 phiên thì ô trên hiện thêm **mua chủ động cả đợt**; số này chưa kiểm chứng được nên không tham gia kết luận. Ước tính cần khoảng 2 năm dữ liệu mới kiểm chứng được (nếu nó mạnh ngang số đo bằng nến ngày).
Tải lần lượt từng mã, nghỉ 2 giây, khoảng 4 phút. **Đừng tải dồn:** ngày 22/12/2026 thử 4 luồng cùng lúc thì sau khoảng 80 mã VPS chặn kết nối từ máy chừng 5 phút, thẻ Khớp lệnh và bảng Kiểm tra trước khi mua cũng mất dữ liệu theo. Ba mã lỗi liên tiếp thì app tự dừng; chạy lại `scan.bat` ngay tối đó thì lưu tiếp phần còn thiếu.

### Sổ lệnh thử nghiệm: tự mua lúc 14h10–14h29 (`intraday.auto_buy`, `core/paper.py`)

**Mục đích:** app tự "mua" các mã đạt kịch bản mua đẹp, rồi tự bán đúng luật. Điểm mua sai thì app cắt lỗ. Sau vài chục lệnh, xem nhóm điều kiện nào thắng, nhóm nào thua, rồi chỉnh luật quét và skill. Đây không phải lệnh thật và không tính vào Danh mục.

**Khi nào chạy:** lúc 14h10, 14h15, 14h20 và 14h25.

**Quét gì:** mọi mã có GT TB20 ≥ `MIN_LIQ_BIL`. Mỗi mã được phân tích lại với nến hôm nay đang chạy.

**Điều kiện mua đẹp** (`good_setup`), mã phải đạt đủ tất cả:
- Kế hoạch có điểm mua: LPS, LPS mới, LPS sâu, Backup, Phá trần hoặc Spring/Test.
- Giá nằm trong vùng mua. Đã vượt cận trên thì không mua đuổi.
- Lời/lỗ ≥ 2, tính từ giá đang mua (`plan.rr_at`), không phải từ giữa vùng mua như con số ghi trong kế hoạch.
- Giá ở nửa trên biên độ phiên.
- Riêng LPS và Backup: giá đóng cửa tăng so với hôm qua (phiên quay đầu).
- KL đã khớp dưới 0,85 lần TB20. Riêng Phá trần: KL ≥ 0,85 × 1,5 lần TB20 và giá trên trần.
- Nếu có phiên bán mạnh trong 10 phiên gần nhất: đã có 2 phiên lùi liên tiếp với KL dưới TB20.
- LPS, Backup: đáy nhịp lùi (thấp nhất 10 phiên) đã giữ ít nhất 2 phiên.
- Tham khảo (không chặn): LPS, Backup phiên quay đầu có KL nhích lên; LPS nhịp lùi không quá 50% nhịp SOS.
- Spring/Test: chỉ mua ở lần test thứ 2: đáy Spring/ST từ ≥ 3 phiên trước, sau đó đã bật ≥ 5% có phiên tăng KL ≥ TB20, nay lùi lại với đáy cao hơn.

**Khi một mã đạt:**
- Ghi vào bảng `paper_trades` ở giá lúc kiểm tra, kèm cắt lỗ, mục tiêu và toàn bộ kế hoạch lúc mua.
- Ghi thêm các yếu tố để phân tích sau: đèn, lời/lỗ, KL đã khớp / TB20, vị trí giá trong phiên.
- Đèn đỏ vẫn mua, để đo xem mua lúc đèn đỏ có đáng không.
- Mỗi mã báo và mua tối đa 1 lần/ngày. Không mua chồng khi lệnh cũ của mã đó chưa bán hết: mã sổ đang giữ mà đạt điều kiện thì vẫn báo (🔔), chỉ không mua thêm.
- Báo Telegram, reo chuông trên web và hiện ở thẻ "Trong phiên hôm nay" trên trang chủ (biểu tượng quyển sổ, 📒 trên Telegram = app vừa mua thử). Tin Telegram và bảng Kiểm tra trước khi mua có dòng ⚠️ ghi lịch sử của luật (% thắng, R TB hai giai đoạn): luật chỉ lãi nhẹ ở 2019–23 và lỗ ở 2024–26, nên chưa nên mua theo bằng tiền thật.

**Bán theo luật** (`positions.simulate`, cùng luật với backtest):
- Đóng cửa dưới cắt lỗ thì bán phiên sau, có tính T+2.
- T1: bán 1/3 và dời cắt lỗ về giá vốn. T2: bán thêm 1/3.
- Phần còn lại dời cắt lỗ theo đáy thấp nhất 10 phiên.
- 20 phiên chưa tới T1 thì bán.

Tin Telegram lúc 15:30 có mục "Sổ thử nghiệm" liệt kê các lệnh vừa cắt lỗ, chốt lời hoặc dời cắt lỗ trong ngày.

**Phân tích:**
- Trang **Kết quả** có thẻ "Sổ lệnh thử nghiệm". Thẻ thống kê % thắng, % cắt lỗ và R TB (đã trừ phí, thuế, trượt giá), chia theo loại kế hoạch, đèn, KL, lời/lỗ và vị trí giá.
  - Cột **Lịch sử 19–23 · 24–26**: R TB của cùng nhóm trong *backtest kịch bản mua đẹp* (xem phần Backtest), để so sổ với lịch sử. Nhóm sổ chưa có lệnh vẫn hiện số lịch sử.
  - Cột **Đóng cửa**: giá sau ATC của phiên mua và lệch % so với giá mua lúc 14h10. Rê chuột để xem R nếu mua ở giá đóng cửa (như backtest), cho thấy ATC làm sổ lệch backtest bao nhiêu.
  - **Khớp lệnh lúc mua** (VPS: mua chủ động %, lệnh lớn) được lưu vào mỗi lệnh từ 13/12/2026 (cột `tape`). Nhóm thống kê "Khớp lệnh lúc mua" dùng để kiểm chứng mục "khớp lệnh không bị xả" sau khi đủ mẫu, vì nguồn khớp lệnh không có lịch sử để backtest.
  - Nút **Cập nhật giá trong phiên**: tải giá đang khớp cho các lệnh đang giữ (`/api/paper?live=1`), cột Giá mới nhất ghi "trong phiên". Lãi/lỗ và R là tạm tính; luật bán (cắt lỗ, T1/T2) vẫn chỉ chạy theo nến đã đóng cửa.
  - Khối **Điều kiện nào giúp thắng?**: các biến thể bỏ / thêm từng điều kiện của backtest đó, kèm kết luận.
- Xem trên terminal: `.venv\Scripts\python -m app.core.paper`.
- **Review hàng tháng (07:30 ngày 1, task "Wyckoff Monthly Review"):** `scripts\monthly-review.bat` chạy lại backtest tín hiệu, backtest danh mục, `app.setup_bt`, Sổ Top 10 trên lịch sử (`app.rank_bt --book`) và kiểm tra sức khỏe (khoảng 13 phút; backtest chạy đủ mã nên thống kê trên trang mã và trang Kết quả cũng được cập nhật), gom sổ thử nghiệm, các lần chạy lỗi và commit trong tháng (`app.monthly`). Sau đó Claude Code ở chế độ chỉ đọc làm theo `scripts\monthly-review.md`: đối chiếu kế hoạch tháng trước, so số liệu với tháng trước, rà logic Wyckoff/code, rồi ghi **kế hoạch P1, P2…** vào `logs\monthly-plan-YYYYMM.md` và gửi tóm tắt Telegram. Không tự sửa gì. **Duyệt:** mở Claude Code trong thư mục app, gõ `duyệt kế hoạch tháng MM/YYYY: P1, P3` (hoặc `tất cả`). Thay đổi luật chỉ được giữ khi backtest tốt hơn và có lãi ở cả 2019–23 lẫn 2024–26. Chạy tay: `scripts\monthly-review.bat`. Đăng ký: `register-task.ps1`.
- **Xem lại hằng tuần (16:00 thứ 6):** `scripts\weekly-review.bat` chạy lại `app.rank_bt` và `app.setup_bt` (khoảng 5 phút), rồi chạy Claude Code ở chế độ chỉ đọc. Claude đọc sổ thử nghiệm (`app.core.paper --review`, có cả backtest cùng luật), luật mua và skill, rồi ghi `logs\review-YYYYMMDD.md` (lệnh thua và dấu hiệu bị bỏ qua, lệnh thắng, giả thuyết sửa luật) và gửi tóm tắt Telegram. Claude không tự sửa luật. Báo cáo tách 2 loại phát hiện:
  - **Lỗi lệch so với luật skill**: sửa được ngay, sau khi bạn duyệt.
  - **Đổi luật**: bằng chứng chính là backtest cùng luật. Biến thể nào tốt hơn "Đủ luật" ≥ 0,1R ở cả 2019–23 lẫn 2024–26 **và R TB > 0 ở cả hai** (mỗi giai đoạn ≥ 100 lệnh) thì được đề xuất ngay; tốt hơn mà vẫn lỗ thì chỉ ghi lại. Sổ thử nghiệm dùng để kiểm thực tế có giống backtest không: kết luận cho cả sổ cần ≥ 50 lệnh đã đóng, so giữa các nhóm cần ≥ 100 lệnh đã đóng (mỗi nhóm ≥ 30 lệnh).
  - **So hai sổ**: Sổ thử nghiệm và Sổ Top 10 (xem phần *Top 10 tiềm năng*); dưới 20 lệnh đã đóng thì chưa kết luận.
  - Thứ 6 cuối mỗi tháng có thêm **tổng kết tháng**, so với các tháng trước và với backtest cùng luật.
  Bạn duyệt rồi mới sửa `good_setup`, `plan.py` hoặc skill.
- Kết quả không được lưu sẵn mà tính lại từ phiên mua mỗi lần xem, nên đổi luật bán thì kết quả cũ cũng đổi theo.

**Lưu ý:**
- Cần task "Wyckoff Intraday" (14:05, `--loop --only-auto`, chỉ tự mua, không cảnh báo giá; chạy cả khi máy dùng pin). Đăng ký bằng `scripts\register-task.ps1`.
- Thử ngay mà không ghi, không gửi: `scripts\intraday.bat --dry-run --auto`.

**Mã đang giống sơ đồ nào** (`wyckoff.classify`), hiện trên trang mã và tô sáng pha trên sơ đồ mẫu:
- Tích lũy mẫu 1 (có Spring) / mẫu 2 (đáy nâng). Ở Pha A–B ghi "chưa rõ mẫu" vì Pha C mới quyết định.
- Phân phối mẫu 1 (có UTAD) / mẫu 2 (đỉnh hạ).
- Tái tích lũy: vùng sau nhịp điều chỉnh < 20% (nghỉ giữa xu hướng tăng). App chưa báo mua loại này.
- Tái phân phối: thủng đáy vùng với KL ≥ 1,5 lần TB20 khi MA50 < MA200 (giảm tiếp, không phải Spring).

Biểu đồ trên trang mã có 2 khung nến **Ngày / Tuần**, vẽ toàn bộ lịch sử (kéo/cuộn để xem cũ hơn). Khung chỉ đổi cách vẽ. Phân tích, mốc Wyckoff và kế hoạch vẫn tính theo ngày trên cửa sổ 420 ngày. Muốn có lịch sử dài thì chạy `app.backtest --backfill` trước.

**Kênh song song** (nút **Kênh song song**): bấm 2 điểm để vẽ đường chính (ví dụ 2 đáy), bấm điểm thứ 3 để đặt đường song song (ví dụ 1 đỉnh); Esc để hủy. Kênh có đường giữa, kéo dài về phía trước, lưu trong trình duyệt theo mã + khung. Dưới biểu đồ mỗi kênh có:
- cạnh dưới/trên, giá ở bao nhiêu % kênh, độ dốc; tiềm năng tới cạnh trên/dưới, lời/lỗ (cắt lỗ dưới cạnh dưới 3%), mục tiêu bứt = cạnh trên + độ cao kênh;
- **Wyckoff theo kênh** (`frontend/lib/channelWyckoff.ts`): cạnh dưới = hỗ trợ, cạnh trên = kháng cự; mỗi lượt chạm/xuyên cạnh được gắn nhãn (mở đầu ở cạnh dưới = tích lũy: SC, AR, ST, Spring, Test, UT, SOS, LPS; ở cạnh trên = phân phối: BC, AR, ST, UTAD, SOW, LPSY), tô dải Pha A–E và kết luận pha hiện tại. Luật đơn giản hóa, chưa backtest;
- nút **Phân tích Wyckoff khoảng này**: chạy phân tích của app trong khoảng từ điểm đầu kênh tới phiên mới nhất (xem dưới).

Khi có kênh, mốc tự dò của app được ẩn để không chồng nhãn. Nút **Mốc Wyckoff** bật/tắt mốc tự dò, ô vùng SC–AR và các đường Vào / Cắt lỗ / T1–T4.

**Phân tích một khoảng tự chọn** (nút **Phân tích Wyckoff khoảng này** trên thẻ kênh): app phân tích lại tại ngày cuối của khoảng:
- chỉ dùng dữ liệu tới ngày đó, và chỉ dò vùng tích lũy/phân phối trong khoảng đã chọn (tối thiểu 60 phiên);
- giữ cả vùng phân phối lẫn vùng tích lũy nếu khoảng chọn có cả hai (mặc định app bỏ phân phối cũ khi đã có tích lũy mới);
- nến sau khoảng chọn vẫn hiện trên biểu đồ để so với diễn biến thực tế.

Link trang có `?from=…&at=…` nên tải lại hay chia sẻ vẫn đúng khoảng.

**Kịch bản Wyckoff** (nút **Kịch bản** trên khung Ngày, mặc định bật): vẽ đường đứt nét từ phiên phân tích theo kế hoạch giao dịch.
- Xanh = kịch bản thành công: về/vượt vùng vào, rồi lần lượt tới T1, T2… Đỏ = kịch bản hỏng: từ điểm vào về cắt lỗ.
- Thời gian là ước lượng: vào sau 1 phiên nếu đang trong vùng, không thì 5 phiên; T1 sau 15 phiên (trong hạn 20 phiên của cắt lỗ theo thời gian); mỗi mục tiêu sau thêm 15 phiên.
- Nhánh xanh đi **zigzag** như giá thật: mỗi đoạn đi lên chia thành các nhịp lên – điều chỉnh (~1 nhịp mỗi 7 phiên, tối đa 4), nhịp tăng ít nhất ~1,2 ATR 14 và điều chỉnh ít nhất ~40% nhịp tăng, vẫn đi qua đúng các mốc Vào/T1/T2/T3. Hai đường chấm mờ hai bên là **dải biến động ~68%**: lộ trình × e^(±σ·√n), σ = độ lệch chuẩn lợi nhuận ngày 60 phiên qua, n = số phiên tính từ phiên phân tích.
- Chỉ vẽ khi kế hoạch có vùng vào, cắt lỗ và mục tiêu cao hơn điểm vào (không vẽ cho "Không vào", "Đang tăng (Pha E)").
- Đây là minh họa kế hoạch, không phải dự báo. Khi xem phiên cũ, kịch bản nằm đè lên nến thực tế để so.
- Dưới kịch bản có **tỷ lệ lịch sử** của loại kế hoạch đó (chạm T1, cắt lỗ, hết thời gian, R TB và KTC95%), lấy từ lần chạy `app.backtest` đầy đủ gần nhất (bảng `backtest_stats`). Chạy backtest lại khi đổi luật để số liệu khớp.
- Mục Kế hoạch giao dịch có phần **"Trước đây, lệnh … đã khớp đi theo kịch bản nào?"**: cùng các lệnh backtest đó, tách theo màu đèn lúc báo (ưu tiên màu đèn của phiên đang xem, nhóm dưới 30 lệnh thì dùng "mọi đèn"), kèm R TB và KTC95% từng màu (bảng `scenario_stats`). Chỉ đếm lệnh **đã khớp vùng vào và đã đóng**, nên dòng "mọi đèn" trùng số với dòng thống kê dưới biểu đồ. (Bản trước đếm mọi phiên có kế hoạch kể cả khi không khớp lệnh, mẫu chồng lên nhau, nên ra số khác hẳn backtest – đã bỏ.)

**MCDX Plus** (nút *MCDX* trên biểu đồ trang mã, cột *Banker* trên Tổng quan; `core/mcdx.py`): cột chồng 0–20 = 100%: đỏ *banker* = 1,5 × (RSI 50 phiên − 50), vàng *hot money* = 0,7 × (RSI 40 phiên − 30), kẹp trong 0–20, xanh *nhỏ lẻ* = phần còn lại; đường đen = TB 10 phiên của banker. RSI kiểu Wilder như TradingView. Cột Banker (% của cột, ▲▼ so với 5 phiên trước) tính lúc quét cuối ngày. Thực chất là RSI tách tầng, không phải dữ liệu lệnh theo nhà đầu tư.
Kiểm chứng 28/11/2026 (`--compare`, 1.304 lệnh đã đóng): banker đang tăng / banker > 0 tách được lệnh tốt hơn ở cả hai giai đoạn khi đứng riêng, nhưng **trong các lệnh luật ẩn theo đèn đã giữ lại** thì không: banker đang tăng 2019–23 +0,47R so với +0,58R (không tăng), 2024–26 +0,05R so với −0,26R; banker ≥ 50% 2019–23 +0,30R so với +0,63R, 2024–26 +0,13R so với −0,11R. Không qua được cả hai giai đoạn nên chưa đưa vào luật báo mua; chỉ để xem bối cảnh.
Theo mức banker lúc mua (mọi lệnh): 0% kém nhất ở cả hai giai đoạn (2019–23 −0,07R, 2024–26 −0,23R); mức tốt nhất đổi theo giai đoạn (25–50% ở 2019–23, ≥ 50% ở 2024–26).
**Nhãn trạng thái MCDX** (dưới khung MCDX, dưới cột Banker): *Chưa ai kéo* (không đỏ, vàng thấp) · *Chỉ có đầu cơ* (có vàng, không đỏ) · *Tay to rút ở vùng cao* (đỏ giảm ≥ 10% cột trong 5 phiên khi giá trong 3% dưới đỉnh 20 phiên) · *Tay to bắt đầu vào* (đỏ vừa xuất hiện hoặc tăng ≥ 10% cột khi còn dưới nửa cột) · *Tay to dẫn dắt* (đỏ ≥ 50% và trên TB 10 phiên) · *Tay to giảm* · *Tay to có mặt*. Bảng Kiểm tra trước khi mua có dòng **MCDX (tham khảo)**: ⚠ khi banker 0%; dòng này không ảnh hưởng kết luận, tự mua thử nghiệm và nhật ký.

**RS so VNINDEX** (nút cùng tên trên biểu đồ trang mã cổ phiếu, mặc định bật; `wyckoff.rs_line`): đường RS = giá mã ÷ VNINDEX, thang 100 = đỉnh RS của 120 phiên tới phiên đang xem. Trên nét đứt (90% đỉnh 120 phiên, màu xanh) = khỏe hơn thị trường, dưới (đỏ) = yếu hơn. Dòng đọc nhanh ghép thêm *cung cạn* = KL TB 10 phiên thấp hơn KL TB 60 phiên (cùng cách tính với bảng Top). Đèn đỏ thì không xếp loại tốt / xấu.
Đo 22/12/2026: mọi mã GT TB20 ≥ 10 tỷ, 4 phiên mỗi tháng từ 6/2019; lợi nhuận 60 phiên sau hơn trung bình các mã cùng phiên bao nhiêu điểm % (2019–23 / 2024–26):

| | Đèn xanh | Đèn vàng | Đèn đỏ |
|---|---|---|---|
| Khỏe + cung cạn | **+3,3 / +4,2** | **+3,9 / +3,4** | −0,5 / −1,6 |
| Khỏe + KL còn lớn | +1,3 / +1,1 | +1,3 / +0,5 | −1,3 / −1,7 |
| Yếu + cung cạn | −3,6 / −1,0 | −2,6 / −0,2 | +1,2 / +0,4 |
| Yếu + KL còn lớn | −1,6 / −2,3 | −3,2 / −1,5 | −1,6 / +1,1 |

Chưa trừ phí, chỉ có mã đang niêm yết, và ngưỡng chọn trên chính dữ liệu này nên thực tế nhiều khả năng kém hơn. Chỉ để xem: không vào luật mua, không vào công thức Top 10.
**Chỉ báo khác đã đo cùng ngày (không cần thêm hay đo lại):** MA20/50/200, Ichimoku, RSI, MACD, MCDX đứng một mình đều không đoán được 20 phiên sau (|t| ≤ 1,1). MA50, Ichimoku, RSI và MCDX gần như trùng nhau (tương quan hạng 0,79–0,91), bật một cái là đủ. OBV, CMF, sóng khối lượng (Weis) và vùng giá nhiều KL nhất (POC) gần bằng 0 hoặc đổi chiều giữa hai giai đoạn.

**Lọc 💎 Cơ bản tốt** (Tổng quan, `fundamentals.is_good`): có lãi, LNST 4 quý tăng ≥ 15% so với 4 quý trước, ROE ≥ 15%, nợ vay ≤ 1,5 lần VCSH (ngưỡng "Tốt" của thẻ Cơ bản; không xét P/E vì DB không lưu). Chỉ để chọn doanh nghiệp, không phải điều kiện mua.
**Gợi ý mã cơ bản tốt sắp / vừa bùng nổ** (`core/fundwatch.py`, để không lỡ nhịp kiểu KLB 25/11/2026). Chỉ xét mã cơ bản tốt có GT TB20 ≥ 1 tỷ (thấp hơn ngưỡng quét, thanh khoản mỏng nên cẩn thận):
- **⏳ Đang nén**: 15 phiên đi ngang trong biên ≤ 8%, KL TB 10 phiên gần nhất ≤ 0,7 × KL TB 50 phiên trước (cung cạn). Kèm mốc cần vượt và KL cần có.
- **🚀 Bùng nổ**: tăng ≥ 4%, KL ≥ 2,5 × TB20, đóng cửa ở 30% trên của phiên, vượt khỏi nền 15 phiên rộng ≤ 10%.
- Tin Telegram tối (15h30) có mục **💎 Cơ bản tốt** gồm cả hai danh sách. Trong phiên, task Wyckoff Intraday (14h10–14h29) báo **💎 Cơ bản tốt bùng nổ hôm nay** khi KL đã khớp ≥ 2 × TB20, mỗi mã 1 lần/ngày.
- Chỉ là gợi ý chú ý, không vào sổ thử nghiệm. Ngày bùng nổ là SOS: theo luật, điểm mua đẹp là nhịp lùi KL thấp sau đó; nếu vào ngay thì chỉ thăm dò ≤ 1/3.

**Khối ngoại** (trang mã, chỉ cổ phiếu): hai tầng, trên là **đường lũy kế** (trục trái: đi lên đều khi giá ở đáy vùng là gom, đi xuống khi giá lên gần trần là xả), dưới là cột mua ròng từng phiên (trục phải, tỷ đồng); chọn **Theo vùng** (mặc định: từ đáy vùng Wyckoff SC tới nay, lấy đủ số phiên dù vùng dài hơn 1 năm) hoặc **10 / 30 / 50 / 90 / 250 phiên**, kèm tổng ròng, tổng mua/bán, số phiên mua/bán ròng và room còn lại. Chỉ để xem bối cảnh: backtest không thấy lọc theo khối ngoại giúp chọn lệnh tốt hơn.

**Tự doanh CTCK** (nút *Tự doanh* trên cùng thẻ): giá trị mua/bán của tự doanh các công ty chứng khoán theo mã, cùng các khung và đường lũy kế. Nguồn CafeF (API không chính thức) chỉ có ~1 năm gần nhất và chỉ có dòng cho phiên tự doanh có giao dịch: phiên giao dịch không có dòng tính là 0, phiên ngoài khoảng nguồn có dữ liệu thì bỏ. Tải khi mở trang mã, lưu bảng `prop_trade` / `prop_meta`, chỉ tải lại khi có thể có phiên mới. Chưa kiểm chứng bằng backtest (nguồn quá ngắn). Dữ liệu từ VNDirect finfo `/foreigns` (API không chính thức), tải khi mở trang mã rồi lưu bảng `foreign_trade`; chỉ tải lại khi có phiên giá mới. Khi xem phiên cũ thì lấy 90 phiên tới ngày đó. Số liệu có thể lệch đôi chút so với nguồn khác (cách tính thỏa thuận).

**Dòng tiền** (trang riêng): tiền đang rút khỏi ngành nào, chảy vào ngành nào. Đo bằng **tỷ trọng giá trị giao dịch** (KL × giá) của mỗi ngành ICB trong toàn thị trường, kỳ gần (5/10/20 phiên) so với kỳ trước (20/60 phiên). Vì giao dịch nhiều có thể do bị bán ra, mỗi ngành được xếp loại theo cả tỷ trọng lẫn giá so với VNINDEX: **Tiền vào** (tỷ trọng tăng, giá mạnh hơn), **Bị xả** (tỷ trọng tăng, giá yếu hơn), **Tăng thiếu lực** (giá mạnh hơn, tỷ trọng giảm), **Tiền rút ra** (cả hai giảm). Ba biểu đồ: thanh chênh tỷ trọng, bốn ô tỷ trọng × giá (cỡ chấm = tỷ trọng), bản đồ nhiệt 12 tuần để thấy dòng tiền xoay vòng; bảng chi tiết kèm khối ngoại và các mã giao dịch nhiều nhất. Tính trực tiếp từ dữ liệu giá đã có, không cần quét thêm.

**Ngành dẫn dắt** (thẻ trên Tổng quan): mỗi ngành ICB có ít nhất 3 mã GT ≥ 10 tỷ, trung vị RS20/RS60 so với VNINDEX, % mã ở Pha D/sát trần, tổng khối ngoại 10 phiên. Sắp xếp theo từng cột; bấm một ngành để lọc bảng mã theo ngành đó. Tính lúc quét (bảng `sector_stats`), xem lại được theo phiên. Chỉ để xem bối cảnh: `app.backtest --compare` không thấy lọc theo ngành mạnh giúp chọn mã tốt hơn.

Trang **Tổng quan** có cột **NN 10p** (tỷ đồng): khối ngoại mua ròng 10 phiên tới phiên quét, sắp xếp được. Lần quét cuối ngày tải khối ngoại cho các mã có GT TB20 ≥ 1 tỷ (khoảng 240 mã, thêm khoảng 10 giây). Hiện "–" khi mã kém thanh khoản hoặc nguồn chưa có số liệu của đúng phiên quét.

## Top 10 tiềm năng (trang `/top`, `core/rank.py`)
Bảng xếp hạng **để tham khảo, không phải luật mua mới**: tín hiệu, luật ẩn theo đèn, kế hoạch giao dịch và tự mua thử nghiệm không đổi.

**Điểm xếp hạng (từ 28/11/2026).** Mỗi phiên, các mã GT TB20 ≥ 10 tỷ **trừ nhóm B/C (đang chờ), SOS hỏng và dưới hỗ trợ** được so với nhau theo 3 thành phần; mỗi thành phần là % số mã trong nhóm mà mã này hơn (0–100, thiếu dữ liệu = 50), **điểm % = trung bình 3 thành phần**:

| Thành phần | Cách đo |
|---|---|
| **Cung cạn** | KL TB 10 phiên ÷ KL TB 60 phiên, càng thấp càng tốt (cạn cung theo Wyckoff) |
| **Biến động thấp** | độ lệch chuẩn lợi nhuận ngày 20 phiên, càng thấp càng tốt |
| **Điểm sẵn sàng** | điểm sẵn sàng của kế hoạch (`core/plan.readiness`), càng cao càng tốt |

Vì sao: đo riêng từng tiêu chí trên lịch sử 2019–2026 (đầu mỗi tháng, mọi mã đủ thanh khoản), 3 thành phần trên và việc loại 3 nhóm kia cùng chiều ở cả hai giai đoạn; RSI, MACD, khối ngoại đổi chiều giữa hai giai đoạn, còn lời/lỗ và dư địa tới mục tiêu của kế hoạch thì ngược chiều (cao lại kém), nên không tính. Công thức 3 mục cũ (Wyckoff · Kỹ thuật & Cơ bản · Dòng tiền, 1/3 mỗi mục) vẫn được chấm và hiện trong phần chi tiết mỗi mã để tham khảo, không tính vào điểm:

| Mục (cũ, tham khảo) | Thành phần (điểm) |
|---|---|
| **1. Wyckoff** | Pha: D-LPS 40 · D sớm 36 · D-LPS? 34 · D-SOS 30 · sát trần 28 · B/C 18 (+12 có Spring ≤ 15 phiên, +6 có ST) · dưới hỗ trợ 12 nếu kế hoạch Spring/Test, không thì 8 · E? 10 · SOS hỏng 6 · mới tạo đáy 4. Điểm sẵn sàng ≥ 80: 20 · 70–79: 16 · 60–69: 12 · < 60: 4. Giá trong vùng vào 15 · dưới vùng, trên cắt lỗ 10 · trên vùng ≤ 3%: 6. Lời/lỗ ≥ 3: 15 · ≥ 2: 10 · ≥ 1,5: 5. Dư địa tới mục tiêu chính ≥ 25%: 10 · ≥ 15%: 7 · ≥ 8%: 4. Trừ 8 nếu có chuỗi đỉnh hạ, trừ 10 nếu có vùng phân phối. Kẹp 0–100. |
| **2. Kỹ thuật & Cơ bản** (5 × 20) | RSI 14: 50–65: 20 · 65–75: 14 · 45–50: 12 · 35–45: 8 · ≥ 75: 6 · < 35: 4. MACD 12-26-9: trên tín hiệu 8 + histogram tăng 6 + trên 0 được 6. MCDX: tay to bắt đầu vào 20 · dẫn dắt 18 · có mặt 12 · giảm 7 · chỉ đầu cơ 5 · rút/chưa ai kéo 0. Ichimoku: trên mây 8 (trong mây 4) + Tenkan > Kijun 6 + mây phía trước xanh 3 + giá trên giá 26 phiên trước 3. BCTC: lãi 4 quý, tăng trưởng, ROE, biên lãi, nợ vay/VCSH, cùng ngưỡng thẻ Cơ bản, 20 × (tốt + ½ trung bình) / số chỉ tiêu; không tính P/E (không có số liệu theo thời điểm). Thiếu dữ liệu: nửa điểm. |
| **3. Dòng tiền** (2 × 50) | Khối ngoại: 25 + 25 × (mua ròng 20 phiên / GT 20 phiên ÷ 10%), kẹp 0–50. Tự doanh: như trên với thang 3%. Thiếu dữ liệu: 25 (trung tính). |

- **Danh sách mặc định: mọi mã được xếp hạng** (trang, tin Telegram và lịch sử Top 10; từ 22/12/2026, trước đó chỉ xếp trong 4 điểm vào đẹp). Lý do: giữ 60 phiên và không mua lúc đèn đỏ thì mọi mã được +18,4%/năm, 4 điểm vào +12,0%/năm (hơn rõ ở 2019–23, ngang nhau ở 2024–26).
- **Lọc điểm vào đẹp** (ô *Điểm vào* trên trang): Spring / chuẩn bị Spring (kế hoạch Spring/Test hoặc sát đáy SC ±5% chưa test), sát trần, vừa SOS phá trần (D-SOS, D sớm), D-LPS. Mã Spring nằm ở nhóm bị loại (B/C, dưới hỗ trợ) được chấm theo thang của nhóm được xếp để lọc được. Kiểm chứng 2019–2026, top 10 trong 4 điểm vào vượt TB thị trường mỗi 20 phiên: công thức mới +0,71% / +0,98%, cũ −0,42% / +1,32% (2019–23 / 2024–26); riêng nhóm sát trần và SOS phá trần hơn TB ở cả hai giai đoạn, Spring và D-LPS đứng riêng thì không.
- **Tính lại sau mỗi phiên**: lần quét 15:30 (quét đủ mọi mã) chấm xong thì lưu cả bảng của phiên vào `rank_daily`; trong giờ giao dịch không tính. Trang hiện ▲▼ / nhãn *mới* so với phiên trước hoặc 1 tuần trước (phiên quét thứ 5 trước đó), các mã **rời top** (kèm hạng hiện tại hoặc lý do) và số phiên mỗi mã nằm trong top trong 20 phiên gần nhất. Lần đầu (và máy D sau khi pull) chạy một lần `python -m app.rank_bt --daily` để lấp các phiên đã quét.
- **Tự doanh** tải lúc quét cho các mã GT ≥ 10 tỷ (`proprietary.sync_prop`), chấp nhận nguồn CafeF trễ ≤ 2 phiên; chỉ dùng cho mục Dòng tiền (tham khảo).
- **Tin Telegram 15:30** có thêm đoạn `🏆 Top 10 tiềm năng` (mã · điểm, 🆕 = mới vào top, dòng *Rời top*, link trang `/top`); đèn đỏ thì ghi "chỉ để theo dõi". Khi Sổ Top 10 có việc cho phiên tới, và mỗi thứ 6, có thêm dòng `📗 Sổ Top 10 (giấy)`.
- Danh sách có thể gồm mã **chưa có điểm mua** (vd đang tăng Pha E, mới tạo đáy): chờ nhịp lùi / vùng vào theo kế hoạch. Ô *Chỉ mã có điểm mua* trên trang để lọc. Phí + thuế + trượt giá ~1% mỗi lần mua–bán nên dùng để chọn mã nắm 1–3 tháng, không đổi liên tục.
- **Kiểm chứng lịch sử** (`python -m app.rank_bt`, khoảng 1 phút): đầu mỗi tháng từ 2019-06 chấm lại mọi mã đủ thanh khoản chỉ bằng dữ liệu tới ngày đó (cùng hàm chấm điểm), so lợi nhuận 20 phiên sau (mua giá mở cửa phiên kế tiếp) của top 10 với nhóm được xếp, mọi mã đủ thanh khoản và VNINDEX, tách 2019–23 / 2024–26. Cách đọc: *có lợi thế* khi cột Top cao hơn cột *Đủ thanh khoản* ở **cả hai** giai đoạn; *Top thắng* = % số tháng top hơn TB mọi mã đủ thanh khoản; IC = tương quan hạng giữa điểm (tổng và từng thành phần) với lợi nhuận, > 0,05 mới có ích. Giới hạn: chỉ mã đang niêm yết, chưa trừ phí và trượt giá. Kết quả ghi bảng `rank_bt` (thẻ trên trang Top) và `logs/rank-bt-YYYYMMDD.csv`; task thứ 6 (`scripts/weekly-review.bat`) tự chạy lại, log ở `logs/rank-bt-last.txt`. Lần chạy 28/11/2026 với công thức mới: top 10 +1,49% / 20 phiên so với +0,41% của mọi mã đủ thanh khoản ở 2019–23, +1,39% so với +0,09% ở 2024–26, thắng 60% / 65% số tháng (công thức cũ: −0,08% ở 2019–23, IC ≈ 0).

### Công thức cũ 3 mục: chỉ chạy ngầm để đối chứng (từ 22/12/2026)
Trang và tin Telegram chỉ còn một bảng, theo công thức hiện tại (cung cạn · biến động thấp · sẵn sàng). Công thức cũ không có bảng riêng và **không gộp** vào điểm. Lý do, chấm lại mọi phiên 06/2019 – 12/2026 (1.890 phiên):

| Cách chọn 10 mã | Hơn TB mọi mã đủ thanh khoản sau 20 phiên, điểm % (2019–23 / 2024–26, chưa trừ phí) | Lãi mỗi năm theo luật Sổ Top 10 (đã trừ phí) | Sụt vốn sâu nhất |
|---|---|---|---|
| **Công thức hiện tại** | +0,60 / +1,01 | +20,9% | −25,1% |
| Công thức cũ | −0,37 / +0,25 | +4,9% | −38,3% |
| Gộp 50/50 | +0,04 / +0,69 | +12,0% | −28,4% |
| 5 mã mỗi công thức | −0,04 / +0,65 | +17,3% | −30,1% |
| Hiện tại + mục Kỹ thuật & Cơ bản | +0,85 / +1,11 | +20,6% | −27,3% |

- Mã được **cả hai công thức cùng chọn** (TB 2,2 mã mỗi phiên): −0,57 / +1,33, không ổn định, nên không coi là tín hiệu mạnh hơn.
- Vẫn lưu mỗi phiên vào `rank_daily_ref` và kiểm chứng riêng (`rank_bt_ref`, cùng lệnh `python -m app.rank_bt`). Xem bảng: `GET /api/top?formula=old` (chỉ mã có điểm mua, như ban đầu).
- **So lại khoảng 06/2027 bằng số liệu thật**: lợi nhuận các phiên sau của 10 mã đầu trong `rank_daily` và `rank_daily_ref` kể từ 28/11/2026. Cần làm vì công thức hiện tại được chọn trên chính dữ liệu lịch sử này, và công thức cũ ở bảng trên được chấm thiếu số liệu tự doanh (nguồn chỉ có khoảng 1 năm).

### Sổ Top 10 (sổ giấy, `core/topbook.py`, thẻ trên trang `/top`)
Sổ thứ hai, chạy song song với *Sổ lệnh thử nghiệm* từ thứ 6 25/12/2026 để so. Không phải lệnh thật, không tính vào Danh mục.

**Luật:**
- Mỗi thứ 6 sau lần quét 15:30: còn chỗ (tối đa 10 mã, mỗi mã 1/10 vốn) và đèn không đỏ thì mua mã hạng cao nhất chưa có, trong top 20 của danh sách mọi mã. Thứ 6 nghỉ lễ thì bỏ qua tuần đó.
- Giữ đủ 60 phiên: còn trong top 20 thì giữ thêm 60 phiên, không thì bán.
- Đóng cửa thấp hơn giá mua 20% thì bán. Mức này làm giảm nhẹ lợi nhuận trong lịch sử; vẫn giữ vì dữ liệu chỉ có mã đang niêm yết nên không thấy rủi ro một mã sập hẳn.
- Mọi lệnh khớp ở giá mở cửa phiên sau, trừ phí, thuế và trượt giá. Trần trắng không mua được, sàn trắng dời bán sang phiên sau.

**Không lưu lệnh:** mỗi lần xem chạy lại từ thứ hạng và màu đèn đã lưu lúc quét (`rank_daily`) và giá, nên đổi ngưỡng đèn trong `.env` không làm đổi quá khứ. API `GET /api/topbook`.

**Cùng luật trên lịch sử** (`.venv\Scripts\python -m app.rank_bt --book`, khoảng 2 phút, tự chạy ngày 1 hằng tháng, ghi bảng `topbook_bt`). Lần chạy 22/12/2026, TB của 5 cách chọn ngày xét trong tuần, đã trừ phí:

| 06/2019 – 12/2026 | Lợi nhuận mỗi năm | Sụt vốn sâu nhất | Thắng 2019–23 / 2024–26 | Lãi TB mỗi lệnh |
|---|---|---|---|---|
| **Sổ Top 10** | +20,5% | −25,7% | 61% / 51% | +14,1% / +3,3% |
| Chọn mã bừa, cùng luật | +3,0% | −47,5% | 51% / 36% | +6,4% / −2,3% |
| Mua-giữ VNINDEX | +7,4% | −40,3% | – | – |

**Giới hạn:** luật được chọn trên chính dữ liệu này, dữ liệu chỉ có mã đang niêm yết, và năm 2021 góp phần lớn lợi nhuận, nên thực tế nhiều khả năng kém hơn. Đèn của sổ thật còn xét thêm hai ngưỡng `VNI_RED`/`VNI_GREEN`, đèn trong lịch sử thì không. Trước khi dùng tiền thật, nên chờ sổ giấy chạy ít nhất một vòng 60 phiên kể từ lần mua đầu.

## Danh mục đang giữ
Trên trang mã, mục Kế hoạch giao dịch, bấm **Ghi nhận đã mua**. Có thể sửa giá mua; nếu mua từ trước thì chọn ngày mua. Cắt lỗ và mục tiêu được **chốt theo kế hoạch tại ngày mua**, không đổi theo các lần quét sau. Mã được tự thêm vào watchlist.

Mỗi lần quét, app tính lại từ ngày mua theo luật bán (`core/positions.py`, dùng chung với backtest), báo lên trang **Danh mục** và Telegram:
- ⛔ **Cắt lỗ**: phiên đóng cửa dưới cắt lỗ thì bán phiên sau. Hàng về chiều T+2 nên ở phiên đó bán theo giá đóng cửa.
- 💰 **Chốt lời**: chạm T1 bán 1/3 và dời cắt lỗ về giá vốn; chạm T2 bán thêm 1/3; mục tiêu cuối bán hết.
- 🔼 **Dời cắt lỗ**: sau T1, cắt lỗ dời lên đáy thấp nhất 10 phiên.
- ⏱ **Hết thời gian**: 20 phiên chưa chạm T1 thì bán.

Bán thực tế thì bấm **Bán** trên trang Danh mục (bán được từng phần); bán hết thì lệnh tự đóng. Mục **Lịch sử bán** ghi từng lần bán với lãi/lỗ sau phí. Cắt lỗ sửa được ngay trong bảng.

**Rủi ro danh mục** (thẻ đầu trang Danh mục):
- **Tổng rủi ro mở** = tổng số cp còn giữ × (giá hiện tại − cắt lỗ hiện tại): số tiền mất thêm nếu mọi lệnh cùng về cắt lỗ, tính theo % vốn. Lệnh chưa nhập số lượng thì không tính được.
- Ngưỡng mặc định: tổng rủi ro mở ≤ 6% vốn, ≤ 6 lệnh, một ngành ≤ 40% giá trị đang giữ. Vốn, % rủi ro/lệnh và các ngưỡng sửa ngay trên thẻ, lưu ở backend (bảng `settings`), dùng chung với máy tính khối lượng trên trang mã.
- **Theo đèn**: đèn vàng giảm % rủi ro/lệnh gợi ý còn ½, đèn đỏ về 0 (không mở lệnh mới) vì backtest cho thấy lệnh mở khi đèn đỏ có kỳ vọng âm.
- Máy tính khối lượng hiện tổng rủi ro mở trước và sau khi vào lệnh, báo nếu vượt ngưỡng.
- Cảnh báo (vượt ngưỡng, đèn đỏ mà rủi ro mở > 3%, mã đã dưới cắt lỗ) được gửi kèm tin Telegram cuối ngày.

**Nhật ký & kỷ luật** (thẻ cuối trang Danh mục): so kết quả thật với kết quả nếu làm đúng luật.
- **R thật** = lãi/lỗ sau phí ÷ rủi ro lúc mua (giá mua − cắt lỗ đầu, lưu ở cột `stop0`, không đổi khi bạn sửa cắt lỗ). Lệnh đang mở tính phần chưa bán theo giá hiện tại.
- **R theo luật** = cùng điểm mua, bán đúng luật của Danh mục. **Chênh** âm nghĩa là bạn làm kém luật.
- **Cờ lúc mua**: mua ngoài vùng vào (lệch > 1%), mua khi đèn đỏ, kế hoạch lời/lỗ < 2. **Cờ lúc bán**: cắt lỗ trễ (còn giữ quá 2 phiên sau tín hiệu cắt lỗ), giữ quá hạn 20 phiên, bán sớm trước mọi tín hiệu bán và dưới T1.
- Tổng hợp: R TB của bạn, R TB nếu đúng luật, R TB backtest, tổng R mất ở các lệnh có vi phạm.
- **Điểm sai & cách khắc phục** từng lệnh, viết bằng lời kèm con số và câu "Lần sau: …": mua khi kế hoạch chưa có điểm mua, mua đuổi / dưới vùng mua, mua khi đèn đỏ, lời/lỗ < 2, phiên mua chưa đạt kịch bản mua đẹp (theo nến cả ngày, cùng luật bảng Kiểm tra trước khi mua), cắt lỗ xa hơn 8%, khối lượng vượt mức rủi ro (vốn × % rủi ro × hệ số đèn), cắt lỗ trễ / giữ quá 20 phiên, bán sớm trước tín hiệu (so R thật với R theo luật); kèm các điểm làm tốt. Kế hoạch tại ngày mua tính lại theo luật hiện tại (nếu khác loại kế hoạch lúc ghi nhận thì ghi rõ).

**Sao lưu:** sau mỗi lần quét tự động hoặc `scan.bat` (nút Quét lại trên web thì không), danh mục, lịch sử bán, watchlist, cài đặt, tín hiệu đã báo, sổ thử nghiệm, thứ hạng Top 10 và khớp lệnh từng phiên được ghi ra `backups\portfolio-YYYYMMDD.json.gz` (giữ 30 bản). Khôi phục: `.venv\Scripts\python -m app.backup restore ..\backups\portfolio-YYYYMMDD.json.gz` (bản cũ đuôi `.json` vẫn dùng được). Bản sao lưu nằm cùng ổ cứng với app, nên hỏng ổ là mất cả hai: thỉnh thoảng chép thư mục `backups` ra chỗ khác. Giá OHLCV không sao lưu, mất thì tải lại bằng `app.backtest --backfill`.

## Backtest
```bat
cd backend
.venv\Scripts\python -m app.backtest --backfill                       :: một lần: tải ~8 năm lịch sử (khoảng 1 phút)
.venv\Scripts\python -m app.backtest                                  :: mọi mã từ 2019-06-01
.venv\Scripts\python -m app.backtest --symbols DPG,TCH --from 2022-01-01 --to 2024-12-31
```
Cách chạy:
- Mỗi phiên chạy lại phân tích chỉ với dữ liệu tới phiên đó.
- Lệnh mua khớp theo vùng vào trong tối đa 10 phiên:
  - kế hoạch Phá trần: khớp ở giá đóng cửa của phiên đóng cửa trong vùng với KL ≥ 1,5 lần TB20
  - các kế hoạch khác: lệnh giới hạn ở cận trên vùng
- Lệnh bán theo đúng luật của Danh mục (có T+2; phiên sàn trắng không bán được, dời sang phiên sau). Phiên trần trắng không khớp lệnh mua.
- Phân tích dùng sàn của mã (bước giá, biên độ trần/sàn) như bộ quét hằng ngày; KL đã điều chỉnh theo chia cổ phiếu.
- Backtest danh mục (`--portfolio`): tiền bán về sau T+2 mới dùng được để mua lệnh mới. Mỗi lệnh mua tối đa 5% giá trị giao dịch TB20 của mã (`LIQ_CAP`), tính theo vốn ở trang Danh mục: mã mỏng không mua đủ được như ngoài thực tế; số lệnh bị giới hạn ghi trên trang Kết quả.
- Phí: 0,15% mỗi chiều, bán thêm thuế 0,1%.
- Trượt giá mỗi chiều (mua cao hơn, bán thấp hơn giá lý thuyết), mặc định **tự tính theo từng lệnh** (`core/costs.slip_for`):
  - nửa bước giá / giá: giá khớp trong dữ liệu nằm giữa giá chào mua và chào bán, mua hay bán đều mất khoảng nửa chênh lệch (tối thiểu 1 bước). Mã giá thấp hoặc sàn HNX/UPCoM (bước 100đ) chịu nhiều hơn: ở giá 12.000 là 0,42% mỗi chiều;
  - cộng phần thanh khoản theo GT TB20 lúc khớp: ≥ 50 tỷ +0,05%, 20–50 tỷ +0,15%, 10–20 tỷ +0,3%, dưới 10 tỷ +0,5%.
  - `--slip 0.25` dùng mức cố định cũ, `--slip 0` để so với bản không trượt giá. Mỗi lệnh trong CSV có cột `slip` (%/chiều) và `R_fixed` (R nếu trượt giá cố định 0,25%); báo cáo in so sánh hai cách theo 2019–23 / 2024–26.
  - Chấm điểm tín hiệu thật và sổ lệnh thử nghiệm dùng cùng cách tính (sổ thử nghiệm lưu trượt giá lúc mua; lệnh cũ chưa có thì dùng 0,25%).

Kết quả tính theo **R** (lời/lỗ sau phí và trượt giá, chia rủi ro ban đầu). Báo cáo chia theo loại tín hiệu, loại kế hoạch, đèn thị trường lúc báo, điểm sẵn sàng và năm. Chi tiết từng lệnh ghi vào `logs\backtest-YYYYMMDD.csv`.
- **KTC95% R**: khoảng tin cậy 95% của R TB. Khoảng chứa 0 nghĩa là chưa chắc nhóm đó có lợi thế.
- Dấu `*` sau số lệnh: nhóm dưới 30 lệnh, kết quả chưa đáng tin.
- Chạy đủ mọi mã (không `--symbols`) thì thống kê theo loại kế hoạch được lưu cho trang mã (dòng tỷ lệ dưới kịch bản).

Giới hạn:
- Chỉ có mã đang niêm yết, mã đã hủy niêm yết không có trong dữ liệu.
- Giá đã điều chỉnh.
- Trượt giá theo bước giá + thanh khoản là ước lượng, chưa theo độ sâu sổ lệnh thật và khối lượng đặt.

Kết quả 28/11/2026 với trượt giá tự tính (TB 0,33%/chiều): R TB theo luật ẩn 2019–23 +0,51 (cố định 0,25%: +0,57), 2024–26 −0,06 (−0,05). Một số lệnh "LPS mới" khớp sát cắt lỗ (vd rủi ro 0,04%) nên R rất âm dù lỗ tiền chỉ ~3%, làm R TB nhóm này dao động mạnh.

**Backtest kịch bản mua đẹp** (`app/setup_bt.py`): backtest ở trên khớp lệnh giới hạn theo tín hiệu, còn luật bạn mua thật (bảng *Kiểm tra trước khi mua*) và sổ thử nghiệm dùng **kịch bản mua đẹp**. Bản này chạy đúng luật đó:
```bat
.venv\Scripts\python -m app.setup_bt                                  :: mọi mã từ 2019-06-01, ~5 phút, ghi bảng setup_bt
.venv\Scripts\python -m app.setup_bt --symbols TCH,DPG --from 2024-01-01   :: thử nhanh, không ghi bảng
```
- Mỗi phiên, mọi mã GT TB20 ≥ `MIN_LIQ_BIL` được phân tích lại chỉ với dữ liệu tới phiên đó. Mã có kế hoạch mua, giá đóng cửa trong vùng mua và đạt các điều kiện của `intraday.checklist` theo **nến cả ngày** (KL cả ngày < 1 lần TB20, Phá trần ≥ 1,5 lần) thì mua ở **giá đóng cửa**, rồi bán theo luật (`positions.simulate`, có T+2). Mỗi mã một lệnh mỗi lúc. Mọi màu đèn đều mua, kết quả có nhóm theo đèn như sổ thử nghiệm.
- **Biến thể** (`VARIANTS`): *Đủ luật* · bỏ từng điều kiện (giá nửa trên phiên, phiên quay đầu, điều kiện KL, 2 phiên lùi sau bán mạnh, lời/lỗ ≥ 2) · *Chỉ cần trong vùng mua* · *Thêm: MCDX có đỏ* · *Thêm: sẵn sàng ≥ 60* (± đã giảm ≥ 20%) · *Bỏ: giữ đáy LPS 2 phiên* · *Thêm: 2 phiên lùi TRƯỚC hôm mua* · *Thêm: không có chuỗi ≥ 3 đỉnh hạ* · *Thêm: Spring/Test chỉ khi đã vượt đỉnh hạ* · *Thêm: không mua Spring/Test* (± cổng sẵn sàng) · *Thêm: Spring/Test chỉ khi sẵn sàng ≥ 60* · *Bỏ: Spring/Test chỉ ở lần test thứ 2* · *Thêm: KL quay đầu nhích lên* · *Thêm: LPS lùi ≤ 50% nhịp SOS*. Cách đọc: bỏ một điều kiện mà R TB **kém hơn Đủ luật ở cả 2019–23 lẫn 2024–26** thì điều kiện đó có ích; tốt hơn ở cả hai thì đáng xem xét bỏ; ngược chiều giữa hai giai đoạn thì chưa rõ; giai đoạn dưới 30 lệnh là chưa đủ mẫu.
- Kết quả: bảng `setup_bt` (thẻ Sổ lệnh thử nghiệm trên trang **Kết quả**: cột *Lịch sử 19–23 · 24–26* và khối *Điều kiện nào giúp thắng?*), chi tiết từng lệnh `logs\setup-bt-YYYYMMDD.csv` (cột `variant`). Task thứ 6 chạy lại mỗi tuần.
- Giới hạn: mua giá đóng cửa, còn sổ thử nghiệm mua giá lúc 14h10–14h25 (ATC có thể khác); chỉ mã đang niêm yết; giá đã điều chỉnh; giả định khớp đủ khối lượng.

**Chấm điểm tín hiệu thật** (trang **Kết quả**, mục "Tín hiệu đã báo"): mỗi tín hiệu mua đã báo (lần đầu, không bị ẩn theo đèn) được chấm theo đúng luật backtest: có khớp vùng vào trong 10 phiên không (chờ khớp / không khớp / đang giữ / đã đóng), rồi bán theo luật được bao nhiêu R sau phí + trượt giá. So với R TB backtest để biết hệ thống còn hoạt động như kỳ vọng không. Tín hiệu tạo lại bằng `scan --from` được đánh dấu (`signals.replay = 1`) và mặc định không tính; các tín hiệu có trước khi thêm cột này đều coi là tạo lại.

**Backtest cấp danh mục** (`--portfolio`, xem trên trang **Kết quả**): mô phỏng một tài khoản 100 triệu theo đúng luật app (ẩn tín hiệu theo đèn, rủi ro 1%/lệnh × hệ số đèn, tối đa 6 lệnh, tổng rủi ro ≤ 6%, ưu tiên điểm sẵn sàng cao), định giá theo giá đóng cửa mỗi phiên. So với **mua-giữ VNINDEX** và **chỉ theo đèn** (giữ VNINDEX khi đèn không đỏ, tiền mặt khi đỏ). Chỉ số: tổng, lợi nhuận năm, sụt giảm lớn nhất, Sharpe, % thời gian có vị thế, theo 2019–23 / 2024–26 / toàn kỳ và từng năm.

**Chia vốn lõi–vệ tinh** (cùng lệnh `--portfolio`, thẻ "Chia vốn" trên trang **Kết quả**, ô chọn để vẽ một cách lên biểu đồ):
- *Lõi VNINDEX x% + app*: x% vốn mua-giữ VNINDEX, phần còn lại theo app; phiên đầu mỗi tháng tái cân bằng về tỷ trọng mục tiêu (x = 50 / 70 / 80).
- *Lõi theo đèn x% + app*: như trên nhưng phần lõi theo đèn (giữ VNINDEX khi đèn không đỏ).
- *App + tiền nhàn rỗi vào chỉ số*: tiền mặt app chưa dùng thì giữ VNINDEX khi đèn không đỏ.
- Phí mua/bán chỉ số 0,25% mỗi lần đổi, tái cân bằng, rút/nộp tiền. Xếp theo mức hơn/kém mua-giữ ở giai đoạn **tệ hơn** trong 2019–23 / 2024–26. VNINDEX là chỉ số giá (chưa gồm cổ tức ~1–2%/năm), quỹ ETF thật có thêm phí quản lý và sai số bám chỉ số.

Kết quả 28/11/2026 (trượt giá tự tính, lợi nhuận năm · sụt giảm lớn nhất toàn kỳ):

| Cách | 2019–23 | 2024–26 | Toàn kỳ | Sụt max |
|---|---|---|---|---|
| Mua-giữ VNINDEX | +3,8% | +14,2% | +7,7% | −40,3% |
| Wyckoff app | +5,7% | −3,6% | +2,0% | −29,7% |
| Chỉ theo đèn | +7,2% | +1,7% | +5,0% | −24,2% |
| Lõi VNINDEX 80% + app 20% | +4,6% | +10,5% | +6,9% | −35,2% |
| Lõi theo đèn 80% + app 20% | +7,0% | +0,7% | +4,5% | −25,1% |
| App + tiền nhàn rỗi vào chỉ số | +5,3% | −7,1% | +0,4% | −41,1% |

Chưa cách nào thắng mua-giữ ở **cả hai** giai đoạn. Gần nhất là lõi VNINDEX 80% (kém 3,7 điểm %/năm ở 2024–26, sụt giảm nhỏ hơn một chút, Sharpe ngang). Các cách dựa vào đèn thắng rõ ở 2019–23 (có năm 2022 sập −33%) nhưng thua xa ở 2024–26 (thị trường tăng mạnh). App chỉ có vị thế ~30% thời gian.
Lần chạy 22/11/2026 (trượt giá cố định 0,25%, luật kế hoạch cũ): app +4,1%/năm toàn kỳ, 2019–23 +10,0%, 2024–26 −4,6%.

**Kiểm chứng bộ lọc mới:**
```bat
.venv\Scripts\python -m app.backtest --backfill-foreign     :: một lần: ~8 năm khối ngoại cho mã từng có GT ≥ 10 tỷ (~40 giây)
.venv\Scripts\python -m app.backtest --compare              :: so từng bộ lọc: giữ lại / bỏ đi, tách 2019–23 và 2024–26
```
So các bộ lọc: luật ẩn hiện tại, chỉ đèn xanh, khối ngoại mua ròng 10 phiên > 0, ngành mạnh hơn VNINDEX (trung vị RS20 các mã cùng ngành ICB có GT ≥ 10 tỷ), các kết hợp, và cắt lỗ thời gian 15/20/30 phiên (`--time-stop`). Bộ lọc chỉ đáng dùng khi "giữ lại" tốt hơn "bỏ đi" ở **cả hai** giai đoạn. Chi tiết từng lệnh kèm đặc trưng: `logs\compare-YYYYMMDD.csv`.

Kết quả 22/11/2026 (1.341 lệnh, trượt giá 0,25%): luật ẩn hiện tại và "chỉ đèn xanh" cho kết quả gần như nhau, cả hai đều tách được lệnh tốt/xấu ở hai giai đoạn. Khối ngoại, ngành mạnh và các kết hợp không qua được 2024–26 (ngành mạnh còn cho kết quả ngược). Cắt lỗ thời gian 15/30 phiên không tốt hơn 20 một cách nhất quán. Vì vậy chưa đổi luật nào.

**Lọc cơ bản (BCTC quý):**
```bat
.venv\Scripts\python -m app.backtest --backfill-fundamentals    :: một lần: BCTC quý cho mã từng có GT ≥ 10 tỷ (~20 giây)
```
Nguồn VNDirect finfo `/financial_statements` (LNST công ty mẹ, VCSH, doanh thu, vay nợ). Chỉ số tại một ngày chỉ dùng báo cáo **đã công bố** trước ngày đó (`createdDate`), nên backtest không nhìn trước tương lai. `--compare` có thêm bộ lọc: LNST 4 quý tăng trưởng > 0, ROE > 10%, cả hai, và luật ẩn + cả hai. Kết quả 22/11/2026: **không bộ lọc nào giúp**, nhóm mã có nền tảng tốt còn cho R thấp hơn ở cả 2019–23 lẫn 2024–26, nên không đưa vào luật. Trang mã có khối **Cơ bản** để tham khảo, viết cho người mới: mỗi chỉ số (lãi 1 năm, lãi tăng so với năm trước, ROE, biên lợi nhuận, nợ vay/vốn chủ, P/E, vốn hóa) có một câu giải thích, nhãn **Tốt / Trung bình / Yếu** theo ngưỡng thông dụng (tăng trưởng ≥ 15%, ROE ≥ 15% / < 10%, biên ≥ 15% / < 5%, nợ vay < 0,5 / > 1,5 lần, P/E chia tăng trưởng < 1 / > 2), cột **trung vị ngành** ICB (các mã cùng ngành có BCTC, tốt hơn / kém hơn ngành) và một dòng tóm tắt bằng lời; nợ vay đúng bằng 0 (nguồn ghi 0) được gắn "Cần kiểm tra"; lần quét cuối ngày tải lại BCTC mỗi tuần cho mã đủ thanh khoản.

Khi chỉnh tham số, so sánh hai giai đoạn (vd `--to 2023-12-31` rồi `--from 2024-01-01`) để tránh khớp quá mức với dữ liệu cũ.

## Kiểm thử
```bat
cd backend && .venv\Scripts\python -m pytest -q
```
