"""Sổ Top 10: sổ giấy mua theo bảng xếp hạng (core/rank.py) rồi giữ khoảng 3 tháng, chạy song song với sổ lệnh thử
nghiệm (core/paper.py) để so. Không có lệnh thật, không đụng Danh mục.

Luật (người dùng duyệt 22/12/2026, kiểm chứng: python -m app.rank_bt --book):
- Mỗi thứ 6 sau lần quét: còn chỗ (SLOTS mã, mỗi mã 1/SLOTS vốn) và đèn không đỏ thì mua mã hạng cao nhất chưa có, trong
  KEEP hạng đầu. Thứ 6 nghỉ lễ thì bỏ qua tuần đó.
- Giữ đủ HOLD phiên: còn trong KEEP hạng đầu thì giữ thêm HOLD phiên nữa, không thì bán.
- Đóng cửa thấp hơn giá mua STOP: bán. Lịch sử cho thấy mức này làm giảm nhẹ lợi nhuận; vẫn giữ vì dữ liệu chỉ có mã đang
  niêm yết nên không thấy được rủi ro một mã sập hẳn.
- Mọi lệnh khớp ở giá mở cửa phiên sau, trừ phí, thuế và trượt giá.

Không lưu lệnh: mỗi lần xem chạy lại từ thứ hạng và màu đèn đã lưu lúc quét (rank_daily) và giá, nên không sửa được quá khứ.
"""
import datetime as dt
from functools import lru_cache

from ..fmt import num, pct
from . import rank
from .costs import BUY_FEE, SELL_FEE, slip_for
from .data import get_ohlcv
from .limits import locked
from .positions import SETTLE

START = "2026-12-25"            # thứ 6 đầu tiên sau khi chốt luật: chỉ tính từ đây mới là kiểm chứng ngoài mẫu
SLOTS, HOLD, KEEP, STOP, WEEKDAY = 10, 60, 20, 0.20, 4
MIN_CLOSED = 20                 # ít lệnh đã bán hơn: chưa kết luận


def loader(conn):
    """bars(mã) -> (nến, {ngày: chỉ số}), đọc DB một lần mỗi mã."""
    @lru_cache(None)
    def bars(s):
        R = get_ohlcv(conn, s, 4000, refresh=False)
        return R, {r["d"]: i for i, r in enumerate(R)}
    return bars


def replay(days, picks, light, bars, floors, weekday=WEEKDAY) -> dict:
    """Chạy luật qua các phiên `days` (tăng dần). picks(d) -> mã theo hạng; light(d) -> màu đèn; bars như loader();
    floors: {mã: sàn}. Trả equity (vốn cuối mỗi phiên, bắt đầu 1), trades (đã bán), held (đang giữ), todo (việc phiên sau)."""
    def fill(s, d, stuck):
        """(giá mở cửa, trượt giá) nếu khớp được. None: không giao dịch, hoặc trần trắng (mua) / sàn trắng (bán)."""
        R, ix = bars(s)
        i = ix.get(d)
        if not i or locked(R[i], R[i - 1]["c"], floors.get(s)) == stuck:
            return None
        w = R[max(0, i - 20):i]
        return R[i]["o"], slip_for(R[i]["o"], sum(x["v"] for x in w) / len(w) * R[i - 1]["c"], floors.get(s))

    cash, held, trades, equity, sell, buy = 1.0, {}, [], [], {}, []
    value = lambda: cash + sum(p["q"] * p["last"] for p in held.values())
    for k, d in enumerate(days):
        # 1) khớp việc đã chốt cuối phiên trước; tiền bán dùng mua ngay
        # shortcut: tiền bán thật về T+2; giữ ~60 phiên nên chênh không đáng kể, cần chính xác thì hoãn mua 2 phiên
        late = {}
        for s, why in sell.items():
            f, p = fill(s, d, "dn"), held[s]
            if not f:
                late[s] = why
                continue
            got = p["q"] * f[0] * (1 - SELL_FEE - f[1])
            cash += got
            trades.append(dict(sym=s, buy_d=p["d"], buy_px=p["px"], sell_d=d, sell_px=f[0], why=why, days=k - p["k"],
                               ret=round((got / p["paid"] - 1) * 100, 2)))
            del held[s]
        part = value() / SLOTS
        for s in buy:
            f, pay = fill(s, d, "up"), min(part, cash)
            if f and len(held) < SLOTS and pay > part * 0.3:
                held[s] = dict(d=d, k=k, due=k + HOLD, px=f[0], q=pay / (f[0] * (1 + BUY_FEE + f[1])), paid=pay,
                               slip=f[1], last=f[0])
                cash -= pay
        # 2) định giá theo giá đóng cửa
        for s, p in held.items():
            R, ix = bars(s)
            p["last"] = R[ix[d]]["c"] if d in ix else p["last"]
        equity.append(value())
        # 3) chốt việc cho phiên sau
        sell, buy = late, []
        for s, p in held.items():
            if p["last"] < p["px"] * (1 - STOP) and k - p["k"] >= SETTLE:
                sell.setdefault(s, "cắt lỗ")
        top = picks(d)[:KEEP] if dt.date.fromisoformat(d).weekday() == weekday else []
        if top:                                 # rỗng: không phải ngày xét, hoặc phiên đó chưa có thứ hạng
            for s, p in held.items():
                if k >= p["due"] and s not in sell:
                    if s in top:
                        p["due"] = k + HOLD
                    else:
                        sell[s] = f"đủ {HOLD} phiên"
            if light(d) != "red":
                buy = [s for s in top if s not in held][:SLOTS - len(held) + len(sell)]
    n = len(days) - 1
    return dict(equity=equity, trades=trades, todo=dict(sell=sell, buy=buy), held=[
        dict(sym=s, buy_d=p["d"], buy_px=p["px"], last=p["last"], stop=round(p["px"] * (1 - STOP), 2), days=n - p["k"],
             left=max(p["due"] - n, 0), ret=round((p["q"] * p["last"] * (1 - SELL_FEE - p["slip"]) / p["paid"] - 1) * 100, 2))
        for s, p in held.items()])


