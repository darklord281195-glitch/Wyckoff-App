"""Backtest kịch bản mua đẹp (app.setup_bt): ghép lệnh theo biến thể, ứng viên trên dữ liệu thật, kết luận, lưu + hiện ở sổ."""
import datetime as dt
import json
from pathlib import Path

from app import setup_bt as sb
from app.core import paper
from app.core.plan import BUY_KINDS
from app.db import connect

FX = Path(__file__).parent / "fixtures"
load = lambda s: json.load(open(FX / f"{s}.json"))


def _bars(n=30):
    R = [dict(d=(dt.date(2024, 1, 1) + dt.timedelta(days=k)).isoformat(), o=10, h=10, l=10, c=10, v=1) for k in range(n)]
    R[9].update(o=10.2, h=11.5, c=11.2)                       # chạm T1 11
    return R


def _cand(i, bad=(), mcdx=True):
    return dict(i=i, plan=dict(kind="LPS", stop=9, rr=3, targets=[dict(price=11)]), bad=set(bad), mcdx=mcdx,
                vx=0.6, close_pos=0.7)


def test_trades_for_sequencing_ignore_require():
    R = _bars()
    cands = [_cand(5, mcdx=False), _cand(7), _cand(12, bad=("upper",))]
    full = sb.trades_for("X", R, cands, slip=0)
    # mua giá đóng cửa phiên đạt; phiên 7 đang giữ lệnh nên bỏ; phiên 12 hỏng "nửa trên" nên bỏ
    assert len(full) == 1 and full[0]["sig_d"] == R[5]["d"] and full[0]["entry"] == 10
    assert full[0]["why"] == "T1" and full[0]["exit_d"] == R[9]["d"] and not full[0]["open"]
    assert full[0]["R"] == 0.96                                # (11 × (1 − 0,25%) − 10 × 1,0015) / 1
    ign = sb.trades_for("X", R, cands, ignore=("upper",), slip=0)
    assert [t["sig_d"] for t in ign] == [R[5]["d"], R[12]["d"]] and ign[1]["open"]    # bán xong phiên 9 mới mua tiếp
    req = sb.trades_for("X", R, cands, require=("mcdx",), slip=0)
    assert [t["sig_d"] for t in req] == [R[7]["d"]]           # phiên 5 MCDX không có đỏ: bỏ


def test_candidates_on_fixtures():
    idx, n = load("VNINDEX"), 0
    for s in ("TCH", "DPG", "CTS", "CII", "DIG"):
        R = load(s)
        cs = sb.candidates(R, idx, floor="HOSE")
        assert [c["i"] for c in cs] == sorted(c["i"] for c in cs)
        for c in cs:
            p, b = c["plan"], R[c["i"]]
            assert p["kind"] in BUY_KINDS and p["entry_lo"] <= b["c"] <= p["entry_hi"], s
            assert not c["bad"] & {"plan", "zone"} and c["vx"] > 0 and 0 <= c["close_pos"] <= 1, s
            st = p["kind"] == "Spring/Test"
            assert c["not_st"] == (not st) and (c["st_ok"] or st) and (c["sell_prior"] or p.get("selloff")), s
            assert c["few_lh"] or not c["st_ok"] or not st, s        # Spring/Test qua st_ok thì không còn đỉnh hạ
        n += len(cs)
    assert n > 0


def test_verdict():
    st = lambda n, r: dict(n=n, avg_r=r)
    full = {"2019–23": st(100, 0.2), "2024–26": st(100, 0.0)}
    assert sb.verdict(full, {"2019–23": st(90, 0.3), "2024–26": st(90, 0.1)}) == "tốt hơn Đủ luật ở cả hai giai đoạn"
    assert sb.verdict(full, {"2019–23": st(90, 0.1), "2024–26": st(90, -0.1)}) == "kém hơn Đủ luật ở cả hai giai đoạn"
    assert sb.verdict(full, {"2019–23": st(90, 0.3), "2024–26": st(90, -0.1)}).startswith("chưa rõ")
    assert sb.verdict(full, {"2019–23": st(10, 0.9), "2024–26": st(90, 0.5)}) == "chưa đủ mẫu"
    # đỡ lỗ hơn nhưng vẫn lỗ ở một giai đoạn: không đề xuất áp dụng
    loss = sb.verdict(full, {"2019–23": st(90, 0.3), "2024–26": st(90, 0.0)}, "Thêm: MCDX có đỏ")
    assert loss.startswith("chưa rõ")                                    # 0,0 không hơn 0,0
    loss = sb.verdict({"2019–23": st(100, 0.1), "2024–26": st(100, -0.3)}, {"2019–23": st(90, 0.3), "2024–26": st(90, -0.1)})
    assert loss.startswith("tốt hơn Đủ luật") and loss.endswith("chưa áp dụng")
    # kèm nghĩa theo loại biến thể: bỏ một điều kiện mà kém hơn = điều kiện đó có ích
    worse = {"2019–23": st(90, 0.1), "2024–26": st(90, -0.1)}
    assert sb.verdict(full, worse, "Bỏ: phiên quay đầu").endswith(": điều kiện này có ích")
    assert sb.verdict(full, worse, "Chỉ cần trong vùng mua").endswith(": các điều kiện có ích")
    assert sb.verdict(full, {"2019–23": st(90, 0.3), "2024–26": st(90, 0.1)}, "Thêm: MCDX có đỏ").endswith("thêm vào luật")


