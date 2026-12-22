"""Backtest đúng "Kịch bản mua đẹp": luật của bảng Kiểm tra trước khi mua và sổ lệnh thử nghiệm (intraday.checklist),
khác app.backtest (khớp lệnh giới hạn ở cận trên vùng mua trong 10 phiên sau tín hiệu).

Mỗi phiên, mọi mã đủ thanh khoản được phân tích lại chỉ với dữ liệu tới phiên đó (như auto_buy). Mã có kế hoạch mua,
giá đóng cửa trong vùng mua và đạt các điều kiện theo nến cả ngày (checklist full_day: KL cả ngày < 1 lần TB20, Phá trần
≥ 1,5 lần) thì "mua" ở giá đóng cửa, rồi bán theo luật (positions.simulate). Mỗi mã một lệnh mỗi lúc. Mọi màu đèn đều
mua, kết quả có nhóm theo đèn (như sổ thử nghiệm).

Biến thể (VARIANTS): bỏ từng điều kiện / chỉ cần trong vùng / thêm MCDX, để biết điều kiện nào thật sự giúp thắng.
Bỏ một điều kiện mà kém hơn "Đủ luật" ở CẢ 2019–23 lẫn 2024–26 = điều kiện đó có ích.

  .venv\\Scripts\\python -m app.setup_bt                          # mọi mã từ 2019-06-01, ghi bảng setup_bt + logs\\setup-bt-YYYYMMDD.csv
  .venv\\Scripts\\python -m app.setup_bt --symbols TCH,DPG --from 2024-01-01

Giới hạn: mua giá đóng cửa (sổ thử nghiệm mua giá lúc 14h10–14h25, ATC có thể khác); chỉ mã đang niêm yết; giá đã
điều chỉnh; giả định khớp đủ khối lượng.
"""
import argparse, bisect, csv, datetime as dt, time
from collections import defaultdict

from .config import LOG_DIR, MIN_LIQ_BIL
from .db import connect
from .core.data import get_ohlcv
from .core.wyckoff import analyse
from .core.plan import BUY_KINDS, rr_at
from .core.positions import simulate
from .core import limits, corpact
from .core.costs import slip_for, net_r
from .core.paper import GROUPS, FULL, BT_PERIODS
from .core import mcdx
from .core.signals import READY_BUY
from .intraday import checklist
from .backtest import HISTORY, FEW, PERIODS, _window, _liq, add_breadth, lights, stats, _slip_label
from .universe import universe, listing, INDEX
from . import health

