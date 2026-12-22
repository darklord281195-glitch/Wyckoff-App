"""Việc TRONG PHIÊN, dùng nến ngày đang chạy của VNDirect (không ghi vào DB):
1. Cảnh báo giá: mã đang giữ chạm cắt lỗ / mục tiêu, mã watchlist vào vùng mua (mốc từ lần quét cuối ngày gần nhất).
   Luật bán vẫn theo giá ĐÓNG CỬA, tin nhắn chỉ là "chú ý".
2. Tự mua thử nghiệm 14h10–14h29 (auto_buy): quét mọi mã đủ thanh khoản, phân tích lại với nến hôm nay; mã đạt
   đúng "Kịch bản mua đẹp" (good_setup) thì ghi vào sổ lệnh thử nghiệm (core/paper.py), báo Telegram và reo chuông
   trên web (/api/bell); mã sổ đang giữ thì chỉ báo, không mua thêm. Sổ này tự bán theo luật để đo điểm mua nào
   đúng / sai, không phải lệnh thật và không đụng Danh mục.
Mỗi cảnh báo / mỗi mã mua tối đa 1 lần/ngày.

  .venv\\Scripts\\python -m app.intraday --dry-run          # kiểm tra 1 lần, chỉ in
  .venv\\Scripts\\python -m app.intraday --dry-run --auto   # thử tự mua thử nghiệm ngay (không ghi, không gửi)
  .venv\\Scripts\\python -m app.intraday --loop             # 9:15–14:45 thứ 2–6, mỗi 5 phút (Task Scheduler gọi lúc 9:10)
"""
import argparse, json, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor

from .config import MIN_LIQ_BIL
from .db import connect
from .fmt import price as _p, num, pct
from .core.data import adj_factor, fetch_remote, get_ohlcv, fetch_trades
from .core.positions import simulate
from .core.wyckoff import analyse, trim
from .core.market import traffic_light
from .core.plan import BUY_KINDS, LPS_HOLD, rr_at, scaled
from .core.costs import slip_for
from .core import mcdx
from .core import paper
from .core import fundwatch
from .universe import INDEX, listing
from . import notify, health

VN = dt.timezone(dt.timedelta(hours=7))
EVERY = 300                                       # giây giữa hai lần kiểm tra
SESSIONS = ((dt.time(9, 15), dt.time(11, 30)), (dt.time(13, 0), dt.time(14, 45)))
AUTO = (dt.time(14, 10), dt.time(14, 29))         # tự mua thử nghiệm: nến ngày gần xong, kịp đặt LO trước ATC
VOL_SO_FAR = 0.85                                 # tới ~14h20 thường đã khớp 85–90% KL ngày
TURN = ("LPS", "LPS mới (vượt trần hỏng)", "LPS sâu (vượt trần hỏng)", "Backup")   # cần phiên quay đầu (đóng cửa tăng)
LIGHT_VN = {"green": "xanh", "yellow": "vàng", "red": "đỏ"}


def check(bar, stop=None, target=None, plan=None):
    """[(kind, text)] cho một nến đang chạy. stop/target: lệnh đang giữ; plan: kế hoạch mua (mã watchlist)."""
    out = []
    if stop and bar["l"] <= stop:
        out.append(("stop", f"chạm cắt lỗ {_p(stop)} (thấp nhất {_p(bar['l'])})"))
    if target and bar["h"] >= target:
        out.append(("target", f"chạm mục tiêu {_p(target)} (cao nhất {_p(bar['h'])})"))
    lo, hi = (plan or {}).get("entry_lo"), (plan or {}).get("entry_hi")
    if lo and hi and bar["l"] <= hi and bar["h"] >= lo:
        out.append(("zone", f"vào vùng mua {_p(lo)}–{_p(hi)} ({plan.get('kind')})"))
    return out


