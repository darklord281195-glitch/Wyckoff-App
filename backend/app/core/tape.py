"""Đánh giá cung cầu cuối phiên từ khớp lệnh cả ngày (data.fetch_trades): ai chủ động, giá có đi theo không, KL lớn hay nhỏ.
Tinh thần "nỗ lực so với kết quả" của Wyckoff. Chưa kiểm chứng: nguồn chỉ có khớp lệnh hôm nay, nên chỉ để xem."""
import datetime as dt

from ..fmt import num, pct
from .limits import state

BUY, SELL = 60, 40              # mua chủ động ≥ 60% = bên mua ép, ≤ 40% = bên bán ép (cùng mốc 40% với intraday.TAPE_BUY_MIN)
MOVE = 0.5                      # giá đổi quá 0,5% mới coi là tăng / giảm
LOUD, QUIET = 1.2, 0.8          # KL so với TB 20 phiên
CLOSE = dt.time(15)             # HNX/UPCoM khớp tới 15h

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


def review(s: dict, bars: list[dict], floor: str | None, now: dt.datetime) -> dict | None:
    """s = data.summarize_trades(...); bars = nến ngày trong DB. None: phiên chưa đóng cửa hoặc chưa đủ dữ liệu."""
    if not s.get("date") or s["buy_pct"] is None or (s["date"] == now.date().isoformat() and now.time() < CLOSE):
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
