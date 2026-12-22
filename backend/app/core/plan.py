"""Kế hoạch giao dịch theo Wyckoff cho một mã: phát hiện sớm (điểm sẵn sàng), vùng giá vào,
cắt lỗ (cấu trúc + thời gian), mục tiêu theo Nhân – Quả (đếm Point & Figure) và tỷ lệ lời/lỗ.

Hàm thuần: nhận R (OHLCV), kết quả analyse() và chỉ số các mốc trong R.
Đây là ước lượng của bộ lọc tự động, không phải khuyến nghị đầu tư.
"""
import math
from ..fmt import price, num, day, pct
from . import limits
from .limits import tick       # bước giá (giữ tên plan.tick cho code cũ)

REVERSAL = 3          # P&F 3 ô đảo chiều (chuẩn Wyckoff)
TIME_STOP = 20        # số phiên chờ tối đa sau khi vào mà giá chưa chạm T1
SELLOFF_LOOK = 10     # phiên bán mạnh còn chặn mua tới 10 phiên, trừ khi đã có 2 phiên lùi KL thấp liên tiếp
LPS_HOLD = 2          # số phiên giá phải giữ trên đáy LPS thì LPS mới coi là xác nhận
TRAIL = 10            # sau T1: dời cắt lỗ lên đáy thấp nhất 10 phiên gần nhất
# loại kế hoạch có các bước mua (kịch bản mua đẹp); loại khác ("Không vào", "Chờ (Pha B)", "Đang tăng") không mua
BUY_KINDS = ("LPS", "LPS mới (vượt trần hỏng)", "LPS sâu (vượt trần hỏng)", "Backup", "Phá trần (SOS)", "Spring/Test")


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def main_target(p: dict) -> dict | None:
    return next((t for t in p.get("targets") or [] if t.get("k") == p.get("main_target")), None)


def rr_at(p: dict, px: float) -> float | None:
    """Lời/lỗ tới mục tiêu chính nếu mua ở giá px (luật skill: tính từ giá mua thật). p["rr"] tính từ giữa vùng mua, nên
    mua gần cận trên thì p["rr"] đẹp hơn thực tế. None: kế hoạch chưa có mục tiêu, hoặc px đã ở dưới cắt lỗ."""
    t, stop = main_target(p), p.get("stop")
    return round((t["price"] - px) / (px - stop), 1) if t and stop and px > stop else None


def scaled(p: dict, k: float) -> dict:
    """Kế hoạch đã lưu, quy sang thang giá điều chỉnh hiện tại (k = data.adj_factor)."""
    if k == 1:
        return p
    x = lambda v: v and round(v * k, 3)
    return dict(p, entry_lo=x(p.get("entry_lo")), entry_hi=x(p.get("entry_hi")), stop=x(p.get("stop")),
                targets=[dict(t, price=x(t["price"])) for t in p.get("targets") or []])


# ---------------------------------------------------------------- bước giá
def on_tick(p, floor, up=False):
    """Làm tròn p xuống (mặc định) hoặc lên theo bước giá của sàn; floor=None thì giữ nguyên."""
    if p is None or not floor:
        return p
    t = tick(p, floor)
    k = round(p / t, 6)                     # khử sai số float, vd 30.7/0.05 = 613.9999…
    return round((math.ceil(k) if up else math.floor(k)) * t, 2)


# ---------------------------------------------------------------- Point & Figure
def box_size(p: float) -> float:
    """Ô P&F theo mức giá (giá nghìn đồng; chỉ số dùng ô 10 điểm)."""
    for lim, box in ((5, 0.05), (10, 0.1), (20, 0.2), (50, 0.5), (100, 1.0), (300, 2.0)):
        if p < lim:
            return box
    return 10.0