def test2(R, v20, look=15, bounce=0.05) -> tuple[bool, str]:
    """Lần test thứ 2 sau Spring/ST (người dùng chọn 05/12/2026, backtest: Spring/Test lần đầu −0,27R / −0,53R, lần 2
    −0,03R / −0,44R): đáy thấp nhất `look` phiên nằm ≥ 3 phiên trước hôm nay, sau đáy đó giá đã bật ≥ 5% với ít nhất
    một phiên tăng có KL ≥ TB20 (cầu vào), và hôm nay là nhịp lùi về, đáy vẫn cao hơn đáy Spring/ST. Trả (đạt, chi tiết)."""
    w = R[-look:]
    k = min(range(len(w)), key=lambda i: w[i]["l"])
    low, ld = w[k]["l"], f"{w[k]['d'][8:]}/{w[k]['d'][5:7]}"
    if k > len(w) - 4:
        return False, f"đáy {_p(low)} ngày {ld} mới {len(w) - 1 - k} phiên trước: đây vẫn là lần test đầu"
    mid = w[k + 1:-1]
    top = max(x["h"] for x in mid)
    up_v = any(x["c"] > y["c"] and x["v"] >= v20 for y, x in zip(w[k:-1], mid))
    txt = (f"đáy {_p(low)} ngày {ld} · bật lên {_p(top)} (+{num((top / low - 1) * 100, 1)}%) · "
           f"{'có' if up_v else 'chưa có'} phiên tăng KL ≥ TB20")
    return top >= low * (1 + bounce) and up_v, txt


