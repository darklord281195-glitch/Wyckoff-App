"""Theo dõi mã CƠ BẢN TỐT (fundamentals.is_good) để không lỡ nhịp bùng nổ kiểu KLB 25/11/2026:
nền đi ngang hẹp, KL cạn nhiều phiên ("nén") rồi một phiên tăng mạnh với KL đột biến ("bùng nổ" = SOS).

- Tối (quét 15h30, scan.py): danh sách mã đang nén + mã bùng nổ hôm nay, gắn vào tin Telegram.
- Trong phiên (intraday.burst_alert, 14h10–14h29): mã bùng nổ ngay hôm nay, báo 1 lần/ngày.
Chỉ là gợi ý chú ý, không phải luật mua: ngày SOS mua đuổi rủi ro, điểm mua đẹp vẫn là nhịp lùi KL thấp sau đó.
"""
import json

from . import fundamentals as fund
from ..fmt import price as _p, num

BASE_N = 15            # số phiên của nền trước phiên bùng nổ
BASE_MAX = 0.10        # nền hẹp: (cao nhất / thấp nhất − 1) của BASE_N phiên
COIL_MAX = 0.08        # đang nén: nền hẹp hơn nữa
COIL_VOL = 0.7         # và KL TB 10 phiên gần nhất ≤ 0,7 × KL TB 50 phiên trước đó (cung cạn)
BURST_CHG = 4.0        # bùng nổ: tăng ≥ 4%
BURST_VX = 2.5         # KL ≥ 2,5 × TB20 (cả ngày); trong phiên lúc 14h10 dùng 2,0 (đã khớp ~85% KL ngày)
BURST_VX_LIVE = 2.0
BURST_POS = 0.7        # đóng cửa ở 30% trên của biên độ phiên
MIN_LIQ = 1.0          # tỷ đồng/ngày: thấp hơn ngưỡng quét (KLB trước khi nổ chỉ ~2 tỷ) nên thanh khoản mỏng, cẩn thận


def width(bars):
    return max(b["h"] for b in bars) / min(b["l"] for b in bars) - 1 if bars else 9.0


def vx(R):
    v20 = sum(b["v"] for b in R[-21:-1]) / 20 if len(R) > 21 else 0
    return R[-1]["v"] / v20 if v20 else 0.0


def burst(R, live=False) -> dict | None:
    """Phiên cuối của R có phải phiên bùng nổ sau nền hẹp không. Trả số liệu để báo, hoặc None."""
    if len(R) < BASE_N + 22 or not R[-2]["c"]:
        return None
    b = R[-1]
    chg = (b["c"] / R[-2]["c"] - 1) * 100
    rng = b["h"] - b["l"]
    pos = (b["c"] - b["l"]) / rng if rng > 0 else 1.0
    x, w = vx(R), width(R[-1 - BASE_N:-1])
    if chg >= BURST_CHG and x >= (BURST_VX_LIVE if live else BURST_VX) and pos >= BURST_POS and w <= BASE_MAX:
        return dict(c=b["c"], chg=round(chg, 1), vx=round(x, 1), base=round(w * 100, 1),
                    base_hi=max(x["h"] for x in R[-1 - BASE_N:-1]))
    return None


def coil(R) -> dict | None:
    """Đang nén: BASE_N phiên gần nhất đi ngang hẹp, KL 10 phiên gần nhất cạn so với 50 phiên trước."""
    if len(R) < 60:
        return None
    w = width(R[-BASE_N:])
    v10 = sum(b["v"] for b in R[-10:]) / 10
    v50 = sum(b["v"] for b in R[-60:-10]) / 50
    if w <= COIL_MAX and v50 and v10 / v50 <= COIL_VOL:
        return dict(c=R[-1]["c"], base=round(w * 100, 1), dry=round(v10 / v50, 2),
                    hi=max(b["h"] for b in R[-BASE_N:]), v20=sum(b["v"] for b in R[-20:]) / 20)
    return None


def good_syms(conn, d: str, min_liq: float = MIN_LIQ) -> dict:
    """{mã: GT TB20} các mã cơ bản tốt tại phiên quét d, thanh khoản ≥ min_liq tỷ."""
    out = {}
    for sym, data in conn.execute("SELECT sym, data FROM scan_results WHERE date=?", (d,)):
        r = json.loads(data)
        if r and (r.get("liq") or 0) >= min_liq and fund.is_good(fund.metrics_at(fund.load(conn, sym), d)):
            out[sym] = r["liq"]
    return out


def burst_line(sym, b, liq) -> str:
    return (f"🚀 {sym} +{num(b['chg'], 1)}% · KL x{num(b['vx'], 1)} TB20 · vượt nền {num(b['base'], 1)}% ({BASE_N} phiên, đỉnh nền "
            f"{_p(b['base_hi'])}) · GT {liq:.0f} tỷ/ngày")


def evening(conn, d: str, bars_of) -> list[str]:
    """Các dòng gắn vào tin Telegram tối. bars_of(sym) -> OHLCV tăng dần tới d."""
    syms = good_syms(conn, d)
    bursts, coils = [], []
    for s, liq in sorted(syms.items(), key=lambda x: -x[1]):
        R = [b for b in bars_of(s) if b["d"] <= d]
        if not R or R[-1]["d"] != d:
            continue
        if (b := burst(R)):
            bursts.append(burst_line(s, b, liq))
        elif (c := coil(R)):
            coils.append(f"⏳ {s} {_p(c['c'])} · nền {num(c['base'], 1)}% {BASE_N} phiên · KL cạn x{num(c['dry'], 2)} · "
                         f"chờ vượt {_p(c['hi'])} với KL ≥ {num(c['v20'] * BURST_VX, 2)} triệu cp · GT {liq:.0f} tỷ")
    if not bursts and not coils:
        return []
    return (["💎 Cơ bản tốt (gợi ý chú ý, không phải điểm mua):"] + bursts[:10] + coils[:10]
            + (["  Ngày bùng nổ đừng mua đuổi: chờ nhịp lùi KL thấp rồi phiên quay đầu."] if bursts else []))
