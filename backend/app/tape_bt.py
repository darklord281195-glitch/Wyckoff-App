"""Cần gộp bao nhiêu phiên để đọc cung cầu (core/tape.py span)? Chấm mọi mã đủ thanh khoản ở mọi phiên từ 2019-06 bằng đúng
hàm tape.lean với từng số phiên, rồi so lợi nhuận HOLD phiên sau (mua giá mở cửa phiên kế tiếp) với trung bình các mã đủ
thanh khoản cùng ngày, tách 2019–23 / 2024–26. Chỉ in ra, không ghi DB. Bảng thứ hai là nguồn của tape.PAST.

Cách dùng (trong thư mục backend):  .venv\\Scripts\\python -m app.tape_bt      # dưới 1 phút

Giới hạn: chỉ có mã đang niêm yết; chưa trừ phí; mua chủ động không có lịch sử nên chỉ đo được bằng nến ngày.
"""
import statistics as st
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from .config import MIN_LIQ_BIL
from .db import connect
from .core import tape
from .core.data import get_ohlcv
from .backtest import HISTORY, _liq
from .rank_bt import PERIODS, fwd
from .universe import universe

WINDOWS = (1, 3, 5, 8, 10, 15, 20, 30, 40)
HOLD = 10
START = "2019-06-01"
SHOW = (("buy", "up"), ("sell", "down"))          # hai kết luận rõ nhất, để so các số phiên với nhau


def collect(syms) -> list[tuple]:
    """[(ngày, lợi nhuận HOLD phiên sau hoặc None, kết luận theo WINDOWS, kết luận hôm trước)] của các mã."""
    conn, out = connect(init=False), []
    for s in syms:
        R, prev = get_ohlcv(conn, s, HISTORY, refresh=False), None
        for i, b in enumerate(R):
            if b["d"] < START or _liq(R, i) < MIN_LIQ_BIL:
                prev = None; continue
            now = tuple((tape.lean(R, i, n) or (None, None))[:2] for n in WINDOWS)
            out.append((b["d"], fwd(R, i, HOLD), now, prev))
            prev = now
    return out


def summarize(rows: list[tuple]) -> dict:
    """{(số phiên, kết luận, giai đoạn): (n, hơn TB %, % hơn mã trung vị, t theo tháng)} + {số phiên: % kết luận đổi hôm sau}."""
    day = defaultdict(list)
    for d, r, *_ in rows:
        if r is not None:
            day[d].append(r)
    base = {d: (st.fmean(x), st.median(x)) for d, x in day.items() if len(x) >= 20}
    cell, flip = defaultdict(lambda: [0, 0, defaultdict(list)]), {}
    for k, n in enumerate(WINDOWS):
        two = [(now[k], prev[k]) for _, _, now, prev in rows if prev and now[k][0] and prev[k][0]]
        flip[n] = 100 * sum(a != b for a, b in two) / len(two) if two else None
        for d, r, now, _ in rows:
            if r is None or d not in base or not now[k][0]:
                continue
            for p, inside in PERIODS:
                if inside(d):
                    c = cell[n, now[k], p]
                    c[0] += 1; c[1] += r > base[d][1]; c[2][d[:7]].append(r - base[d][0])
    out = {}
    for key, (n, win, months) in cell.items():
        m = [st.fmean(x) for x in months.values()]
        t = st.fmean(m) / (st.stdev(m) / len(m) ** 0.5) if len(m) > 2 and st.stdev(m) else 0.0
        out[key] = (n, sum(map(sum, months.values())) / n, 100 * win / n, t)
    return dict(cell=out, flip=flip)


def report(res: dict):
    cell, ps = res["cell"], [p for p, _ in PERIODS]
    f = lambda n, k: " / ".join(f"{cell[n, k, p][1]:+.2f} (t{cell[n, k, p][3]:+.1f})" if (n, k, p) in cell else "–" for p in ps)
    print(f"\nHơn trung bình các mã đủ thanh khoản sau {HOLD} phiên (%), {' / '.join(ps)}")
    print(f"{'Gộp':>4} {'hôm sau đổi kết luận':>21}   {'bên mua thắng':<46}{'bên bán thắng'}")
    for n in WINDOWS:
        print(f"{n:>4} {res['flip'][n]:>20.0f}%   {f(n, SHOW[0]):<46}{f(n, SHOW[1])}")
    print(f"\nSau từng kết luận khi gộp {tape.SPAN} phiên: số mẫu, hơn TB %, % hơn mã trung vị, t")
    for k, (_, title, _) in tape.READ_SPAN.items():
        print(f"  {title:<20}" + " | ".join("{:>7} {:+.2f} {:4.1f}% t{:+.1f}".format(*cell[tape.SPAN, k, p]) if (tape.SPAN, k, p) in cell else "–" for p in ps) + f"   {k}")


def main():
    conn = connect(init=False)
    syms = universe(conn)
    with ProcessPoolExecutor(8) as ex:
        rows = [r for part in ex.map(collect, [syms[k::32] for k in range(32)]) for r in part]
    report(summarize(rows))


if __name__ == "__main__":
    main()