def checklist(plan: dict | None, R: list[dict], res: float | None = None, full_day: bool = False) -> list[dict]:
    """Từng điều kiện của "Kịch bản mua đẹp" (luật skill wyckoff) với nến hôm nay R[-1], theo thứ tự kiểm tra:
    [dict(key, label, ok, detail, why)]; ok = True / False / None (không áp dụng cho loại kế hoạch này);
    why = lý do không đạt (good_setup báo mục False đầu tiên). Một nguồn luật cho tự mua thử nghiệm và bảng kiểm tra."""
    p, items = plan or {}, []

    def add(key, label, ok, detail, why="", advisory=False):
        items.append(dict(key=key, label=label, ok=ok, detail=detail, why=why, advisory=advisory))

    has = p.get("kind") in BUY_KINDS and bool(p.get("entry_lo"))
    add("plan", "Kế hoạch có điểm mua", has, p.get("kind") or "–", f"kế hoạch {p.get('kind') or '–'} không có điểm mua")
    if not has:
        return items
    b, y = R[-1], R[-2]
    v20 = sum(x["v"] for x in R[-21:-1]) / 20
    lo, hi = p["entry_lo"], p["entry_hi"]
    add("zone", "Giá trong vùng mua", lo <= b["c"] <= hi,
        f"giá {_p(b['c'])} · vùng {_p(lo)}–{_p(hi)}" + (" · đã vượt cận trên: không mua đuổi" if b["c"] > hi else
                                                     " · chưa về tới vùng" if b["c"] < lo else ""),
        f"giá {_p(b['c'])} ngoài vùng mua {_p(lo)}–{_p(hi)}")
    rr = rr_at(p, b["c"])
    if rr is None:
        add("rr", "Lời/lỗ ≥ 2", False, "chưa tính được", "giá đã dưới cắt lỗ hoặc kế hoạch chưa có mục tiêu")
    else:
        add("rr", "Lời/lỗ ≥ 2", rr >= 2, f"lời/lỗ {num(rr, 1)} nếu mua ở {_p(b['c'])}", f"lời/lỗ {num(rr, 1)} < 2")
    rng = b["h"] - b["l"]
    # nến không biên độ: đứng giá trần (tăng) thì coi là đỉnh phiên, đứng giá sàn (giảm, sàn trắng) là đáy phiên
    pos = (b["c"] - b["l"]) / rng if rng > 0 else (1.0 if b["c"] >= y["c"] else 0.0)
    add("upper", "Giá ở nửa trên biên độ phiên", pos >= 0.5,
        f"{round(pos * 100)}% biên độ (thấp {_p(b['l'])} – cao {_p(b['h'])})", "giá ở nửa dưới biên độ phiên")
    if p["kind"] in TURN:
        add("turn", "Phiên quay đầu (giá tăng so với hôm qua)", b["c"] > y["c"], f"hôm qua {_p(y['c'])} → {_p(b['c'])}",
            "chưa phải phiên quay đầu (giá chưa tăng so với hôm qua)")
    else:
        add("turn", "Phiên quay đầu", None, f"không cần với {p['kind']}")
    vx = b["v"] / v20 if v20 else 9
    vol = f"KL x{num(vx, 2)} TB20 ({num(b['v'], 2)} / {num(v20, 2)} triệu cp)"
    # ngưỡng KL: lúc 14h10–14h29 đã khớp ~85–90% KL ngày -> 0,85 lần TB20; phiên đã đóng (KL cả ngày) -> 1 lần TB20
    lim = 1.0 if full_day else VOL_SO_FAR
    now_txt = "cả ngày" if full_day else "lúc này"
    if p["kind"] == "Phá trần (SOS)":
        add("above", "Giá trên trần", not res or b["c"] > res, f"trần {_p(res)}" if res else "–",
            f"chưa vượt trần {_p(res)}" if res else "")
        add("vol", f"KL {now_txt} ≥ x{num(lim * 1.5, 2)} TB20 (phiên phá trần)", vx >= lim * 1.5, vol,
            f"KL x{num(vx, 2)} chưa đủ lớn cho phiên phá trần")
    else:
        add("vol", f"KL {now_txt} < x{num(lim, 2)} TB20 (cung cạn)", vx < lim, vol,
            f"KL x{num(vx, 2)} đã cao (cần dưới x{num(lim, 2)} {now_txt})")
    if p.get("selloff"):          # sau phiên bán mạnh: cần 2 phiên lùi liên tiếp KL < TB20 (2 phiên cuối, tính cả hôm nay)
        after = [x for x in R if x["d"] > p["selloff"]]
        ok = len(after) >= 2 and all(x["v"] < v20 for x in after[-2:])
        sd = f"{p['selloff'][8:]}/{p['selloff'][5:7]}"
        add("selloff", "Đủ 2 phiên lùi KL thấp sau phiên bán mạnh", ok,
            f"bán mạnh {sd} · sau đó {len(after)} phiên, {sum(x['v'] < v20 for x in after)} phiên KL dưới TB20",
            f"vừa bán mạnh {sd}, chưa đủ 2 phiên lùi KL thấp")
    else:
        add("selloff", "Không vừa có phiên bán mạnh", None, "không có phiên bán mạnh chưa cạn cung")
    if p["kind"] in TURN:         # luật skill Pha D: nhịp lùi giữ đáy ≥ LPS_HOLD phiên rồi mới mua ở phiên quay đầu
        # shortcut: đáy nhịp lùi = đáy thấp nhất 10 phiên gần nhất (ước lượng); cần chính xác thì truyền lps_age từ analyse
        w = R[-10:]
        low = min(x["l"] for x in w)
        k = max(i for i, x in enumerate(w) if x["l"] == low)
        age = len(w) - 1 - k
        add("hold", f"Giữ đáy nhịp lùi ≥ {LPS_HOLD} phiên", age >= LPS_HOLD,
            f"đáy {_p(low)} ngày {w[k]['d'][8:]}/{w[k]['d'][5:7]}, đã giữ {age} phiên",
            f"mới giữ đáy {age} phiên, cần ≥ {LPS_HOLD}")
    else:
        add("hold", "Giữ đáy nhịp lùi", None, f"không cần với {p['kind']}")
    if p["kind"] == "Spring/Test":
        ok2, txt = test2(R, v20)
        add("test2", "Lần test thứ 2 (sau nhịp bật ≥ 5% có KL ≥ TB20)", ok2, txt,
            "chưa phải lần test thứ 2: chờ giá bật lên có KL rồi lùi lại, đáy cao hơn đáy Spring/ST")
    else:
        add("test2", "Lần test thứ 2", None, f"không cần với {p['kind']}")
    # hai mục sau chỉ tham khảo (advisory): luật skill nhưng backtest 13/12/2026 không cải thiện (KL nhích lên +0,01 / −0,01R)
    # hoặc kém hơn (lùi ≤ 50%: −0,03 / −0,09R, bỏ gần nửa số lệnh); người dùng chọn giữ để xem, không chặn tự mua
    if p["kind"] in TURN:         # luật skill: phiên quay đầu có KL nhích lên (lúc 14h10 mới khớp ~85% KL ngày)
        k = 1.0 if full_day else VOL_SO_FAR
        add("turnvol", "Phiên quay đầu có KL nhích lên so với hôm qua (tham khảo)", b["v"] >= y["v"] * k,
            f"KL {num(b['v'], 2)} / hôm qua {num(y['v'], 2)} triệu cp" + ("" if full_day else f" (cần ≥ x{num(k, 2)})"),
            "KL chưa nhích lên so với hôm qua", advisory=True)
    else:
        add("turnvol", "KL nhích lên", None, f"không cần với {p['kind']}")
    leg = p.get("sos_leg")
    if p["kind"] == "LPS" and leg:
        add("retrace", "Nhịp lùi ≤ 50% nhịp SOS (tham khảo)", leg["retrace"] <= 0.5,
            f"nhịp SOS {_p(leg['base'])} → {_p(leg['top'])}, đã lùi {round(leg['retrace'] * 100)}%",
            f"lùi {round(leg['retrace'] * 100)}% nhịp SOS (quá 50%): cầu yếu, LPS kém tin cậy", advisory=True)
    else:
        add("retrace", "Nhịp lùi ≤ 50% nhịp SOS", None, "không áp dụng" if p["kind"] == "LPS" else f"không cần với {p['kind']}")
    # MCDX chỉ tham khảo (advisory: không chặn kết luận, không tính vào good_setup): backtest cho thấy mua khi banker 0%
    # kém nhất ở cả 2019–23 và 2024–26, nhưng lọc thêm trong các lệnh luật đã giữ thì chưa ổn định
    m = mcdx.last([x["c"] for x in R])
    if m:
        add("mcdx", "MCDX: có đỏ (xu hướng dài hạn tăng)", m["banker"] > 0,
            f"{m['label']} · banker {num(m['banker'], 0)}% · hot money {num(m['hot'], 0)}%",
            "banker 0%: xu hướng dài hạn chưa tăng (backtest: mua lúc này kém nhất)", advisory=True)
    return items


