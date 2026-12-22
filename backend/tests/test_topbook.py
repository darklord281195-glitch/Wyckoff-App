"""Sổ Top 10 (core/topbook.py): luật mua/bán trên nến giả, sổ thật từ thứ hạng đã lưu, tin Telegram, báo cáo, API, lịch sử."""
import datetime as dt
import json
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from app import api, rank_bt  # noqa: E402
from app.core import paper, topbook as tb  # noqa: E402
from app.db import connect  # noqa: E402

FX = Path(__file__).parent / "fixtures"
SYMS = ["TCH", "DPG", "CTS", "CII", "DIG"]


def _days(n):
    """n phiên thứ 2–6 liên tiếp; phiên 0 là thứ 5, nên phiên 1, 6, 11, … là thứ 6."""
    d, out = dt.date(2026, 1, 1), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def _run(n, picks, light=lambda i: "green", fix=None, floor=None):
    """Nến phẳng giá 10 cho mọi mã; fix: {(mã, phiên): giá hoặc nến}. picks / light nhận số thứ tự phiên."""
    days = _days(n)
    no = {d: i for i, d in enumerate(days)}
    data = {}

    def bars(s):
        if s not in data:
            R = [dict(d=d, o=10.0, h=10.1, l=9.9, c=10.0, v=10.0) for d in days]
            for (sym, i), x in (fix or {}).items():
                if sym == s and i < n:
                    R[i].update(x if isinstance(x, dict) else dict(o=x, h=x * 1.01, l=x * 0.99, c=x))
            data[s] = R, no
        return data[s]
    return days, tb.replay(days, lambda d: picks(no[d]), lambda d: light(no[d]), bars, dict.fromkeys("AB", floor))


def test_buys_top_ranks_at_next_open():
    picks = lambda i: [f"M{k:02d}" for k in range(25)]
    days, r = _run(2, picks)                                    # phiên cuối là thứ 6: mới chốt việc, chưa mua
    assert r["todo"]["buy"] == [f"M{k:02d}" for k in range(10)] and not r["held"] and r["equity"] == [1.0, 1.0]
    days, r = _run(4, picks, fix={("M00", 2): dict(o=9.0)})
    assert len(r["held"]) == 10 and all(x["buy_d"] == days[2] for x in r["held"])
    assert r["held"][0]["buy_px"] == 9.0 and r["held"][0]["stop"] == 7.2 and r["held"][0]["ret"] > 9      # khớp giá mở cửa
    assert 0.99 < r["equity"][-1] < 1.02 and r["held"][1]["ret"] < 0                                    # phẳng giá: lỗ đúng phần phí


def test_red_light_blocks_buys_but_keeps_holdings():
    assert not _run(12, lambda i: ["A"], light=lambda i: "red")[1]["held"]
    _, r = _run(12, lambda i: ["A"] if i < 3 else ["B"], light=lambda i: "green" if i < 3 else "red")
    assert [x["sym"] for x in r["held"]] == ["A"] and not r["trades"] and r["todo"] == dict(sell={}, buy=[])


def test_after_60_sessions_sell_or_extend():
    out = lambda i: ["A"] if i < 60 else ["B"]                    # mua phiên 2, đủ 60 phiên ở 62, thứ 6 kế tiếp là 66
    days, r = _run(68, out)
    t = r["trades"][0]
    assert (t["sym"], t["sell_d"], t["days"], t["why"]) == ("A", days[67], 65, "đủ 60 phiên") and t["ret"] < 0
    days, r = _run(68, lambda i: ["A"])
    assert not r["trades"] and r["held"][0]["left"] == 59          # còn trong top: giữ thêm 60 phiên từ phiên 66
    assert not _run(68, lambda i: ["A"] if i < 60 else [])[1]["trades"]   # tuần không có thứ hạng (lỡ quét): không bán nhầm


def test_stop_waits_for_settlement_and_locked_sessions():
    fall = {("A", i): 7.9 for i in range(3, 12)}
    days, r = _run(8, lambda i: ["A"] if i < 3 else ["B"], fix=fall)
    t = r["trades"][0]                                          # mua phiên 2, thủng −20% ngay phiên 3, hàng về phiên 4
    assert (t["sell_d"], t["sell_px"], t["why"]) == (days[5], 7.9, "cắt lỗ") and t["ret"] < -21
    white = dict(o=7.35, h=7.35, l=7.35, c=7.35)                 # sàn trắng: không ai mua, dời sang phiên sau
    days, r = _run(8, lambda i: ["A"] if i < 3 else ["B"], fix={**fall, ("A", 5): white, ("A", 6): 7.3}, floor="HOSE")
    assert (r["trades"][0]["sell_d"], r["trades"][0]["sell_px"]) == (days[6], 7.3)
    _, r = _run(4, lambda i: ["A"], fix={("A", 2): dict(o=10.7, h=10.7, l=10.7, c=10.7)}, floor="HOSE")      # trần trắng: không mua được
    assert not r["held"]


