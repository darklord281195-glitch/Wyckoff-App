"""Đánh giá cung cầu, tinh thần "nỗ lực so với kết quả" của Wyckoff. Chỉ để xem, không vào luật mua.

review: một phiên, từ khớp lệnh cả ngày (data.fetch_trades): ai chủ động, giá có đi theo không, KL lớn hay nhỏ. Chưa kiểm
        chứng được vì nguồn chỉ có khớp lệnh hôm nay.
span:   gộp SPAN phiên, từ nến ngày: KL dồn vào phiên tăng hay phiên giảm, giá có đi theo không. Đã đo trên lịch sử
        (python -m app.tape_bt).
Khớp lệnh mỗi phiên được lưu vào bảng tape_daily (save khi mở trang mã, sync khi quét) để sau này gộp được cả mua chủ động."""
import datetime as dt, sqlite3, time

import httpx

from ..fmt import num, pct
from .data import HEADERS, MATCH_TOL, fetch_trades
from .limits import state

BUY, SELL = 60, 40              # mua chủ động ≥ 60% = bên mua ép, ≤ 40% = bên bán ép (cùng mốc 40% với intraday.TAPE_BUY_MIN)
MOVE = 0.5                      # giá đổi quá 0,5% mới coi là tăng / giảm
LOUD, QUIET = 1.2, 0.8          # KL so với TB 20 phiên
CLOSE = dt.time(15)             # HNX/UPCoM khớp tới 15h
SPAN = 10                       # số phiên gộp trong span: 1–3 phiên là nhiễu, trên 30 phiên thì đã cũ (app.tape_bt)
SPAN_MOVE = 2.0                 # giá đổi quá 2% sau 10 phiên mới coi là tăng / giảm (gộp n phiên thì nhân căn bậc hai của n/10)
MIN_SAVED = 5                   # lưu được khớp lệnh từ 5/10 phiên mới tính mua chủ động của cả đợt
PAUSE, GIVE_UP = 2.0, 3         # sync: nghỉ 2 giây giữa hai mã; 3 mã lỗi liên tiếp thì dừng

# (bên chủ động, hướng giá) -> (màu, tiêu đề, nhận xét)
READ = {
    ("sell", "down"): ("warn", "Bên bán thắng", "Bán chủ động nhiều hơn và giá giảm theo. Chờ phiên giảm có KL cạn hoặc phiên quay đầu."),
    ("sell", "flat"): ("info", "Có lực đỡ", "Bán chủ động nhiều hơn mà giá không giảm: có người mua đỡ bên dưới. Phiên tới giữ được giá thấp nhất hôm nay thì lực đỡ mới đáng tin."),
    ("sell", "up"): ("good", "Lực đỡ tốt", "Bán chủ động nhiều hơn mà giá vẫn tăng: hàng bán ra được mua hết. Phiên tới không mất giá đóng cửa hôm nay là tốt."),
    ("buy", "up"): ("good", "Bên mua thắng", "Mua chủ động nhiều hơn và giá tăng theo. Không mua đuổi, chờ nhịp lùi có KL cạn."),
    ("buy", "flat"): ("warn", "Có lực chặn", "Mua chủ động nhiều hơn mà giá không lên: có người bán chặn phía trên. Chờ giá vượt mức cao nhất hôm nay."),
    ("buy", "down"): ("warn", "Có lực chặn mạnh", "Mua chủ động nhiều hơn mà giá vẫn giảm: người bán đang ra hàng ở phía trên. Chưa nên mua."),
    ("even", "up"): ("info", "Nghiêng về bên mua", "Hai bên chủ động ngang nhau, giá tăng."),
    ("even", "down"): ("info", "Nghiêng về bên bán", "Hai bên chủ động ngang nhau, giá giảm."),
    ("even", "flat"): ("info", "Cung cầu cân bằng", "Chưa bên nào thắng. Chờ phiên phá khỏi vùng giá hôm nay với KL lớn."),
}

