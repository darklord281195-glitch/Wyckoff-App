from ..config import VNI_RED, VNI_GREEN
from ..fmt import num

ORDER = ("red", "yellow", "green")          # từ thận trọng nhất
ACTION = {"green": "Mua ở LPS với tỷ trọng bình thường", "yellow": "Chỉ mua ở LPS, tỷ trọng 1/3–1/2",
          "red": "Không mua mới, siết cắt lỗ"}


def traffic_light(idx_result: dict | None, breadth: float | None = None, fixed: bool = True) -> dict:
    """Đèn thị trường = màu thận trọng nhất trong:
    (1) xu hướng VNINDEX: đỏ nếu dưới MA200 và MA50 < MA200, xanh nếu trên MA50 và MA50 > MA200, còn lại vàng;
    (2) độ rộng (% mã thanh khoản trên MA50): đỏ < 30, vàng < 50, còn lại xanh;
    (3) ngưỡng cố định VNI_RED/VNI_GREEN trong .env (fixed=False bỏ qua, vd backtest nhiều năm)."""
    if not idx_result:
        return dict(light="?", text="Không có dữ liệu VNINDEX")
    c, m50, m200 = idx_result["c"], idx_result.get("ma50"), idx_result.get("ma200")
    lights, why = [], []
    if m50 and m200:
        if c < m200 and m50 < m200:
            lights.append("red"); why.append(f"dưới MA200 {num(m200)}, MA50 < MA200")
        elif c > m50 > m200:
            lights.append("green"); why.append(f"trên MA50 {num(m50)}, MA50 > MA200")
        else:
            lights.append("yellow"); why.append(f"{'trên' if c >= m50 else 'dưới'} MA50 {num(m50)}")
    if breadth is not None:
        lights.append("red" if breadth < 30 else "yellow" if breadth < 50 else "green")
        why.append(f"{num(breadth)}% mã thanh khoản trên MA50")
    if fixed:
        lights.append("green" if c >= VNI_GREEN else "red" if c < VNI_RED else "yellow")
        why.append(f"trên {num(VNI_GREEN)}" if c >= VNI_GREEN else f"dưới {num(VNI_RED)}" if c < VNI_RED
                   else f"giữa {num(VNI_RED)}–{num(VNI_GREEN)}")
    light = min(lights or ["yellow"], key=ORDER.index)
    return dict(light=light, text=f"{ACTION[light]} ({' · '.join(why)})", c=c, chg=idx_result.get("chg"),
                red=VNI_RED, green=VNI_GREEN, breadth=breadth)


LIGHT_NAME = {"red": "Đèn đỏ", "yellow": "Đèn vàng", "green": "Đèn xanh"}


def breadth_history(conn, end: str, n: int = 60, index: str = "VNINDEX") -> list[dict]:
    """Độ rộng (% mã thanh khoản trên MA50) của `n` phiên tới `end`, tính lại từ giá trong DB
    theo đúng định nghĩa của scan.py (GT TB20 ≥ MIN_LIQ_BIL, đóng cửa > MA50); phiên đã quét thì lấy số đã lưu."""
    import datetime as dt
    import json
    from ..config import MIN_LIQ_BIL
    dates = [r[0] for r in conn.execute("SELECT d FROM ohlcv WHERE sym=? AND d<=? ORDER BY d DESC LIMIT ?",
                                        (index, end, n))][::-1]
    if not dates:
        return []
    since = (dt.date.fromisoformat(dates[0]) - dt.timedelta(days=110)).isoformat()   # đủ 50 phiên trước phiên đầu
    rows: dict[str, list] = {}
    for s, d, c, v in conn.execute("SELECT sym,d,c,v FROM ohlcv WHERE length(sym)=3 AND d>=? AND d<=? ORDER BY sym,d",
                                   (since, end)):
        rows.setdefault(s, []).append((d, c, v))
    idx = {s: {r[0]: i for i, r in enumerate(R)} for s, R in rows.items()}
    stored = {r[0]: json.loads(r[1]).get("breadth") for r in conn.execute(
        "SELECT date, data FROM scan_results WHERE sym=? AND date>=? AND date<=?", (index, dates[0], end))}
    out = []
    for d in dates:
        if stored.get(d) is not None:
            out.append(dict(d=d, b=stored[d])); continue
        up = tot = 0
        for s, R in rows.items():
            k = idx[s].get(d)
            if k is None or k < 49:
                continue
            if sum(x[2] for x in R[k - 19:k + 1]) / 20 * R[k][1] < MIN_LIQ_BIL:
                continue
            tot += 1
            up += R[k][1] > sum(x[1] for x in R[k - 49:k + 1]) / 50
        out.append(dict(d=d, b=round(100 * up / tot) if tot >= 30 else None))
    return out