def good_setup(plan: dict | None, R: list[dict], res: float | None = None) -> tuple[bool, str]:
    """Mã có đạt "Kịch bản mua đẹp" ngay lúc này không (luật của skill wyckoff). R[-1] = nến hôm nay đang chạy.
    Trả (đạt?, lý do không đạt / mô tả ngắn khi đạt)."""
    bad = next((x for x in checklist(plan, R, res) if x["ok"] is False and not x.get("advisory")), None)
    if bad:
        return False, bad["why"]
    v20 = sum(x["v"] for x in R[-21:-1]) / 20
    vx = R[-1]["v"] / v20 if v20 else 9
    return True, f"{plan['kind']} · KL x{num(vx, 1)} · lời/lỗ {num(rr_at(plan, R[-1]['c']), 1)}"


def verdict(items: list[dict], light: str | None, price: float, plan: dict | None) -> tuple[str, str]:
    """Kết luận bảng kiểm tra: (mã, câu). no = không vào (không có điểm mua, lời/lỗ < 2, đã vượt cận trên vùng mua);
    wait = chờ (điều kiện còn lại chưa đạt); red = đạt nhưng đèn đỏ (luật rủi ro: không mở lệnh mới);
    half = nên vào, ½ rủi ro (đèn vàng); buy = nên vào."""
    p = plan or {}
    bad = [x for x in items if x["ok"] is False and not x.get("advisory")]
    hard = [x for x in bad if x["key"] in ("plan", "rr") or (x["key"] == "zone" and price > (p.get("entry_hi") or 0))]
    if hard:
        return "no", "Không vào: " + hard[0]["why"]
    if bad:
        return "wait", "Chờ: " + bad[0]["why"]
    if light == "red":
        return "red", "Đạt kịch bản mua đẹp, nhưng đèn đỏ: không mở lệnh mới (luật rủi ro theo đèn)"
    if light == "yellow":
        return "half", "Nên vào bước 1, với ½ mức rủi ro (đèn vàng)"
    return "buy", "Nên vào bước 1 (mua 1/3)"


TAPE_BUY_MIN = 40           # khớp lệnh: mua chủ động dưới 40% = bên bán đang chủ động
TAPE_BIG_NET = -0.15        # lệnh lớn bán ròng quá 15% tổng KL khớp = đang bị xả


