"""Phân tích Wyckoff (tích lũy) cho một mã - port từ skill wyckoff (find_range + analyse của screen.py),
bổ sung danh sách sự kiện, mốc giá và sức mạnh tương đối (RS) so với VNINDEX.

Đầu vào: R = list dict {d,o,h,l,c,v} tăng dần theo ngày (giá nghìn đồng, KL triệu cp, KL đã điều chỉnh theo
cổ tức cổ phiếu/thưởng - core/corpact.py). Hàm thuần, không gọi mạng/DB.

Sự kiện tích lũy: PS, SC, AR, ST, UT (vượt trần rồi rơi lại trong Pha B), Spring (kèm loại 1/2/3), Test, SOS, LPS.
Sự kiện phân phối: PSY, BC, AR, ST, UT/UTAD, SOW, LPSY. Mỗi sự kiện có KL/TB20 (vx); ST còn có KL so với SC (vsc).
"""
import datetime as dt
from ..fmt import num, price, day
from . import limits
from .plan import make_plan, supply_sign

ANALYSIS_DAYS = 420          # cùng cửa sổ dữ liệu với skill (fetch 420 ngày)
AR_WIN = 45                  # AR = đỉnh cao nhất 45 phiên sau SC (30 phiên sau BC với phân phối) - xem pick_ar
# nhịp phản ứng đầu tiên (chỉ để nhận ra "phá vỡ sớm"): cao hơn SC ≥ 5%, rồi lùi lại ≥ 60% nhịp đó trong 45 phiên
AR_MOVE = 0.05
AR_BACK = 0.6
AR_CONFIRM = 45
UT_HOLD = 5                  # vượt trần/đỉnh: đóng cửa lại dưới trong 5 phiên = upthrust; giữ trên 5 phiên = đi tiếp
UTAD_MIN = 15                # upthrust ít nhất 15 phiên sau AR và sau một ST mới là UTAD (Pha C); sớm hơn là UT (Pha B)
SPRING_FRESH = 40            # Spring cũ hơn 40 phiên (chưa có SOS) không còn coi là Pha C
PS_LOOK = 30                 # PS/PSY: tìm trong 30 phiên trước SC/BC
CLIMAX = 1.5                 # KL ≥ 1,5×TB20 hoặc biên độ ≥ 1,5×TB20 biên độ: phiên cao trào (SC/BC)


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _ratio(a, b):
    return round(a / b, 2) if b else None


def trim(R, days=ANALYSIS_DAYS, today=None):
    today = today or dt.date.today()
    since = (today - dt.timedelta(days=days)).isoformat()
    return [r for r in R if r["d"] >= since]


def _spread_x(R, i, w=20):
    """Biên độ phiên i so với TB biên độ w phiên trước."""
    avg = _mean([x["h"] - x["l"] for x in R[max(0, i - w):i]])
    return (R[i]["h"] - R[i]["l"]) / avg if avg > 0 else None


def close_pos(bar):
    """Vị trí giá đóng cửa trong biên độ phiên (0 = đáy, 1 = đỉnh); phiên không biên độ coi là 1 nếu tăng."""
    rng = bar["h"] - bar["l"]
    return (bar["c"] - bar["l"]) / rng if rng > 0 else 1.0


def pick_ar(R, i0, end, up=True, win=AR_WIN, lim=None):
    """(AR, phá vỡ sớm): AR = cao nhất (up) / thấp nhất trong `win` phiên sau SC/BC (cách cũ, giữ có chủ đích);
    phá vỡ sớm = chỉ số phiên đóng cửa vượt đỉnh (thủng đáy) của nhịp phản ứng đầu tiên với KL ≥ 1,5×TB20 hoặc giá
    trần/sàn TRONG cửa sổ đó - cú phá vỡ này đã bị gộp vào AR, None nếu không có.

    Vì sao không lấy nhịp phản ứng đầu tiên làm AR (đúng sách hơn): đã thử 12/2026, cả hai cách (mọi vùng / chỉ vùng có
    phá vỡ sớm) đều làm backtest kém đi. Cú phá vỡ khi vùng chưa tới 45 phiên phần lớn là phá vỡ giả: Pha B quá ngắn,
    Nhân chưa đủ cho một đợt tăng. Cửa sổ 45 phiên vì vậy là bộ lọc "Nhân tối thiểu"; app chỉ cảnh báo phá vỡ sớm."""
    n = min(end, len(R)); stop = min(n, i0 + win)
    lo = i0 + 1 if up else i0 + 3
    if stop <= lo:
        return None, None
    ext = (lambda i: R[i]["h"]) if up else (lambda i: R[i]["l"])
    old = (max if up else min)(range(lo, stop), key=ext)
    fr = first_reaction(R, i0, n, up=up, win=win)
    if fr is None or fr == old:
        return old, None
    V = [x["v"] for x in R]
    lvl = ext(fr)
    for i in range(fr + 5, stop):
        if ((R[i]["c"] > lvl) if up else (R[i]["c"] < lvl)) and (
                V[i] >= 1.5 * _mean(V[max(0, i - 20):i]) or (lim is not None and lim[i] == ("up" if up else "dn"))):
            return old, i
    return old, None