def pnf_columns(closes: list[float], box: float, rev: int = REVERSAL) -> int:
    """Số cột P&F (giá đóng cửa, đảo chiều rev ô) hình thành trên chuỗi giá."""
    if len(closes) < 2:
        return 0
    q = lambda x: int(x // box)
    cur = q(closes[0]); direction = 0; cols = 1
    hi = lo = cur
    for x in closes[1:]:
        b = q(x)
        if direction >= 0 and b > hi:
            hi = b; direction = 1 if direction == 0 else direction
        elif direction <= 0 and b < lo:
            lo = b; direction = -1 if direction == 0 else direction
        if direction == 1 and b <= hi - rev:
            cols += 1; direction = -1; lo = b; hi = b
        elif direction == -1 and b >= lo + rev:
            cols += 1; direction = 1; hi = b; lo = b
        elif direction == 0:
            hi, lo = max(hi, b), min(lo, b)
    return cols


def cause_effect(R, i0: int, i1: int, base_low: float, count_line: float) -> dict:
    """Đếm ngang P&F từ i0 tới i1 (vùng tích lũy) -> mục tiêu thận trọng (từ đáy) và mở rộng (từ đường đếm)."""
    box = box_size(count_line)
    cols = pnf_columns([r["c"] for r in R[i0:i1 + 1]], box)
    width = cols * box * REVERSAL
    return dict(cols=cols, box=box, width=width,
                conservative=round(base_low + width, 3), aggressive=round(count_line + width, 3))


# ---------------------------------------------------------------- kháng cự phía trên
def overhead(R, above: float, end: int, win: int = 7) -> float | None:
    """Đỉnh swing gần nhất (theo giá) phía trên `above` trong ~1 năm trước `end` - vùng kẹt hàng đầu tiên."""
    cands = []
    for i in range(max(win, end - 250), end - win):
        h = R[i]["h"]
        if h > above and h == max(r["h"] for r in R[i - win:i + win + 1]):
            cands.append(h)
    return min(cands) if cands else None


# ---------------------------------------------------------------- điểm sẵn sàng
def readiness(R, r: dict, ix: dict) -> dict:
    """Chấm 0–100 mức 'sẵn sàng tăng' của một vùng tích lũy (phát hiện sớm, trước SOS)."""
    V = [x["v"] for x in R]; n = len(R)
    rg = r.get("range")
    if not rg:
        return dict(score=0, parts={})
    sup, res, sc = rg["sup"], rg["res"], ix["sc"]
    parts = {}
    # 1. Cung cạn: KL 10 phiên gần nhất so với KL quanh SC
    sc_v = _mean(V[max(0, sc - 2):sc + 3]) or 1e-9
    dry = _mean(V[-10:]) / sc_v
    parts["Cung cạn"] = 20 if dry <= 0.5 else 12 if dry <= 0.7 else 5 if dry <= 1.0 else 0
    # 2. Đáy nâng dần sau AR (đáy 20 phiên gần nhất > đáy 20 phiên trước đó, cả hai trên/sát SC)
    lo_a = min(x["l"] for x in R[-20:]); lo_b = min(x["l"] for x in R[-40:-20])
    spring_ok = any(e["k"] == "Spring" and (e["vx"] or 9) < 1.0 for e in r["events"])
    parts["Đáy nâng / Spring"] = (12 if lo_a > lo_b and lo_a >= sup * 0.98 else 0) + (8 if spring_ok else 0)
    # 3. Vị trí trong vùng
    posr = (r["c"] - sup) / max(res - sup, 1e-9)
    parts["Vị trí trong vùng"] = 20 if posr >= 0.75 else 10 if posr >= 0.5 else 0
    # 4. Sức mạnh tương đối so với VNINDEX
    parts["RS"] = (10 if (r.get("rs20") or -1) > 0 else 0) + (10 if (r.get("rs60") or -1) > 0 else 0)
    # 5. Độ dài 'Nhân' (số phiên từ SC)
    length = n - 1 - sc
    parts["Độ dài Nhân"] = 20 if length >= 40 else 10 if length >= 25 else 0
    return dict(score=min(100, sum(parts.values())), parts=parts, dry=round(dry, 2), pos=round(posr * 100))


# ---------------------------------------------------------------- kế hoạch
def make_plan(R, r: dict, ix: dict, floor: str | None = None) -> dict | None:
    rg = r.get("range")
    if not rg or r["stage"] in ("new",):
        return None
    n = len(R); c = r["c"]
    sup, res = rg["sup"], rg["res"]
    tag = r["tag"]; lv = r.get("levels") or {}
    low10 = min(x["l"] for x in R[-10:])
    plan = dict(kind=None, entry_lo=None, entry_hi=None, trigger="", stop=None, stop_reason="",
                time_stop=TIME_STOP, targets=[], rr=None, risk_pct=None, ready=readiness(R, r, ix), notes=[])

    recent_test = [e for e in r["events"] if e["k"] in ("Spring", "ST", "Test") and e["d"] >= R[max(0, n - 15)]["d"]]
    fbx = failed_breakout(R, res)
    fb = fb_top = None
    if fbx:
        fb, fb_top = max(fbx[0], res * 0.94), fbx[1]      # như LPS: nền không sâu hơn trần cũ −6%
    deep = None
    if fb and c < fb * 0.99:
        # đã thủng cả nền trước cú vượt: chờ LPS sâu ở đáy nâng gần nhất trong vùng (không quay lại kế hoạch phá trần)
        lows = [e["price"] for e in r["events"] if e["k"] in ("ST", "Spring", "Test") and e["price"] < c * 0.99]
        deep = max(lows) if lows else None
    if fb and tag not in ("D-SOS", "E?", "dưới hỗ trợ") and c < fb * 0.99:
        ma50 = r.get("ma50") or c
        if deep:
            plan.update(kind="LPS sâu (vượt trần hỏng)", entry_lo=deep * 1.005, entry_hi=max(deep * 1.04, min(ma50, c * 0.99)),
                        trigger=f"Vượt trần {price(res)} hỏng và đã thủng nền {price(fb)}: không mua lại ở trên trần. "
                                f"Chờ giá lùi về đáy nâng {price(deep)}–MA50 với KL thấp, giữ đáy rồi quay đầu.",
                        stop=deep * 0.99,
                        stop_reason="Thủng đáy nâng trong vùng: cú vượt trần là UTAD, vùng có thể là phân phối")
        else:
            plan.update(kind="Không vào", trigger=f"Vượt trần {price(res)} hỏng và đã thủng nền {price(fb)}: "
                                                 "không mua lại ở trên trần, chờ vùng đáy mới.")
    elif fb and tag not in ("D-SOS", "E?", "dưới hỗ trợ"):
        # vượt trần rồi đóng cửa lại dưới trần: không chờ phá trần lần nữa, chờ LPS mới quanh đáy trước cú vượt
        plan.update(kind="LPS mới (vượt trần hỏng)", entry_lo=fb, entry_hi=fb * 1.015,
                    trigger=f"Vượt trần {price(res)} rồi đóng cửa lại dưới trần: cung ở trần còn. Không mua đuổi; "
                            f"chờ giá lùi về đáy trước cú vượt ({price(fb)}), giữ đáy ít nhất {LPS_HOLD} phiên với KL thấp rồi quay đầu.",
                    stop=fb * 0.99,
                    stop_reason="Thủng đáy trước cú vượt trần: lần vượt là phá vỡ giả, quay lại đi ngang trong vùng")
    elif tag in ("D-LPS", "D-LPS?"):
        # vùng LPS: từ đáy LPS (không thấp hơn trần cũ −6%) tới trần cũ +3%
        lo = max(min(lv.get("support", res), res * 0.97), res * 0.94); hi = res * 1.03
        plan.update(kind="LPS", entry_lo=lo, entry_hi=hi,
                    trigger=f"Vào khi giá giữ đáy LPS ít nhất {LPS_HOLD} phiên với KL thấp (dưới TB20), "
                            "ưu tiên phiên rút chân/đóng cửa nửa trên.",
                    stop=min(lv.get("invalid", res * 0.94), lv.get("support", res)) * 0.99,
                    stop_reason="Dưới đáy LPS / trần cũ −6%: LPS thất bại, cấu trúc Pha D hỏng")
        sos, pk, lps = ix.get("sos"), ix.get("pk"), ix.get("lps")
        if sos is not None and pk is not None and lps is not None:
            # nhịp SOS = từ đáy thấp nhất 20 phiên trước SOS lên đỉnh sau SOS; luật skill: LPS lùi ≤ ~50% nhịp đó
            base, top = min(x["l"] for x in R[max(0, sos - 20):sos + 1]), R[pk]["h"]
            if top > base:
                plan["sos_leg"] = dict(base=base, top=top, retrace=round((top - R[lps]["l"]) / (top - base), 2))
    elif tag == "D-SOS":
        plan.update(kind="Backup", entry_lo=res, entry_hi=res * 1.03,
                    trigger="Không mua đuổi. Chờ giá lùi về test trần cũ với KL thấp rồi giữ được.",
                    stop=min(res * 0.95, low10) * 0.99,
                    stop_reason="Thủng trần cũ sâu: SOS là phá vỡ giả")
    elif tag == "B/C" and not recent_test and c < res * 0.92:
        # Pha B còn xa trần: chưa có điểm mua (cùng ngưỡng −8% với tín hiệu "Tiềm năng sớm")
        plan.update(kind="Chờ (Pha B)",
                    trigger=f"Pha B, giá còn cách trần {price(res)} hơn 8%: chưa có điểm mua. Chờ Spring/ST về gần đáy "
                            f"{price(sup)} với KL dưới TB20, hoặc phiên đóng cửa vượt trần với KL ≥ 1,5 lần TB20.")
    elif tag == "D sớm" or (tag in ("sát trần", "B/C") and not recent_test):
        plan.update(kind="Phá trần (SOS)", entry_lo=res * 1.005, entry_hi=res * 1.04,
                    trigger=f"Vào khi đóng cửa vượt {price(res)} với KL ≥ 1,5 lần TB20; hoặc chờ LPS sau đó (an toàn hơn).",
                    stop=max(low10, res * 0.95) * 0.99,
                    stop_reason="Dưới đáy 10 phiên gần nhất: cú phá trần thất bại")
        if tag in ("sát trần", "B/C"):
            plan["notes"].append("Chưa có SOS: đây là kế hoạch chờ, chưa phải điểm vào.")
    elif tag in ("sát trần", "B/C") and recent_test:
        t = min((e for e in recent_test if e["k"] != "Test"), key=lambda e: e["price"], default=None) \
            or min(recent_test, key=lambda e: e["price"])
        # Spring trong 15 phiên được ưu tiên hơn ST (nhãn trên bảng tổng quan và bộ lọc Spring / ST)
        plan["test_kind"] = "Spring" if any(e["k"] == "Spring" for e in recent_test) else "ST"
        plan.update(kind="Spring/Test", entry_lo=min(sup, t["price"]) * 1.005, entry_hi=max(sup, t["price"]) * 1.04,
                    trigger="Vào tỷ trọng nhỏ (≤1/3) ở lần test thứ 2: sau Spring/ST giá đã bật ≥ 5% có phiên KL ≥ TB20, "
                            "rồi lùi lại với KL thấp, đáy cao hơn đáy Spring/ST, đóng cửa trên đáy SC.",
                    stop=min(t["price"], sup) * 0.98,
                    stop_reason="Thủng đáy Spring/Test: không phải tích lũy, giá giảm tiếp")
        bar = next((x for x in R if x["d"] == t["d"]), None)
        if t["k"] == "Spring" and (t["vx"] or 0) >= 1.5 and bar and bar["h"] > bar["l"] \
                and (bar["c"] - bar["l"]) / (bar["h"] - bar["l"]) < 0.5:
            plan["notes"].insert(0, f"Spring {day(t['d'])} có KL lớn (x{num(t['vx'], 1)}) mà đóng cửa nửa dưới phiên: "
                                    "kém tin cậy, cần một phiên Test KL thấp xác nhận.")
        if t["k"] == "Spring" and t.get("stype"):
            plan["notes"].append({1: f"Spring loại 1 (thủng sâu {num(t.get('depth'), 1)}% hoặc KL lớn): rũ bỏ mạnh, "
                                     "bắt buộc chờ Test KL thấp; thủng lại đáy Spring là gãy thật.",
                                  2: f"Spring loại 2 (thủng {num(t.get('depth'), 1)}%): chờ Test KL thấp hơn Spring.",
                                  3: f"Spring loại 3 (thủng nông {num(t.get('depth'), 1)}%, KL thấp): cung đã cạn, "
                                     "Test đầu tiên giữ đáy là điểm mua."}[t["stype"]])
    elif tag == "dưới hỗ trợ":
        plan.update(kind="Không vào", trigger=f"Giá dưới hỗ trợ {price(sup)}: chờ phiên đóng cửa trở lại trên hỗ trợ "
                                             "với KL thấp (Spring) rồi mới tính.")
    elif tag == "E?":
        plan.update(kind="Đang tăng (Pha E)", trigger="Không mua đuổi; chờ nền tái tích lũy mới rồi tìm LPS.",
                    stop=max(res, low10 * 0.99), stop_reason="Người đang cầm: dời cắt lỗ theo đáy gần nhất / trần cũ")
    else:   # SOS hỏng
        plan.update(kind="Không vào", trigger="Cấu trúc hỏng, chờ vùng mới hình thành.",
                    stop=None, stop_reason="")

    # giá đặt lệnh phải đúng bước giá: vào từ entry_lo (lên) tới entry_hi (xuống), cắt lỗ và mục tiêu làm tròn xuống
    plan["entry_lo"] = on_tick(plan["entry_lo"], floor, up=True)
    plan["entry_hi"] = on_tick(plan["entry_hi"], floor)
    plan["stop"] = on_tick(plan["stop"], floor)
    _scenario(plan, R, res, floor)
    if r.get("limit") == "dn":
        plan["notes"].insert(0, "Hôm nay đóng cửa giá sàn: KL thấp là do hết người mua, không phải cạn cung. Chưa mua.")

    # mục tiêu: kháng cự gần + Nhân–Quả (P&F)
    end = ix.get("lps") or ix.get("pk") or (n - 1)
    count_line = lv.get("support") if ix.get("lps") else res
    ce = cause_effect(R, ix["sc"], end, sup, count_line or res)
    ref = max(plan["entry_hi"] or c, c)
    above = ref * 1.02
    res_cands = [x for x in (overhead(R, above, n), lv.get("resistance")) if x and x > above]
    targets = []
    kind = plan["kind"] or ""
    if fb_top and kind.startswith(("LPS mới", "LPS sâu")):   # đỉnh cú vượt hỏng, nơi cung vừa xuất hiện
        if kind.startswith("LPS sâu") and res > above:
            targets.append(dict(k="", price=res, basis="Trần vùng cũ – nơi cú vượt bị đạp lại", ce=False, main=True))
        targets.append(dict(k="", price=fb_top, basis="Đỉnh cú vượt trần hỏng – cung vừa xuất hiện ở đây", ce=False))
        above = max(above, (targets[0]["price"] if kind.startswith("LPS sâu") else fb_top) * 0.999)
    elif kind == "Spring/Test":
        # Pha C: giá phải vượt đỉnh hạ gần nhất rồi trần trước; Nhân–Quả chỉ tính sau khi vượt trần
        lh = r.get("lh") or []
        if lh and lh[-1]["h"] < res * 0.98:
            targets.append(dict(k="", price=lh[-1]["h"], basis="Đỉnh hạ gần nhất – phải vượt mới thoát chuỗi đỉnh hạ", ce=False))
        elif res_cands and min(res_cands) < res * 0.98:
            targets.append(dict(k="", price=min(res_cands), basis="Kháng cự gần (đỉnh cũ) – chốt lời một phần", ce=False))
        targets.append(dict(k="", price=res, basis="Trần vùng (AR) – đích của nhịp hồi từ đáy Pha C", ce=False, main=True))
    elif res_cands:
        targets.append(dict(k="", price=min(res_cands), basis="Kháng cự gần (đỉnh cũ) – chốt lời một phần", ce=False))
    targets.append(dict(k="", price=ce["conservative"], ce=True,
                        basis=f"Nhân–Quả thận trọng: {ce['cols']} cột P&F × ô {num(ce['box'], 2)} × 3 cộng từ đáy"))
    targets.append(dict(k="", price=ce["aggressive"], ce=True, basis="Nhân–Quả mở rộng: cộng từ đường đếm"))
    targets = sorted([t for t in targets if t["price"] > above], key=lambda t: t["price"])
    targets = [t for i, t in enumerate(targets) if i == 0 or t["price"] > targets[i - 1]["price"] * 1.02 or t.get("main")]
    for i, t in enumerate(targets):
        t["k"] = f"T{i + 1}"; t["price"] = on_tick(t["price"], floor)
    plan["targets"] = targets; plan["cause"] = ce
    plan["notes"].append(f"Đo đơn giản: trần + chiều cao vùng = {price(res + (res - sup))}.")

    if plan["entry_lo"] and plan["stop"]:
        entry = (plan["entry_lo"] + plan["entry_hi"]) / 2
        plan["risk_pct"] = round((plan["stop"] / entry - 1) * 100, 1)
        risk = max(entry - plan["stop"], 1e-9)
        if targets:
            for t in targets:
                t["pct"] = round((t["price"] / entry - 1) * 100, 1)
                t["rr"] = round((t["price"] - entry) / risk, 1)
            plan["rr_t1"] = targets[0]["rr"]
            # mục tiêu chính: trần vùng với Spring/Test và LPS sâu, còn lại là Nhân–Quả gần nhất
            main = next((t for t in targets if t.get("main")), None) or next((t for t in targets if t["ce"]), targets[0])
            plan["rr"] = main["rr"]; plan["main_target"] = main["k"]
        if plan["risk_pct"] < -8:
            plan["notes"].append("Cắt lỗ xa hơn 8%: giảm tỷ trọng hoặc chờ điểm vào gần hơn.")
        if plan["rr"] is not None and plan["rr"] < 2:
            plan["notes"].append("Lời/lỗ tới mục tiêu Nhân–Quả dưới 2 lần: chưa hấp dẫn.")
        plan["in_zone"] = plan["entry_lo"] <= c <= plan["entry_hi"]
    # mỗi dòng một ý: frontend hiển thị thành gạch đầu dòng. take = chốt lời, exit = cắt lỗ / thoát
    def tg(t):
        return f"{t['k']} {price(t['price'])}" + (f" ({pct(t['pct'])})" if t.get("pct") is not None else "")
    take = []
    if targets:
        take.append(f"Chạm {tg(targets[0])}: bán 1/3, dời cắt lỗ về giá vốn (lệnh không còn lỗ).")
    if len(targets) > 1:
        take.append(f"Chạm {tg(targets[1])}: bán thêm 1/3.")
    if targets:
        take.append(f"Phần còn lại: dời cắt lỗ lên đáy thấp nhất {TRAIL} phiên, bán hết ở {tg(targets[-1])} "
                    "hoặc khi đóng cửa dưới mốc dời đó.")
    # cùng ngưỡng với supply_sign() -> cảnh báo "Chốt lời?" trên Telegram
    take.append("Chưa tới mục tiêu mà có phiên KL ≥ 2×TB20 đóng cửa ở 40% dưới của phiên, hoặc vượt đỉnh rồi rơi lại (upthrust): "
                "cung xuất hiện, chốt thêm 1/3 thay vì chờ mục tiêu (app báo \"Chốt lời?\").")
    if not plan["entry_lo"]:
        take = []                                   # "Không vào": chưa có lệnh nên chưa có gì để chốt
    stop_txt = f"Đóng cửa dưới {price(plan['stop'])}" + (f" ({pct(plan['risk_pct'])})" if plan.get("risk_pct") is not None else "") \
        if plan["stop"] else "Đóng cửa dưới mốc cắt lỗ"
    plan["take"] = "\n".join(take)
    plan["exit"] = "\n".join([
        f"{stop_txt}: bán ở phiên sau (nhớ T+2: chưa về hàng thì bán ngay khi được).",
        f"Sau {TIME_STOP} phiên chưa chạm T1: thoát (Nhân chưa đủ), chuyển tiền sang cơ hội khác."])
    for k in ("entry_lo", "entry_hi", "stop"):
        if plan[k] is not None: plan[k] = round(plan[k], 3)
    return plan


def selloff(R, look: int = SELLOFF_LOOK, floor: str | None = None) -> str | None:
    """Phiên bán mạnh chưa cạn cung: trong `look` phiên gần nhất có phiên giảm ≥ 3%, KL ≥ 1,2 lần TB20 và đóng cửa ở 1/3
    dưới của biên độ - hoặc phiên đóng cửa giá sàn (KL bao nhiêu cũng vậy: sàn trắng KL thấp vì hết người mua, nến
    không biên độ) - mà trước phiên cuối chưa có 2 phiên liên tiếp KL < TB20 (TB20 tại ngày bán mạnh).
    Trả về ngày của phiên bán mạnh gần nhất như vậy, hoặc None (không có / đã cạn cung)."""
    for i in range(len(R) - 1, max(21, len(R) - look) - 1, -1):
        x, p = R[i], R[i - 1]
        rng = x["h"] - x["l"]
        v20 = _mean([y["v"] for y in R[i - 20:i]])
        at_floor = limits.state(x, p["c"], floor) == "dn"
        if at_floor or (rng > 0 and x["c"] <= p["c"] * 0.97 and x["v"] >= 1.2 * v20 and (x["c"] - x["l"]) / rng <= 1 / 3):
            low = [y["v"] < v20 for y in R[i + 1:-1]]
            return None if any(a and b for a, b in zip(low, low[1:])) else x["d"]
    return None


def failed_breakout(R, res: float, look: int = 5, base: int = 7) -> tuple[float, float] | None:
    """Vượt trần hỏng: trong `look` phiên gần nhất có phiên đóng cửa trên trần, nay đóng cửa lại dưới trần.
    Trả về (nền, đỉnh): nền = đáy thấp nhất `base` phiên trước phiên ĐẦU TIÊN của đợt đóng cửa trên trần
    (lùi về tận cú vượt thật, vd SOS 2 tuần trước), đỉnh = giá cao nhất từ cú vượt tới nay. Không có thì None."""
    n = len(R)
    if R[-1]["c"] >= res:
        return None
    above = [i for i in range(max(base, n - look), n - 1) if R[i]["c"] > res]
    if not above:
        return None
    i0 = above[0]
    while i0 - 1 >= base and R[i0 - 1]["c"] > res:
        i0 -= 1
    return min(x["l"] for x in R[i0 - base:i0]), max(x["h"] for x in R[i0:])


def _scenario(plan: dict, R, res: float, floor: str | None = None):
    """Thêm vào kế hoạch: ngưỡng KL bằng số (triệu cp), các bước mua chia 1/3, điều kiện hủy và cảnh báo phiên bán mạnh."""
    kind = plan["kind"]
    if not plan["entry_lo"] or kind not in BUY_KINDS:
        plan.update(steps=[], cancel="", selloff=None, timing="")
        return
    v20 = _mean([x["v"] for x in R[-21:-1]])
    lo_v, hi_v = num(v20, 1), num(v20 * 1.5, 1)
    zone = f"{price(plan['entry_lo'])}–{price(plan['entry_hi'])}"
    stop = price(plan["stop"]) if plan["stop"] else "cắt lỗ"
    if kind == "Phá trần (SOS)":
        plan["trigger"] = plan["trigger"].replace("1,5 lần TB20", f"1,5 lần TB20 (≥ {hi_v} triệu cp)")
        steps = [f"Phiên đóng cửa vượt {price(res)} với KL ≥ {hi_v} triệu cp: mua 1/3.",
                 f"Lùi lại vùng {zone} với KL < {lo_v} triệu cp rồi giữ được (LPS/Backup): mua thêm 1/3.",
                 "Vượt đỉnh của phiên phá trần: mua nốt 1/3."]
        cancel = f"Đóng cửa trở lại dưới {price(res)} trong 3 phiên sau khi vượt (phá vỡ giả).\nĐóng cửa dưới {stop}."
    else:
        plan["trigger"] += f" KL thấp nghĩa là dưới {lo_v} triệu cp (TB20)."
        first = ("lần test thứ 2: sau nhịp bật ≥ 5% có phiên KL ≥ TB20, giá lùi lại, đáy cao hơn đáy Spring/ST, đóng cửa nửa trên, KL thấp"
                 if kind == "Spring/Test" else "phiên quay đầu (đóng cửa tăng ở nửa trên phiên, KL nhích lên)")
        # LPS/Backup đã ở trên trần cũ: mốc xác nhận là đỉnh 20 phiên gần nhất (đỉnh nhịp SOS)
        top = res if kind == "Spring/Test" else max(x["h"] for x in R[-20:])
        steps = [f"Mua 1/3 trong vùng {zone} ở {first}.",
                 f"Mua thêm 1/3 khi giá vượt đỉnh của phiên mua với KL > {lo_v} triệu cp.",
                 f"Mua nốt 1/3 khi đóng cửa vượt {price(top)} với KL ≥ {hi_v} triệu cp, hoặc ở nhịp Backup sau đó."]
        if kind == "Spring/Test":
            steps = steps[:1] + ["Chưa vượt đỉnh hạ gần nhất thì giữ ở mức thăm dò (≤ 1/3)."] + steps[1:]
        cancel = f"Đóng cửa dưới {stop}.\nPhiên giảm có KL ≥ {hi_v} triệu cp (cung quay lại)."
    # tín hiệu dựa trên nến cả ngày: tới ~14h20 đã khớp ~85% KL ngày nên đọc được gần chắc
    vol_now = (f"KL đã khớp ≥ {num(v20 * 1.5 * 0.85, 1)} triệu cp" if kind == "Phá trần (SOS)"
               else f"KL đã khớp dưới ~{num(v20 * 0.85, 1)} triệu cp (để cả phiên < {lo_v} triệu)")
    timing = "\n".join([
        "Đặt lệnh LO lúc 14h15–14h29, khi nến ngày đã gần xong.",
        f"Giá ở nửa trên biên độ phiên và trong vùng {zone}.",
        f"{vol_now}.",
        f"Giá đã vượt {price(plan['entry_hi'])}: không mua đuổi.",
        "Hàng về chiều T+2: nếu bị đạp ngay, lỗ thực tế có thể gấp đôi khoảng cắt lỗ, nên bước đầu chỉ 1/3."])
    d = selloff(R, floor=floor)
    if d:
        steps.insert(0, f"Vừa có phiên bán mạnh {day(d)} (giảm ≥ 3% KL lớn đóng cửa gần đáy phiên, hoặc giảm sàn): chưa mua, "
                        f"chờ ít nhất 2 phiên lùi với KL < {lo_v} triệu cp rồi mới xét bước 1.")
        plan["notes"].insert(0, f"Phiên {day(d)} bị bán mạnh: cung còn, điểm mua lùi lại, có thể phải chờ LPS thấp hơn.")
    plan.update(steps=steps, cancel=cancel, selloff=d, timing=timing)


def supply_sign(R, floor: str | None = None) -> bool:
    """Dấu hiệu cung phiên cuối: KL ≥ 2 lần TB20 nhưng giá đóng ở 40% dưới của biên độ phiên, hoặc đóng cửa giá sàn
    (sàn trắng: nến không biên độ, KL thấp vì hết người mua - cung áp đảo hoàn toàn)."""
    V = [x["v"] for x in R]; x = R[-1]
    if len(R) > 1 and limits.state(x, R[-2]["c"], floor) == "dn":
        return True
    rng = x["h"] - x["l"]
    return rng > 0 and V[-1] >= 2 * _mean(V[-21:-1]) and (x["c"] - x["l"]) / rng <= 0.4