def test_save_then_paper_shows_backtest(tmp_path):
    conn = connect(tmp_path / "t.db")
    t = lambda d, r: dict(kind="LPS", light="green", vx=0.6, rr=3.5, close_pos=0.7, sig_d=d, R=r, ret=r, days=10,
                          why="T1" if r > 0 else "Cắt lỗ", hit=int(r > 0), open=False)
    out = {name: [] for name, _, _ in sb.VARIANTS}
    out[paper.FULL] = [t("2020-03-02", 0.5)] * 40 + [t("2024-03-04", 0.5)] * 40
    out["Bỏ: phiên quay đầu"] = [t("2020-03-02", 0.2)] * 40 + [t("2024-03-04", -0.2)] * 40
    sb.save(conn, sb.summarize(out))
    s = paper.score(conn)
    assert [v["variant"] for v in s["variants"]] == [paper.FULL, "Bỏ: phiên quay đầu"]
    assert s["variants"][0]["verdict"] is None
    assert s["variants"][1]["verdict"] == "kém hơn Đủ luật ở cả hai giai đoạn: điều kiện này có ích"
    assert s["summary"]["n"] == 0 and s["summary"]["bt"]["2019–23"]["n"] == 40 and s["bt_updated"]
    light = next(g for g in s["groups"] if g["name"] == "Đèn lúc mua")
    assert [(r["label"], r["n"], r["bt"]["2024–26"]["avg_r"]) for r in light["rows"]] == [("xanh", 0, 0.5)]   # sổ chưa có lệnh vẫn có dòng
    assert "Bỏ: phiên quay đầu" in paper.review_data(conn)
    assert "thắng 100%, R TB +0,50" in paper.history_line(conn) and "Chưa nên mua" not in paper.history_line(conn)
    conn.execute("UPDATE setup_bt SET avg_r=-0.3 WHERE variant=? AND period='2024–26'", (paper.FULL,))
    assert paper.history_line(conn).endswith("R TB -0,30. Chưa nên mua theo bằng tiền thật.")
    conn.execute("DELETE FROM setup_bt")
    assert paper.history_line(conn) == ""


def test_evaluate_live_marks_open_trade_only():
    from app.core.paper import evaluate
    t = dict(d="2026-01-02", entry_px=10.0, stop=9.0, targets=[12.0, 14.0], slip=0)
    bars = [dict(d="2026-01-02", o=10, h=10.2, l=9.9, c=10.0, v=1)]
    base = evaluate(t, bars)
    out = evaluate(t, bars, dict(d="2026-01-05", o=10, h=11, l=10, c=11.0, v=1))
    assert out["live"] and out["last"] == 11.0 and out["status"] == "đang giữ" and out["ret"] > base["ret"]
    assert evaluate(t, bars, dict(bars[0]))["live"] is False      # nến cùng ngày đã chốt: bỏ qua


def test_test2_second_test_after_bounce():
    from app import intraday as it
    b = lambda l, h, c, v: dict(d="2026-01-01", o=c, h=h, l=l, c=c, v=v)
    flat = [b(10.2, 10.5, 10.3, 1.0)] * 8
    W = flat + [b(9.8, 10.1, 10.0, 1.2), b(10.0, 10.6, 10.55, 1.5), b(10.4, 10.7, 10.6, 0.8), b(10.1, 10.3, 10.2, 0.6)]
    assert it.test2(W, 1.0)[0]                                  # đáy Spring 9,8, bật 10,7 có KL, hôm nay lùi đáy 10,1
    assert not it.test2(W, 2.0)[0]                              # nhịp bật không có phiên KL ≥ TB20
    assert not it.test2(W[:-3] + [b(9.7, 10.0, 9.9, 0.5)], 1.0)[0]   # hôm nay thủng đáy: chưa phải lần 2
