"""Cổ tức / chia cổ phiếu: nguồn đổi giá quá khứ thì giá app đã lưu (Danh mục, lần bán, sổ thử nghiệm, kế hoạch đã báo) đổi theo."""
import datetime as dt
import json
import warnings
from pathlib import Path

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from app import api, intraday as it  # noqa: E402
from app.core import data, paper, signals as sig  # noqa: E402
from app.core.forward import score  # noqa: E402
from app.db import connect  # noqa: E402

FX = Path(__file__).parent / "fixtures"
K = 0.9602                                                # cổ tức tiền ~4%: hệ số lẻ để lộ lỗi làm tròn
EX = "2026-11-23"                                         # ngày GDKHQ
# 18/11 cao nhất đúng T1 (21,35): sau quy đổi vẫn phải tính là đã chạm
OLD = [dict(d=f"2026-11-{d}", o=o, h=h, l=l, c=c, v=1.0) for d, o, h, l, c in (
    ("12", 20.0, 20.3, 19.9, 20.15), ("13", 20.2, 20.6, 20.0, 20.45), ("16", 20.4, 20.8, 20.3, 20.7),
    ("17", 20.7, 21.1, 20.5, 20.95), ("18", 21.0, 21.35, 20.6, 20.75), ("19", 20.7, 20.8, 20.3, 20.55),
    ("20", 20.4, 20.5, 19.8, 19.85))]
NEW = data.Rows([dict(r, **{k: round(r[k] * K, 3) for k in "ohlc"}) for r in OLD] + [dict(d=EX, o=19.1, h=19.4, l=19.05, c=19.3, v=1.0)])


@pytest.fixture
def conn(tmp_path, monkeypatch):
    c = connect(tmp_path / "t.db")
    c.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('AAA',:d,:o,:h,:l,:c,:v)", OLD)
    c.executemany("INSERT INTO positions(id,sym,entry_d,entry_px,qty,stop,stop0,targets,status,exit_d,exit_px) VALUES (?,'AAA',?,?,?,?,?,?,?,?,?)", [
        (1, "2026-11-12", 20.45, 1000, 19.85, 19.85, "[21.35, 23.0]", "open", None, None),        # đã bán 400 cp trước ngày GDKHQ
        (2, EX, 19.2, 500, 18.6, 18.6, "[20.5]", "open", None, None),                             # mua đúng ngày GDKHQ
        (3, "2026-11-13", 20.4, 100, 19.9, 19.9, "[]", "closed", "2026-11-17", 21.0)])            # đã bán hết trước đó
    c.executemany("INSERT INTO sales(pos_id,d,px,qty) VALUES (?,?,?,?)", [(1, "2026-11-18", 21.35, 400), (3, "2026-11-17", 21.0, 100)])
    c.executemany("INSERT INTO paper_trades(id,d,at,sym,kind,entry_px,stop,targets,light,rr,vx,close_pos) "
                  "VALUES (?,?,'14:20','AAA','LPS',?,?,?,'red',3,0.5,0.8)", [(1, "2026-11-12", 20.1, 19.85, "[21.35, 23.0]"), (2, EX, 19.2, 18.6, "[20.5]")])
    c.commit()
    monkeypatch.setattr(data.corpact, "sync", lambda *a, **k: [])
    monkeypatch.setattr(data, "fetch_remote", lambda sym, days, *a, **k: NEW)
    monkeypatch.setattr(api, "conn", c)
    data.RESCALED.clear()
    return c