# (tên, điều kiện được bỏ qua, điều kiện bắt buộc thêm); key theo intraday.checklist, riêng các điều kiện thêm:
# mcdx = MCDX có đỏ (banker > 0) · ready = điểm sẵn sàng ≥ READY_BUY · scan = như cổng tín hiệu mua của bộ quét
# (signals.build: có pha, đợt giảm trước ≥ 20%, điểm sẵn sàng ≥ READY_BUY), bảng kiểm tra chưa có hai điều kiện này ·
# sell_prior = sau phiên bán mạnh đã có 2 phiên lùi KL < TB20 TRƯỚC hôm mua (hiện tính cả hôm mua) · few_lh = < 3 đỉnh hạ
# · st_ok = Spring/Test chỉ khi chuỗi đỉnh hạ đã bị phá · not_st = không phải Spring/Test · st_ready = Spring/Test chỉ khi
# điểm sẵn sàng ≥ READY_BUY
VARIANTS = (
    (FULL, (), ()),
    ("Bỏ: giá nửa trên phiên", ("upper",), ()),
    ("Bỏ: phiên quay đầu", ("turn",), ()),
    ("Bỏ: điều kiện KL", ("vol",), ()),
    ("Bỏ: 2 phiên lùi sau bán mạnh", ("selloff",), ()),
    ("Bỏ: lời/lỗ ≥ 2", ("rr",), ()),
    ("Chỉ cần trong vùng mua", ("rr", "upper", "turn", "vol", "above", "selloff"), ()),
    ("Thêm: MCDX có đỏ", (), ("mcdx",)),
    ("Thêm: sẵn sàng ≥ 60", (), ("ready",)),
    ("Thêm: sẵn sàng ≥ 60 + đã giảm ≥ 20%", (), ("scan",)),
    ("Bỏ: giữ đáy LPS 2 phiên", ("hold",), ()),
    ("Thêm: 2 phiên lùi TRƯỚC hôm mua (sau bán mạnh)", (), ("sell_prior",)),
    ("Thêm: không có chuỗi ≥ 3 đỉnh hạ", (), ("few_lh",)),
    ("Thêm: Spring/Test chỉ khi đã vượt đỉnh hạ", (), ("st_ok",)),
    ("Thêm: không mua Spring/Test", (), ("not_st",)),
    ("Thêm: không Spring/Test + sẵn sàng ≥ 60 + giảm ≥ 20%", (), ("not_st", "scan")),
    ("Thêm: Spring/Test chỉ khi sẵn sàng ≥ 60", (), ("st_ready",)),
    ("Bỏ: Spring/Test chỉ ở lần test thứ 2", ("test2",), ()),
    ("Thêm: KL quay đầu nhích lên", (), ("turnvol",)),
    ("Thêm: LPS lùi ≤ 50% nhịp SOS", (), ("retrace",)),
)


def candidates(R, IDX, start="0000", end="9999", floor=None) -> list[dict]:
    """Các phiên có kế hoạch mua và giá đóng cửa trong vùng mua, kèm điều kiện chưa đạt (bad) theo checklist nến cả ngày.
    dict(i, plan, bad=set(key), mcdx=True/False/None, ready, scan, vx, close_pos)."""
    D, DI = [r["d"] for r in R], [r["d"] for r in IDX]
    MC = mcdx.series([r["c"] for r in R])            # một lần cho cả chuỗi: RSI đã hội tụ, nhanh hơn tính lại mỗi phiên
    out = []
    for i in range(max(bisect.bisect_left(D, start), 119), len(R)):
        if D[i] > end:
            break
        if _liq(R, i) < MIN_LIQ_BIL:
            continue
        W = _window(R, D, i)
        k = bisect.bisect_right(DI, D[i]) - 1
        a = analyse(W, _window(IDX, DI, k) if k >= 0 else None, floor or "UPCOM") or {}
        p = a.get("plan") or {}
        b = R[i]
        # lọc nhanh trước checklist (checklist kiểm lại đúng điều kiện này)
        if p.get("kind") not in BUY_KINDS or not p.get("entry_lo") or not p["entry_lo"] <= b["c"] <= p["entry_hi"]:
            continue
        if limits.locked(b, R[i - 1]["c"], floor or "UPCOM") == "up":     # trần trắng: không mua được ở giá đóng cửa
            continue
        items = checklist(p, W, (a.get("range") or {}).get("res"), full_day=True)
        bad = {x["key"] for x in items if x["ok"] is False and not x["advisory"]}
        adv = {x["key"] for x in items if x["ok"] is False and x["advisory"]}   # mục tham khảo không đạt
        if bad & {"plan", "zone"}:
            continue
        v20 = sum(x["v"] for x in R[i - 20:i]) / 20
        rng = b["h"] - b["l"]
        ready = (p.get("ready") or {}).get("score", 0) >= READY_BUY
        after = [x for x in W[:-1] if p.get("selloff") and x["d"] > p["selloff"]]
        lh = sum(e["k"] == "Đỉnh hạ" for e in a.get("events", []))
        st = p["kind"] == "Spring/Test"
        out.append(dict(i=i, plan=p, bad=bad, mcdx=MC["banker"][i] > 0 if MC["banker"][i] is not None else None,
                        ready=ready, scan=ready and not a.get("weak_drop") and a.get("tag") not in (None, "mới tạo đáy"),
                        sell_prior=not p.get("selloff") or (len(after) >= 2 and all(x["v"] < v20 for x in after[-2:])),
                        turnvol="turnvol" not in adv, retrace="retrace" not in adv,
                        few_lh=lh < 3, st_ok=not st or lh == 0, not_st=not st, st_ready=not st or ready,
                        vx=round(b["v"] / v20, 2) if v20 else 9.0,
                        close_pos=round((b["c"] - b["l"]) / rng, 2) if rng > 0 else 1.0))
    return out