def _db(tmp_path):
    conn = connect(tmp_path / "t.db")
    for s in ["VNINDEX", *SYMS]:
        conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES (?,?,?,?,?,?,?)",
                         [(s, r["d"], r["o"], r["h"], r["l"], r["c"], r["v"]) for r in json.load(open(FX / f"{s}.json"))])
    conn.commit()
    return conn


def test_live_book_message_report_api(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    ds = [r[0] for r in conn.execute("SELECT d FROM ohlcv WHERE sym='VNINDEX' ORDER BY d")]
    fri = [d for d in ds if dt.date.fromisoformat(d).weekday() == 4][-1]
    monkeypatch.setattr(tb, "START", fri)
    monkeypatch.setattr(tb.rank, "light_at", lambda c, d: "red")
    conn.executemany("INSERT INTO rank_daily(date,sym,total,w,t,f,eligible,setup,pool) VALUES (?,?,?,0,0,0,1,NULL,?)",
                     [(fri, "TCH", 90, 1), (fri, "DPG", 80, 1), (fri, "CTS", 99, 0)])               # CTS thuộc nhóm bị loại
    conn.execute("DELETE FROM ohlcv WHERE d>?", (fri,))                                          # thứ 6 là phiên mới nhất
    assert "đèn đỏ, chưa mua mới" in tb.message(conn, fri)
    monkeypatch.setattr(tb.rank, "light_at", lambda c, d: "yellow")
    s = tb.score(conn)
    assert s["todo"]["buy"] == ["TCH", "DPG"] and s["ret"] == 0 and s["vni"] == 0 and s["stats"]["n"] == 0
    assert "mua TCH, DPG (mỗi mã 1/10 vốn)" in tb.message(conn, fri) and tb.message(conn, ds[0]) is None
    assert "# Sổ Top 10" in paper.review_data(conn) and "chưa kết luận" in tb.report(conn) and "mua TCH, DPG" in tb.report(conn)
    monkeypatch.setattr(api, "conn", conn)
    j = TestClient(api.app).get("/api/topbook").json()
    assert j["date"] == fri and j["rule"] == dict(slots=10, hold=60, keep=20, stop=20, min_closed=20) and j["history"] == []
    monkeypatch.setattr(tb, "START", "2999-01-01")                                                # chưa tới ngày bắt đầu
    assert tb.score(conn)["date"] is None and tb.message(conn, fri) is None and "Chưa tới ngày" in tb.report(conn)


def test_past_light_is_pinned(tmp_path, monkeypatch):
    """Đổi ngưỡng .env hay quét lại vài mã (mất độ rộng) không được đổi đèn của phiên cũ, kẻo sổ đổi cả quá khứ."""
    conn, d = connect(tmp_path / "t.db"), "2026-12-25"
    conn.execute("INSERT INTO scan_results(date,sym,stage,data) VALUES (?,'VNINDEX',NULL,?)", (d, json.dumps(dict(c=9999, ma50=2, ma200=1))))
    assert tb.rank.light_at(conn, d) == "green"                                                    # chưa ghim: tính từ dòng VNINDEX
    row = dict(sym="TCH", total=90, parts=dict(dry=1, vol=1, ready=1), eligible=True, setup=None, excluded=False, ref_total=50,
               pillars={k: dict(score=1) for k in ("wyckoff", "tech", "flow")})
    monkeypatch.setattr(tb.rank, "rank", lambda *a: [row])
    tb.rank.save_daily(conn, d, "red")
    assert tb.rank.light_at(conn, d) == "red"


def test_history_run(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    monkeypatch.setattr(rank_bt, "connect", lambda init=True: conn)
    monkeypatch.setattr(rank_bt, "MIN_LIQ_BIL", 0)
    part = rank_bt.snaps((SYMS, "2026-03-01"))
    d, s, ranked, raw = part[0][0]
    assert d >= "2026-03-01" and s in SYMS and isinstance(ranked, bool) and set(raw) == {"dry", "vol", "ready"}
    rank_bt.save_book(conn, rank_bt.book(conn, [part], "2026-03-01"))
    h = tb.history(conn)
    assert {(x["name"], x["period"]) for x in h} == {(n, p) for n in ("book", "random", "vni") for p in ("2024–26", "Toàn kỳ")}
    assert all(x["lo"] <= x["cagr"] <= x["hi"] and x["mdd"] <= 0 for x in h) and "Chọn mã bừa" in tb.report(conn)