def tape_item(s: dict | None) -> dict:
    """Mục "Khớp lệnh không bị xả" cho bảng kiểm tra (chỉ bảng kiểm tra, không vào good_setup / sổ thử nghiệm):
    chưa kiểm chứng bằng backtest vì nguồn khớp lệnh chỉ có hôm nay. s = data.summarize_trades(...) hoặc None (lỗi nguồn)."""
    label = "Khớp lệnh không bị xả (chưa kiểm chứng)"
    if not s or not s["n"] or s["buy_pct"] is None:
        return dict(key="tape", label=label, ok=None, detail="chưa có dữ liệu khớp lệnh hôm nay" if s else
                    "không lấy được khớp lệnh", why="", advisory=False)
    net = (s["big_buy"] - s["big_sell"]) / s["total"] if s["total"] else 0
    ok = s["buy_pct"] >= TAPE_BUY_MIN and net >= TAPE_BIG_NET
    big = f"lệnh lớn mua {num(s['big_buy'] / 1e6, 2)} / bán {num(s['big_sell'] / 1e6, 2)} triệu cp"
    return dict(key="tape", label=label, ok=ok, detail=f"mua chủ động {s['buy_pct']}% · {big}", advisory=False,
                why=f"khớp lệnh nghiêng về bán (mua chủ động {s['buy_pct']}%, {big})")


def live_check(conn, sym: str, fetch=fetch_remote, now: dt.datetime | None = None, trades=fetch_trades) -> dict:
    """Bảng kiểm tra trước khi mua cho một mã: nến hôm nay đang chạy (ngoài giờ: nến ngày gần nhất) của mã và VNINDEX,
    phân tích lại như auto_buy, rồi checklist + kết luận. Lỗi mạng -> RuntimeError."""
    now = now or dt.datetime.now(VN)
    sym = sym.upper()
    bars, ibars = fetch(sym, 7), fetch(INDEX, 7)
    if not bars or not ibars:
        raise RuntimeError(f"{sym}: chưa lấy được nến hôm nay")
    bar = bars[-1]
    row = conn.execute("SELECT data FROM scan_results WHERE sym=? AND date<=? ORDER BY date DESC LIMIT 1",
                       (INDEX, bar["d"])).fetchone()
    breadth = (json.loads(row[0]) or {}).get("breadth") if row else None
    IDX = trim(_with_today(conn, INDEX, ibars, 600))
    light = traffic_light(analyse(IDX), breadth)["light"]
    R = _with_today(conn, sym, bars)
    if len(R) < 120:
        raise RuntimeError(f"{sym}: chưa đủ dữ liệu lịch sử")
    a = analyse(trim(R), IDX, (listing(conn).get(sym) or {}).get("floor") or "UPCOM") or {}
    p = a.get("plan") or {}
    today = now.date().isoformat()
    t = now.time()
    live = bar["d"] == today and now.weekday() < 5 and dt.time(9, 0) <= t <= dt.time(14, 45)
    items = checklist(p, R, (a.get("range") or {}).get("res"), full_day=not live)   # phiên đã đóng: so KL cả ngày
    if items[0]["ok"] and bar["d"] == today:      # khớp lệnh của nguồn chỉ có hôm nay
        try:
            tape = trades(sym)
        except Exception:                         # nguồn không chính thức lỗi: bỏ qua mục này, không chặn kết luận
            tape = None
        items.append(tape_item(tape))
    code, text = verdict(items, light, bar["c"], p)
    note = ("Phiên đang chạy: KL so với TB20 chỉ chuẩn trong 14h10–14h29 (lúc đó đã khớp ~85–90% KL ngày)."
            if live and not AUTO[0] <= t <= AUTO[1] else
            "Đúng giờ đặt lệnh: đặt LO 14h15–14h29; giá ATC có thể khác lúc này." if live else
            f"Phiên {bar['d'][8:]}/{bar['d'][5:7]} đã đóng: kết quả theo giá đóng cửa, để chuẩn bị cho phiên tới.")
    note = f"{note} {paper.history_line(conn)}".rstrip()
    return dict(sym=sym, at=f"{now:%H:%M}", d=bar["d"], live=live, price=bar["c"],
                chg=round((bar["c"] / R[-2]["c"] - 1) * 100, 2) if len(R) > 1 and R[-2]["c"] else None,
                light=light, kind=p.get("kind"), entry_lo=p.get("entry_lo"), entry_hi=p.get("entry_hi"), stop=p.get("stop"),
                rr=rr_at(p, bar["c"]), t1=(p.get("targets") or [{}])[0].get("price"), items=items, verdict=code, text=text, note=note)