# như READ nhưng cho SPAN phiên: bên mạnh = KL dồn vào phiên tăng (≥ 60%) hay phiên giảm (≤ 40%)
READ_SPAN = {
    ("buy", "up"): ("good", "Bên mua thắng", "KL dồn vào các phiên tăng và giá lên theo. Không mua đuổi, chờ nhịp lùi có KL cạn."),
    ("buy", "flat"): ("info", "Có lực chặn", "KL dồn vào các phiên tăng mà giá gần như không lên: có người bán chặn phía trên."),
    ("buy", "down"): ("warn", "Có lực chặn mạnh", "KL dồn vào các phiên tăng mà giá vẫn giảm: người bán đang ra hàng ở phía trên. Chưa nên mua."),
    ("even", "up"): ("info", "Nghiêng về bên mua", "Giá tăng nhưng KL phiên tăng và phiên giảm gần ngang nhau: lực mua chưa áp đảo."),
    ("even", "flat"): ("info", "Cung cầu cân bằng", "Chưa bên nào thắng. Chờ giá ra khỏi vùng của các phiên này với KL lớn."),
    ("even", "down"): ("warn", "Nghiêng về bên bán", "KL hai bên gần ngang nhau mà giá vẫn giảm: người mua chưa đủ sức giữ giá. Chưa nên mua."),
    ("sell", "up"): ("info", "Lực đỡ tốt", "KL dồn vào các phiên giảm mà giá vẫn lên: hàng bán ra được mua hết."),
    ("sell", "flat"): ("info", "Có lực đỡ", "KL dồn vào các phiên giảm mà giá giữ được: có người mua đỡ bên dưới."),
    ("sell", "down"): ("warn", "Bên bán thắng", "KL dồn vào các phiên giảm và giá xuống theo. Chưa nên mua, chờ KL phiên giảm cạn dần."),
}
# python -m app.tape_bt, 06/2019–12/2026, đo 22/12/2026: giá SPAN phiên sau mỗi kết luận hơn / kém trung bình các mã đủ thanh
# khoản cùng ngày bao nhiêu % (2019–23, 2024–26), và t của cả giai đoạn (|t| < 2: có thể chỉ do may rủi)
PAST = {("buy", "up"): (0.44, 0.20, 3.8), ("buy", "flat"): (-0.14, 0.15, -0.1), ("buy", "down"): (-1.09, -0.11, -1.6),
        ("even", "up"): (0.17, -0.17, 0.7), ("even", "flat"): (0.0, 0.11, 0.4), ("even", "down"): (-0.53, -0.14, -3.3),
        ("sell", "up"): (-0.21, -0.79, -1.9), ("sell", "flat"): (0.14, -0.05, 0.3), ("sell", "down"): (-0.44, -0.20, -3.7)}
WHY = ("Đo trên mọi mã đủ thanh khoản từ 2019 đến 2026. Kết luận từ 1 phiên đổi ngay hôm sau 65% số lần, và dù bên nào thắng thì giá "
       "10 phiên kế tiếp cũng như nhau. Gộp 8–10 phiên thì hai bên tách nhau rõ nhất: sau “Bên mua thắng” giá hơn trung bình thị trường "
       "0,35%, sau “Bên bán thắng” kém 0,33%. Gộp từ 15 phiên trở lên thì yếu dần vì gồm cả những phiên đã cũ.")


def _closed(s: dict, now: dt.datetime) -> bool:
    """Khớp lệnh `s` là của một phiên đã đóng cửa và có lệnh chủ động."""
    return bool(s.get("date")) and s["buy_pct"] is not None and not (s["date"] == now.date().isoformat() and now.time() < CLOSE)


