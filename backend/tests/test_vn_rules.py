"""Các sửa đổi theo rà soát Wyckoff 12/2026: biên độ trần/sàn, AR = nhịp hồi đầu tiên, UTAD nhiều phiên, Test,
loại Spring, điều chỉnh KL theo chia cổ phiếu, tiền bán về T+2."""
import pytest
from app.core import limits, corpact
from app.core.plan import selloff, supply_sign
from app.core.positions import simulate
from app.core import wyckoff as w


def bar(d, o, h, l, c, v=1.0):
    return dict(d=d, o=o, h=h, l=l, c=c, v=v)


def _days(n):
    out, y, m, dd = [], 2025, 1, 1
    for _ in range(n):
        out.append(f"{y}-{m:02d}-{dd:02d}")
        dd += 1
        if dd > 28:
            dd, m = 1, m + 1
            if m > 12:
                m, y = 1, y + 1
    return out


def series(closes, vols=None, hi=None, lo=None):
    D = _days(len(closes))
    return [bar(D[i], c, (hi or {}).get(i, c * 1.01), (lo or {}).get(i, c * 0.99), c, (vols or {}).get(i, 1.0))
            for i, c in enumerate(closes)]


# ---------------------------------------------------------------- trần / sàn
def test_limit_state_by_exchange():
    # HOSE ±7%: 10,00 -> 9,30 đóng cửa ở đáy phiên = sàn; HNX cần −10%
    assert limits.state(bar("d", 9.5, 9.6, 9.3, 9.3), 10.0, "HOSE") == "dn"
    assert limits.state(bar("d", 9.5, 9.6, 9.3, 9.3), 10.0, "HNX") is None
    assert limits.state(bar("d", 9.5, 9.6, 9.0, 9.0), 10.0, "HNX") == "dn"
    assert limits.state(bar("d", 10.2, 10.7, 10.2, 10.7), 10.0, "HOSE") == "up"
    assert limits.state(bar("d", 9.5, 9.6, 9.2, 9.3), 10.0, "HOSE") is None       # giảm 7% nhưng đã có giá thấp hơn: không phải sàn
    assert limits.state(bar("d", 9.5, 9.6, 9.3, 9.3), 10.0, None) is None         # không rõ sàn: không đoán
    assert limits.locked(bar("d", 9.3, 9.3, 9.3, 9.3), 10.0, "HOSE") == "dn"      # sàn trắng
    assert limits.locked(bar("d", 9.8, 9.9, 9.3, 9.3), 10.0, "HOSE") is None


def test_floor_bar_counts_as_selloff_and_supply():
    R = series([10.0] * 30)
    R.append(bar("x", 9.3, 9.3, 9.3, 9.3, 0.2))           # sàn trắng, KL rất thấp, nến không biên độ
    assert selloff(R) is None                              # cách cũ (không biết sàn) bỏ qua nến H = L
    assert selloff(R, floor="HOSE") == "x"
    assert supply_sign(R) is False and supply_sign(R, "HOSE") is True


def test_cannot_sell_on_locked_floor():
    bars = [bar("d0", 10, 10, 10, 10)] + [bar(f"d{i}", 10, 10.1, 9.9, 10) for i in (1, 2)]
    bars += [bar("d3", 9.4, 9.5, 9.3, 9.3)]                # đóng cửa dưới cắt lỗ 9,5 -> bán phiên sau
    bars += [bar("d4", 8.65, 8.65, 8.65, 8.65), bar("d5", 8.1, 8.3, 8.05, 8.2)]   # d4 sàn trắng
    s0 = simulate(10, 9.5, [12], bars)
    s1 = simulate(10, 9.5, [12], bars, floor="HOSE")
    assert s0["exits"][-1]["d"] == "d4" and s0["exits"][-1]["px"] == 8.65
    assert s1["exits"][-1]["d"] == "d5" and s1["exits"][-1]["px"] == 8.1       # bán được ở phiên sau, giá mở cửa


