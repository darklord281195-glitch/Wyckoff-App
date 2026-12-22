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


def test_fund_is_good():
    from app.core.fundamentals import is_good
    g = dict(np_ttm=100, np_growth=32.3, roe=22.9, debt_equity=None)
    assert is_good(g) and not is_good(None) and not is_good({})
    assert not is_good(dict(g, np_growth=10)) and not is_good(dict(g, roe=12))
    assert not is_good(dict(g, debt_equity=2.0)) and not is_good(dict(g, np_ttm=-5))