def trades_for(sym, R, cands, ignore=(), require=(), slip=None, floor=None) -> list[dict]:
    """Lệnh theo một biến thể: mua giá đóng cửa phiên đạt; mỗi mã một lệnh mỗi lúc (lệnh trước bán xong ở phiên e thì
    từ e+1 mới xét tiếp), bán theo luật. slip: None = tự tính theo bước giá + thanh khoản (costs.slip_for)."""
    D, trades, free = [r["d"] for r in R], [], 0
    for c in cands:
        if c["i"] < free or c["bad"] - set(ignore) or not all(c.get(k) for k in require):
            continue
        i, p = c["i"], c["plan"]
        px = R[i]["c"]
        s = simulate(px, p["stop"], [t["price"] for t in p.get("targets", [])], R[i:], floor=floor)
        e = bisect.bisect_left(D, s["exits"][-1]["d"]) if not s["open"] else len(R) - 1
        gross = sum(z["frac"] * z["px"] for z in s["exits"]) + s["left"] * R[e]["c"]
        sl = slip if slip is not None else slip_for(px, _liq(R, i), floor)
        r_net, ret = net_r(px, p["stop"], gross, sl)
        trades.append(dict(sym=sym, kind=p["kind"], sig_d=D[i], entry=px, stop=p["stop"], rr=rr_at(p, px) or 0,
                           vx=c["vx"], close_pos=c["close_pos"], mcdx=c["mcdx"],
                           ready=(p.get("ready") or {}).get("score"), scan=c.get("scan"), exit_d=D[e],
                           why="đang giữ" if s["open"] else s["exits"][-1]["why"], hit=s["hit"], days=e - i,
                           R=r_net, ret=ret, open=s["open"], slip=round(sl * 100, 3)))
        free = e + 1
    return trades


def collect(conn, syms, start, end, slip=None, log=print) -> dict:
    """{biến thể: [lệnh]} cho mọi mã; đèn lúc mua gắn sau khi đã cộng đủ độ rộng thị trường."""
    t0 = time.time()
    corpact.sync(conn, syms)              # sự kiện cổ tức cổ phiếu/thưởng để điều chỉnh KL
    IDX = get_ohlcv(conn, INDEX, HISTORY + 400, refresh=False)
    lst = listing(conn)
    up, tot = defaultdict(int), defaultdict(int)
    out = {name: [] for name, _, _ in VARIANTS}
    for n, s in enumerate(syms, 1):
        R = get_ohlcv(conn, s, HISTORY + 400, refresh=False)
        add_breadth(R, up, tot)
        floor = (lst.get(s) or {}).get("floor")
        cands = candidates(R, IDX, start, end, floor)
        for name, ignore, require in VARIANTS:
            out[name] += trades_for(s, R, cands, ignore, require, slip, floor)
        if n % 100 == 0:
            log(f"  {n}/{len(syms)} mã · {len(out[FULL])} lệnh đủ luật · {time.time() - t0:.0f} giây")
    light = lights(IDX, up, tot)
    for trades in out.values():
        for t in trades:
            t["light"] = light.get(t["sig_d"], "?")
    return out


def by_period(trades) -> dict:
    """{giai đoạn: stats} của các lệnh đã đóng (giai đoạn không có lệnh thì bỏ)."""
    closed, out = [t for t in trades if not t["open"]], {}
    for p, f in PERIODS:
        xs = [t for t in closed if f(t)]
        if xs:
            out[p] = stats(xs)
    return out