def test_no_buy_signal_on_floor_close():
    import json
    from pathlib import Path
    from app.core import signals as sig
    FX = Path(__file__).parent / "fixtures"
    r = w.analyse(json.load(open(FX / "DPG.json")), json.load(open(FX / "VNINDEX.json")))
    assert "LPS" in [s["kind"] for s in sig.build("DPG", r, None, False)]
    r["limit"] = "dn"
    assert not [s for s in sig.build("DPG", r, None, False) if s["kind"] in sig.BUY]


# ---------------------------------------------------------------- AR / SOS
def _acc(breakout_at):
    """Giảm 20 -> 10, SC 10, AR 12 (+20%), lùi về 10,6, đi ngang 10,6–11,6, phá vỡ 12,6 KL x3 ở `breakout_at` phiên sau SC."""
    down = [20 - 10 * i / 99 for i in range(100)]
    rally = [10.3, 10.7, 11.1, 11.5, 12.0, 11.7, 11.3, 11.0, 10.7, 10.6]
    base = [10.6 + (i % 5) * 0.25 for i in range(breakout_at - len(rally))]
    closes = down + rally + base + [12.6, 12.7, 12.8]
    return series(closes, vols={100 + breakout_at: 3.0})


def test_early_breakout_is_flagged_not_sos():
    """Phá vỡ khi vùng chưa tới 45 phiên: giữ AR cũ (gộp vào trần) có chủ đích - backtest cho thấy phần lớn là phá vỡ
    giả (Nhân còn ngắn) - nhưng gắn sự kiện "Phá vỡ sớm" để người xem biết."""
    R = _acc(30)
    sc, ar, _ = w.find_range(R)
    assert ar >= 100 + 30                                   # cú phá vỡ bị gộp vào AR
    r = w.analyse(R)
    assert r["sos"] is None
    early = [e for e in r["events"] if e["k"] == "Phá vỡ sớm"]
    assert early and early[0]["d"] == R[100 + 30]["d"]
    assert "Nhân còn ngắn" in r["schema"]["note"]
    assert not [e for e in w.analyse(_acc(50))["events"] if e["k"] == "Phá vỡ sớm"]   # phá vỡ sau 45 phiên: SOS thường


def test_weak_sos_is_flagged_not_dropped():
    R = _acc(50)
    i = 100 + 50
    R[i] = dict(R[i], h=14.0, l=12.1, c=12.6)               # râu trên dài: đóng cửa ở 1/4 dưới phiên
    sos = w.analyse(R)["sos"]
    assert sos["d"] == R[i]["d"] and "râu trên" in sos["weak"]
    assert w.analyse(_acc(50))["sos"]["weak"] == ""


def test_limit_up_close_is_sos_even_with_low_volume():
    R = _acc(50)
    i = 100 + 50
    prev = R[i - 1]["c"]
    R[i] = dict(R[i], o=prev, l=prev, h=round(prev * 1.07, 2), c=round(prev * 1.07, 2), v=0.4)   # trần, KL thấp
    R[i - 1] = dict(R[i - 1])
    assert w.analyse(R)["sos"] is None or w.analyse(R)["sos"]["d"] != R[i]["d"]          # không biết sàn: không nhận
    assert w.analyse(R, floor="HOSE")["sos"]["d"] == R[i]["d"]


# ---------------------------------------------------------------- phân phối: UTAD nhiều phiên
def test_utad_after_closing_above_top_for_two_sessions():
    up = [10 + 10 * i / 99 for i in range(100)]
    rng = [18.5 + (i % 6) * 0.2 for i in range(40)]
    ut = len(up) + len(rng)
    closes = up + rng + [20.5, 20.6, 19.6, 19.3] + [18.8] * 8          # đóng cửa trên đỉnh 2 phiên rồi rơi lại
    d = w.distribution(series(closes))
    assert d is not None, "trước đây 1 phiên đóng cửa > đỉnh +2% là hủy cả vùng"
    utad = [e for e in d["events"] if e["k"] in ("UTAD", "UT")]
    assert utad and utad[0]["conf"] == series(closes)[ut + 2]["d"]       # xác nhận ở phiên đóng cửa lại dưới đỉnh
    # giữ trên đỉnh 5 phiên: tăng tiếp, không còn phân phối
    assert w.distribution(series(up + rng + [20.5, 20.6, 20.7, 20.8, 20.9, 21.0] + [21] * 6)) is None


