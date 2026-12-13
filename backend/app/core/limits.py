"""Biên độ giá trần/sàn của thị trường Việt Nam.

Mỗi phiên giá chỉ được dao động trong ±biên độ quanh giá tham chiếu (giá đóng cửa phiên trước):
HOSE ±7%, HNX ±10%, UPCoM ±15% (bỏ qua ngày đầu niêm yết / giao dịch trở lại, biên độ rộng hơn).

Vì sao cần cho Wyckoff: phiên đóng cửa ở giá sàn thường có KL THẤP vì không còn người mua (sàn trắng), không phải vì cạn
cung; phiên trần trắng có KL thấp vì không còn người bán, tức cầu rất mạnh. Đọc KL như thị trường không biên độ sẽ hiểu
ngược cả hai. Phiên trắng (cả phiên đứng ở giá trần/sàn) cũng không mua/bán được như backtest giả định.

Giá trong DB đã điều chỉnh cổ tức/chia tách nên không đúng bước giá: so theo tỷ lệ với dung sai một bước giá.
"""

def tick(p: float, floor: str | None) -> float:
    """Bước giá (nghìn đồng). HOSE: dưới 10.000đ là 10đ, dưới 50.000đ là 50đ, còn lại 100đ.
    HNX/UPCoM/không rõ sàn: 100đ (bội số 100đ hợp lệ ở mọi sàn)."""
    if floor == "HOSE":
        return 0.01 if p < 10 else 0.05 if p < 50 else 0.1
    return 0.1

PCT = {"HOSE": 0.07, "HNX": 0.10, "UPCOM": 0.15}
EPS = 0.002                # dung sai làm tròn (0,2%) ngoài một bước giá


def pct(floor: str | None) -> float | None:
    return PCT.get((floor or "").upper())


def state(bar: dict, prev_c: float, floor: str | None) -> str | None:
    """'dn' = đóng cửa ở giá sàn, 'up' = đóng cửa ở giá trần, None = không (hoặc không rõ sàn)."""
    p = pct(floor)
    if not p or not prev_c or prev_c <= 0:
        return None
    tol = tick(prev_c, floor) / prev_c + EPS
    ret = bar["c"] / prev_c - 1
    if ret <= -p + tol and bar["c"] - bar["l"] <= EPS * bar["c"]:
        return "dn"
    if ret >= p - tol and bar["h"] - bar["c"] <= EPS * bar["c"]:
        return "up"
    return None


def locked(bar: dict, prev_c: float, floor: str | None) -> str | None:
    """Phiên 'trắng': cả phiên đứng ở giá trần/sàn (cao ≈ thấp). 'dn' = không bán được, 'up' = không mua được."""
    s = state(bar, prev_c, floor)
    return s if s and bar["h"] - bar["l"] <= EPS * bar["c"] + tick(prev_c, floor) else None


class _Lazy:
    """state() của từng phiên, chỉ tính khi được hỏi (phân tích chỉ cần vài phiên, tính cả chuỗi mỗi lần thì chậm)."""
    __slots__ = ("R", "floor", "memo")

    def __init__(self, R, floor):
        self.R, self.floor, self.memo = R, floor, {}

    def __len__(self):
        return len(self.R)

    def __getitem__(self, i):
        n = len(self.R)
        if i < 0:
            i += n
        if not 0 <= i < n:
            raise IndexError(i)
        if i not in self.memo:
            self.memo[i] = None if i == 0 or not self.floor else state(self.R[i], self.R[i - 1]["c"], self.floor)
        return self.memo[i]


def series(R: list[dict], floor: str | None):
    """state() cho từng phiên của R (phiên đầu None), dùng như list: lim[i], lim[-1]; tính khi được hỏi."""
    return _Lazy(R, floor)