def _gap(c: float, level: float) -> float:
    """% giá phải đi để tới `level` (dương = phải tăng)."""
    return round((level / c - 1) * 100, 1)


def market_review(idx: dict, hist: list[dict], sectors: list[dict]) -> dict:
    """Đánh giá VNINDEX cho trang chỉ số: đèn và điều kiện chuyển màu, vị trí trong vùng Wyckoff,
    kịch bản tích cực / tiêu cực với mốc cụ thể, xu hướng độ rộng, ngành mạnh / yếu."""
    c, m50, m200, b = idx["c"], idx.get("ma50"), idx.get("ma200"), idx.get("breadth")
    tl = traffic_light(idx, b)
    light = tl["light"]

    def chk(label, ok, now, need=None, short=None):
        """need: mức giá VNINDEX phải tới (tính % còn cách); short: mô tả phần còn thiếu khi không phải giá."""
        gap = None if ok or need is None else _gap(c, need)
        return dict(label=label, ok=bool(ok), now=now, gap=gap,
                    short=None if ok else short or (f"VNINDEX cần {'+' if gap > 0 else ''}{num(gap, 1)}%" if gap is not None else None))
    yellow, green = [], []
    if m50 and m200:
        yellow.append(chk(f"Giá trên MA200 {num(m200)} hoặc MA50 cắt lên MA200", not (c < m200 and m50 < m200),
                          f"giá {num(c)} · MA50 {num(m50)}", m200))
        green.append(chk(f"Giá trên MA50 {num(m50)}", c > m50, f"giá {num(c)}", m50))
        green.append(chk(f"MA50 nằm trên MA200 {num(m200)}", m50 > m200, f"MA50 {num(m50)}",
                         short=f"MA50 còn thấp hơn MA200 {num((m200 / m50 - 1) * 100, 1)}% (cần nhiều tuần)"))
    if b is not None:
        yellow.append(chk("Độ rộng ≥ 30% mã trên MA50", b >= 30, f"{num(b)}%", short=f"còn thiếu {num(30 - b)} điểm %"))
        green.append(chk("Độ rộng ≥ 50% mã trên MA50", b >= 50, f"{num(b)}%", short=f"còn thiếu {num(50 - b)} điểm %"))
    yellow.append(chk(f"VNINDEX ≥ {num(VNI_RED)}", c >= VNI_RED, f"giá {num(c)}", VNI_RED))
    green.append(chk(f"VNINDEX ≥ {num(VNI_GREEN)}", c >= VNI_GREEN, f"giá {num(c)}", VNI_GREEN))

    # cấu trúc Wyckoff
    rg, ev, lh = idx.get("range"), idx.get("events") or [], idx.get("lh") or []
    v20 = idx.get("avg20") or 0
    big = f"KL ≥ {num(1.5 * v20)} triệu cp" if v20 else "KL lớn"
    up, down, structure = [], [], None
    if rg:
        sup, res = rg["sup"], rg["res"]
        lows = [e for e in ev if e.get("pos") == "low" and e["d"] >= rg["start"]]
        floor = min(lows, key=lambda e: e["price"]) if lows else dict(k="SC", price=sup, d=rg["start"])
        structure = dict(sup=sup, res=res, start=rg["start"], pos=round((c - sup) / (res - sup) * 100) if res > sup else None,
                         floor=floor["price"], floor_k=floor["k"], floor_d=floor["d"],
                         lh=[x["h"] for x in lh], extra=idx.get("extra"))
        if c > res:
            up.append(dict(text=f"Lùi về trần cũ {num(res)} với KL thấp rồi giữ được (Backup): xu hướng tăng xác nhận",
                           level=res, gap=_gap(c, res)))
            down.append(dict(text=f"Đóng cửa lại dưới trần {num(res)}: vượt trần hỏng, quay về đi ngang",
                             level=res, gap=_gap(c, res)))
        else:
            if floor["k"] in ("Spring", "ST", "Test") and c > floor["price"]:
                up.append(dict(text=f"Lùi lại nhưng giữ trên đáy {floor['k']} {num(floor['price'])}, KL dưới TB20 "
                                    f"({num(v20)} triệu cp): Test thành công, cung cạn", level=floor["price"],
                               gap=_gap(c, floor["price"])))
            if lh and lh[-1]["h"] > c:
                up.append(dict(text=f"Đóng cửa trên {num(lh[-1]['h'])} (đỉnh hạ gần nhất): phá chuỗi {len(lh)} đỉnh hạ",
                               level=lh[-1]["h"], gap=_gap(c, lh[-1]["h"])))
            up.append(dict(text=f"Đóng cửa trên trần {num(res)} với {big}: SOS, thị trường vào Pha D (tăng)",
                           level=res, gap=_gap(c, res)))
            down.append(dict(text=f"Đóng cửa dưới {num(floor['price'])} (đáy {floor['k']}) với {big}: SOW, "
                                  "vùng nghiêng về phân phối, giảm tiếp", level=floor["price"], gap=_gap(c, floor["price"])))
        if m50 and m50 > c:
            up.append(dict(text=f"Đóng cửa lại trên MA50 {num(m50)}: điều kiện đầu tiên để đèn sáng dần",
                           level=m50, gap=_gap(c, m50)))
    else:
        if m50:
            (up if c < m50 else down).append(dict(
                text=f"{'Đóng cửa lại trên' if c < m50 else 'Thủng'} MA50 {num(m50)}", level=m50, gap=_gap(c, m50)))
        if idx.get("lo52"):
            down.append(dict(text=f"Thủng đáy 52 tuần {num(idx['lo52'])}: xu hướng giảm tiếp diễn",
                             level=idx["lo52"], gap=_gap(c, idx["lo52"])))
    up.sort(key=lambda x: abs(x["gap"]))
    down.sort(key=lambda x: abs(x["gap"]))

    # độ rộng: hiện tại, 5 và 20 phiên trước
    vals = [h["b"] for h in hist if h["b"] is not None]
    trend = None
    if len(vals) >= 6:
        d5 = vals[-1] - vals[-6]
        trend = "đang cải thiện" if d5 >= 5 else "đang xấu đi" if d5 <= -5 else "đi ngang"
    sch = idx.get("schema") or {}
    head = f"{LIGHT_NAME.get(light, 'Đèn ?')}: {ACTION.get(light, '')}."
    if sch.get("title"):
        head += f" Cấu trúc giống {sch['title'].lower()}" + (f", Pha {sch['phase']}" if sch.get("phase") else "") + "."
    if structure and structure["pos"] is not None:
        head += f" Giá ở {structure['pos']}% vùng {num(structure['sup'])}–{num(structure['res'])}."
    sec = [s for s in sectors if s.get("rs20") is not None and (s.get("n") or 0) >= 3]
    return dict(c=c, light=light, action=ACTION.get(light), head=head, note=sch.get("note"),
                checks=dict(yellow=yellow, green=green), structure=structure, up=up, down=down,
                breadth=dict(now=b, d5=vals[-1] - vals[-6] if len(vals) >= 6 else None,
                             d20=vals[-1] - vals[-21] if len(vals) >= 21 else None, trend=trend, hist=hist),
                vol=dict(v=idx.get("v"), vx=idx.get("vx"), avg20=v20),
                strong=sec[:3], weak=sec[-3:][::-1] if len(sec) > 3 else [])
