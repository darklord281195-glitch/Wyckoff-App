"""Kiểm chứng lịch sử Top tiềm năng: đầu mỗi tháng chấm lại mọi mã đủ thanh khoản (chỉ dữ liệu tới phiên đó, cùng hàm
rank.factors / rank.pct_scores như bản chạy thật), so lợi nhuận `hold` phiên sau của top N với nhóm được xếp (bỏ
rank.EXCLUDE_TAGS), mọi mã đủ thanh khoản và VNINDEX. Có lợi thế khi top N hơn TB mọi mã đủ thanh khoản ở CẢ 2019–23
lẫn 2024–26. Công thức cũ 3 mục (rank.score_symbol, chỉ mã có điểm mua) được kiểm chứng song song, ghi rank_bt_ref.

Cách dùng (trong thư mục backend):
  .venv\\Scripts\\python -m app.rank_bt                    # mọi mã từ 2019-06-01, ghi bảng rank_bt + logs\\rank-bt-YYYYMMDD.csv
  .venv\\Scripts\\python -m app.rank_bt --symbols TCH,DPG --from 2024-01-01 --to 2024-12-31
  .venv\\Scripts\\python -m app.rank_bt --daily            # lấp snapshot rank_daily cho các phiên đã quét (chạy 1 lần)
  .venv\\Scripts\\python -m app.rank_bt --book             # Sổ Top 10 (core/topbook.py) trên lịch sử, ghi bảng topbook_bt (~2 phút)

Giới hạn: chỉ có mã đang niêm yết (survivorship, kết quả có thể đẹp hơn thực tế); chưa trừ phí và trượt giá;
điểm tính ở giá đóng cửa phiên đầu tháng, mua giá mở cửa phiên sau.
"""
import argparse, bisect, csv, datetime as dt, random, time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from .config import LOG_DIR, MIN_LIQ_BIL
from .db import connect
from .core.data import get_ohlcv
from .core.wyckoff import analyse
from .core.foreign import net_sum
from .core import fundamentals as fund
from .core import rank as rank_mod, topbook
from .backtest import HISTORY, _window, _liq, add_breadth, lights
from .portfolio_bt import metrics, PERIODS as BOOK_PERIODS
from .universe import universe, listing, INDEX
from . import health

MIN_E = 10                      # tháng có ít mã được xếp hơn: không tính IC
PERIODS = (("2019–23", lambda d: d < "2024"), ("2024–26", lambda d: d >= "2024"), ("Tất cả", lambda d: True))


def fwd(R, i, hold):
    """Lợi nhuận % từ giá mở cửa phiên sau phiên chấm (i+1) tới giá đóng cửa phiên i+hold; None nếu chưa đủ dữ liệu."""
    if i + hold >= len(R) or i + 1 >= len(R) or not R[i + 1]["o"]:
        return None
    return round((R[i + hold]["c"] / R[i + 1]["o"] - 1) * 100, 2)