def stats(trades) -> dict:
    """Các lệnh đã bán: số lệnh, % thắng, lãi TB mỗi lệnh / lệnh thắng / lệnh thua (%, sau phí), số phiên giữ TB."""
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    rets = [t["ret"] for t in trades]
    win = [x for x in rets if x > 0]
    return dict(n=len(rets), win=round(100 * len(win) / len(rets)) if rets else None, avg=avg(rets), avg_win=avg(win),
                avg_loss=avg([x for x in rets if x <= 0]), days=round(sum(t["days"] for t in trades) / len(rets)) if rets else None)


def score(conn) -> dict:
    """Sổ thật từ phiên START: vốn và VNINDEX (% từ đầu), đang giữ, đã bán, việc phiên tới. date=None: chưa tới ngày bắt đầu."""
    from ..universe import listing
    bars = loader(conn)
    R, ix = bars(rank.INDEX)
    days = [d for d in ix if d >= START]
    r = replay(days, lambda d: list(rank.positions(conn, d)), lambda d: rank.light_at(conn, d), bars,
               {s: v.get("floor") for s, v in listing(conn).items()})
    return dict(start=START, date=days[-1] if days else None, light=rank.light_at(conn, days[-1]) if days else None,
                rule=dict(slots=SLOTS, hold=HOLD, keep=KEEP, stop=round(STOP * 100), min_closed=MIN_CLOSED),
                ret=round((r["equity"][-1] - 1) * 100, 2) if days else None,
                vni=round((R[-1]["c"] / R[ix[days[0]]]["c"] - 1) * 100, 2) if days else None,
                stats=stats(r["trades"]), held=r["held"], trades=r["trades"][::-1], todo=r["todo"])


def history(conn) -> list[dict]:
    """Cùng luật trên lịch sử (bảng topbook_bt, python -m app.rank_bt --book); rỗng nếu chưa chạy."""
    return [dict(x) for x in conn.execute("SELECT * FROM topbook_bt ORDER BY rowid")]


def message(conn, d: str) -> str | None:
    """Dòng trong tin cuối ngày: việc của phiên tới. Thứ 6 không có việc thì nói đang đứng ngoài hay đang giữ gì."""
    s = score(conn)
    if s["date"] != d:
        return None
    sell, buy = s["todo"]["sell"], s["todo"]["buy"]
    do = ([f"bán {', '.join(f'{x} ({why})' for x, why in sell.items())}"] if sell else []) + \
         ([f"mua {', '.join(buy)} (mỗi mã 1/{SLOTS} vốn)"] if buy else [])
    if do:
        return "📗 Sổ Top 10 (giấy) · phiên tới, giá mở cửa: " + " · ".join(do)
    if dt.date.fromisoformat(d).weekday() != WEEKDAY:
        return None
    return (f"📗 Sổ Top 10 (giấy): {'đèn đỏ, chưa mua mới' if s['light'] == 'red' else 'phiên tới không có việc'} · "
            f"đang giữ {len(s['held'])}/{SLOTS} mã")


def report(conn) -> str:
    """Phần Sổ Top 10 cho buổi xem lại tuần / tháng (paper.review_data)."""
    s, name = score(conn), dict(book="Sổ Top 10", random="Chọn mã bừa, cùng luật", vni="Mua-giữ VNINDEX")
    out = [f"# Sổ Top 10 (giấy, bắt đầu {START}; tối đa {SLOTS} mã, giữ {HOLD} phiên, đèn đỏ không mua, cắt lỗ {STOP * 100:.0f}%)"]
    if s["date"]:
        st = s["stats"]
        out.append(f"Tới {s['date']}: vốn {pct(s['ret'], 2)}, VNINDEX {pct(s['vni'], 2)} · đang giữ {len(s['held'])} mã · đã bán {st['n']} lệnh"
                   + (f", thắng {st['win']}%, TB {pct(st['avg'])}/lệnh" if st["n"] else "")
                   + (f" (dưới {MIN_CLOSED} lệnh: chưa kết luận)" if st["n"] < MIN_CLOSED else ""))
        out.append(message(conn, s["date"]) or "Phiên tới không có việc.")
        out += [f"  giữ {x['sym']}: mua {x['buy_d']} giá {x['buy_px']:g}, nay {x['last']:g} ({pct(x['ret'])}), {x['days']} phiên" for x in s["held"]]
        out += [f"  bán {x['sym']}: {x['buy_d']} → {x['sell_d']}, {pct(x['ret'])}, {x['why']}" for x in s["trades"]]
    else:
        out.append("Chưa tới ngày bắt đầu.")
    h = history(conn)
    if h:
        out.append(f"Cùng luật trên lịch sử (chạy {h[0]['updated']}; chọn luật trên chính dữ liệu này nên thực tế có thể kém hơn):")
        out += [f"  {name[x['name']]} · {x['period']}: {pct(x['cagr'])}/năm, sụt sâu nhất {pct(x['mdd'])}"
                + (f", thắng {num(x['win'])}%, TB {pct(x['avg'])}/lệnh" if x["win"] is not None else "") for x in h]
    return "\n".join(out)
