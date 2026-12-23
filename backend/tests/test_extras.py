"""Trượt giá + khoảng tin cậy trong backtest, thống kê theo kế hoạch ở API, khối ngoại lúc quét (fx10)."""
import json
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from app import api, backtest  # noqa: E402
from app.core.foreign import sync_foreign, net_sum  # noqa: E402
from app.db import connect  # noqa: E402

FX = Path(__file__).parent / "fixtures"
load = lambda s: json.load(open(FX / f"{s}.json"))


def test_slippage_lowers_every_trade():
    IDX = load("VNINDEX")
    base, slipped = [], []
    for s in ["TCH", "DPG", "CTS", "DIG", "CII"]:
        R = load(s)
        base += backtest.run_symbol(s, R, IDX, slip=0)
        slipped += backtest.run_symbol(s, R, IDX, slip=0.0025)
    assert base, "fixture phải sinh ít nhất một lệnh"
    assert len(base) == len(slipped)                      # trượt giá không đổi điểm vào/ra, chỉ đổi lời/lỗ
    for a, b in zip(base, slipped):
        assert (a["sym"], a["entry_d"], a["exit_d"]) == (b["sym"], b["entry_d"], b["exit_d"])
        assert b["ret"] < a["ret"] and b["R"] <= a["R"]
        assert b["R_fixed"] == b["R"] and b["slip"] == 0.25          # cố định 0,25%: R_fixed trùng R


def test_auto_slip_uses_floor_and_liquidity():
    IDX, R = load("VNINDEX"), load("TCH")
    auto = backtest.run_symbol("TCH", R, IDX, floor="HOSE")              # slip=None: tự tính
    fixed = backtest.run_symbol("TCH", R, IDX, slip=0.0025, floor="HOSE")
    assert auto and [(t["entry_d"], t["exit_d"]) for t in auto] == [(t["entry_d"], t["exit_d"]) for t in fixed]
    for t in auto:
        assert 0 < t["slip"] < 1 and t["R_fixed"] == next(f["R"] for f in fixed if f["entry_d"] == t["entry_d"])


def test_stats_confidence_interval():
    xs = [dict(R=r, ret=r, days=10, why="Cắt lỗ" if r < 0 else "Chạm T1", hit=int(r > 0), open=False)
          for r in [1.0, -1.0, 2.0, -1.0, 0.5]]
    s = backtest.stats(xs)
    assert s["n"] == 5 and s["avg_r"] == 0.3 and s["ci_lo"] < 0.3 < s["ci_hi"]
    assert s["stop"] == 40.0 and s["hit_t1"] == 60.0 and s["win"] == 60.0


def test_save_stats_and_api_plan_stats(tmp_path, monkeypatch):
    conn = connect(tmp_path / "t.db")
    for s in ["VNINDEX", "TCH"]:
        conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES (?,?,?,?,?,?,?)",
                         [(s, r["d"], r["o"], r["h"], r["l"], r["c"], r["v"]) for r in load(s)])
    trades = [dict(plan="Backup", R=1.0, ret=5, days=12, why="Chạm T1", hit=1, open=False),
              dict(plan="Backup", R=-1.0, ret=-5, days=6, why="Cắt lỗ", hit=0, open=False),
              dict(plan="Phá trần (SOS)", R=0.5, ret=2, days=9, why="Hết thời gian", hit=0, open=False)]
    backtest.save_stats(conn, trades, "2019–2026", 0.25)
    got = {r["plan"]: dict(r) for r in conn.execute("SELECT * FROM backtest_stats")}
    assert set(got) == {"Backup", "Phá trần", "Tất cả"} and got["Backup"]["n"] == 2 and got["Tất cả"]["n"] == 3

    monkeypatch.setattr(api, "conn", conn)
    s = TestClient(api.app).get("/api/symbols/TCH").json()
    kind = (s["analysis"].get("plan") or {}).get("kind") or ""
    want = got.get(kind.split(" (")[0])
    assert (s["plan_stats"] or None) == (want or None)       # đúng dòng của loại kế hoạch hiện tại, hoặc None