# nghĩa của kết luận theo loại biến thể: (khi tốt hơn Đủ luật, khi kém hơn)
MEANING = {"Bỏ": ("đáng xem xét bỏ điều kiện này", "điều kiện này có ích"),
           "Chỉ": ("các điều kiện chưa giúp gì", "các điều kiện có ích"),
           "Thêm": ("đáng xem xét thêm vào luật", "thêm vào không giúp")}


def verdict(full: dict, var: dict, name: str = "") -> str:
    """So R TB của biến thể `name` với Đủ luật ở CẢ 2019–23 lẫn 2024–26 (full/var = {giai đoạn: stats}), kèm nghĩa."""
    if any((x.get(p) or {}).get("n", 0) < FEW for x in (full, var) for p in BT_PERIODS):
        return "chưa đủ mẫu"
    d = [var[p]["avg_r"] - full[p]["avg_r"] for p in BT_PERIODS]
    better, worse = all(x > 0 for x in d), all(x < 0 for x in d)
    if not (better or worse):
        return "chưa rõ: hai giai đoạn khác chiều"
    if better and any(var[p]["avg_r"] <= 0 for p in BT_PERIODS):      # đỡ lỗ hơn vẫn là lỗ: không đề xuất áp dụng
        return "tốt hơn Đủ luật ở cả hai giai đoạn nhưng vẫn có giai đoạn lỗ: chưa áp dụng"
    first = name.split()[0].rstrip(":") if name else ""               # "Bỏ: ..." -> "Bỏ"
    meaning = MEANING.get(first, ("", ""))[0 if better else 1]
    return f"{'tốt' if better else 'kém'} hơn Đủ luật ở cả hai giai đoạn" + (f": {meaning}" if meaning else "")


def summarize(out: dict) -> list[dict]:
    """Các dòng kết quả: mỗi biến thể (nhóm 'Tất cả', kèm verdict) và Đủ luật theo từng nhóm của sổ thử nghiệm."""
    full = by_period(out[FULL])
    rows = []
    for name, _, _ in VARIANTS:
        per = by_period(out[name])
        v = None if name == FULL else verdict(full, per, name)
        rows += [dict(variant=name, grp="Tất cả", label="Tất cả", period=p, verdict=v, **s) for p, s in per.items()]
    for grp, key in GROUPS:
        g = defaultdict(list)
        for t in out[FULL]:
            g[key(t)].append(t)
        for label in sorted(g):
            rows += [dict(variant=FULL, grp=grp, label=label, period=p, verdict=None, **s) for p, s in by_period(g[label]).items()]
    return rows


COLS = ("variant", "grp", "label", "period", "n", "win", "avg_r", "ci_lo", "ci_hi", "stop", "hit_t1", "timeout", "verdict")


def save(conn, rows):
    conn.execute("DELETE FROM setup_bt")
    conn.executemany(f"INSERT INTO setup_bt({','.join(COLS)},updated) VALUES ({','.join('?' * len(COLS))},date('now','localtime'))",
                     [tuple(r[c] for c in COLS) for r in rows])
    conn.commit()