def first_reaction(R, i0, end, up=True, win=AR_WIN, move=AR_MOVE):
    """Đỉnh (up) / đáy (down) của NHỊP PHẢN ỨNG ĐẦU TIÊN sau phiên i0 (SC / BC) - đó là AR.
    Điều kiện: cao/thấp nhất kể từ i0, cách giá i0 ≥ move, rồi giá quay lại ≥ AR_BACK nhịp đó trong AR_CONFIRM phiên
    trước khi vượt mức đó. Không có thì: cửa sổ đã đủ `win` phiên -> cao/thấp nhất cửa sổ (cách cũ), chưa đủ -> None
    (AR chưa xác nhận: chưa thành vùng). Trước đây AR = đỉnh cao nhất 45 phiên nên cú phá vỡ sớm bị nuốt vào AR."""
    n = min(end, len(R))
    base = R[i0]["l"] if up else R[i0]["h"]
    ext = (lambda i: R[i]["h"]) if up else (lambda i: R[i]["l"])
    stop = min(n, i0 + win)
    best = None
    for i in range(i0 + 1, stop):
        x = ext(i)
        if best is not None and (x <= best if up else x >= best):
            continue
        best = x
        if (x < base * (1 + move)) if up else (x > base * (1 - move)):
            continue
        thr = x - (x - base) * AR_BACK if up else x + (base - x) * AR_BACK
        for j in range(i + 1, min(n, i + 1 + AR_CONFIRM)):
            if (R[j]["h"] > x) if up else (R[j]["l"] < x):
                break
            if (R[j]["l"] <= thr) if up else (R[j]["h"] >= thr):
                return i
    if n >= i0 + win and stop > i0 + 1:
        return (max if up else min)(range(i0 + 1, stop), key=ext)
    return None


def find_range(R, lookback=190, lim=None):
    """(sc, ar, mlo_i): vùng đáy GẦN NHẤT sau đỉnh lớn gần nhất.
    SC = đáy cục bộ sớm nhất trong dải 8% trên đáy thấp nhất (đáy thấp nhất có thể là Spring về sau).
    AR = đỉnh cao nhất 45 phiên sau SC (pick_ar; phá vỡ sớm bị gộp vào AR thì analyse() gắn sự kiện "Phá vỡ sớm")."""
    n = len(R); S = max(0, n - lookback)
    pk = max(range(S, max(S + 1, n - 20)), key=lambda i: R[i]["h"])
    if n - 5 - pk >= 25: S = pk
    mlo_i = min(range(S, n), key=lambda i: R[i]["l"]); mlo = R[mlo_i]["l"]
    loc = [i for i in range(S, n - 5) if R[i]["l"] <= mlo * 1.08
           and R[i]["l"] == min(r["l"] for r in R[max(S, i-5):i+6])] or [mlo_i]
    sc = loc[0]
    ar, _ = pick_ar(R, sc, n, up=True, lim=lim)
    return sc, ar, mlo_i


def _ret(R, k):
    return R[-1]["c"] / R[-1 - k]["c"] - 1 if len(R) > k else None


def rs_vs_index(R, IDX):
    """Chênh lệch % thay đổi giá mã so với VNINDEX trong 5/20/60 phiên (theo ngày khớp)."""
    if not IDX: return {}
    idx_by_d = {r["d"]: r for r in IDX}
    common = [r for r in R if r["d"] in idx_by_d]
    I = [idx_by_d[r["d"]] for r in common]
    out = {}
    for k in (5, 20, 60):
        a, b = _ret(common, k), _ret(I, k)
        out[f"rs{k}"] = None if a is None or b is None else round((a - b) * 100, 1)
    return out


RS_WIN = 120


def rs_line(R, IDX, d):
    """Đường RS = giá mã ÷ VNINDEX từng phiên của R, thang 100 = đỉnh RS của RS_WIN phiên tới phiên `d`.
    v: RS (None nếu thiếu VNINDEX phiên đó); hi: đỉnh RS của RS_WIN phiên tới phiên đó; now: RS tại `d`; peak: ngày
    có đỉnh. None khi chưa đủ RS_WIN phiên."""
    ix = {r["d"]: r["c"] for r in IDX}
    v = [r["c"] / ix[r["d"]] if ix.get(r["d"]) else None for r in R]
    hi = [max(x for x in v[i - RS_WIN + 1:i + 1] if x) if v[i] and i >= RS_WIN - 1 else None for i in range(len(v))]
    n = max((i for i, r in enumerate(R) if r["d"] <= d and hi[i]), default=None)
    if n is None: return None
    pct = lambda xs: [x and round(x / hi[n] * 100, 2) for x in xs]
    return dict(d=R[n]["d"], now=round(v[n] / hi[n] * 100, 1), peak=R[v.index(hi[n], n - RS_WIN + 1)]["d"], v=pct(v), hi=pct(hi))


def _climax(R, V, i):
    """Phiên cao trào: KL hoặc biên độ ≥ CLIMAX lần TB20."""
    vx = _ratio(V[i], _mean(V[max(0, i - 20):i])) or 0
    sx = _spread_x(R, i) or 0
    return vx >= CLIMAX or sx >= CLIMAX


def _preliminary(R, V, i0, S, up):
    """PS (up=False: đáy) / PSY (up=True: đỉnh): điểm dừng sơ bộ trong PS_LOOK phiên trước SC/BC - đỉnh/đáy cục bộ
    (±3 phiên) có KL ≥ 1,5×TB20, chưa thấp hơn SC (cao hơn BC). Lấy điểm gần SC/BC nhất; không có thì None."""
    ext = (lambda i: R[i]["h"]) if up else (lambda i: R[i]["l"])
    for i in range(i0 - 3, max(S, i0 - PS_LOOK, 20) - 1, -1):
        w = [ext(j) for j in range(max(0, i - 3), min(len(R), i + 4))]
        if ext(i) != (max(w) if up else min(w)):
            continue
        if (ext(i) >= ext(i0)) if up else (ext(i) <= ext(i0)):
            continue
        if V[i] >= CLIMAX * _mean(V[i - 20:i]):
            return i
    return None