def test_sync_foreign_only_missing_and_net_sum(tmp_path):
    conn = connect(tmp_path / "t.db")
    days = ["2026-11-%02d" % d for d in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 17, 18, 19, 20)]
    calls = []
    def fake(sym, end=None, size=110):
        calls.append((sym, size))
        if sym == "BAD":
            raise OSError("lỗi mạng")
        return [dict(d=d, buy=2.0, sell=1.0, net=1.0, net_vol=1, room=1, total_room=2) for d in days[::-1]]
    assert sync_foreign(conn, ["AAA", "BAD"], "2026-11-20", fetcher=fake) == ["BAD"]
    from app.core.foreign import MAX_SESSIONS
    assert ("AAA", MAX_SESSIONS + 20) in calls                # chưa có gì -> tải dài
    calls.clear()
    assert sync_foreign(conn, ["AAA"], "2026-11-20", fetcher=fake) == [] and calls == []   # đã đủ -> không tải
    assert net_sum(conn, "AAA", "2026-11-20") == 10.0
    assert net_sum(conn, "AAA", "2026-11-21") is None         # thiếu phiên 21/11 -> không báo số cũ
    assert net_sum(conn, "AAA", "2026-11-06") is None         # chưa đủ 10 phiên


def test_sector_medians_and_rs():
    from collections import defaultdict
    acc = defaultdict(list)
    idx = {f"2026-01-{d:02d}": 100.0 for d in range(1, 32)}
    # mã tăng 10% trong 20 phiên, VNINDEX đứng yên -> RS20 = +10; GT đủ lớn để qua ngưỡng thanh khoản
    R = [dict(d=f"2026-01-{d:02d}", o=10, h=10, l=10, c=10 + (d > 21), v=10) for d in range(1, 32)]
    backtest.add_sector_rs(R, idx, "8600", acc)
    backtest.add_sector_rs(R, idx, None, acc)                 # mã không có ngành: bỏ qua
    assert all(k[0] == "8600" for k in acc) and round(acc[("8600", "2026-01-22")][0], 1) == 10.0
    med = backtest.sector_medians({("x", "d"): [1, 5, 3], ("y", "d"): [1, 2]})
    assert med == {("x", "d"): 3}                              # nhóm < 3 mã bị bỏ


def test_backfill_foreign_requests_long_history(tmp_path):
    from app.core.foreign import backfill_foreign, HISTORY_SESSIONS
    conn = connect(tmp_path / "t.db")
    asked = []
    def fake(sym, end=None, size=0):
        asked.append(size)
        return [dict(d="2026-11-20", buy=1.0, sell=0.0, net=1.0, net_vol=1, room=1, total_room=1)]
    assert backfill_foreign(conn, ["AAA", "BBB"], fetcher=fake) == []
    assert asked == [HISTORY_SESSIONS] * 2 and conn.execute("SELECT count(*) FROM foreign_trade").fetchone()[0] == 2


def test_sector_stats_and_api(tmp_path, monkeypatch):
    from app.core import sectors
    lst = {s: dict(icb="8600", icb_name="Bất động sản") for s in ("A1", "A2", "A3")} | {"B1": dict(icb="8300", icb_name="Ngân hàng")}
    res = {"A1": dict(liq=20, rs20=5, rs60=1, stage="D", fx10=2.0), "A2": dict(liq=20, rs20=-1, rs60=3, stage="BC", fx10=None),
           "A3": dict(liq=20, rs20=3, rs60=2, stage="near", fx10=-1.0), "B1": dict(liq=50, rs20=9, rs60=9, stage="D", fx10=5.0),
           "A4": dict(liq=1, rs20=99, rs60=99, stage="D")}                      # kém thanh khoản: bỏ
    rows = sectors.sector_stats(res, lst, 10)
    assert rows == [dict(icb="8600", name="Bất động sản", n=3, rs20=3, rs60=2, pct_d=67, fx10=1.0)]   # Ngân hàng < 3 mã
    conn = connect(tmp_path / "t.db")
    conn.execute("INSERT INTO scan_results(date,sym,stage,data) VALUES ('2026-11-20','A1','D','{}')")
    sectors.save(conn, "2026-11-20", rows); conn.commit()
    monkeypatch.setattr(api, "conn", conn)
    got = TestClient(api.app).get("/api/sectors").json()
    assert got["date"] == "2026-11-20" and got["rows"][0]["name"] == "Bất động sản"