def _today_bars(syms, today, fetch, workers=6):
    """{mã: nến 7 ngày gần nhất, cuối là hôm nay} tải song song; mã lỗi mạng / chưa có nến hôm nay thì bỏ qua."""
    def job(s):
        try:
            bars = fetch(s, 7)
        except Exception:
            return s, None
        return s, bars if bars and bars[-1]["d"] == today else None
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return {s: b for s, b in ex.map(job, syms) if b}


def _with_today(conn, sym, bars, days=500):
    """Lịch sử trong DB + nến hôm nay (bars[-1]). Ngày GDKHQ nguồn đã điều chỉnh giá các phiên trước còn DB đợi lần quét 15h30:
    đưa lịch sử về cùng thang giá với hôm nay."""
    H = [x for x in get_ohlcv(conn, sym, days, refresh=False) if x["d"] < bars[-1]["d"]]
    k = adj_factor(bars, H[-1] if H else None)
    return (H if k == 1 else [dict(x, **{f: x[f] * k for f in "ohlc"}) for x in H]) + [bars[-1]]


def _tape(sym, trades):
    """Tóm tắt khớp lệnh lúc mua để lưu vào sổ (không có danh sách lệnh); nguồn lỗi thì None, không chặn việc mua."""
    try:
        x = trades(sym)
    except Exception:
        return None
    return {k: x.get(k) for k in ("at", "n", "total", "buy", "sell", "buy_pct", "delta", "big_buy", "big_sell")} if x else None


def auto_buy(conn, dry_run=False, log=print, fetch=fetch_remote, now=None, trades=fetch_trades):
    """Quét mọi mã đủ thanh khoản với nến hôm nay; mã đạt good_setup thì ghi vào sổ lệnh thử nghiệm (core/paper)
    ở giá lúc kiểm tra và báo (📒); mã sổ đang giữ thì chỉ báo (🔔). Không đụng Danh mục thật. Trả các dòng đã báo."""
    now = now or dt.datetime.now(VN)
    today = now.date().isoformat()
    last = conn.execute("SELECT max(date) FROM scan_results WHERE date<?", (today,)).fetchone()[0]
    if not last:
        return []
    held = paper.open_syms(conn)              # mã đang có lệnh thử nghiệm chưa bán hết: vẫn báo, không mua chồng
    done = {r[0] for r in conn.execute("SELECT sym FROM intraday_alerts WHERE date=? AND kind='buy'", (today,))}
    idx_prev, cands, liq = None, [], {}
    for sym, data in conn.execute("SELECT sym, data FROM scan_results WHERE date=?", (last,)).fetchall():
        d = json.loads(data)
        if sym == INDEX:
            idx_prev = d
        elif d and (d.get("liq") or 0) >= MIN_LIQ_BIL and sym not in done:
            cands.append(sym); liq[sym] = d["liq"]
    bars = _today_bars(cands + [INDEX], today, fetch)
    if INDEX not in bars:
        log("Chưa có nến VNINDEX hôm nay: bỏ qua tự mua thử nghiệm")
        return []
    IDX = trim(_with_today(conn, INDEX, bars[INDEX], 600))
    light = traffic_light(analyse(IDX), (idx_prev or {}).get("breadth"))["light"]
    lst = listing(conn)
    hits = []
    for s in cands:
        if s not in bars:
            continue
        R = _with_today(conn, s, bars[s])
        if len(R) < 120:
            continue
        try:
            a = analyse(trim(R), IDX, (lst.get(s) or {}).get("floor") or "UPCOM")
        except Exception as e:                    # một mã lỗi không được chặn cả lượt quét
            log(f"{s}: {e}")
            continue
        p = (a or {}).get("plan")
        ok, why = good_setup(p, R, ((a or {}).get("range") or {}).get("res"))
        if ok:
            hits.append((s, R, p, why))
    if not hits:
        return []
    at = f"{now:%H:%M}"
    rows, lines = [], []
    for sym, R, p, why in sorted(hits, key=lambda h: -rr_at(h[2], h[1][-1]["c"])):
        b = R[-1]
        rng = b["h"] - b["l"]
        v20 = sum(x["v"] for x in R[-21:-1]) / 20
        rows.append(dict(d=today, at=at, sym=sym, kind=p["kind"], entry_px=b["c"], stop=p["stop"],
                         targets=[t["price"] for t in p.get("targets", [])], light=light, rr=rr_at(p, b["c"]),
                         vx=round(b["v"] / v20, 2) if v20 else None,
                         close_pos=round((b["c"] - b["l"]) / rng, 2) if rng > 0 else 1.0, why=why, plan=p,
                         slip=slip_for(b["c"], liq.get(sym), (lst.get(sym) or {}).get("floor")), tape=_tape(sym, trades)))
        lines.append(f"{'🔔' if sym in held else '📒'} {sym} {_p(b['c'])} · {why} · vùng {_p(p['entry_lo'])}–{_p(p['entry_hi'])} · "
                     f"cắt lỗ {_p(p['stop'])} ({pct((p['stop'] / b['c'] - 1) * 100)})"
                     + (f" · T1 {_p(p['targets'][0]['price'])}" if p.get("targets") else "")
                     + (" · sổ thử nghiệm đang giữ" if sym in held else "")
                     + f" · đèn {LIGHT_VN.get(light, '?')}")          # đèn luôn ở cuối: chuông trên web lấy ra làm tiêu đề
    if not dry_run:
        paper.record(conn, [r for r in rows if r["sym"] not in held])
        conn.executemany("INSERT OR IGNORE INTO intraday_alerts(date, sym, kind, text, at) VALUES (?,?,?,?,?)",
                         [(today, r["sym"], "buy", t, at) for r, t in zip(rows, lines)])
        conn.commit()
    msg = "\n".join([f"🔔 Đạt kịch bản mua đẹp lúc {at} (📒 = app mua thử vào sổ, sẽ tự bán theo luật; không phải lệnh thật):", *lines,
                     paper.history_line(conn)]).rstrip()
    log(msg)
    if not dry_run and notify.enabled():
        notify.send_text(msg)
    return lines