def table(conn, t):
    return [dict(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY id")]


@pytest.mark.parametrize("full", [False, True])            # quét hằng ngày và --backfill
def test_saved_prices_follow_readjustment_exactly_once(conn, full):
    web = TestClient(api.app)
    before = {t: table(conn, t) for t in ("positions", "sales", "paper_trades")}
    money = web.get("/api/sales").json()
    ev = lambda: [(e["d"], e["kind"]) for e in paper.score(conn)["items"][-1]["events"]]
    events = ev()
    assert events == [("2026-11-18", "Chốt lời"), ("2026-11-20", "Cắt lỗ")]      # chạm T1, dời cắt lỗ về giá vốn 20,1, rồi thủng
    for _ in range(2):                                     # lần đồng bộ thứ hai không được nhân nữa
        assert data.sync_many(conn, ["AAA"], 500, full=full) == []
        pos, sales, book = (table(conn, t) for t in ("positions", "sales", "paper_trades"))
        near = lambda x: pytest.approx(x * K, abs=6e-4)
        assert (pos[0]["entry_px"], pos[0]["stop"], pos[0]["stop0"]) == (near(20.45), near(19.85), near(19.85))
        assert json.loads(pos[0]["targets"]) == [near(21.35), near(23.0)] and pos[0]["adj"] == pytest.approx(K, abs=1e-4)
        assert pos[1] == before["positions"][1] and book[1] == before["paper_trades"][1]    # mua đúng ngày GDKHQ: đã là giá mới
        assert pos[2]["exit_px"] == near(21.0) and [s["px"] for s in sales] == [near(21.35), near(21.0)]
        assert (book[0]["entry_px"], book[0]["stop"]) == (near(20.1), near(19.85))
        assert ev() == events                              # kết quả lệnh cũ không đổi vì làm tròn
    assert data.RESCALED == {"AAA": pytest.approx(K, abs=1e-4)}
    # tiền đã lãi trước ngày GDKHQ và giá trong lịch sử bán giữ nguyên từng đồng
    seen = lambda xs: [(x["pnl_vnd"], x["pnl"], round(x["px"], 6), round(x["entry_px"], 6)) for x in xs]
    assert seen(web.get("/api/sales").json()) == seen(money) and money[0]["pnl_vnd"] > 0
    # bán phần còn lại sau ngày GDKHQ: giá vốn đã trừ cổ tức
    assert web.post("/api/positions/1/sell", json=dict(px=19.3, d=EX)).status_code == 200
    s = next(x for x in web.get("/api/sales").json() if x["d"] == EX)
    assert s["qty"] == 600 and s["px"] == 19.3 and s["entry_px"] == near(20.45) and s["pnl_vnd"] == pytest.approx((19.3 * 0.9975 - 20.45 * K * 1.0015) * 6e5, abs=600)
    web.delete(f"/api/sales/{s['id']}")
    p = next(x for x in web.get("/api/positions").json() if x["id"] == 1)
    assert p["pnl"] == round((19.3 / (20.45 * K) - 1) * 100, 1)                             # lãi/lỗ gồm cả cổ tức


def test_one_bad_record_changes_nothing(conn):
    """Một lệnh hỏng dữ liệu: báo lỗi mã đó, không lệnh nào bị quy đổi dở và giá cũ còn nguyên."""
    conn.execute("UPDATE paper_trades SET targets='hỏng' WHERE id=1"); conn.commit()
    before = [table(conn, t) for t in ("positions", "sales", "paper_trades")]
    assert data.sync_many(conn, ["AAA"], 500) == ["AAA"]
    assert [table(conn, t) for t in ("positions", "sales", "paper_trades")] == before
    assert conn.execute("SELECT max(c), count(*) FROM ohlcv").fetchone()[:] == (20.95, 7)


def test_failed_reload_changes_nothing(conn, monkeypatch):
    before = [table(conn, t) for t in ("positions", "sales", "paper_trades")]
    calls = []

    def once(sym, days, *a, **k):
        calls.append(days)
        if len(calls) > 1:
            raise RuntimeError("mạng")
        return NEW
    monkeypatch.setattr(data, "fetch_remote", once)
    assert data.sync_many(conn, ["AAA"], 500) == ["AAA"]
    assert [table(conn, t) for t in ("positions", "sales", "paper_trades")] == before
    assert conn.execute("SELECT max(c) FROM ohlcv").fetchone()[0] == 20.95


def test_levels_equal_to_a_bar_stay_equal():
    """Mọi mốc trùng đúng giá đóng cửa / cao nhất của một nến thì sau quy đổi vẫn bằng nến đó (không thành "thủng" hay "chưa chạm")."""
    conn = connect(":memory:")
    ticks = [round(15 + i * 0.05, 2) for i in range(300)]
    days = [(dt.date(2025, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(301)]
    conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('AAA',?,?,?,?,?,1)", [(d, 20.35, x, x, x) for d, x in zip(days, [20.35] + ticks)])
    conn.executemany("INSERT INTO paper_trades(d,sym,entry_px,stop,targets) VALUES (?,'AAA',20,?,?)", [(d, x, f"[{x}]") for d, x in zip(days, ticks)])
    rows = [dict(r, **{k: round(r[k] * K, 3) for k in "ohlc"}) for r in conn.execute("SELECT * FROM ohlcv ORDER BY d")]
    data._rescale(conn, "AAA", rows)
    got = conn.execute("SELECT stop, targets FROM paper_trades ORDER BY d").fetchall()
    assert [(g[0], json.loads(g[1])[0]) for g in got] == [(r["c"], r["c"]) for r in rows[1:]]


def test_break_alert_compares_same_price_scale():
    """TMB 22/12/2026: thưởng 100:183 và 24.141 đ/cp tiền mặt, giá 85,0 thành 21,5; trước đây báo nhầm "Gãy hỗ trợ"."""
    r = dict(tag="Pha B", stage="B", liq=20, d="2026-12-22", c=23.6, events=[])
    prev = dict(tag="D-LPS", stage="D", d="2026-12-21", c=85.0, plan=dict(stop=69.3))
    k = data.adj_factor([dict(d="2026-12-21", c=21.497), dict(d="2026-12-22", c=23.6)], prev)
    assert k == pytest.approx(0.2529, abs=1e-4)
    broken = lambda c, adj: [x["text"] for x in sig.build("TMB", dict(r, c=c), prev, False, adj) if x["kind"] == "Gãy hỗ trợ"]
    assert broken(23.6, k) == [] and broken(23.6, 1.0)      # không quy đổi thì báo nhầm
    assert "17.526" in broken(17.0, k)[0]                   # thủng thật vẫn báo, mốc theo giá mới
    assert data.adj_factor([dict(d="2026-12-21", c=85.2)], prev) == 1.0 == data.adj_factor([], prev) == data.adj_factor([], None)


def test_small_symbols_warn_only_when_followed():
    """Mã giao dịch dưới 10 tỷ/ngày chỉ được cảnh báo khi đang theo dõi hoặc đang giữ; mã lớn thì luôn cảnh báo khi vừa ở Pha D."""
    r = dict(tag="SOS hỏng", stage="failed", d="2026-12-22", c=10, events=[], supply=True)
    prev = dict(tag="D-LPS", stage="D", d="2026-12-21", c=12, plan=dict(stop=11))
    kinds = lambda liq, followed, **k: [x["kind"] for x in sig.build("AAA", dict(r, liq=liq, **k), prev, followed)]
    assert kinds(5, False) == [] == kinds(5, False, tag="E?", stage="E", c=13)
    assert kinds(5, True) == ["Chốt lời?", "Rời Pha D", "Gãy hỗ trợ"]
    assert kinds(20, False) == ["Rời Pha D", "Gãy hỗ trợ"] and kinds(20, False, tag="E?", stage="E", c=13) == ["Chốt lời?"]


def test_in_session_on_ex_date(conn, monkeypatch):
    """Trong phiên ngày GDKHQ DB còn giá cũ (15h30 mới tải lại): phân tích và cảnh báo vẫn phải cùng một thang giá."""
    R = it._with_today(conn, "AAA", NEW)
    assert [r["d"] for r in R] == [r["d"] for r in NEW] and [r["c"] for r in R] == pytest.approx([r["c"] for r in NEW], abs=1e-3)
    assert it._with_today(conn, "AAA", OLD)[:-1] == OLD[:-1]                                 # ngày thường: giữ nguyên

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 23, 10, 0, tzinfo=tz)
    monkeypatch.setattr(it, "dt", type("dt", (), dict(datetime=Clock)))
    conn.execute("DELETE FROM positions WHERE id<>1"); conn.execute("UPDATE positions SET targets='[23.0]'")
    conn.execute("INSERT INTO watchlist(sym) VALUES ('BBB')")
    conn.execute("INSERT INTO scan_results(date,sym,stage,data) VALUES ('2026-11-20','BBB','D',?)",
                 (json.dumps(dict(d="2026-11-20", c=19.85, plan=dict(kind="LPS", entry_lo=19.1, entry_hi=19.6, stop=18.5, targets=[]))),))
    bar = lambda lo: NEW[:-1] + [dict(NEW[-1], l=lo)]
    monkeypatch.setattr(it, "fetch_remote", lambda s, days: bar(19.1))
    assert it.run_once(conn, dry_run=True, log=lambda *a: None) == []                         # thấp nhất 19,1: trên cắt lỗ 19,06 và vùng mua 18,34–18,82
    monkeypatch.setattr(it, "fetch_remote", lambda s, days: bar(18.8))
    lines = it.run_once(conn, dry_run=True, log=lambda *a: None)
    assert [x[:5] for x in lines] == ["⛔ AAA", "🎯 BBB"] and "19.060" in lines[0] and "18.340–18.820" in lines[1]


def test_reported_signal_scored_on_new_scale(tmp_path):
    """Tín hiệu đã báo trước ngày GDKHQ: kế hoạch lúc báo quy về giá hiện tại, kết quả như khi không có cổ tức."""
    R = json.load(open(FX / "TCH.json"))
    a = R[100]
    got = []
    for name, k in (("goc", 1.0), ("co_tuc", 1.25)):       # lúc báo giá cao hơn 25% so với giá đã điều chỉnh bây giờ
        conn = connect(tmp_path / f"{name}.db")
        conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('TCH',:d,:o,:h,:l,:c,:v)", R)
        p = a["c"] * k
        conn.execute("INSERT INTO scan_results(date,sym,stage,data) VALUES (?,'TCH','D',?)", (a["d"], json.dumps(dict(
            d=a["d"], c=p, plan=dict(kind="LPS", entry_lo=p * 0.98, entry_hi=p * 1.02, stop=p * 0.9, targets=[dict(price=p * 1.1)])))))
        conn.execute("INSERT INTO signals(date,sym,kind,is_new,text,replay) VALUES (?,'TCH','LPS',1,'x',0)", (a["d"],))
        got.append(score(conn)["items"][0])
    assert got[0]["R"] is not None and got[1]["R"] == pytest.approx(got[0]["R"], abs=0.02)
    assert (got[1]["exit_d"], got[1]["why"]) == (got[0]["exit_d"], got[0]["why"]) and got[1]["stop"] == pytest.approx(got[0]["stop"], abs=1e-3)


def test_trade_recorded_during_session_keeps_today(tmp_path, monkeypatch):
    """Ghi lệnh trong phiên (nến hôm nay chưa vào DB): ngày là hôm nay, không lùi về phiên trước."""
    at = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=api.VN_TZ)
    day = dt.date(2026, 12, 22)
    assert api._live_day(None, at("2026-12-22 14:20")) == api._live_day(day, at("2026-12-22 14:20")) == "2026-12-22"
    assert api._live_day(dt.date(2026, 12, 21), at("2026-12-22 14:20")) is None                # nhập lệnh cũ
    assert api._live_day(None, at("2026-12-22 08:30")) is None and api._live_day(None, at("2026-12-26 10:00")) is None   # trước phiên, thứ 7

    conn = connect(tmp_path / "t.db")
    R = json.load(open(FX / "TCH.json"))
    conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('TCH',:d,:o,:h,:l,:c,:v)", R)
    conn.commit()
    monkeypatch.setattr(api, "conn", conn)
    monkeypatch.setattr(api, "_live_day", lambda typed: "2099-01-05")
    c = TestClient(api.app)
    px = R[-1]["c"]
    p = c.post("/api/positions", json=dict(sym="TCH", entry_px=px, qty=300, stop=px * 0.95, targets=[px * 1.2])).json()[0]
    assert (p["entry_d"], p["c"], p["pnl"], p["days"], p["cur_stop"]) == ("2099-01-05", px, 0, 0, px * 0.95)
    assert c.get("/api/portfolio/risk").json()["items"][0]["held"] == 300
    assert c.post(f"/api/positions/{p['id']}/sell", json=dict(qty=100, px=px)).status_code == 200    # cùng ngày: không báo "bán trước ngày mua"