def test_fundamentals_point_in_time():
    from app.core import fundamentals as F
    rows = []
    for i, (f, created) in enumerate([("2025-03-31", "2025-04-25"), ("2025-06-30", "2025-07-25"), ("2025-09-30", "2025-10-25"),
                                      ("2025-12-31", "2026-01-25"), ("2026-03-31", "2026-04-25"), ("2026-06-30", "2026-07-25"),
                                      ("2026-09-30", "2026-10-25"), ("2026-12-31", "2027-01-25")]):
        rows += [dict(fiscal=f, created=created, item="np", value=10.0 + i * 0 + (5 if i >= 4 else 0)),
                 dict(fiscal=f, created=created, item="equity", value=100.0),
                 dict(fiscal=f, created=created, item="debt_st", value=20.0)]
    m = F.metrics_at(rows, "2026-11-20")              # quý 4/2026 công bố 25/01/2027: chưa được dùng
    assert m["fiscal"] == "2026-09-30"
    assert m["np_ttm"] == 15 + 15 + 15 + 10           # 4 quý: Q4/25 (10) + Q1–Q3/26 (15)
    assert m["np_growth"] is None                     # thiếu quý 4/2024 để có 4 quý trước đó
    m2 = F.metrics_at(rows)                           # không giới hạn ngày: Q1–Q4/2026 = 60 so với 40
    assert m2["np_ttm"] == 60 and m2["np_growth"] == 50.0 and m2["roe"] == 60.0 and m2["debt_equity"] == 0.2
    assert F.metrics_at(rows, "2025-01-01") is None   # chưa có báo cáo nào được công bố


def test_quarters_back():
    from app.core.fundamentals import _quarters_back
    assert _quarters_back("2026-09-30", 4) == "2025-09-30" and _quarters_back("2026-03-31", 1) == "2025-12-31"


def test_proprietary_zero_days_coverage_and_cache(tmp_path):
    from app.core.proprietary import get_prop
    conn = connect(tmp_path / "t.db")
    for d in ("2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"):
        conn.execute("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('TCH',?,1,1,1,1,1)", (d,))
    conn.commit()
    calls = []
    def fake(sym, size=400):
        calls.append(sym)
        return [dict(d="2026-11-27", buy=0.0, sell=0.27), dict(d="2026-11-25", buy=0.17, sell=0.0)], "2026-11-27"
    rows, err = get_prop(conn, "TCH", None, 10, fetcher=fake)
    assert err is None and [r["d"] for r in rows] == ["2026-11-25", "2026-11-26", "2026-11-27"]   # 24/11: trước khi nguồn có dữ liệu
    assert rows[1]["net"] == 0 and rows[2]["net"] == -0.27                                       # 26/11 không giao dịch = 0
    get_prop(conn, "TCH", None, 10, fetcher=fake)
    assert len(calls) == 1                                                                       # không có gì mới: không tải lại
    conn.execute("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('TCH','2026-11-30',1,1,1,1,1)"); conn.commit()
    rows, _ = get_prop(conn, "TCH", None, 10, fetcher=fake)
    assert len(calls) == 2 and rows[-1]["d"] == "2026-11-27"                                     # nguồn chưa có 30/11: không coi là 0