def _upthrusts(R, k0, end, top, hold=UT_HOLD):
    """Các lần vượt `top` rồi đóng cửa lại dưới trong `hold` phiên, từ k0 tới end: [(phiên cao nhất, phiên xác nhận)].
    Cụm = các phiên liền nhau có giá cao ≥ top·0,97. Giữ trên top ≥ hold phiên liên tiếp thì không phải upthrust."""
    out, k, n = [], k0, min(end, len(R))
    while k < n:
        if R[k]["h"] < top * 0.97:
            k += 1; continue
        j = k
        while j + 1 < n and R[j + 1]["h"] >= top * 0.97: j += 1
        b = max(range(k, j + 1), key=lambda i: R[i]["h"])
        if R[b]["h"] > top:
            run = best = 0
            for i in range(k, min(len(R), b + hold + 1)):
                run = run + 1 if R[i]["c"] > top else 0; best = max(best, run)
            back = next((i for i in range(b, min(len(R), b + hold + 1)) if R[i]["c"] < top), None)
            if back is not None and best < hold:
                out.append((b, back))
        k = j + 1
    return out


def distribution(R, lookback=190):
    """Vùng phân phối gần nhất (ngược với tích lũy) hoặc None.
    BC = đỉnh cục bộ sớm nhất trong dải 5% dưới đỉnh cao nhất, sau đợt tăng ≥ 30%; AR = đáy nhịp giảm đầu tiên sau BC;
    sau đó dò ST quanh đỉnh và upthrust (vượt đỉnh rồi đóng cửa lại dưới trong UT_HOLD phiên): UT nếu sớm (Pha B),
    UTAD nếu ≥ UTAD_MIN phiên sau AR và đã có ST (Pha C). SOW = đóng cửa thủng đáy AR với KL ≥ 1,5×TB20,
    LPSY = nhịp hồi sau SOW không vượt lại đáy AR, KL thấp hơn. Ice = đường hỗ trợ của các đáy Pha B (≥ đáy AR).
    Vùng chỉ bị hủy khi giá giữ trên đỉnh BC+2% ít nhất UT_HOLD phiên liên tiếp (trước đây 1 phiên là hủy, nên UTAD
    kiểu đóng cửa trên đỉnh 1–3 phiên rồi rơi lại bị bỏ sót)."""
    n = len(R); S = max(0, n - lookback)
    if n - S < 60:
        return None
    V = [r["v"] for r in R]
    avg = lambda i: _mean(V[max(0, i - 20):i])
    # BC = đỉnh cục bộ SỚM NHẤT trong dải 5% dưới đỉnh cao nhất (đỉnh cao nhất có thể là UTAD về sau)
    mx = max(R[i]["h"] for i in range(S, n - 10))
    bc = next((i for i in range(S, n - 10) if R[i]["h"] >= mx * 0.95
               and R[i]["h"] == max(r["h"] for r in R[max(S, i - 5):i + 6])),
              max(range(S, n - 10), key=lambda i: R[i]["h"]))
    if R[bc]["h"] < 1.3 * min(r["l"] for r in R[max(0, bc - 250):bc + 1]):
        return None                                         # trước BC không có đợt tăng đáng kể
    if bc + 3 >= min(n, bc + 30):
        return None
    ar, _ = pick_ar(R, bc, n, up=False, win=30)
    if ar is None:
        return None
    top, bot = R[bc]["h"], R[ar]["l"]
    if bot > top * 0.93:
        return None                                         # vùng quá hẹp
    run = 0
    for i in range(ar, n):                                  # giữ trên đỉnh ≥ UT_HOLD phiên: đã tăng tiếp, không phải phân phối
        run = run + 1 if R[i]["c"] > top * 1.02 else 0
        if run >= UT_HOLD:
            return None
    ev = lambda i, k, pos: dict(d=R[i]["d"], k=k, pos=pos, price=R[i]["l"] if pos == "low" else R[i]["h"],
                                v=round(V[i], 2), vx=_ratio(V[i], avg(i)))
    events = [dict(ev(bc, "BC", "high"), climax=_climax(R, V, bc)), ev(ar, "AR", "low")]
    psy = _preliminary(R, V, bc, max(0, bc - PS_LOOK), up=True)
    if psy is not None:
        events.append(ev(psy, "PSY", "high"))
    sow = next((i for i in range(ar + 3, n) if R[i]["c"] < bot and V[i] >= 1.5 * avg(i)), None)
    end = sow if sow is not None else n
    uts = _upthrusts(R, ar + 1, end, top)
    ut_bars = {b for b, _ in uts}
    k = ar + 1; st_seen = False
    while k < end:                                          # các lần quay lại gần đỉnh mà không vượt: ST
        if R[k]["h"] >= top * 0.97:
            j = k
            while j + 1 < end and R[j + 1]["h"] >= top * 0.97: j += 1
            b = max(range(k, j + 1), key=lambda i: R[i]["h"])
            if b not in ut_bars and R[b]["h"] <= top:
                events.append(ev(b, "ST", "high"))
            k = j + 1
        else:
            k += 1
    for b, back in uts:
        st_seen = any(e["k"] == "ST" and e["d"] < R[b]["d"] for e in events)
        kind = "UTAD" if b - ar >= UTAD_MIN and st_seen else "UT"
        events.append(dict(ev(b, kind, "high"), conf=R[back]["d"]))
    # Ice: đáy cục bộ (±5) cao nhất trong khoảng [đáy AR, đáy AR +8%] giữa AR và SOW
    piv = [R[i]["l"] for i in range(ar + 1, max(ar + 1, end - 2))
           if R[i]["l"] == min(x["l"] for x in R[max(ar, i - 5):i + 6]) and bot <= R[i]["l"] <= bot * 1.08]
    ice = max(piv) if piv else bot
    lpsy = None
    if sow is not None:
        events.append(ev(sow, "SOW", "low"))
        if sow + 2 < n:
            j = max(range(sow + 1, n), key=lambda i: R[i]["h"])
            if j > sow and R[j]["h"] <= bot * 1.03 and _mean(V[sow + 1:j + 1]) < V[sow] and R[-1]["c"] < R[j]["h"]:
                lpsy = j; events.append(ev(j, "LPSY", "high"))
    c = R[-1]["c"]
    tag = ("LPSY" if lpsy is not None else "Markdown" if sow is not None and c < bot * 0.9 else
           "SOW" if sow is not None else "UTAD" if any(e["k"] == "UTAD" for e in events) else "Pha B?")
    events.sort(key=lambda e: e["d"])
    return dict(tag=tag, top=top, bot=bot, ice=ice, start=R[bc]["d"], events=events)