def burst_alert(conn, dry_run=False, log=print, fetch=fetch_remote, now=None):
    """14h10–14h29: mã cơ bản tốt (theo lần quét gần nhất) đang bùng nổ ngay hôm nay sau nền hẹp (fundwatch.burst,
    KL đã khớp ≥ 2 × TB20). Báo Telegram 1 lần/ngày/mã. Chỉ là chú ý, không ghi sổ thử nghiệm."""
    now = now or dt.datetime.now(VN)
    today = now.date().isoformat()
    last = conn.execute("SELECT max(date) FROM scan_results WHERE date<?", (today,)).fetchone()[0]
    if not last:
        return []
    done = {r[0] for r in conn.execute("SELECT sym FROM intraday_alerts WHERE date=? AND kind='burst'", (today,))}
    syms = {s: v for s, v in fundwatch.good_syms(conn, last).items() if s not in done}
    lines = []
    for s, b in _today_bars(list(syms), today, fetch).items():
        x = fundwatch.burst(_with_today(conn, s, b), live=True)
        if x:
            lines.append(fundwatch.burst_line(s, x, syms[s]))
    if not lines:
        return []
    msg = (f"💎 Cơ bản tốt bùng nổ hôm nay {now:%H:%M} (KL đã khớp, phiên chưa xong):\n" + "\n".join(lines)
           + "\nNgày SOS mua đuổi rủi ro: nếu vào chỉ thăm dò ≤ 1/3, cắt lỗ dưới đỉnh nền; điểm mua đẹp là nhịp lùi KL thấp sau đó.")
    log(msg)
    if not dry_run:
        conn.executemany("INSERT OR IGNORE INTO intraday_alerts(date, sym, kind, text, at) VALUES (?,?,?,?,?)",
                         [(today, l.split()[1], "burst", l, f"{now:%H:%M}") for l in lines])
        conn.commit()
        if notify.enabled():
            notify.send_text(msg)
    return lines