def test_listing_api(tmp_path, monkeypatch):
    from app.universe import SCHEMA as LISTING_SCHEMA
    conn = connect(tmp_path / "t.db")
    conn.executescript(LISTING_SCHEMA)
    conn.executemany("INSERT INTO listing(sym,floor,name) VALUES (?,?,?)", [("HPG", "HOSE", "Hòa Phát"), ("ACB", "HOSE", "ACB")])
    conn.commit()
    monkeypatch.setattr(api, "conn", conn)
    got = TestClient(api.app).get("/api/listing").json()
    assert [x["sym"] for x in got] == ["VNINDEX", "ACB", "HPG"] and got[2]["name"] == "Hòa Phát"


def test_hourly_add_atc():
    from app.core.data import add_atc
    H = [dict(d="2026-11-25T13:00", o=23.8, h=23.85, l=23.5, c=23.65, v=0.68),
         dict(d="2026-11-25T14:00", o=23.65, h=23.8, l=22.8, c=23.45, v=1.19),
         dict(d="2026-11-26T09:00", o=10.0, h=10.0, l=10.0, c=10.0, v=1.0)]
    D = [dict(d="2026-11-25", o=23.8, h=24.4, l=22.8, c=23.0, v=2.0),
         dict(d="2026-11-26", o=8.0, h=8.0, l=8.0, c=7.0, v=5.0)]          # giá ngày đã điều chỉnh: lệch -> bỏ qua
    out = add_atc(H, D)
    assert out[1]["c"] == 23.0 and out[1]["l"] == 22.8 and out[1]["v"] == 1.32   # thêm 0,13 tr cp của ATC
    assert out[0] == H[0] and out[2] == H[2] and H[1]["c"] == 23.45               # nến khác và dữ liệu gốc không đổi


def test_peer_medians(tmp_path, monkeypatch):
    from app.core import fundamentals as F
    conn = connect(tmp_path / "t.db")
    def rows(np_q, rev=None):
        out = []
        for f in ("2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"):
            out += [dict(fiscal=f, created="2026-01-01", item="np", value=np_q), dict(fiscal=f, created="2026-01-01", item="equity", value=100.0)]
            if rev:
                out.append(dict(fiscal=f, created="2026-01-01", item="revenue", value=rev))
        return out
    data = {"A": rows(2.5, 10), "B": rows(5.0, 20), "C": rows(1.0, 50), "D": rows(9.0)[:2]}   # D: chỉ có quý cũ -> bỏ
    monkeypatch.setattr(F, "load", lambda c, s: data[s])
    m = F.peer_medians(conn, list(data), "2026-09-30")
    assert (m["n"], m["roe"], m["margin"], m["np_growth"], m["pe"]) == (3, 10.0, 25.0, 0.0, None)   # ROE 10/20/4, biên 25/25/2
    assert F.peer_medians(conn, ["A", "D"], "2026-09-30") is None                                     # dưới 3 mã: không so


def test_summarize_trades_vps():
    """Khớp lệnh VPS: KL theo 10 cp, mới nhất trước, ATC (side rỗng) không tính chủ động, lệnh lớn ≥ 500 triệu."""
    from app.core.data import summarize_trades
    raw = [dict(time="09:15:00", lastPrice=18.45, lastVol=5480, side="", change="0.25"),
           dict(time="10:00:01", lastPrice=18.5, lastVol=3000, side="B", change="0.3"),     # 30.000 cp × 18.500 = 555 triệu
           dict(time="10:00:05", lastPrice=18.4, lastVol=100, side="S", change="0.2")]
    s = summarize_trades(raw)
    assert s["total"] == 85800 and s["buy"] == 30000 and s["sell"] == 1000 and s["delta"] == 29000
    assert s["buy_pct"] == 97 and s["big_buy"] == 30000 and s["big_sell"] == 0
    assert s["at"] == "10:00:05" and s["items"][0]["t"] == "10:00:05" and s["items"][0]["v"] == 1000
    assert summarize_trades([])["buy_pct"] is None
    down = summarize_trades([dict(raw[0], cl="d", sID="1797905704032")])      # change của VPS không có dấu
    assert down["items"][0]["chg"] == -0.25 and down["date"] == "2026-12-22"