def review(s: dict, bars: list[dict], floor: str | None, now: dt.datetime) -> dict | None:
    """s = data.summarize_trades(...); bars = nến ngày trong DB. None: phiên chưa đóng cửa hoặc chưa đủ dữ liệu."""
    if not _closed(s, now):
        return None
    items = s["items"]                                                    # mới nhất trước
    p = [x["p"] for x in items]
    c, ref = p[0], p[0] - items[0]["chg"]
    chg = (c / ref - 1) * 100
    old = [b["v"] for b in bars if b["d"] < s["date"]][-20:]
    vx = s["total"] / 1e6 / (sum(old) / 20) if len(old) == 20 and sum(old) else None
    side = "sell" if s["buy_pct"] <= SELL else "buy" if s["buy_pct"] >= BUY else "even"
    move = "up" if chg > MOVE else "down" if chg < -MOVE else "flat"
    tone, title, text = READ[side, move]
    lim = state(dict(c=c, h=max(p), l=min(p)), ref, floor)
    if lim == "dn":
        tone, title, text = "bad", "Đóng cửa giá sàn", "Hết người mua. KL thấp lúc này không phải là cung cạn. Không mua."
    elif lim == "up":
        tone, title, text = "good", "Đóng cửa giá trần", "Hết người bán, cầu rất mạnh. Không mua đuổi, chờ nhịp lùi có KL cạn."
    elif vx is not None and vx >= LOUD and side != "buy" and move == "down":
        tone, title, text = "bad", "Cung áp đảo", "Giá giảm với KL lớn: đang bị bán mạnh. Không mua, chờ KL cạn lại."
    elif vx is not None and vx <= QUIET:                                   # KL nhỏ: không bên nào thật sự ra sức
        if (side, move) in (("sell", "flat"), ("sell", "up"), ("buy", "flat"), ("buy", "down")):    # giá đi ngược bên chủ động
            tone, text = "info", text + " KL nhỏ nên dấu hiệu này còn yếu."
        elif move == "down":
            tone, title, text = "info", "Giảm vì vắng người mua", "Giá giảm nhưng KL nhỏ: bên bán không mạnh, bên mua cũng chưa vào. Chờ phiên tăng có KL để biết cầu quay lại."
        elif move == "up":
            tone, title, text = "info", "Tăng nhưng thiếu KL", "Giá tăng chủ yếu vì ít người bán, cầu chưa mạnh. Chờ phiên tăng có KL lớn hơn trung bình."
        else:
            tone, title, text = "info", "Cả hai bên đều yếu", "KL nhỏ, giá gần như đứng yên. Chưa có tín hiệu gì rõ."
    points = [f"Giá {pct(chg)}, đóng cửa ở {num((c - min(p)) / (max(p) - min(p)) * 100)}% biên độ ngày (0% = thấp nhất, 100% = cao nhất)."
              if max(p) > min(p) else f"Giá {pct(chg)}, cả phiên chỉ khớp một mức giá."]
    if vx is not None:
        points.append(f"KL bằng {num(vx, 1)} lần trung bình 20 phiên" + (": lớn." if vx >= LOUD else ": nhỏ." if vx <= QUIET else ": bình thường."))
    points.append(f"Mua chủ động {s['buy_pct']}%, bán chủ động {100 - s['buy_pct']}%.")
    half = []
    for f in (lambda t: t < "12", lambda t: t >= "12"):
        b, a = (sum(x["v"] for x in items if x["side"] == k and f(x["t"])) for k in "BS")
        half.append(round(100 * b / (a + b)) if a + b else None)
    if None not in half and abs(half[1] - half[0]) >= 15:
        points.append(f"Buổi chiều bên {'mua' if half[1] > half[0] else 'bán'} mạnh lên: mua chủ động từ {half[0]}% (sáng) thành {half[1]}% (chiều).")
    net = (s["big_buy"] - s["big_sell"]) / s["total"] * 100
    points.append(f"Lệnh lớn {'mua' if net > 0 else 'bán'} ròng {num(abs(net))}% tổng KL." if abs(net) >= 5 else "Lệnh lớn mua và bán gần cân nhau."
                  if s["big_buy"] + s["big_sell"] else "Không có lệnh lớn chủ động nào.")
    return dict(date=s["date"], tone=tone, title=title, text=text, points=points)


