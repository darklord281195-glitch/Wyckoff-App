"""Tự mua thử nghiệm 14h10: điều kiện "Kịch bản mua đẹp" (good_setup), ghi sổ thử nghiệm (auto_buy) và chấm kết quả (paper)."""
import datetime as dt
import json

from fastapi.testclient import TestClient

from app import api
from app import intraday as it
from app.core import paper
from app.db import connect

TODAY = "2026-11-30"
NOW = dt.datetime(2026, 11, 30, 14, 20, tzinfo=it.VN)
PLAN = dict(kind="LPS", entry_lo=9.9, entry_hi=10.3, stop=9.5, rr=3.0, main_target="T1", targets=[dict(k="T1", price=12.3)],
            selloff=None)            # mua 10,2: lãi 2,1 / lỗ 0,7 = 3,0 lần


def bars(n=25, today=None):
    R = [dict(d=(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat(), o=10, h=10.1, l=9.9, c=10.0, v=1.0)
         for i in range(n)]
    R[-3]["l"] = 9.8                              # đáy nhịp lùi 3 phiên trước hôm nay: LPS đã giữ đáy đủ 2 phiên
    R[-1]["v"] = 0.5                              # hôm qua KL 0,5: phiên quay đầu hôm nay KL nhích lên (≥ 0,85 lần)
    return R + [dict(dict(d=TODAY, o=10.0, h=10.25, l=9.9, c=10.2, v=0.5), **(today or {}))]


def test_good_setup_rules():
    ok = lambda plan=None, **today: it.good_setup(dict(PLAN, **(plan or {})), bars(today=today))
    assert ok() == (True, "LPS · KL x0,5 · lời/lỗ 3,0")
    assert "ngoài vùng" in ok(c=10.4, h=10.45)[1]                          # đã vượt cận trên: không mua đuổi
    assert "nửa dưới" in ok(c=10.0, h=10.3)[1]
    assert "quay đầu" in ok(c=9.98, h=10.0)[1]                             # LPS cần đóng cửa tăng
    assert "lần test thứ 2" in ok(plan=dict(kind="Spring/Test"), c=9.98, h=10.0)[1]   # Spring/Test chỉ mua lần test thứ 2
    st = bars(today=dict(c=9.98, h=10.0))                                 # đáy 9,8 (3 phiên trước) → bật 10,6 có KL → lùi
    st[-2].update(h=10.6, c=10.5, v=1.2)
    assert it.good_setup(dict(PLAN, kind="Spring/Test"), st)[0]           # phiên Test không cần tăng giá
    assert "KL" in ok(v=0.9)[1]
    near = dict(targets=[dict(k="T1", price=11.5)])                        # kế hoạch (giữa vùng) ghi 3,0 nhưng mua 10,2 chỉ còn 1,9
    assert ok(plan=near)[1] == "lời/lỗ 1,9 < 2" and ok(plan=near, c=10.13)[0]   # mua thấp hơn thì đủ 2 lần
    assert "dưới cắt lỗ" in next(x for x in it.checklist(PLAN, bars(today=dict(c=9.4, l=9.3))) if x["key"] == "rr")["why"]
    assert not ok(plan=dict(kind="Không vào"))[0]
    # vừa bán mạnh: cần ≥ 2 phiên lùi KL thấp sau phiên đó (tính cả hôm nay)
    R = bars(); R[-2]["v"] = 1.0
    assert "bán mạnh" in it.good_setup(dict(PLAN, selloff=R[-2]["d"]), R)[1]
    assert "bán mạnh" in it.good_setup(dict(PLAN, selloff=R[-3]["d"]), R)[1]     # phiên giữa KL = TB20: chưa cạn
    R[-2]["v"] = 0.55
    assert it.good_setup(dict(PLAN, selloff=R[-3]["d"]), R)[0]
    brk = dict(PLAN, kind="Phá trần (SOS)")
    assert "KL" in it.good_setup(brk, bars(), res=10.1)[1]
    assert it.good_setup(brk, bars(today=dict(v=1.4)), res=10.1)[0]


def _db(tmp_path):
    conn = connect(tmp_path / "t.db")
    for s in ("AAA", "BBB", "VNINDEX"):
        conn.executemany("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES (?,?,?,?,?,?,?)",
                         [(s, b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]) for b in bars(130)[:-1]])
        conn.execute("INSERT INTO scan_results(date,sym,stage,data) VALUES (?,?,?,?)",
                     ("2026-11-27", s, "", json.dumps(dict(liq=50, breadth=40))))
    conn.commit()
    return conn