def _tape(close, buy, sell, vol=1.0, now=(22, 15, 5), floor="HOSE", lo=9.5, hi=10.5):
    """Phiên 22/12, tham chiếu 10, KL TB20 = 1 triệu cp; vol = tổng KL (triệu), buy/sell = tỷ trọng chủ động."""
    import datetime as dt
    from app.core.data import summarize_trades
    from app.core.tape import review
    t = lambda time, p, v, side: dict(time=time, lastPrice=p, lastVol=v * vol * 1e5, side=side, change=abs(p - 10),
                                      cl="d" if p < 10 else "i", sID="1797925509094")
    raw = [t("09:15:00", lo, 0, ""), t("10:00:00", hi, 0, ""), t("10:01:00", 10, buy, "B"), t("14:00:00", 10, sell, "S"), t("14:45:00", close, 0, "")]
    bars = [dict(d=f"2026-11-{i:02d}", v=1.0) for i in range(1, 21)] + [dict(d="2026-12-22", v=99.0)]     # nến hôm nay không tính vào TB20
    return review(summarize_trades(raw), bars, floor, dt.datetime(2026, 12, *now))


def test_tape_review():
    """Đánh giá cuối phiên: bên chủ động so với kết quả giá, KL lớn / nhỏ, giá sàn; chưa đóng cửa thì chưa đánh giá."""
    title = lambda *a, **k: _tape(*a, **k)["title"]
    assert title(10.2, .3, .7) == "Lực đỡ tốt" and title(10, .3, .7) == "Có lực đỡ" and title(9.8, .3, .7) == "Bên bán thắng"
    assert title(9.8, .3, .7, vol=1.5) == "Cung áp đảo" and title(9.8, .3, .7, vol=.5) == "Giảm vì vắng người mua"
    weak = _tape(10, .3, .7, vol=.5)                                             # giá giữ được dù bị bán, nhưng KL nhỏ
    assert (weak["title"], weak["tone"]) == ("Có lực đỡ", "info") and weak["text"].endswith("còn yếu.")
    assert title(10, .5, .5, vol=.5) == "Cả hai bên đều yếu" and title(10.2, .5, .5, vol=.5) == "Tăng nhưng thiếu KL"
    assert title(10.2, .7, .3) == "Bên mua thắng" and title(10, .7, .3) == "Có lực chặn" and title(10, .5, .5) == "Cung cầu cân bằng"
    assert title(9.3, .5, .5, vol=.3, lo=9.3) == "Đóng cửa giá sàn"             # KL thấp ở giá sàn không phải cung cạn
    r = _tape(10.2, .3, .7)
    assert "KL bằng 1,0 lần trung bình 20 phiên: bình thường." in r["points"] and "đóng cửa ở 70% biên độ" in r["points"][0]
    assert _tape(10.2, .3, .7, now=(22, 14, 50)) is None and _tape(10.2, .3, .7, now=(23, 8, 0))["date"] == "2026-12-22"


def _span_bars(moves):
    """25 phiên đứng giá 10, KL 1 triệu cp, rồi các phiên (% giá đổi, KL); phiên cuối là 21/12/2026."""
    import datetime as dt
    rows, c = [], 10.0
    for chg, v in [(0, 1.0)] * 25 + moves:
        c *= 1 + chg / 100
        rows.append(dict(o=c, h=c * 1.01, l=c * 0.99, c=c, v=v))
    return [dict(r, d=(dt.date(2026, 12, 21) - dt.timedelta(days=len(rows) - 1 - i)).isoformat()) for i, r in enumerate(rows)]


