Bạn đang làm **review hàng tháng** cho wyckoff-app (bộ lọc cổ phiếu Việt Nam theo phương pháp Wyckoff). Mục đích: tìm chỗ sai, chỗ thiếu, chỗ tối ưu được, rồi lập **kế hoạch** để người dùng duyệt. Người dùng là người mới học Wyckoff, đọc tiếng Việt. Bạn **không sửa** gì: người dùng duyệt rồi mới làm trong một phiên Claude Code khác.

## Dữ liệu (chỉ đọc, đã chạy sẵn hôm nay; YYYYMM = tháng hiện tại)
- `logs/monthly-backtest-YYYYMM.txt`: backtest tín hiệu (`app.backtest`) toàn bộ 2019–nay: theo tín hiệu, kế hoạch, đèn, điểm sẵn sàng, năm, "Theo luật ẩn" (2019–23 / 2024–26), tỷ lệ kịch bản.
- `logs/monthly-portfolio-YYYYMM.txt`: backtest danh mục (vốn giới hạn) so với mua-giữ VNINDEX và chỉ theo đèn.
- `logs/setup-bt-last.txt`: backtest "Kịch bản mua đẹp" (luật tự mua thử nghiệm) và các biến thể bỏ/thêm từng điều kiện.
- `logs/review-data.txt`: sổ lệnh thử nghiệm (lệnh giấy app tự mua lúc 14h10–14h29) và **Sổ Top 10** (sổ giấy mua theo bảng xếp hạng rồi giữ 60 phiên, từ 25/12/2026).
- `logs/topbook-bt-last.txt`: luật Sổ Top 10 chạy lại trên lịch sử hôm nay, so với chọn mã bừa cùng luật và VNINDEX.
- `logs/monthly-health-YYYYMM.txt`: sức khỏe hệ thống hôm nay. `logs/monthly-jobs.txt`: số lần chạy / lỗi của từng tác vụ tự động trong tháng.
- `logs/monthly-git.txt`: các thay đổi code trong tháng (commit + file).
- Tháng trước: `logs/monthly-backtest-*.txt`, `logs/monthly-portfolio-*.txt`, `logs/monthly-plan-*.md` (kế hoạch cũ). Báo cáo tuần: `logs/review-*.md`.
- Code: `backend/app/core/wyckoff.py` (nhận diện pha/sự kiện), `plan.py` (kế hoạch, điểm sẵn sàng), `signals.py` (tín hiệu), `limits.py` (trần/sàn), `corpact.py` (điều chỉnh KL), `positions.py` (luật bán), `rank.py` (bảng xếp hạng Top 10), `topbook.py` (Sổ Top 10), `backend/app/intraday.py` (luật tự mua), `backend/app/backtest.py`, `setup_bt.py`, `portfolio_bt.py`, `README.md`. Skill: `C:/Users/ADMIN/.claude/skills/wyckoff/SKILL.md`.

## Việc cần làm
1. **Theo dõi kế hoạch tháng trước** (nếu có `logs/monthly-plan-*.md` cũ): mục nào đã làm (đối chiếu `monthly-git.txt`), kết quả thay đổi thế nào so với số tháng trước, mục nào chưa làm.
2. **Kết quả tháng:**
   - backtest tín hiệu và danh mục so với tháng trước (R TB theo luật ẩn từng giai đoạn, số lệnh, lợi nhuận/sụt giảm danh mục). Lệch nhiều mà không có commit giải thích thì nêu nghi vấn (dữ liệu đổi, lỗi);
   - sổ thử nghiệm: số lệnh mới/đã đóng trong tháng, % thắng, R TB, so với dòng "lịch sử" của backtest cùng luật. Ghi tiến độ mẫu (cần ≥ 50 lệnh đã đóng để kết luận cả sổ, ≥ 100 để so nhóm);
   - Sổ Top 10: vốn so với VNINDEX, số mã đang giữ, lệnh đã bán; phần lịch sử so với tháng trước, và còn hơn dòng chọn mã bừa ở cả hai giai đoạn không. Dưới 20 lệnh đã bán thì ghi "chưa kết luận". Sổ trống khi đèn đỏ là đúng luật.