def _ranks(xs):
    """Hạng trung bình (1..n) khi trùng giá trị."""
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    out = [0.0] * len(xs)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            out[idx[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(a, b):
    """Tương quan hạng Spearman (Pearson trên hạng trung bình); None nếu < 3 cặp hoặc một bên không đổi."""
    if len(a) < 3:
        return None
    ra, rb = _ranks(a), _ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
    return cov / (va * vb) ** 0.5 if va and vb else None


def month_starts(IDX, start, end, hold):
    """Phiên giao dịch đầu mỗi tháng (theo VNINDEX) trong [start, end], phía sau còn ≥ hold+1 phiên."""
    out, seen = [], set()
    for i, r in enumerate(IDX):
        m = r["d"][:7]
        if m in seen:
            continue
        seen.add(m)
        if start <= r["d"] <= end and i + hold + 1 < len(IDX):
            out.append(r["d"])
    return out


def collect(conn, syms, start, end, hold=20, log=print):
    """Các lượt chấm: dict(date, sym, tag, excluded, eligible, dry, vol, ready, fwd20, fwd60) + {ngày: lợi nhuận
    VNINDEX}. Điểm công thức mới (total, p_dry, p_vol, p_ready) được tính theo từng tháng trong months(); công thức cũ
    (ref_total, W, T, F) chấm luôn ở đây (tự doanh trung tính vì nguồn chỉ có ~1 năm)."""
    t0 = time.time()
    IDX = get_ohlcv(conn, INDEX, HISTORY + 400, refresh=False)
    DI = [r["d"] for r in IDX]
    days = month_starts(IDX, start, end, hold)
    vni = {d: fwd(IDX, DI.index(d), hold) for d in days}
    lst, stats = listing(conn), rank_mod.plan_stats(conn)
    out = []
    for n, s in enumerate(syms, 1):
        R = get_ohlcv(conn, s, HISTORY + 400, refresh=False)
        if len(R) < 120:
            continue
        D = [r["d"] for r in R]
        floor = (lst.get(s) or {}).get("floor") or "UPCOM"
        frows = None
        for d in days:
            i = bisect.bisect_left(D, d)
            if i >= len(D) or D[i] != d or i < 119 or _liq(R, i) < MIN_LIQ_BIL:
                continue
            k = bisect.bisect_right(DI, d) - 1
            r = analyse(_window(R, D, i), _window(IDX, DI, k), floor)
            if not r:
                continue
            since = (dt.date.fromisoformat(d) - dt.timedelta(days=500)).isoformat()
            bars = R[bisect.bisect_right(D, since, 0, i):i + 1]
            if frows is None:
                frows = fund.load(conn, s)
            sc = rank_mod.score_symbol(r, bars, fund.metrics_at(frows, d), net_sum(conn, s, d, 20),
                                       net_sum(conn, s, d, 5), None, stats)
            p = sc["pillars"]
            out.append(dict(date=d, sym=s, tag=r.get("tag"), excluded=int(r.get("tag") in rank_mod.EXCLUDE_TAGS),
                            eligible=int(rank_mod.eligible(r)), **rank_mod.factors(r, bars),
                            ref_total=sc["total"], W=p["wyckoff"]["score"], T=p["tech"]["score"], F=p["flow"]["score"],
                            fwd20=fwd(R, i, hold), fwd60=fwd(R, i, 60), top=0, top_ref=0))
        if n % 100 == 0:
            log(f"  {n}/{len(syms)} mã · {len(out)} lượt chấm · {time.time() - t0:.0f} giây")
    return out, vni


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def months(picks, vni, top_n=10, formula="new"):
    """Mỗi tháng: lợi nhuận TB của top N, của nhóm xét E, mọi mã đủ thanh khoản, VNINDEX; IC Spearman giữa điểm (và
    từng thành phần) với fwd20 trong E (|E| ≥ MIN_E).
    formula='new': E = bỏ EXCLUDE_TAGS, chấm phần trăm (ghi total / p_dry / p_vol / p_ready, top=1);
    formula='old': E = mã có điểm mua, xếp theo ref_total rồi W (ghi top_ref=1); IC từng mục W/T/F."""
    by = defaultdict(list)
    for x in picks:
        if x["fwd20"] is not None:
            by[x["date"]].append(x)
    out = []
    for d in sorted(by):
        xs = by[d]
        old = formula == "old"
        E = [x for x in xs if (x["eligible"] if old else not x["excluded"])]
        if not E:
            continue
        if old:
            E.sort(key=lambda x: (-x["ref_total"], -x["W"], x["sym"]))
        else:
            for x, sc in zip(E, rank_mod.pct_scores(E)):
                x.update(total=sc["total"], p_dry=sc["dry"], p_vol=sc["vol"], p_ready=sc["ready"])
            E.sort(key=lambda x: (-x["total"], -x["p_dry"], x["sym"]))
        top = E[:top_n]
        for x in top:
            x["top_ref" if old else "top"] = 1
        ic = {}
        keys = (("ic", "ref_total"), ("ic_w", "W"), ("ic_t", "T"), ("ic_f", "F")) if old else \
            (("ic", "total"), ("ic_w", "p_dry"), ("ic_t", "p_vol"), ("ic_f", "p_ready"))
        for k, key in keys:
            ic[k] = spearman([x[key] for x in E], [x["fwd20"] for x in E]) if len(E) >= MIN_E else None
        out.append(dict(date=d, n_e=len(E), top_ret=_mean(x["fwd20"] for x in top), elig_ret=_mean(x["fwd20"] for x in E),
                        liq_ret=_mean(x["fwd20"] for x in xs), vni_ret=vni.get(d),
                        wins=sum(x["fwd20"] > 0 for x in top), n_top=len(top), **ic))
    return out


def summarize(ms, top_n, hold):
    """{giai đoạn: chỉ số} (lợi nhuận %/hold phiên, TB các tháng; beat_pct = % tháng top thắng TB mọi mã đủ thanh
    khoản; top_win = % lượt chọn lãi; ic_w / ic_t / ic_f = IC của cung cạn / biến động thấp / sẵn sàng)."""
    res = {}
    for name, f in PERIODS:
        xs = [m for m in ms if f(m["date"])]
        if not xs:
            continue
        ic = lambda k: (round(sum(m[k] for m in xs if m[k] is not None) / n, 3)
                        if (n := sum(m[k] is not None for m in xs)) else None)
        res[name] = dict(months=len(xs), top_n=top_n, hold=hold, top_ret=_mean(m["top_ret"] for m in xs),
                         elig_ret=_mean(m["elig_ret"] for m in xs), liq_ret=_mean(m["liq_ret"] for m in xs),
                         vni_ret=_mean(m["vni_ret"] for m in xs),
                         beat_pct=round(100 * sum(m["top_ret"] > m["liq_ret"] for m in xs) / len(xs), 1),
                         top_win=round(100 * sum(m["wins"] for m in xs) / max(sum(m["n_top"] for m in xs), 1), 1),
                         ic=ic("ic"), ic_w=ic("ic_w"), ic_t=ic("ic_t"), ic_f=ic("ic_f"))
    return res


COLS = ("months", "top_n", "hold", "top_ret", "elig_ret", "liq_ret", "vni_ret", "beat_pct", "top_win", "ic", "ic_w", "ic_t", "ic_f")


def save(conn, res, table="rank_bt"):
    conn.execute(f"DELETE FROM {table}")
    conn.executemany(f"INSERT INTO {table}(period,{','.join(COLS)},updated) VALUES (?,{','.join('?' * len(COLS))},"
                     "date('now','localtime'))", [(k, *(v[c] for c in COLS)) for k, v in res.items()])
    conn.commit()


def print_report(res, hold, top_n, old=False):
    f = lambda x, d=2: "–" if x is None else f"{x:+.{d}f}"
    print(f"\n{'CÔNG THỨC CŨ (3 mục, chỉ mã có điểm mua)' if old else 'CÔNG THỨC MỚI (cung cạn · biến động thấp · sẵn sàng)'}"
          f" · lợi nhuận TB {hold} phiên (%, chưa trừ phí), mua giá mở cửa phiên sau ngày chấm đầu tháng:")
    print(f"{'giai đoạn':<10}{'tháng':>6}{'top' + str(top_n):>8}{'có ĐM' if old else 'nhóm xếp':>9}{'đủ TK':>8}{'VNI':>8}"
          f"{'thắng%':>8}{'lãi%':>7}{'IC':>8}" + (f"{'IC W':>8}{'IC T':>8}{'IC F':>8}" if old else
                                                f"{'IC cạn':>8}{'IC b.đ':>8}{'IC s.s':>8}"))
    for k, v in res.items():
        print(f"{k:<10}{v['months']:>6}{f(v['top_ret']):>8}{f(v['elig_ret']):>9}{f(v['liq_ret']):>8}{f(v['vni_ret']):>8}"
              f"{v['beat_pct']:>8.0f}{v['top_win']:>7.0f}{f(v['ic'], 3):>8}{f(v['ic_w'], 3):>8}{f(v['ic_t'], 3):>8}"
              f"{f(v['ic_f'], 3):>8}")
    if not old:
        print("nhóm xếp = mã đủ thanh khoản trừ B/C, SOS hỏng, dưới hỗ trợ · có ĐM = mã có điểm mua · thắng% = % số tháng "
              "top thắng TB mọi mã đủ thanh khoản · lãi% = % lượt chọn có lời · IC = tương quan hạng điểm với lợi nhuận "
              "(> 0,05 là có ích). Có lợi thế khi top > đủ TK ở CẢ 2019–23 lẫn 2024–26.")


# ---------------------------------------------------------------- Sổ Top 10 trên lịch sử
WORKERS, N_RAND = 6, 12
BOOK_COLS = ("period", "name", "cagr", "lo", "hi", "mdd", "n", "win", "avg", "avg_win", "avg_loss", "days")


def snaps(job):
    """job = (danh sách mã, ngày đầu), chạy trong tiến trình riêng. Mọi phiên đủ thanh khoản, chỉ dùng dữ liệu tới phiên đó:
    [(phiên, mã, có được xếp, factors)] + số mã trên MA50 / đủ thanh khoản mỗi phiên (cộng các nhóm lại để tính đèn)."""
    syms, start = job
    conn = connect(init=False)
    IDX, lst = get_ohlcv(conn, INDEX, HISTORY + 400, refresh=False), listing(conn)
    DI, out, up, tot = [r["d"] for r in IDX], [], defaultdict(int), defaultdict(int)
    for s in syms:
        R = get_ohlcv(conn, s, HISTORY + 400, refresh=False)
        add_breadth(R, up, tot)
        D, floor = [r["d"] for r in R], (lst.get(s) or {}).get("floor") or "UPCOM"
        for i in range(max(bisect.bisect_left(D, start), 119), len(R)):
            if _liq(R, i) < MIN_LIQ_BIL:
                continue
            W = _window(R, D, i)
            r = analyse(W, _window(IDX, DI, bisect.bisect_right(DI, D[i]) - 1), floor)
            if r:
                out.append((D[i], s, r.get("tag") not in rank_mod.EXCLUDE_TAGS, rank_mod.factors(r, W)))
    return out, dict(up), dict(tot)


def book(conn, parts, start) -> list[dict]:
    """Chạy topbook.replay trên lịch sử từ kết quả các snaps(). Sổ Top 10: TB của 5 cách chọn ngày xét trong tuần (một ngày
    có thể đẹp do may). Đối chứng: chọn mã bừa trong mọi mã đủ thanh khoản, cùng luật, N_RAND lần; và mua-giữ VNINDEX."""
    by, up, tot = defaultdict(list), defaultdict(int), defaultdict(int)
    for rows, u, t in parts:
        for d, *x in rows:
            by[d].append(x)
        for d in t:
            up[d] += u.get(d, 0); tot[d] += t[d]
    top = {}
    for d, xs in by.items():
        pool = [(s, raw) for s, ok, raw in xs if ok]
        sc = rank_mod.pct_scores([raw for _, raw in pool])
        top[d] = [s for *_, s in sorted((-x["total"], -round(x["dry"]), s) for (s, _), x in zip(pool, sc))]
    IDX = get_ohlcv(conn, INDEX, HISTORY + 400, refresh=False)
    days = [r["d"] for r in IDX if r["d"] >= start]
    light, bars = lights(IDX, up, tot), topbook.loader(conn)
    floors = {s: v.get("floor") for s, v in listing(conn).items()}
    run = lambda picks, wd: topbook.replay(days, picks, light.get, bars, floors, wd)

    def rand(seed):
        rnd = random.Random(seed)
        return lambda d: rnd.sample([x[0] for x in by[d]], min(topbook.KEEP, len(by[d])))

    out = []
    for name, runs in (("book", [run(lambda d: top.get(d, []), w) for w in range(5)]),
                       ("random", [run(rand(k), k % 5) for k in range(N_RAND)]),
                       ("vni", [dict(equity=[r["c"] for r in IDX if r["d"] >= start], trades=[])])):
        for p, a, b in BOOK_PERIODS:
            ix = [i for i, d in enumerate(days) if a <= d <= b]
            ms = [metrics([days[i] for i in ix], [r["equity"][i] for i in ix]) for r in runs]
            if not all(ms):                      # dưới 2 phiên trong giai đoạn
                continue
            cg, st = [m["cagr"] for m in ms], topbook.stats([t for r in runs for t in r["trades"] if a <= t["buy_d"] <= b])
            out.append(dict(st, period=p, name=name, cagr=round(sum(cg) / len(cg), 1), lo=min(cg), hi=max(cg),
                            mdd=round(sum(m["mdd"] for m in ms) / len(ms), 1), n=round(st["n"] / len(runs), 1)))
    return out


def save_book(conn, rows):
    conn.execute("DELETE FROM topbook_bt")
    conn.executemany(f"INSERT INTO topbook_bt({','.join(BOOK_COLS)},updated) VALUES ({','.join('?' * len(BOOK_COLS))},"
                     "date('now','localtime'))", [tuple(r[c] for c in BOOK_COLS) for r in rows])
    conn.commit()


def run_book(conn, start):
    t0, started = time.time(), health.now_vn().isoformat(timespec="seconds")
    try:
        syms, n = universe(conn), WORKERS * 4
        with ProcessPoolExecutor(WORKERS) as ex:
            parts = list(ex.map(snaps, [(syms[k::n], start) for k in range(n)]))
        rows = book(conn, parts, start)
        save_book(conn, rows)
        health.record(conn, "topbook_bt", started, "ok", dict(seconds=round(time.time() - t0)))
    except Exception as e:
        health.record(conn, "topbook_bt", started, "error", dict(error=str(e)[:500]))
        raise
    print(f"Sổ Top 10 trên lịch sử từ {start} · {time.time() - t0:.0f} giây")
    print(topbook.report(conn))


def main():
    ap = argparse.ArgumentParser(description="Kiểm chứng lịch sử Top tiềm năng")
    ap.add_argument("--from", dest="start", default="2019-06-01")
    ap.add_argument("--to", dest="end", default="9999-12-31")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--hold", type=int, default=20)
    ap.add_argument("--symbols", help="danh sách mã, mặc định toàn bộ (chỉ chạy đủ mọi mã mới ghi bảng rank_bt)")
    ap.add_argument("--daily", action="store_true", help="lấp snapshot rank_daily cho các phiên đã quét rồi thoát")
    ap.add_argument("--book", action="store_true", help="chạy Sổ Top 10 trên lịch sử, ghi bảng topbook_bt rồi thoát")
    a = ap.parse_args()
    conn = connect()
    t0 = time.time()
    if a.book:
        return run_book(conn, a.start)
    if a.daily:
        n = rank_mod.backfill_daily(conn)
        print(f"Đã lưu Top tiềm năng {n} phiên trong {time.time() - t0:.0f} giây")
        return
    started = health.now_vn().isoformat(timespec="seconds")
    try:
        syms = [s.strip().upper() for s in a.symbols.split(",")] if a.symbols else universe(conn)
        picks, vni = collect(conn, syms, a.start, a.end, a.hold)
        ms = months(picks, vni, a.top)
        res = summarize(ms, a.top, a.hold)
        res_old = summarize(months(picks, vni, a.top, "old"), a.top, a.hold)
        if not res:
            print("Không có tháng nào đủ dữ liệu (đã chạy app.backtest --backfill chưa?)")
            if not a.symbols:
                health.record(conn, "rank_bt", started, "error", dict(error="không có dữ liệu"))
            return
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"rank-bt-{dt.date.today():%Y%m%d}.csv"
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=["date", "sym", "tag", "excluded", "eligible", "dry", "vol", "ready", "total",
                                              "p_dry", "p_vol", "p_ready", "ref_total", "W", "T", "F", "fwd20", "fwd60",
                                              "top", "top_ref"])
            w.writeheader(); w.writerows(picks)
        print(f"Kiểm chứng {len(syms)} mã, {len(ms)} tháng, {len(picks)} lượt chấm · {time.time() - t0:.0f} giây")
        print_report(res, a.hold, a.top)
        print_report(res_old, a.hold, a.top, old=True)
        print(f"\nChi tiết từng lượt chấm: {path}")
        print("Giới hạn: chỉ mã đang niêm yết, chưa trừ phí và trượt giá (~1%/lần mua–bán).")
        if not a.symbols:
            save(conn, res)
            save(conn, res_old, "rank_bt_ref")
            health.record(conn, "rank_bt", started, "ok", dict(months=len(ms), picks=len(picks),
                                                                 seconds=round(time.time() - t0)))
            print("Đã lưu kết quả (thẻ Kiểm chứng lịch sử trên trang Top 10).")
    except Exception as e:
        if not a.symbols:
            health.record(conn, "rank_bt", started, "error", dict(error=str(e)[:500]))
        raise


if __name__ == "__main__":
    main()