def _raw_trades(ref, close, buy, sell, ms="1797925509094"):
    """Khớp lệnh VPS của phiên 22/12: mua / bán chủ động (cp) rồi ATC ở giá `close`."""
    row = lambda t, p, v, side: dict(time=t, lastPrice=p, lastVol=v / 10, side=side, change=abs(p - ref), cl="d" if p < ref else "i", sID=ms)
    return [row("10:00:00", ref, buy, "B"), row("14:00:00", ref, sell, "S"), row("14:45:00", close, 1000, "")]


def test_tape_span():
    """Cung cầu gộp 10 phiên: KL dồn về phiên tăng hay phiên giảm + giá; chỉ dùng phiên đã đóng cửa."""
    import datetime as dt
    from app.core.data import summarize_trades
    from app.core.tape import PAST, READ_SPAN, lean, span
    at = lambda *a: dt.datetime(2026, 12, *a)
    none, now = summarize_trades([]), at(21, 20, 0)
    title = lambda moves: span(_span_bars(moves), none, {}, now)["title"]
    up, down = [(2, 2.0)] * 6 + [(-1, .5)] * 4, [(-2, 2.0)] * 6 + [(1, .5)] * 4
    r = span(_span_bars(up), none, {}, now)
    assert (r["title"], r["tone"], len(r["days"]), r["start"], r["date"]) == ("Bên mua thắng", "good", 10, "2026-12-12", "2026-12-21")
    assert r["points"][0].startswith("KL phiên tăng chiếm 86%: 6 phiên tăng (KL trung bình x") and "nhỉnh hơn trung bình" in r["past"]
    still = span(_span_bars([(1, 1.0)] * 3 + [(0, 1.0)] * 2 + [(-1, 2.0)] * 5), none, {}, now)
    assert still["points"][0].startswith("KL phiên tăng chiếm 23%: 3 phiên tăng (") and still["points"][0].endswith("), 2 phiên đứng giá.")
    assert title(down) == "Bên bán thắng" and "kém trung bình" in span(_span_bars(down), none, {}, now)["past"]
    assert title([(1, .5)] * 5 + [(-1, 2.0)] * 5) == "Có lực đỡ" and title([(1, 2.0)] * 5 + [(-1, .5)] * 5) == "Có lực chặn"
    assert title([(1, 1.0)] * 5 + [(-1, 1.0)] * 5) == "Cung cầu cân bằng" and title([(-1, 1.5)] * 5 + [(-1, .1)] * 2 + [(.1, 3.0)] * 3) == "Nghiêng về bên bán"
    assert span(_span_bars(up)[-9:], none, {}, now) is None and set(PAST) == set(READ_SPAN)
    assert "không khác trung bình thị trường rõ ràng" in span(_span_bars([(1, 1.0)] * 5 + [(-1, 1.0)] * 5), none, {}, now)["past"]
    assert lean(_span_bars(up), 34, 1)[:2] == ("sell", "down")                    # gộp 1 phiên: phiên cuối giảm 1%

    half = _span_bars(up) + [dict(d="2026-12-22", o=9, h=9, l=9, c=9, v=.1)]        # quét giữa phiên 22/12: nến còn dở
    assert span(half, none, {}, at(22, 14, 0))["date"] == "2026-12-21"
    c = half[-2]["c"]
    s = summarize_trades(_raw_trades(c, c * 1.05, 600_000, 400_000))
    assert span(half, s, {}, at(22, 14, 50))["date"] == "2026-12-21"              # chưa tới 15h
    r = span(half, s, {}, at(22, 15, 5))                                           # vừa đóng cửa, DB chưa quét lại: lấy nến từ khớp lệnh
    assert (r["date"], r["days"][-1]["chg"], r["days"][-1]["buy_pct"], r["start"]) == ("2026-12-22", 5.0, 60, "2026-12-13")
    lag = summarize_trades(_raw_trades(c * 1.1, c * 1.1, 600_000, 400_000))         # giá tham chiếu không nối tiếp DB (thiếu phiên / GDKHQ)
    assert span(half[:-1], lag, {}, at(22, 15, 5))["date"] == "2026-12-21"

    old = {f"2026-12-{d}": (70, 30) for d in range(12, 16)}                         # đã lưu 4 phiên, cộng phiên 22/12 là 4 phiên trong 10 phiên cuối
    assert "mới lưu 4/10 phiên" in span(half, s, old, at(22, 15, 5))["points"][-1]
    old["2026-12-16"] = (70, 30)
    assert span(half[:-1], none, old, at(22, 8, 0))["points"][-1] == "Mua chủ động 70%, tính trên 5/10 phiên đã lưu khớp lệnh."