NAMES = {"acc1": "Tích lũy mẫu 1 (có Spring)", "acc2": "Tích lũy mẫu 2 (không Spring, đáy nâng)",
         "dist1": "Phân phối mẫu 1 (có UTAD)", "dist2": "Phân phối mẫu 2 (không UTAD, đỉnh hạ)",
         "reacc": "Tái tích lũy (nghỉ giữa xu hướng tăng)", "redist": "Tái phân phối (nghỉ giữa xu hướng giảm)"}
ACC_NOTE = {"A": "Pha A: vừa dừng giảm, chưa có ST KL thấp hơn SC. Chưa mua.",
            "B": "Pha B: đang tích lũy. Chờ Spring hoặc đáy nâng, rồi SOS vượt trần.",
            "C": "Pha C: vừa có Spring. Chỉ thăm dò nhỏ ở lần Test (KL thấp hơn Spring, đáy cao hơn), chờ SOS.",
            "D": "Pha D: đã có sức mạnh. Vùng mua LPS/Backup theo kế hoạch.",
            "E": "Pha E: đã tăng xa vùng. Không mua đuổi, chờ nền mới."}


def lower_highs(R, ar, w=5):
    """Chuỗi đỉnh hạ sau AR (gồm cả AR): list chỉ số các đỉnh, mỗi đỉnh thấp hơn đỉnh trước.
    Đỉnh = phiên có H cao nhất trong ±w phiên (cần ≥ 2 phiên bên phải để xác nhận).
    Chỉ tính khi giá chưa đóng cửa vượt đỉnh gần nhất (chuỗi chưa bị phá); [] nếu không có."""
    n = len(R)
    H = [x["h"] for x in R]
    piv = [i for i in range(ar + 1, n - 2)            # > bên trái (kể cả AR, bỏ đỉnh bằng nhau), ≥ bên phải
           if H[i] > max(H[max(ar, i - w):i]) and H[i] >= max(H[i + 1:i + w + 1])]
    chain = [ar]
    for i in piv:
        if R[i]["h"] < R[chain[-1]]["h"]:
            chain.append(i)
        else:                        # đỉnh mới cao hơn: chuỗi đỉnh hạ bắt đầu lại từ đỉnh này
            chain = [i]
    if len(chain) < 3 or max(x["c"] for x in R[chain[-1]:]) > R[chain[-1]]["h"]:
        return []
    return chain


def test_kind(R, V, b, sc, sup, back=2):
    """Gọi tên một lần quay về đáy vùng (phiên b):
    - Spring: thủng ĐÁY THẤP NHẤT trước đó của vùng (không chỉ SC) rồi đóng cửa lại trên đáy vùng trong `back` phiên;
    - Thủng đáy / SOW: đóng cửa vẫn dưới đáy vùng (SOW khi KL ≥ 1,5 lần TB20) – chưa phải Spring;
    - ST: còn lại (chạm đáy cũ, hoặc thủng SC nhưng không thấp hơn đáy trước đó)."""
    if R[b]["l"] >= sup:
        return "ST"
    if not any(R[i]["c"] >= sup for i in range(b, min(b + back + 1, len(R)))):
        return "SOW" if V[b] >= 1.5 * _mean(V[max(0, b - 20):b]) else "Thủng đáy"
    prior = min(x["l"] for x in R[sc:b])
    return "Spring" if R[b]["l"] < prior else "ST"


def spring_type(depth, vx):
    """Loại Spring theo Pruden: 3 = thủng nông (≤ 3%) KL thấp, mua được ngay ở Test; 1 = thủng sâu (> 7%) hoặc
    KL lớn (≥ 1,5×TB20) - rũ bỏ mạnh, cần Test KL thấp xác nhận và dễ là gãy thật; 2 = ở giữa."""
    if depth > 0.07 or (vx or 0) >= 1.5:
        return 1
    return 3 if depth <= 0.03 and (vx or 9) < 1.0 else 2


