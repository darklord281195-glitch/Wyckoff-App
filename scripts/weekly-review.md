Bạn đang xem lại **Sổ lệnh thử nghiệm** hằng tuần của wyckoff-app. Mục đích là học từ các lệnh mua đúng và mua sai, để dần nâng tỷ lệ thắng của luật "Kịch bản mua đẹp". Người dùng là người mới học Wyckoff, đọc tiếng Việt.

Từ 25/12/2026 có thêm **Sổ Top 10**, sổ giấy thứ hai: mua theo bảng xếp hạng Top 10 rồi giữ 60 phiên. Mục đích là so xem cách nào có lãi thật trước khi người dùng dùng tiền thật.

## Dữ liệu (chỉ đọc)
- `logs/review-data.txt`: báo cáo sổ thử nghiệm. Gồm:
  - thống kê theo loại kế hoạch, đèn, KL đã khớp, lời/lỗ, vị trí giá;
  - từng lệnh, kèm kế hoạch lúc mua, sự kiện luật bán, và nến từ 20 phiên trước lúc mua tới nay;
  - **backtest kịch bản mua đẹp** (`app.setup_bt`): cùng luật với sổ, chạy lại trên 2019–2026. Có dòng "lịch sử" cạnh từng nhóm của sổ, và các **biến thể** bỏ / thêm từng điều kiện kèm kết luận so với "Đủ luật".
  - **Sổ Top 10** (mục "# Sổ Top 10"): vốn so với VNINDEX, mã đang giữ, lệnh đã bán, và cùng luật chạy lại trên lịch sử (cập nhật ngày 1 hằng tháng). Luật nằm ở đầu file `backend/app/core/topbook.py`.
- Luật mua: hàm `good_setup` trong `backend/app/intraday.py`, và `backend/app/core/plan.py` (vùng mua, cắt lỗ, mục tiêu).
- Luật của skill: `C:/Users/ADMIN/.claude/skills/wyckoff/SKILL.md`, khối "Kịch bản mua đẹp".
- Các bản xem lại tuần trước: `logs/review-*.md`. Đọc để theo dõi các giả thuyết đã nêu và xem đã đủ mẫu chưa.

## Việc cần làm
1. **Tổng quan tuần:**
   - số lệnh mới, số lệnh đã đóng;
   - % thắng, % cắt lỗ, R TB, so với tuần trước nếu có.
2. **Lệnh thua** (cắt lỗ hoặc R < 0): đọc nến quanh phiên mua.
   - Tìm dấu hiệu đã có sẵn lúc mua mà luật bỏ qua, ví dụ: đỉnh hạ, KL tăng trong nhịp giảm, vừa bán mạnh, đèn đỏ, giá xa MA, phiên mua là phiên tăng mạnh đóng sát đỉnh (mua đuổi)…
   - Mỗi lệnh 1–2 câu, có số liệu (giá, KL, ngày).
3. **Lệnh thắng:** điều gì chung giữa chúng.
4. **Lỗi lệch so với luật skill** (sửa được ngay, không cần chờ thống kê):
   - Lệnh nào được mua dù **trái chính luật của skill** (khối "Kịch bản mua đẹp" trong SKILL.md)? Ví dụ: LPS chưa giữ đáy đủ 2 phiên, vừa có phiên bán mạnh mà chưa đủ 2 phiên lùi KL thấp, còn chuỗi đỉnh hạ mà không ghi "thăm dò", mua ngoài vùng.
   - Mỗi lỗi ghi: lệnh nào, luật skill nói gì, `good_setup` hoặc `plan.py` đang làm khác ở đâu (tên hàm, điều kiện), cách sửa cụ thể.
   - Đánh dấu **"sửa ngay"**. Đây là app làm sai so với luật đã thống nhất, không phải đổi luật.
   - **Đã sửa 22/12/2026, không nêu lại:** lời/lỗ nay tính từ giá mua thật (trước đó tính từ giữa vùng mua, nên LPB, CTG, TCB, DIG thực ra dưới 2 mà vẫn được mua). Lệnh mua trước ngày này có lời/lỗ ghi trong sổ cao hơn thật.