def test_tape_bt_summarize():
    """Đo số phiên cần gộp: hơn / kém trung bình các mã cùng ngày, tách giai đoạn, tỷ lệ đổi kết luận hôm sau."""
    from app import tape_bt
    up, down, n = ("buy", "up"), ("sell", "down"), len(tape_bt.WINDOWS)
    rows = []
    for d in ("2020-01-15", "2020-02-15", "2020-03-16"):
        rows += [(d, 2.0, (up,) * n, (up,) * n)] * 10 + [(d, 0.0, (down,) * n, (up,) * n)] * 10
    res = tape_bt.summarize(rows + [("2026-01-15", 9.0, (up,) * n, None)])           # ngày dưới 20 mã: không có mặt bằng để so
    assert res["cell"][10, up, "2019–23"][:3] == (30, 1.0, 100.0) and res["cell"][10, down, "Tất cả"][:3] == (30, -1.0, 0.0)
    assert (10, up, "2024–26") not in res["cell"] and res["flip"][10] == 50.0


def test_tape_saved_each_session(tmp_path):
    """Khớp lệnh mỗi phiên được lưu sau khi đóng cửa (nguồn chỉ giữ phiên gần nhất); đã có thì không tải lại."""
    import datetime as dt
    from app.core import tape
    from app.core.data import summarize_trades
    conn, calls = connect(tmp_path / "t.db"), []
    at = lambda *a: dt.datetime(2026, 12, *a)
    s = summarize_trades(_raw_trades(10, 10.2, 600_000, 400_000))

    def fake(sym):
        calls.append(sym)
        if sym == "BAD":
            raise OSError("lỗi mạng")
        return summarize_trades([]) if sym == "NIL" else s                        # NIL: hôm nay không khớp lệnh nào
    sync = lambda syms, now: tape.sync(conn, syms, "2026-12-22", now, fetcher=fake, pause=0)
    assert sync(["AAA"], at(22, 14, 0)) == [] and not tape.load(conn, "AAA")       # đang trong phiên: khớp lệnh còn dở, không lưu
    assert sync(["AAA", "BAD", "NIL"], at(22, 15, 30)) == ["BAD"]
    assert tape.load(conn, "AAA") == {"2026-12-22": (600_000, 400_000)} and not tape.load(conn, "NIL")
    calls.clear()
    assert sync(["AAA"], at(22, 20, 0)) == [] and calls == []
    assert sync(["BAD", "BAD", "BAD", "CCC", "DDD"], at(22, 20, 0)) == ["BAD", "BAD", "BAD", "CCC", "DDD"] and calls == ["BAD"] * 3   # bị chặn: dừng
    tape.save(conn, "BBB", s, at(22, 14, 50))
    assert not tape.load(conn, "BBB")                                              # chưa đóng cửa: chưa lưu
    tape.save(conn, "BBB", s, at(22, 15, 1)); tape.save(conn, "BBB", s, at(23, 8, 0))
    assert conn.execute("SELECT count(*), max(total) FROM tape_daily WHERE sym='BBB'").fetchone()[:] == (1, 1_001_000)