def is_test2(R, V, t, ie, lim=None, look=15, bounce=0.05):
    """Phiên t có phải lần Test (lần test thứ 2) của Spring/ST ở phiên ie không: ie cách t 3–look phiên, sau ie giá đã
    bật ≥ bounce với ít nhất một phiên tăng KL ≥ TB20 (cầu vào), hôm nay lùi lại (đóng cửa thấp hơn hôm qua hoặc
    đáy thấp hơn), đáy hôm nay cao hơn đáy ie, KL dưới TB20 và dưới KL của ie, không đóng cửa ở giá sàn."""
    if not (3 <= t - ie <= look) or R[t]["l"] <= R[ie]["l"] or any(R[i]["l"] <= R[ie]["l"] for i in range(ie + 1, t)):
        return False
    if lim and lim[t] == "dn":
        return False
    mid = range(ie + 1, t)
    if max(R[i]["h"] for i in mid) < R[ie]["l"] * (1 + bounce):
        return False
    if not any(R[i]["c"] > R[i - 1]["c"] and V[i] >= _mean(V[i - 20:i]) for i in mid):
        return False
    pull = R[t]["c"] < R[t - 1]["c"] or R[t]["l"] < R[t - 1]["l"]
    return pull and V[t] < _mean(V[t - 20:t]) and V[t] < V[ie]


def vsa_bar(R, V, lim=None):
    """Đọc nỗ lực – kết quả của phiên cuối: dict(spread_x, close_pos, label). Nhãn:
    'Sàn' / 'Trần' (đóng cửa ở giá sàn/trần: KL thấp vì hết người mua/bán, không đọc như cạn cung/cầu),
    'Nỗ lực không kết quả' (KL ≥ 1,5×TB20 mà biên độ < 0,7×TB: có lực đối ứng hấp thụ),
    'Không cung' (phiên giảm biên độ hẹp, KL thấp hơn 2 phiên trước), 'Không cầu' (phiên tăng tương tự), hoặc ''."""
    i = len(R) - 1
    sx = _spread_x(R, i); vx = _ratio(V[i], _mean(V[-21:-1])) or 0
    label = ""
    if lim and lim[i] == "dn":
        label = "Sàn"
    elif lim and lim[i] == "up":
        label = "Trần"
    elif sx is not None and vx >= 1.5 and sx < 0.7:
        label = "Nỗ lực không kết quả"
    elif sx is not None and sx < 0.7 and V[i] < min(V[i - 1], V[i - 2]):
        label = "Không cung" if R[i]["c"] < R[i - 1]["c"] else "Không cầu" if R[i]["c"] > R[i - 1]["c"] else ""
    return dict(spread_x=None if sx is None else round(sx, 2), close_pos=round(close_pos(R[i]), 2), label=label)


VSA_NOTE = {"Sàn": "Hôm nay đóng cửa giá sàn: KL thấp là vì hết người mua, không phải cạn cung. Không mua.",
            "Trần": "Hôm nay đóng cửa giá trần: cầu rất mạnh (KL thấp là vì hết người bán).",
            "Nỗ lực không kết quả": "Hôm nay KL lớn mà giá đi rất ít: có lực đối ứng (nỗ lực không có kết quả).",
            "Không cung": "Hôm nay là phiên không cung (giảm biên độ hẹp, KL thấp): bên bán yếu.",
            "Không cầu": "Hôm nay là phiên không cầu (tăng biên độ hẹp, KL thấp): bên mua chưa vào."}