def print_report(rows):
    cell = lambda s: (f"{s['n']:>5}{'*' if s['n'] < FEW else ' '}{s['win']:>4.0f}%{s['avg_r']:>+7.2f}"
                      f" ({s['ci_lo']:+.2f}…{s['ci_hi']:+.2f})") if s else f"{'–':>5}{'':>26}"
    idx = defaultdict(dict)
    for r in rows:
        idx[(r["variant"], r["grp"], r["label"])][r["period"]] = r
    head = "".join(f"{p + ': lệnh thắng R TB (KTC95%)':>36}" for p, _ in PERIODS)
    print(f"\n{'Biến thể':<38}{head}   kết luận")
    for name, _, _ in VARIANTS:
        per = idx[(name, "Tất cả", "Tất cả")]
        v = next((r["verdict"] for r in per.values() if r["verdict"]), "")
        print(f"{name:<38}" + "".join(f"{cell(per.get(p)):>36}" for p, _ in PERIODS) + f"   {v}")
    print("\nĐủ luật theo nhóm (cùng nhóm với sổ thử nghiệm):")
    for grp, _ in GROUPS:
        print(f"\n{grp:<38}{head}")
        for (v, g, label), per in idx.items():
            if v == FULL and g == grp:
                print(f"  {label:<36}" + "".join(f"{cell(per.get(p)):>36}" for p, _ in PERIODS))


def main():
    ap = argparse.ArgumentParser(description="Backtest kịch bản mua đẹp (luật bảng kiểm tra / sổ thử nghiệm)")
    ap.add_argument("--symbols", help="danh sách mã, mặc định toàn bộ (chỉ chạy đủ mọi mã mới ghi bảng setup_bt)")
    ap.add_argument("--from", dest="start", default="2019-06-01")
    ap.add_argument("--to", dest="end", default="9999-12-31")
    ap.add_argument("--slip", default="auto", help="trượt giá mỗi chiều: auto (theo bước giá + thanh khoản) hoặc %%, vd 0.25")
    a = ap.parse_args()
    slip = None if a.slip == "auto" else float(a.slip) / 100
    conn = connect()
    t0 = time.time()
    started = health.now_vn().isoformat(timespec="seconds")
    try:
        syms = [s.strip().upper() for s in a.symbols.split(",")] if a.symbols else universe(conn)
        out = collect(conn, syms, a.start, a.end, slip)
        if not out[FULL]:
            print("Không có lệnh nào (đã chạy app.backtest --backfill chưa?)")
            return
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"setup-bt-{dt.date.today():%Y%m%d}.csv"
        with open(path, "w", newline="", encoding="utf-8-sig") as f:          # utf-8-sig để Excel đọc đúng tiếng Việt
            w = csv.DictWriter(f, fieldnames=["variant"] + list(out[FULL][0]))
            w.writeheader()
            w.writerows(dict(t, variant=name) for name, ts in out.items() for t in ts)
        rows = summarize(out)
        print(f"Backtest kịch bản mua đẹp: {len(syms)} mã · {a.start} → {a.end} · trượt giá {_slip_label(a.slip)} · "
              f"{time.time() - t0:.0f} giây")
        print("Mua giá đóng cửa phiên đạt đủ điều kiện (KL cả ngày), bán theo luật; R sau phí + trượt giá. "
              f"* = dưới {FEW} lệnh. Bỏ một điều kiện mà kém hơn Đủ luật ở CẢ hai giai đoạn = điều kiện đó có ích.")
        print_report(rows)
        old = conn.execute("SELECT n, avg_r, ci_lo, ci_hi, updated FROM backtest_stats WHERE plan='Tất cả'").fetchone()
        if old:
            print(f"\nTham khảo app.backtest (khớp lệnh giới hạn theo tín hiệu, khác luật mua đẹp; chạy {old['updated']}): "
                  f"{old['n']} lệnh, R TB {old['avg_r']:+.2f} ({old['ci_lo']:+.2f}…{old['ci_hi']:+.2f})")
        print(f"\nChi tiết từng lệnh: {path}")
        if not a.symbols:
            save(conn, rows)
            health.record(conn, "setup_bt", started, "ok", dict(trades=len(out[FULL]), seconds=round(time.time() - t0)))
            print("Đã lưu kết quả (thẻ Sổ lệnh thử nghiệm trên trang Kết quả, buổi xem lại thứ 6).")
    except Exception as e:
        if not a.symbols:
            health.record(conn, "setup_bt", started, "error", dict(error=str(e)[:500]))
        raise


if __name__ == "__main__":
    main()