def test_auto_buy_writes_paper_book_once_and_not_portfolio(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    plans = {"AAA": PLAN, "BBB": dict(PLAN, targets=[dict(k="T1", price=11.95)])}      # lời/lỗ 3,0 và 2,5
    monkeypatch.setattr(it, "get_ohlcv", lambda c, s, d, refresh: [dict(r) for r in conn.execute(
        "SELECT d,o,h,l,c,v FROM ohlcv WHERE sym=? ORDER BY d", (s,))])
    monkeypatch.setattr(paper, "get_ohlcv", it.get_ohlcv)
    # analyse(R, IDX, floor) không cho biết mã: ghép mã qua nến hôm nay
    monkeypatch.setattr(it, "analyse", lambda R, *a: dict(plan=plans.get(R[-1].get("sym")), range=dict(res=11)))
    monkeypatch.setattr(it, "traffic_light", lambda *a: dict(light="red"))
    fetch = lambda s, days: [dict(bars()[-1], sym=s)]

    tape = lambda s: dict(n=5, total=1000, buy=600, sell=400, buy_pct=60, delta=200, big_buy=0, big_sell=0, items=[1])
    lines = it.auto_buy(conn, fetch=fetch, now=NOW, log=lambda *a: None, trades=tape)
    assert [x.split()[1] for x in lines] == ["AAA", "BBB"]               # lời/lỗ cao xếp trước
    t = [dict(r) for r in conn.execute("SELECT sym, d, at, entry_px, stop, light, vx, close_pos FROM paper_trades ORDER BY sym")]
    assert t[0] == dict(sym="AAA", d=TODAY, at="14:20", entry_px=10.2, stop=9.5, light="red", vx=0.51, close_pos=0.86)
    assert conn.execute("SELECT count(*) FROM positions").fetchone()[0] == 0      # không đụng Danh mục thật
    saved = paper._trades(conn)[0]["tape"]                                 # khớp lệnh lúc mua được lưu, bỏ danh sách lệnh
    assert saved["buy_pct"] == 60 and "items" not in saved
    assert next(g for g in paper.score(conn)["groups"] if g["name"] == "Khớp lệnh lúc mua")["rows"][0]["label"] == "≥ 55%"
    assert it.auto_buy(conn, fetch=fetch, now=NOW, log=lambda *a: None, trades=tape) == []     # không mua trùng trong ngày
    # hôm sau: lệnh hôm qua chưa bán hết -> không mua chồng
    conn.execute("INSERT INTO ohlcv(sym,d,o,h,l,c,v) VALUES ('AAA',?,10,10.25,9.9,10.2,0.5)", (TODAY,))
    conn.commit()
    assert "AAA" in paper.open_syms(conn)
    item = next(x for x in paper.score(conn)["items"] if x["sym"] == "AAA")      # đã có nến phiên mua
    assert (item["atc"], item["atc_gap"]) == (10.2, 0.0) and item["R_close"] is not None


def test_stock_the_book_holds_still_rings_but_is_not_bought_again(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    monkeypatch.setattr(it, "get_ohlcv", lambda c, s, d, refresh: [dict(r) for r in conn.execute(
        "SELECT d,o,h,l,c,v FROM ohlcv WHERE sym=? ORDER BY d", (s,))])
    monkeypatch.setattr(paper, "get_ohlcv", it.get_ohlcv)
    monkeypatch.setattr(it, "analyse", lambda R, *a: dict(plan=PLAN if R[-1].get("sym") == "AAA" else None, range=dict(res=11)))
    monkeypatch.setattr(it, "traffic_light", lambda *a: dict(light="red"))
    paper.record(conn, [dict(d=bars(130)[-3]["d"], at="14:10", sym="AAA", kind="LPS", entry_px=10.0, stop=9.5, targets=[12.3],
                             light="red", rr=3, vx=0.5, close_pos=1, why="", plan=PLAN)])
    assert paper.open_syms(conn) == {"AAA"}
    said = []
    ring = lambda: it.auto_buy(conn, fetch=lambda s, days: [dict(bars()[-1], sym=s)], now=NOW, log=said.append, trades=lambda s: None)
    (line,) = ring()
    assert line.startswith("🔔 AAA 10.200 · LPS") and line.endswith(" · sổ thử nghiệm đang giữ · đèn đỏ")
    assert said[0].startswith("🔔 Đạt kịch bản mua đẹp lúc 14:20") and line in said[0]
    assert [tuple(r) for r in conn.execute("SELECT date, sym, kind, text, at FROM intraday_alerts")] == [(TODAY, "AAA", "buy", line, "14:20")]
    assert conn.execute("SELECT count(*) FROM paper_trades").fetchone()[0] == 1      # sổ không mua chồng
    assert ring() == []                                                    # mỗi mã báo 1 lần/ngày


def test_bell_has_todays_buys_and_last_good_scan(tmp_path, monkeypatch):
    conn = connect(tmp_path / "t.db")
    monkeypatch.setattr(api, "conn", conn)
    get = lambda: TestClient(api.app).get("/api/bell").json()
    today = dt.datetime.now(it.VN).date().isoformat()
    runs = lambda *rows: conn.executemany("INSERT INTO job_runs(job,started,finished,status,detail) VALUES ('auto_buy',?,?,?,'{}')", rows)
    runs(("2020-01-02T14:25:00+07:00", "2020-01-02T14:25:09+07:00", "ok"))
    assert [get()[k] for k in ("rows", "scanned", "history")] == [[], None, ""]                # hôm khác có quét, hôm nay chưa lần nào
    conn.executemany("INSERT INTO intraday_alerts(date,sym,kind,text,at) VALUES (?,?,?,?,?)", [
        (today, "AAA", "buy", "📒 AAA", "14:10"), (today, "BBB", "buy", "🔔 BBB", "14:15"),
        (today, "CCC", "stop", "⛔ CCC", "14:20"), ("2020-01-02", "DDD", "buy", "📒 DDD", "14:25")])
    runs((f"{today}T14:15:09+07:00", f"{today}T14:15:30+07:00", "ok"), (f"{today}T14:20:36+07:00", f"{today}T14:20:39+07:00", "error"))
    conn.commit()
    assert [r["sym"] for r in get()["rows"]] == ["BBB", "AAA"] and get()["scanned"] == "14:15"    # lượt lỗi không tính là đã quét


def test_paper_evaluate_stop_and_target():
    t = dict(d="2026-12-01", entry_px=10.0, stop=9.5, targets=[11.0, 12.0])
    b = lambda d, h, l, c: dict(d=d, o=c, h=h, l=l, c=c, v=1)
    lose = paper.evaluate(t, [b("2026-12-01", 10.1, 9.9, 10), b("2026-12-02", 10, 9.3, 9.4),
                              b("2026-12-03", 9.4, 9.2, 9.3)])
    assert lose["status"] == "đã đóng" and lose["exit_why"] == "Cắt lỗ" and lose["R"] == -1.57   # T+2: bán chiều phiên 3 ở 9,3 -> lỗ hơn 1R
    win = paper.evaluate(t, [b("2026-12-01", 10.1, 9.9, 10), b("2026-12-02", 10.5, 10, 10.4),
                             b("2026-12-03", 12.2, 10.4, 12.1)])
    assert win["status"] == "đã đóng" and win["hit_t1"] and win["R"] > 2
    assert paper.evaluate(t, [b("2026-11-30", 10, 10, 10)])["status"] == "chờ dữ liệu"     # chưa có nến phiên mua


def test_review_data_has_avg_return_to_compare_books(tmp_path, monkeypatch):
    conn = connect(tmp_path / "t.db")
    monkeypatch.setattr(paper, "score", lambda c, live=None: dict(summary=paper._stats([]), groups=[], variants=[], bt_updated=None, items=[]))
    assert "Để so" not in paper.review_data(conn)
    it2 = [dict(id=i, d="2026-12-01", sym="AAA", kind="LPS", entry_px=10, status=st, exit_why=None, exit_d=None, R=0.1, ret=r, events=[])
           for i, (st, r) in enumerate([("đã đóng", 4.0), ("đã đóng", -10.0), ("đang giữ", 50.0)])]
    monkeypatch.setattr(paper, "score", lambda c, live=None: dict(summary=paper._stats(it2), groups=[], variants=[], bt_updated=None, items=it2))
    monkeypatch.setattr(paper, "_trades", lambda c: [dict(x, at="14:10", stop=9, targets=[], light="red", rr=2, vx=1, close_pos=1, why="", plan=None) for x in it2])
    assert "đã đóng 2 lệnh, TB -3,0%/lệnh" in paper.review_data(conn)


def test_stop_rate_ignores_trailing_exit_in_profit():
    x = lambda r, why: dict(status="đã đóng", R=r, exit_why=why)
    assert paper._stats([x(0.2, "Thủng cắt lỗ dời"), x(-1.5, "Cắt lỗ")])["stop"] == 50       # cùng cách đếm với backtest.stats


def test_checklist_is_the_rule_source_of_good_setup():
    R = bars()
    items = it.checklist(PLAN, R)
    assert [x["key"] for x in items][:7] == ["plan", "zone", "rr", "upper", "turn", "vol", "selloff"]
    assert all(x["ok"] is not False for x in items) and it.good_setup(PLAN, R)[0]
    vol = lambda its: next(x for x in its if x["key"] == "vol")["ok"]
    assert not vol(it.checklist(PLAN, bars(today=dict(v=0.9)))) and vol(it.checklist(PLAN, bars(today=dict(v=0.9)), full_day=True))
    weak = bars(today=dict(c=10.0, h=10.3))                                   # nửa dưới biên độ + chưa tăng giá
    bad = it.checklist(PLAN, weak)
    assert [x["key"] for x in bad if x["ok"] is False] == ["upper", "turn"]
    assert it.good_setup(PLAN, weak)[1] == bad[3]["why"]                      # lý do = mục sai đầu tiên
    assert next(x for x in it.checklist(dict(PLAN, kind="Spring/Test"), R) if x["key"] == "turn")["ok"] is None
    hold = lambda R, kind="LPS": next(x for x in it.checklist(dict(PLAN, kind=kind), R) if x["key"] == "hold")
    assert hold(R)["ok"] and "giữ 3 phiên" in hold(R)["detail"]
    assert hold(bars(today=dict(l=9.7)))["ok"] is False                     # hôm nay tạo đáy mới: giữ 0 phiên
    y = bars(); y[-2]["l"] = 9.7
    assert hold(y)["ok"] is False and "mới giữ đáy 1 phiên" in hold(y)["why"]   # đáy hôm qua, mua hôm nay
    assert hold(R, "Spring/Test")["ok"] is None
    key = lambda R, k, plan=PLAN: next(x for x in it.checklist(plan, R) if x["key"] == k)
    assert key(R, "turnvol")["ok"] and key(bars(today=dict(v=0.4)), "turnvol")["ok"] is False   # 0,4 < 0,85 × 0,5
    assert key(R, "retrace")["ok"] is None                                  # kế hoạch không có mốc nhịp SOS
    leg = lambda r: dict(PLAN, sos_leg=dict(base=9.0, top=11.0, retrace=r))
    assert key(R, "retrace", leg(0.4))["ok"] and key(R, "retrace", leg(0.78))["ok"] is False
    t2 = lambda R: next(x for x in it.checklist(dict(PLAN, kind="Spring/Test"), R) if x["key"] == "test2")
    assert t2(R)["ok"] is False and "chưa có phiên tăng" in t2(R)["detail"]
    assert t2(bars(today=dict(l=9.7)))["ok"] is False and "lần test đầu" in t2(bars(today=dict(l=9.7)))["detail"]
    assert next(x for x in it.checklist(PLAN, R) if x["key"] == "test2")["ok"] is None
    none = it.checklist(dict(PLAN, kind="Không vào"), R)
    assert len(none) == 1 and none[0]["ok"] is False


def test_verdict_levels():
    R, good = bars(), it.checklist(PLAN, bars())
    assert [it.verdict(good, light, 10.2, PLAN)[0] for light in ("green", "yellow", "red")] == ["buy", "half", "red"]
    assert it.verdict(it.checklist(PLAN, bars(today=dict(c=10.4, h=10.45))), "green", 10.4, PLAN)[0] == "no"   # không mua đuổi
    assert it.verdict(it.checklist(dict(PLAN, targets=[dict(k="T1", price=11.25)]), R), "green", 10.2, PLAN)[0] == "no"
    code, text = it.verdict(it.checklist(PLAN, bars(today=dict(c=10.0, h=10.3))), "green", 10.0, PLAN)
    assert code == "wait" and "nửa dưới" in text


def test_size_for_light_lots_and_capital():
    from app.core.risk import size_for, DEFAULTS
    s = dict(DEFAULTS, capital=100.0, risk_pct=1.0)
    x = size_for(s, "green", 20.0, 19.0)                 # rủi ro 1 triệu, 1.000đ/cp -> 1.000 cp, bước 1 = 300
    assert (x["shares"], x["step1"], x["heat_after"]) == (1000, 300, 1.0)
    assert size_for(s, "yellow", 20.0, 19.0)["shares"] == 500 and size_for(s, "red", 20.0, 19.0)["shares"] == 0
    assert size_for(s, "green", 20.0, 19.99)["shares"] == 5000          # cắt lỗ quá sát: giới hạn bởi vốn
    assert size_for(s, "green", 20.0, None) is None


def test_live_check_with_fake_fetch(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    monkeypatch.setattr(it, "get_ohlcv", lambda c, s, d, refresh: [dict(r) for r in conn.execute(
        "SELECT d,o,h,l,c,v FROM ohlcv WHERE sym=? ORDER BY d", (s,))])
    monkeypatch.setattr(it, "analyse", lambda R, *a: dict(plan=PLAN, range=dict(res=11)))
    monkeypatch.setattr(it, "traffic_light", lambda *a: dict(light="yellow"))
    fetch = lambda s, days: bars()[-3:]
    tape = lambda buy_pct, big_sell: lambda s: dict(n=10, total=1_000_000, buy_pct=buy_pct, big_buy=0, big_sell=big_sell)
    out = it.live_check(conn, "aaa", fetch=fetch, now=NOW, trades=tape(55, 0))
    assert (out["sym"], out["d"], out["live"], out["verdict"]) == ("AAA", TODAY, True, "half") and "đặt LO" in out["note"]
    assert out["items"][-1]["key"] == "tape" and out["items"][-1]["ok"]
    later = it.live_check(conn, "AAA", fetch=fetch, now=NOW + dt.timedelta(hours=2), trades=tape(55, 0))   # 16h20: đã đóng
    assert not later["live"] and "đã đóng" in later["note"]
    # khớp lệnh nghiêng về bán: bảng kiểm tra chuyển sang Chờ; nguồn lỗi thì bỏ qua mục này, không chặn
    assert it.live_check(conn, "AAA", fetch=fetch, now=NOW, trades=tape(30, 0))["verdict"] == "wait"
    assert it.live_check(conn, "AAA", fetch=fetch, now=NOW, trades=tape(55, 200_000))["verdict"] == "wait"
    def boom(s):
        raise OSError("mạng")
    out = it.live_check(conn, "AAA", fetch=fetch, now=NOW, trades=boom)
    assert out["verdict"] == "half" and out["items"][-1]["ok"] is None