def classify(r):
    """Mã đang giống biến thể sơ đồ nào: dict(variant acc1/acc2/dist1/dist2/None, phase A–E/None, title, note)."""
    dd = r.get("distrib")
    vnote = VSA_NOTE.get((r.get("vsa") or {}).get("label") or "", "")
    if dd and dd["tag"] != "Pha B?":
        v = "dist1" if any(e["k"] == "UTAD" for e in dd["events"]) else "dist2"
        ph = {"UTAD": "C", "SOW": "D", "LPSY": "D", "Markdown": "E"}[dd["tag"]]
        note = {"C": "Pha C: vừa vượt đỉnh rồi rơi lại (UTAD). Không mua phá đỉnh; đang giữ thì siết cắt lỗ.",
                "D": "Pha D: đã thủng đáy vùng (SOW), cung áp đảo. Không bắt đáy.",
                "E": "Pha E: đang giảm giá (Markdown). Đứng ngoài, chờ vùng tích lũy mới."}[ph]
        return dict(variant=v, phase=ph, title=NAMES[v], note=f"{note} {vnote}".strip())
    tag = r["tag"]
    if tag == "mới tạo đáy":
        return dict(variant=None, phase="A", title="Vừa tạo đáy mới", note="Chưa thành vùng: chờ AR rồi ST.")
    ks = [e["k"] for e in r["events"]]
    v = "acc1" if "Spring" in ks else "acc2"
    if tag == "SOS hỏng":
        return dict(variant=v, phase=None, title=NAMES[v] + " – thất bại",
                    note="Đã vượt trần rồi rơi sâu lại vào vùng: cấu trúc hỏng, có thể chuyển thành phân phối.")
    down = r.get("ma200") and r["ma50"] < r["ma200"]
    brk = next((e for e in reversed(r["events"]) if e["k"] in ("Spring", "SOW", "Thủng đáy")), None)
    if tag == "dưới hỗ trợ" and down and brk and (brk["vx"] or 0) >= 1.5:
        # thủng đáy với KL lớn trong xu hướng giảm: SOW của vùng tái phân phối, không phải Spring
        return dict(variant="redist", phase="D", title=NAMES["redist"],
                    note="Pha D: thủng đáy vùng với KL lớn (≥ 1,5 lần TB20) khi MA50 < MA200: cung áp đảo, "
                         "xu hướng giảm đang tiếp diễn. Không bắt đáy, chờ vùng tích lũy mới.")
    if tag == "dưới hỗ trợ":
        return dict(variant="acc1", phase="C", title="Đang thủng hỗ trợ: Spring hoặc gãy thật",
                    note="Thành Spring (mẫu 1) nếu đóng cửa lại trên đáy SC với KL thấp; KL lớn mà không lấy lại "
                         "được đáy là gãy thật, giá có thể giảm tiếp.")
    # Pha C chỉ khi Spring còn mới (≤ SPRING_FRESH phiên); ST chỉ mở Pha B khi KL thấp hơn SC (lý thuyết: ST yếu hơn SC)
    fresh = r.get("spring_age") is not None and r["spring_age"] <= SPRING_FRESH
    st_ok = any(e["k"] == "ST" and (e.get("vsc") is None or e["vsc"] < 1) for e in r["events"]) or "UT" in ks
    ph = ("D" if tag.startswith("D") else "E" if tag == "E?" else "C" if fresh
          else "B" if st_ok or "Spring" in ks else "A")
    note = ACC_NOTE[ph]
    if ph == "B" and "Spring" in ks and not fresh:
        note += f" Spring đã cũ (hơn {SPRING_FRESH} phiên) mà chưa có SOS: không còn là tín hiệu Pha C."
    sc_ev = next((e for e in r["events"] if e["k"] == "SC"), None)
    if sc_ev and sc_ev.get("climax") is False and ph in ("A", "B", "C"):
        note += " SC không có KL/biên độ cao trào: lực bán có thể chưa cạn hết."
    if r.get("weak_drop"):   # vùng sau nhịp giảm < 20%: nghỉ giữa xu hướng tăng
        return dict(variant="reacc", phase=ph, title=NAMES["reacc"],
                    note=f"Vùng đi ngang sau nhịp điều chỉnh nông ({r.get('drop')}% từ đỉnh). {note} "
                         f"App chưa báo mua với tái tích lũy (chưa kiểm chứng bằng backtest). {vnote}".strip())
    if ph in ("A", "B"):     # Pha C chưa tới: chưa biết có Spring (mẫu 1) hay đáy nâng (mẫu 2)
        v, title = "acc", "Tích lũy – chưa rõ mẫu 1 hay 2 (Pha C sẽ quyết định)"
    else:
        title = NAMES[v]
    if dd:   # vùng đi ngang ngay sau đợt tăng ≥ 30%: đọc theo tích lũy hay phân phối đều được
        note += " Lưu ý: vùng này nằm ngay sau một đợt tăng mạnh (BC), cũng có thể là phân phối; SOS hay SOW sẽ cho biết."
    if any(e["k"] == "Phá vỡ sớm" for e in r["events"]):
        note += (" Đã có phiên phá vỡ KL lớn khi vùng chưa tới 45 phiên: app không coi là SOS (Nhân còn ngắn, backtest "
                 "cho thấy phần lớn là phá vỡ giả) mà gộp vào trần vùng.")
    if r.get("lh"):
        note += (f" ⚠ {len(r['lh'])} đỉnh hạ liên tiếp: mỗi nhịp hồi yếu hơn, cầu chưa vào. "
                 f"Spring/ST chỉ đáng tin khi giá đóng cửa vượt {price(r['lh'][-1]['h'])} với KL tăng.")
    if vnote:
        note += " " + vnote
    return dict(variant=v, phase=ph, title=title, note=note)


def is_sos(R, V, i, res, lim=None):
    """Phiên i là SOS: đóng cửa trên trần với KL ≥ 1,5×TB20, hoặc đóng cửa giá trần (trần trắng: KL thấp vì hết
    người bán, cầu mạnh nhất - trước đây bị bỏ sót vì KL không đủ lớn)."""
    if R[i]["c"] <= res:
        return False
    if lim and lim[i] == "up":
        return True
    return V[i] >= 1.5 * _mean(V[i - 20:i])


def sos_weak(R, i, lim=None) -> str:
    """Nỗ lực – kết quả của phiên SOS: '' nếu tốt; lý do nếu yếu (đóng cửa nửa dưới phiên = râu trên dài, cung chặn;
    biên độ < 0,8×TB20 = KL lớn mà giá đi ít). Chỉ cảnh báo, không loại SOS: backtest 2019–2026 lọc bỏ SOS yếu
    không cải thiện kết quả ở giai đoạn nào (R TB theo luật ẩn +0,10 so với +0,12 khi không lọc)."""
    if lim and lim[i] == "up":
        return ""
    why = []
    if close_pos(R[i]) < 0.5:
        why.append("đóng cửa nửa dưới phiên (râu trên dài)")
    sx = _spread_x(R, i)
    if sx is not None and sx < 0.8:
        why.append("biên độ hẹp so với KL (nỗ lực không kết quả)")
    return ", ".join(why)