def test_scan_saves_tape_of_liquid_and_watched(tmp_path, monkeypatch):
    """Cuối lần quét: lưu mã theo dõi trước rồi tới mã đủ thanh khoản (lớn trước); chỉ khi phiên đã đóng cửa."""
    import datetime as dt
    import logging
    from app import scan
    from app.core import tape
    from app.core.data import summarize_trades
    conn, calls = connect(tmp_path / "t.db"), []
    conn.executemany("INSERT INTO scan_results(date,sym,data) VALUES ('2026-12-22',?,?)",
                     [(s, json.dumps(dict(liq=v))) for s, v in (("BIG", 500), ("MID", 50), ("LOW", 2), ("WAT", 3))] + [("VNINDEX", "null")])
    conn.execute("INSERT INTO watchlist(sym) VALUES ('WAT')")
    monkeypatch.setattr(tape.time, "sleep", lambda s: None)
    monkeypatch.setattr(tape, "fetch_trades", lambda sym, http: calls.append(sym) or summarize_trades(_raw_trades(10, 10.2, 600_000, 400_000)))
    for clock, want in ((dt.time(10), []), (dt.time(15, 31), ["WAT", "BIG", "MID"]), (dt.time(20), ["WAT", "BIG", "MID"])):    # 20h: đã đủ, không tải lại
        monkeypatch.setattr(scan.health, "now_vn", lambda clock=clock: dt.datetime.combine(dt.date(2026, 12, 22), clock))
        scan.save_tape(conn, "2026-12-22", logging.getLogger("test"))
        assert calls == want and conn.execute("SELECT count(*) FROM tape_daily").fetchone()[0] == len(want)


def test_backup_again_after_tape(monkeypatch):
    """Lưu khớp lệnh chạy sau cùng và chậm: sao lưu trước phòng khi bị tắt ngang, xong khớp lệnh thì sao lưu lại cho đủ."""
    import logging
    import sys
    from app import scan
    calls = []
    monkeypatch.setattr(sys, "argv", ["scan"])
    monkeypatch.setattr(scan, "setup_log", lambda: logging.getLogger("test"))
    monkeypatch.setattr(scan, "connect", lambda: None)
    monkeypatch.setattr(scan.health, "record", lambda *a: None)
    monkeypatch.setattr(scan, "run", lambda **k: dict(date="2026-12-23", n=1, signals=[], errors=[]))
    monkeypatch.setattr(scan, "save_tape", lambda *a: calls.append("tape"))
    monkeypatch.setattr(scan.backup, "backup", lambda: calls.append("backup"))
    scan.main()
    assert calls == ["backup", "tape", "backup"]


def test_trades_api_returns_span_and_saves(tmp_path, monkeypatch):
    from app.core import tape
    from app.core.data import summarize_trades
    conn = connect(tmp_path / "t.db")
    monkeypatch.setattr(api, "conn", conn)
    bars = _span_bars([(2, 2.0)] * 6 + [(-1, .5)] * 4)
    conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('AAA',?,?,?,?,?,?)", [(b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]) for b in bars])
    monkeypatch.setattr(api, "get_ohlcv", lambda conn, sym, days, refresh=False: bars)     # không phụ thuộc ngày chạy test
    monkeypatch.setattr(api, "fetch_trades", lambda sym: summarize_trades(_raw_trades(bars[-1]["c"], bars[-1]["c"], 600_000, 400_000, ms="1766391309094")))
    d = TestClient(api.app).get("/api/symbols/aaa/trades").json()                   # khớp lệnh của phiên cũ 22/12/2025: chắc chắn đã đóng cửa
    assert d["n"] == 3 and d["review"]["date"] == "2025-12-22" and d["span"]["n"] == 10 and len(d["span"]["days"]) == 10
    assert tape.load(conn, "AAA") == {"2025-12-22": (600_000, 400_000)}


def test_fund_is_good():
    from app.core.fundamentals import is_good
    g = dict(np_ttm=100, np_growth=32.3, roe=22.9, debt_equity=None)
    assert is_good(g) and not is_good(None) and not is_good({})
    assert not is_good(dict(g, np_growth=10)) and not is_good(dict(g, roe=12))
    assert not is_good(dict(g, debt_equity=2.0)) and not is_good(dict(g, np_ttm=-5))