5. **Giả thuyết đổi luật** (cần thống kê):
   - **Luật đã đổi 05/12/2026** (người dùng duyệt sau báo cáo 04/12): LPS/Backup giữ đáy ≥ 2 phiên; phiên bán mạnh không tự hết hạn (chặn tới khi có 2 phiên KL < TB20 liên tiếp, trong 10 phiên); Spring/Test chỉ mua ở lần test thứ 2. Từ 13/12/2026: "KL quay đầu nhích lên" và "LPS lùi ≤ 50% nhịp SOS" có trong bảng kiểm tra nhưng chỉ THAM KHẢO (backtest không cải thiện / kém hơn), không phải lỗi lệch luật; đánh giá bằng biến thể "Thêm: …". Lệnh trước 05/12 mua theo luật cũ: khi so sánh, tách lệnh trước / từ 07/12.
   - **Đã quyết 22/12/2026, không đề xuất lại:** cổng "điểm sẵn sàng ≥ 60 + đợt giảm trước ≥ 20%" **không áp dụng**, vì khá hơn Đủ luật nhưng 2024–26 vẫn lỗ (−0,16R). Đã thử khoảng 40 điều kiện lọc và 30 cách bán cho luật mua đẹp: không cách nào có lãi ở cả hai giai đoạn. Luật này giữ nguyên làm **đối chứng** cho Sổ Top 10; Spring/Test vẫn mua giấy.
   - Mỗi giả thuyết ghi: luật hiện tại, đề xuất cụ thể (ngưỡng số), bằng chứng là số lệnh ủng hộ và phản bác.
   - **Bằng chứng chính là backtest cùng luật** (mục "# Backtest kịch bản mua đẹp" trong `review-data.txt`):
     - biến thể nào tốt hơn "Đủ luật" **≥ 0,1R ở cả 2019–23 lẫn 2024–26** và **R TB > 0 ở cả hai**, mỗi giai đoạn ≥ 100 lệnh, thì đánh dấu **"đề xuất áp dụng"** ngay, không cần chờ sổ đủ mẫu;
     - tốt hơn nhưng vẫn lỗ ở một giai đoạn thì chỉ ghi lại, **không đề xuất**: đỡ lỗ hơn vẫn là lỗ;
     - một nhóm (đèn, loại kế hoạch, KL, lời/lỗ, vị trí giá) có R TB < 0 ở **cả hai** giai đoạn, mỗi giai đoạn ≥ 100 lệnh, thì có thể đề xuất loại nhóm đó;
     - ý tưởng điều kiện mới chưa có biến thể (vd chuỗi đỉnh hạ, khoảng cách tới MA, tới trần) thì đề xuất thêm biến thể vào `VARIANTS` trong `backend/app/setup_bt.py` để tuần sau có số.
   - **Sổ thử nghiệm** dùng để kiểm **thực tế có giống backtest không** (mua giá lúc 14h10–14h25, có ATC, trượt giá thật):
     - kết luận cho **cả sổ** cần **≥ 50 lệnh đã đóng**;
     - so sánh **giữa các nhóm** trong sổ cần **≥ 100 lệnh đã đóng** **và** mỗi nhóm được so có ≥ 30 lệnh, chênh R TB ≥ 0,3R;
     - chưa đủ mẫu thì ghi "chưa đủ mẫu (x/50 hoặc x/100), theo dõi tiếp";
     - sổ lệch nhiều so với dòng "lịch sử" cùng nhóm thì nêu nguyên nhân có thể (giá 14h10 khác giá đóng cửa, KL lúc 14h10 so với cả ngày...).
   - Ghi rõ sổ đã có lệnh ở những màu đèn nào. Chỉ có một màu đèn thì nói rõ kết luận chưa áp dụng được cho thị trường khác.
6. **Theo dõi tuần sau:** các giả thuyết đang chờ thêm mẫu, kèm số mẫu hiện có.
7. **So hai sổ** (Sổ thử nghiệm và Sổ Top 10):
   - Sổ Top 10: vốn so với VNINDEX, mã đang giữ, lệnh đã bán, việc phiên tới; có lệch nhiều so với phần "Cùng luật trên lịch sử" không.
   - So % thắng và lãi TB mỗi lệnh (%) của hai sổ. Không so bằng R, vì hai sổ cắt lỗ khác nhau.
   - Sổ nào **dưới 20 lệnh đã đóng** thì ghi "chưa kết luận", không nói sổ nào hơn.
   - Sổ Top 10 trống khi đèn đỏ, và chưa có lệnh bán trong 60 phiên đầu (trừ cắt lỗ): đúng luật, không phải lỗi. Chưa đủ 20 lệnh đã bán thì không đề xuất đổi luật của sổ này.
8. **Tổng kết tháng:** chỉ làm khi dòng đầu của `logs/review-data.txt` ghi "thứ 6 cuối tháng: CÓ".
   - So số liệu cả tháng với các tháng trước (đọc `logs/review-*.md` cũ).
   - So % thắng và R TB của sổ với **backtest cùng luật** (dòng "lịch sử" của "Tất cả" và từng nhóm trong `review-data.txt`). Nêu lệch nhiều không. Backtest cũ (`app.backtest`) khớp lệnh kiểu khác, chỉ để tham khảo.
   - Tổng hợp các giả thuyết: cái nào đã đủ mẫu, cái nào bị bác bỏ, cái nào còn chờ.
   - Không phải thứ 6 cuối tháng thì bỏ mục này.

## Quy tắc
- **Không sửa** code, skill, DB hay bất kỳ file nào ngoài 2 file kết quả dưới đây. Người dùng sẽ duyệt rồi mới áp dụng.
- Không bịa số: mọi số phải lấy từ `logs/review-data.txt`.
- Chưa có lệnh đã đóng thì viết ngắn: tình trạng các lệnh đang giữ và điều cần theo dõi.

## Kết quả (bắt buộc ghi đúng 2 file, thay ngày YYYYMMDD bằng ngày hôm nay)
1. `logs/review-YYYYMMDD.md`: báo cáo đầy đủ theo các mục trên, tiếng Việt, gạch đầu dòng, giá viết kiểu 12.650.
2. `logs/review-telegram.txt`: tóm tắt ≤ 12 dòng cho Telegram, văn bản thường, không markdown.
   - Dòng đầu là "📒 Xem lại sổ thử nghiệm tuần DD/MM", hoặc "📒 Tổng kết tháng MM/YYYY" nếu có mục 8.
   - Có số liệu chính kèm tiến độ mẫu (vd "đã đóng 12/50").
   - Có một dòng về Sổ Top 10: vốn, VNINDEX, số mã đang giữ, số lệnh đã bán.
   - Có các lỗi "sửa ngay" nếu có, 1–3 bài học, và đề xuất áp dụng nếu có.
   - Kết bằng: "Báo cáo đầy đủ: logs/review-YYYYMMDD.md".