def analyse(R, IDX=None, floor=None, lookback=190, keep_distrib=False):
    """Trả dict kết quả. R phải là dữ liệu đã cắt ~420 ngày (dùng trim()).
    floor = sàn niêm yết (HOSE/HNX/UPCOM): làm tròn giá kế hoạch theo bước giá và nhận diện phiên trần/sàn
    (biên độ ±7/10/15%); None = không làm tròn, không nhận diện trần/sàn.
    lookback = số phiên cuối được dò vùng tích lũy/phân phối (trang mã cho người dùng tự chọn khoảng).
    keep_distrib = giữ vùng phân phối dù sau đó đã có vùng tích lũy mới (người dùng tự chọn khoảng để xem cả hai)."""
    n = len(R)
    if n < 120:
        return None
    V = [r["v"] for r in R]
    c = R[-1]["c"]
    avg20 = _mean(V[-20:])
    lim = limits.series(R, floor)
    base = dict(
        d=R[-1]["d"], c=c, chg=round((c / R[-2]["c"] - 1) * 100, 2), v=round(V[-1], 2),
        vx=_ratio(V[-1], _mean(V[-21:-1])),
        ma20=round(_mean([r["c"] for r in R[-20:]]), 3), ma50=round(_mean([r["c"] for r in R[-50:]]), 3),
        ma200=round(_mean([r["c"] for r in R[-200:]]), 3) if n >= 200 else None,
        avg20=round(avg20, 3), liq=round(avg20 * c, 1),             # tỷ đồng/ngày
        lo52=min(r["l"] for r in R[-250:]), hi52=max(r["h"] for r in R[-250:]),
        limit=lim[-1], vsa=vsa_bar(R, V, lim),
    )
    base["pos52"] = round((c - base["lo52"]) / max(base["hi52"] - base["lo52"], 1e-9) * 100)
    base.update(rs_vs_index(R, IDX))
    base["distrib"] = distribution(R, lookback)

    sc, ar, mlo_i = find_range(R, lookback, lim)
    if ar is None or ar <= sc + 2:
        out = dict(base, tag="mới tạo đáy", stage="new", events=[], range=None, levels={})
        out["schema"] = classify(out)
        return out

    dd = base["distrib"]
    if dd and dd["events"][-1]["d"] < R[sc]["d"] and not keep_distrib:
        base["distrib"] = None           # phân phối đã xong, giá đã tạo vùng tích lũy mới sau đó
    hi_before = max(r["h"] for r in R[max(0, sc-250):sc+1])
    drop = 1 - R[sc]["l"] / hi_before
    res, sup = R[ar]["h"], R[sc]["l"]
    avg = lambda i: _mean(V[max(0, i-20):i])
    ev = lambda i, k, pos: dict(d=R[i]["d"], k=k, pos=pos, price=R[i]["l"] if pos == "low" else R[i]["h"],
                                v=round(V[i], 2), vx=_ratio(V[i], avg(i)))
    events = [dict(ev(sc, "SC", "low"), climax=_climax(R, V, sc)), ev(ar, "AR", "high")]
    ps = _preliminary(R, V, sc, max(0, sc - PS_LOOK), up=False)
    if ps is not None:
        events.append(ev(ps, "PS", "low"))
    sc_v = _mean(V[max(0, sc - 1):sc + 2]) or 1e-9          # KL quanh SC (SC thường kéo dài 1–3 phiên)
    _, early = pick_ar(R, sc, n, up=True, lim=lim)
    if early is not None:
        events.append(ev(early, "Phá vỡ sớm", "high"))

    sos = None
    for i in range(ar + 5, n):
        if is_sos(R, V, i, res, lim):
            sos = i; break
    seg_end = sos if sos is not None else n

    # các lần quay về gần đáy sau AR: ST / Spring (kèm KL so với SC, loại Spring)
    tests = []
    k = ar + 1
    while k < n:
        if R[k]["l"] <= sup * 1.04:
            j = k
            while j + 1 < n and R[j + 1]["l"] <= sup * 1.04: j += 1
            b = min(range(k, j + 1), key=lambda i: R[i]["l"])
            e = ev(b, test_kind(R, V, b, sc, sup), "low")
            e["vsc"] = round(V[b] / sc_v, 2)
            if lim[b] == "dn":
                e["lim"] = "dn"
            if e["k"] == "Spring":
                depth = (sup - R[b]["l"]) / sup
                e["depth"] = round(depth * 100, 1); e["stype"] = spring_type(depth, e["vx"])
            if e["k"] in ("ST", "Spring"):
                tests.append((b, e["k"]))
            events.append(e)
            k = j + 1
        else:
            k += 1
    # Test (lần test thứ 2) sau mỗi Spring/ST: phiên đầu tiên thỏa is_test2
    taken = {e["d"] for e in events}
    spring_i = None
    for ie, kind in tests:
        if kind == "Spring":
            spring_i = ie
        t = next((t for t in range(ie + 3, min(n, ie + 16)) if is_test2(R, V, t, ie, lim)), None)
        if t is None:
            continue
        same = next((e for e in events if e["d"] == R[t]["d"]), None)
        if same is None:
            events.append(dict(ev(t, "Test", "low"), of=R[ie]["d"], of_k=kind)); taken.add(R[t]["d"])
        elif same["k"] == "ST":                      # lần chạm đáy này chính là lần test thứ 2: gọi là Test
            same.update(k="Test", of=R[ie]["d"], of_k=kind)
    # UT trong Pha B: vượt trần (AR) rồi đóng cửa lại dưới trần, chưa phải SOS
    for b, back in _upthrusts(R, ar + 1, seg_end, res):
        if R[b]["d"] not in taken:
            events.append(dict(ev(b, "UT", "high"), conf=R[back]["d"])); taken.add(R[b]["d"])
    # Creek: đường kháng cự của các đỉnh hồi trong vùng = đỉnh cục bộ (±5) cao nhất trong [trần −8%, trần) giữa AR và SOS
    piv = [R[i]["h"] for i in range(ar + 1, max(ar + 1, seg_end - 2))
           if R[i]["h"] == max(x["h"] for x in R[max(ar, i - 5):i + 6]) and res * 0.92 <= R[i]["h"] < res]
    creek = max(piv) if piv else res

    dist = c / res - 1
    extra = ""; pk = None; lps = None; t = None
    levels = dict(support=sup, resistance=res, invalid=sup, creek=creek)
    weak = sos_weak(R, sos, lim) if sos is not None else ""
    if sos is not None:
        events.append(dict(ev(sos, "SOS", "high"), weak=weak) if weak else ev(sos, "SOS", "high"))
        pk = max(range(sos, n), key=lambda i: R[i]["h"])
        up_v = _mean(V[sos:pk + 1]); pb_v = _mean(V[pk + 1:])
        if dist > 0.25:
            tag = "E?"
        elif dist < -0.06:
            tag = "SOS hỏng"
        elif pk >= n - 3 and c >= R[pk]["h"] * 0.97:
            tag = "D-SOS"
        elif pb_v < up_v * 0.8:
            tag = "D-LPS"
        else:
            tag = "D-LPS?"; extra = "KL lùi lớn"
        if pk > sos:
            events.append(ev(pk, "Đỉnh sau SOS", "high"))
        if tag.startswith("D-LPS") and pk < n - 1:
            lps = min(range(pk + 1, n), key=lambda i: R[i]["l"])
            events.append(ev(lps, "LPS?" if tag == "D-LPS?" else "LPS", "low"))
            extra = f"lùi {num((c / R[pk]['h'] - 1) * 100)}% từ đỉnh {price(R[pk]['h'])}" + (f", {extra}" if extra else "")
            levels = dict(support=R[lps]["l"], resistance=R[pk]["h"], invalid=round(min(res * 0.94, R[lps]["l"]), 3),
                          creek=creek)
        elif tag == "D-SOS":
            levels = dict(support=res, resistance=R[pk]["h"], invalid=round(res * 0.94, 3), creek=creek)
    else:
        t = min(range(ar + 1, n), key=lambda i: R[i]["l"]) if ar + 1 < n else None
        tag = "dưới hỗ trợ" if c < sup else "sát trần" if dist >= -0.06 else "B/C"
        if t is not None and t < n - 5:
            ups = [V[i] for i in range(t + 1, n) if R[i]["c"] > R[i-1]["c"]]
            dns = [V[i] for i in range(t + 1, n) if R[i]["c"] < R[i-1]["c"]]
            rise = c / R[t]["l"] - 1
            if dist >= -0.06 and rise >= 0.12 and _mean(ups) > _mean(dns) * 1.2:
                tag = "D sớm"
                extra = (f"bật +{num(rise * 100)}% từ đáy {price(R[t]['l'])} ngày {day(R[t]['d'])}"
                         f"{' (Spring)' if R[t]['l'] < sup else ''}"
                         + (f", đã vượt Creek {price(creek)}" if c > creek and creek < res else ""))
                levels = dict(support=R[t]["l"], resistance=res, invalid=min(R[t]["l"], sup), creek=creek)
    lh = lower_highs(R, ar) if sos is None else []     # sau SOS thì đỉnh hạ không còn ý nghĩa của vùng
    for i in lh[1:]:
        events.append(ev(i, "Đỉnh hạ", "high"))
    if lh:
        extra = (f"{extra}, " if extra else "") + f"{len(lh) - 1} đỉnh hạ (cầu yếu), phá chuỗi khi đóng > {price(R[lh[-1]]['h'])}"
    weak_drop = drop < 0.20
    stage = ("D" if tag.startswith("D") else "near" if tag == "sát trần" else "below" if tag == "dưới hỗ trợ" else
             "E" if tag == "E?" else "failed" if tag == "SOS hỏng" else "BC")
    events.sort(key=lambda e: e["d"])
    out = dict(base, tag=tag, stage=stage, extra=extra, weak_drop=weak_drop, drop=round(drop * 100, 1),
               dist=round(dist * 100, 1), lps_age=None if lps is None else n - 1 - lps,
               spring_age=None if spring_i is None else n - 1 - spring_i,
               range=dict(start=R[sc]["d"], sup=sup, res=res, creek=creek, sc_d=R[sc]["d"], ar_d=R[ar]["d"]),
               sos=None if sos is None else dict(d=R[sos]["d"], v=round(V[sos], 2), weak=weak,
                                                 vx=_ratio(V[sos], _mean(V[sos-20:sos]))),
               events=events, levels=levels,
               lh=[dict(d=R[i]["d"], h=R[i]["h"]) for i in lh[1:]])
    out["plan"] = make_plan(R, out, dict(sc=sc, ar=ar, sos=sos, pk=pk, lps=lps, t=t), floor)
    out["supply"] = supply_sign(R, floor)
    out["schema"] = classify(out)
    return out