def lean(R: list[dict], i: int, n: int = SPAN) -> tuple | None:
    """(bên mạnh, hướng giá, % KL nằm ở phiên tăng, % giá đổi) của `n` phiên kết thúc ở nến i; None nếu thiếu dữ liệu."""
    if i < n or not R[i - n]["c"]:
        return None
    up = down = 0.0
    for a, b in zip(R[i - n:i], R[i - n + 1:i + 1]):
        if b["c"] > a["c"] * (1 + 1e-6):
            up += b["v"]
        elif b["c"] < a["c"] * (1 - 1e-6):
            down += b["v"]
    if not up + down:
        return None
    share, chg = round(100 * up / (up + down)), (R[i]["c"] / R[i - n]["c"] - 1) * 100
    lim = SPAN_MOVE * (n / SPAN) ** 0.5
    return ("buy" if share >= BUY else "sell" if share <= SELL else "even",
            "up" if chg > lim else "down" if chg < -lim else "flat", share, chg)


def span(bars: list[dict], s: dict, saved: dict, now: dt.datetime) -> dict | None:
    """Cung cầu gộp SPAN phiên đã đóng cửa gần nhất. bars = nến ngày trong DB, s = data.summarize_trades(...),
    saved = load(...). None nếu chưa đủ nến."""
    if now.time() < CLOSE:                                                # quét giữa phiên thì DB có nến hôm nay còn dở
        bars = [b for b in bars if b["d"] < now.date().isoformat()]
    if _closed(s, now):                                                   # phiên vừa đóng, DB chờ lần quét: dựng nến từ khớp lệnh
        p, old = [x["p"] for x in s["items"]], [b for b in bars if b["d"] < s["date"]]
        ref = p[0] - s["items"][0]["chg"]
        if old and abs(ref / old[-1]["c"] - 1) <= MATCH_TOL:              # lệch: DB thiếu phiên hoặc ngày GDKHQ, chỉ dùng nến trong DB
            bars = old + [dict(d=s["date"], h=max(p), l=min(p), c=p[0], v=s["total"] / 1e6)]
            saved = {**saved, s["date"]: (s["buy"], s["sell"])}
    i = len(bars) - 1
    got = lean(bars, i)
    if not got:
        return None
    side, move, share, chg = got
    days = []
    for k in range(i - SPAN + 1, i + 1):
        b, avg = bars[k], sum(x["v"] for x in bars[k - 20:k]) / 20 if k >= 20 else 0
        bs = saved.get(b["d"])
        days.append(dict(d=b["d"], chg=round((b["c"] / bars[k - 1]["c"] - 1) * 100, 2), v=b["v"], vx=round(b["v"] / avg, 2) if avg else None,
                         buy_pct=round(100 * bs[0] / sum(bs)) if bs and sum(bs) else None))
    tone, title, text = READ_SPAN[side, move]
    kind = []
    for name, sel in (("tăng", [x for x in days if x["chg"] > 0]), ("giảm", [x for x in days if x["chg"] < 0])):
        vx = [x["vx"] for x in sel if x["vx"] is not None]
        kind.append(f"{len(sel)} phiên {name}" + (f" (KL trung bình x{num(sum(vx) / len(vx), 1)} TB20)" if vx else ""))
    still = sum(x["chg"] == 0 for x in days)
    if still:
        kind.append(f"{still} phiên đứng giá")
    hi, lo, c = max(b["h"] for b in bars[-SPAN:]), min(b["l"] for b in bars[-SPAN:]), bars[i]["c"]
    points = [f"KL phiên tăng chiếm {share}%: {', '.join(kind)}.",
              f"Giá {pct(chg)} sau {SPAN} phiên" + (f", đang ở {num((c - lo) / (hi - lo) * 100)}% biên độ {SPAN} phiên (0% = thấp nhất, 100% = cao nhất)." if hi > lo else ".")]
    act = [saved[x["d"]] for x in days if x["d"] in saved]
    if len(act) >= MIN_SAVED and sum(map(sum, act)):
        points.append(f"Mua chủ động {num(100 * sum(a[0] for a in act) / sum(map(sum, act)))}%, tính trên {len(act)}/{SPAN} phiên đã lưu khớp lệnh.")
    else:
        points.append(f"Mua / bán chủ động cả đợt: mới lưu {len(act)}/{SPAN} phiên, đủ {MIN_SAVED} phiên sẽ hiện ở đây.")
    return dict(n=SPAN, start=days[0]["d"], date=days[-1]["d"], tone=tone, title=title, text=text, points=points, past=past(side, move), why=WHY, days=days)