def run_once(conn, dry_run=False, log=print):
    today = dt.datetime.now(VN).date().isoformat()
    held = {}
    for p in conn.execute("SELECT * FROM positions WHERE status='open'"):
        held.setdefault(p["sym"], []).append(dict(p, targets=json.loads(p["targets"] or "[]")))
    syms = sorted(set(held) | {r[0] for r in conn.execute("SELECT sym FROM watchlist")})
    lines = []
    for s in syms:
        try:
            bars = fetch_remote(s, 7)
        except Exception as e:
            log(f"{s}: {e}"); continue
        if not bars or bars[-1]["d"] != today:
            continue                              # chưa có nến hôm nay (ngoài giờ / ngày nghỉ)
        bar, alerts = bars[-1], []
        if s in held:
            hist = get_ohlcv(conn, s, 4000, refresh=False)
            for p in held[s]:
                past = [b for b in hist if p["entry_d"] <= b["d"] < today]
                if not past:                      # mua ngay hôm nay: chưa có gì để tính lại, dùng mốc gốc
                    alerts += check(bar, stop=p["stop"], target=(p["targets"] or [None])[0]); continue
                st, k = simulate(p["entry_px"], p["stop"], p["targets"], past), adj_factor(bars, past[-1])
                if st["open"]:
                    alerts += check(bar, stop=st["stop"] * k, target=st["next"] and st["next"] * k)
        else:
            row = conn.execute("SELECT data FROM scan_results WHERE sym=? ORDER BY date DESC LIMIT 1", (s,)).fetchone()
            data = json.loads(row[0]) if row else {}
            plan = data.get("plan")
            if plan and plan.get("entry_lo"):            # "Không vào" / "Chờ (Pha B)" chưa có vùng mua
                alerts += check(bar, plan=scaled(plan, adj_factor(bars, data)))
        for kind, text in dict(alerts).items():    # nhiều lệnh cùng mã: mỗi loại 1 dòng
            icon = {"stop": "⛔", "target": "💰", "zone": "🎯"}[kind]
            line = f"{icon} {s} {_p(bar['c'])} · {text}"
            if dry_run or conn.execute("INSERT OR IGNORE INTO intraday_alerts(date, sym, kind, text, at) VALUES (?,?,?,?,?)",
                                       (today, s, kind, line, f"{dt.datetime.now(VN):%H:%M}")).rowcount:
                lines.append(line)
    conn.commit()
    if lines:
        msg = (f"⏰ Trong phiên {dt.datetime.now(VN):%H:%M} – chú ý, chưa phải lệnh:\n" + "\n".join(lines) +
               "\nLuật bán theo giá đóng cửa: chờ hết phiên rồi mới quyết định cắt lỗ.")
        log(msg)
        if not dry_run and notify.enabled():
            notify.send_text(msg)
    return lines


def in_session(now):
    return now.weekday() < 5 and any(a <= now.time() <= b for a, b in SESSIONS)


def in_auto(now):
    return now.weekday() < 5 and AUTO[0] <= now.time() <= AUTO[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--auto", action="store_true", help="chạy tự mua thử nghiệm ngay, không chờ 14h10")
    ap.add_argument("--only-auto", action="store_true",
                    help="chỉ tự mua thử nghiệm 14h10–14h29, không cảnh báo giá (Task Scheduler gọi lúc 14:05)")
    a = ap.parse_args()
    conn = connect()
    if not a.loop:
        if not a.only_auto:
            run_once(conn, a.dry_run) or print("Không có cảnh báo.")
        if a.auto or in_auto(dt.datetime.now(VN)):
            auto_buy(conn, a.dry_run) or print("Không có mã đạt kịch bản mua đẹp.")
            burst_alert(conn, a.dry_run) or print("Không có mã cơ bản tốt bùng nổ.")
        return
    end = AUTO[1] if a.only_auto else SESSIONS[-1][1]
    while dt.datetime.now(VN).time() < end:
        now = dt.datetime.now(VN)
        if in_session(now):
            jobs = () if a.only_auto else (run_once,)
            for job in jobs + ((auto_buy, burst_alert) if in_auto(now) else ()):
                started = now.isoformat(timespec="seconds")
                try:
                    out = job(conn, a.dry_run)
                    if job is auto_buy and not a.dry_run:      # trang Hệ thống: hôm nay tự mua thử nghiệm đã chạy chưa
                        health.record(conn, "auto_buy", started, "ok", dict(hits=len(out or [])))
                except Exception as e:            # mạng lỗi một lần không được làm dừng cả ngày
                    print("Lỗi:", e)
                    if job is auto_buy and not a.dry_run:
                        health.record(conn, "auto_buy", started, "error", dict(error=str(e)[:300]))
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