def test_ut_early_utad_late():
    up = [10 + 10 * i / 99 for i in range(100)]
    # sau BC: đi ngang 18,6–19,6, đáy AR 18,0 ở phiên +25, vượt đỉnh rồi rơi lại ở phiên +28 (ngay sau AR: UT của Pha B)
    side = [18.6 + (i % 6) * 0.2 for i in range(24)] + [18.0, 18.6, 19.2] + [20.4, 19.5] + [18.8 + (i % 5) * 0.2 for i in range(20)]
    d = w.distribution(series(up + side))
    ks = [e["k"] for e in d["events"]]
    assert "UT" in ks and "UTAD" not in ks


# ---------------------------------------------------------------- Spring / Test
def test_spring_type():
    assert w.spring_type(0.02, 0.6) == 3
    assert w.spring_type(0.05, 0.8) == 2
    assert w.spring_type(0.09, 0.8) == 1 and w.spring_type(0.02, 1.8) == 1


def test_test_event_after_spring():
    down = [20 - 10 * i / 99 for i in range(100)]
    rally = [10.3, 10.7, 11.1, 11.5, 12.0, 11.7, 11.3, 11.0, 10.7, 10.4]
    base = [10.6 + (i % 5) * 0.2 for i in range(25)]
    spring = [10.1, 9.8, 10.2]                                            # thủng đáy SC 9,9 rồi đóng cửa lại trên
    bounce = [10.5, 10.9, 11.0]
    test = [10.6]
    closes = down + rally + base + spring + bounce + test
    sp = len(down) + len(rally) + len(base) + 1
    vols = {sp: 0.8, sp + 2: 1.0, sp + 3: 1.4, sp + 4: 1.3, len(closes) - 1: 0.5}
    R = series(closes, vols=vols)
    r = w.analyse(R)
    ks = {e["k"]: e for e in r["events"]}
    assert "Spring" in ks and ks["Spring"]["stype"] in (2, 3)
    assert "Test" in ks and ks["Test"]["d"] == R[-1]["d"] and ks["Test"]["of_k"] == "Spring"
    assert r["spring_age"] == len(closes) - 1 - sp


# ---------------------------------------------------------------- KL theo chia cổ phiếu
def test_volume_adjusted_before_ex_date():
    rows = [dict(d=d, v=10.0) for d in ("2024-01-02", "2024-01-03", "2024-06-03", "2024-06-04")]
    corpact.adjust(rows, [("2024-01-03", 1.2), ("2024-06-04", 1.5)])
    assert [round(r["v"], 2) for r in rows] == [18.0, 15.0, 15.0, 10.0]


# ---------------------------------------------------------------- T+2 tiền bán
def test_portfolio_sale_cash_settles_t_plus_2():
    from app.portfolio_bt import simulate as psim
    dates = ["d1", "d2", "d3", "d4", "d5"]
    closes = {"AAA": {d: 10 for d in dates}, "BBB": {d: 10 for d in dates}}
    a = dict(sym="AAA", entry_d="d1", exit_d="d2", entry=10, stop=9, ret=0.0, ready=90, kind="LPS", light="green", open=False)
    b = dict(sym="BBB", entry_d="d3", exit_d="d5", entry=10, stop=9, ret=0.0, ready=90, kind="LPS", light="green", open=False)
    # 100% rủi ro/lệnh để lệnh A dùng hết tiền: lệnh B (ngày 3) chỉ mua được khi tiền bán A (ngày 2) đã về - là ngày 4
    _, _, taken = psim([a, b], dates, closes, risk_pct=100, max_pos=6, max_heat=1000)
    assert [t["sym"] for t in taken] == ["AAA"]