def past(side: str, move: str) -> str:
    """Kể lại lịch sử của kết luận (PAST); chỉ nói hơn / kém khi hai giai đoạn cùng chiều và khó là may rủi."""
    a, b, t = PAST[side, move]
    head, both = f"Trước đây, sau kết luận này giá {SPAN} phiên kế tiếp", f"(2019–23: {pct(a, 2)}, 2024–26: {pct(b, 2)})"
    if a * b > 0 and abs(t) >= 2:
        return f"{head} {'nhỉnh hơn' if a > 0 else 'kém'} trung bình thị trường {both}, nhưng xét từng mã thì gần như 50–50."
    return f"{head} không khác trung bình thị trường rõ ràng {both}."


def _row(sym: str, s: dict) -> tuple:
    return sym, s["date"], s["total"], s["buy"], s["sell"], s["big_buy"], s["big_sell"]


def _put(conn, rows: list[tuple]):
    conn.executemany("INSERT OR REPLACE INTO tape_daily(sym,d,total,buy,sell,big_buy,big_sell) VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()


def has(conn, sym: str, d: str) -> bool:
    return conn.execute("SELECT 1 FROM tape_daily WHERE sym=? AND d=?", (sym, d)).fetchone() is not None


def save(conn, sym: str, s: dict, now: dt.datetime):
    """Lưu khớp lệnh của phiên đã đóng cửa khi có người mở trang mã. DB đang bận thì bỏ qua, lần quét hoặc lần mở sau lưu."""
    try:
        if _closed(s, now) and not has(conn, sym, s["date"]):
            _put(conn, [_row(sym, s)])
    except sqlite3.OperationalError:
        pass


def load(conn, sym: str) -> dict:
    """{ngày: (KL mua chủ động, KL bán chủ động)} các phiên đã lưu gần nhất."""
    return {r[0]: (r[1], r[2]) for r in conn.execute(
        "SELECT d, buy, sell FROM tape_daily WHERE sym=? ORDER BY d DESC LIMIT ?", (sym, SPAN + 5))}


def sync(conn, syms: list[str], date: str, now: dt.datetime, fetcher=None, pause: float = PAUSE) -> list[str]:
    """Lưu khớp lệnh phiên đã đóng cửa `date` cho các mã chưa có (nguồn chỉ giữ phiên gần nhất, không lưu thì mất). Trả mã thiếu.
    Tải lần lượt trên một kết nối, có nghỉ: tải dồn (22/12/2026: 4 luồng, khoảng 80 mã trong vài giây) thì VPS chặn cả máy một
    lúc lâu, thẻ Khớp lệnh và bảng Kiểm tra trước khi mua cũng mất dữ liệu theo."""
    left, bad, fails = [s for s in syms if not has(conn, s, date)], [], 0
    with httpx.Client(headers=HEADERS, timeout=10) as http:
        for k, sym in enumerate(left):
            if k:
                time.sleep(pause)
            try:
                s, fails = fetcher(sym) if fetcher else fetch_trades(sym, http), 0
            except Exception:
                bad.append(sym); fails += 1
                if fails == GIVE_UP:
                    return bad + left[k + 1:]
                continue
            if _closed(s, now):
                _put(conn, [_row(sym, s)])                                 # ghi từng mã: dừng giữa chừng vẫn giữ phần đã lưu
    return bad