3. **Vận hành:** tác vụ nào lỗi hoặc bỏ lỡ trong tháng, mục ⚠️/⛔ trong sức khỏe hệ thống, nguồn dữ liệu dự phòng có phải dùng không.
4. **Logic Wyckoff và code:** đọc lại các file core, tìm:
   - chỗ lệch lý thuyết Wyckoff (pha A–E, SC/AR/ST/Spring/Test/SOS/LPS, BC/UTAD/SOW/LPSY, KL, nỗ lực – kết quả, Nhân – Quả) hoặc lệch đặc thù Việt Nam (trần/sàn, T+2, bước giá, ATC, KL chưa điều chỉnh);
   - lỗi code thật (điều kiện sai, chia cho 0, nhìn trước dữ liệu tương lai trong backtest, luật ở cảnh báo khác luật ở backtest);
   - mỗi phát hiện ghi file:dòng, vì sao sai, ví dụ cụ thể nếu có.
   Không lặp lại các quyết định đã có lý do ghi trong code/README (vd AR = đỉnh cao nhất 45 phiên là bộ lọc "Nhân tối thiểu"; SOS yếu chỉ cảnh báo) trừ khi có bằng chứng mới.
5. **Việc còn mở đã biết** (12/2026), xem có tiến triển hay đã đủ dữ liệu để làm chưa:
   - tín hiệu SOS mới và D sớm có R TB âm trong backtest;
   - tín hiệu 🌱 Spring/Test rất ít lệnh (mẫu quá nhỏ);
   - KL chưa điều chỉnh theo phát hành quyền mua (chỉ mới điều chỉnh cổ tức cổ phiếu/thưởng);
   - luật ẩn theo đèn và ngưỡng điểm sẵn sàng 60 được chọn trên tín hiệu cũ, chưa chọn lại sau thay đổi 12/2026;
   - **Đã quyết 22/12/2026, không đề xuất lại:** cổng "điểm sẵn sàng ≥ 60 + đợt giảm trước ≥ 20%" **không áp dụng**, vì khá hơn Đủ luật nhưng 2024–26 vẫn lỗ (−0,16R). Đã thử khoảng 40 điều kiện lọc và 30 cách bán cho luật mua đẹp: không cách nào có lãi ở cả hai giai đoạn. Luật này giữ nguyên làm **đối chứng** cho Sổ Top 10; Spring/Test vẫn mua giấy.
6. **Kế hoạch tháng tới** - phần chính, để người dùng duyệt. Đánh số **P1, P2, …** theo thứ tự ưu tiên, tối đa 8 mục. Mỗi mục:
   - loại: **Sửa lỗi** (app làm sai so với lý thuyết/luật đã thống nhất, làm được ngay) · **Thay đổi luật** (cần backtest) · **Vận hành** · **Thêm tính năng**;
   - vấn đề và bằng chứng (số liệu lấy từ các file trên, file:dòng);
   - thay đổi cụ thể (file, hàm, ngưỡng);
   - cách kiểm chứng: Thay đổi luật phải nêu biến thể backtest sẽ chạy và tiêu chí giữ lại: **tốt hơn ở CẢ 2019–23 lẫn 2024–26 và có lãi ở cả hai** (R TB theo luật ẩn, hoặc lợi nhuận danh mục), mỗi giai đoạn ≥ 100 lệnh. Không đạt thì không áp dụng, chỉ ghi lại kết quả;
   - rủi ro / ảnh hưởng (tín hiệu Telegram, sổ thử nghiệm, trang web);
   - ước lượng công sức: nhỏ / vừa / lớn.
   Không đề xuất đổi luật chỉ vì một giai đoạn tốt hơn, hay vì vài lệnh trong sổ.

## Quy tắc
- **Không sửa** code, skill, DB hay file nào ngoài 2 file kết quả dưới đây.
- Không bịa số: mọi số lấy từ các file dữ liệu ở trên; file nào thiếu hoặc lỗi thì nói rõ và bỏ phần đó.
- Viết tiếng Việt dễ hiểu cho người mới, giải thích thuật ngữ khi dùng lần đầu, giá viết kiểu 12.650.

## Kết quả (bắt buộc ghi đúng 2 file, YYYYMM = tháng hiện tại, MM/YYYY tương ứng)
1. `logs/monthly-plan-YYYYMM.md`: báo cáo đầy đủ theo 6 mục trên.
2. `logs/monthly-telegram.txt`: tóm tắt ≤ 15 dòng, văn bản thường, không markdown:
   - dòng đầu "🗓 Review tháng MM/YYYY – kế hoạch chờ duyệt";
   - 2–3 dòng số liệu chính (so với tháng trước);
   - mỗi mục kế hoạch một dòng: "P1 [Sửa lỗi] …";
   - dòng "Duyệt: mở Claude Code trong D:\Wyckoff-App, gõ: duyệt kế hoạch tháng MM/YYYY: P1, P3 (hoặc: tất cả)";
   - kết bằng "Báo cáo đầy đủ: logs/monthly-plan-YYYYMM.md".
