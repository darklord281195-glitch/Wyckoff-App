"""Điều chỉnh khối lượng theo cổ tức bằng cổ phiếu / cổ phiếu thưởng.

VNDirect dchart trả GIÁ đã điều chỉnh nhưng KL thì KHÔNG: kiểm tra 99 đợt chia ≥ 20% của 120 mã thanh khoản cao
(12/2026), KL trung vị 40 phiên sau ngày GDKHQ cao hơn 40 phiên trước ~22% (log 0,20, đúng mức của KL chưa điều chỉnh),
trong khi ngày ngẫu nhiên ~0%. Vì vậy so KL của hôm nay với KL ở SC cách đó vài tháng, hoặc TB20 vắt qua ngày GDKHQ,
bị lệch đúng bằng tỷ lệ chia.

Cách sửa: nhân KL các phiên TRƯỚC ngày GDKHQ với (1 + tỷ lệ), để KL cùng đơn vị với giá đã điều chỉnh
(giá đã điều chỉnh × KL đã điều chỉnh = giá trị giao dịch thật). Chỉ tính STOCKDIV (cổ tức cổ phiếu) và KINDDIV
(cổ phiếu thưởng); phát hành quyền mua (ISSUE) không tính vì cổ phiếu mới chỉ lên sàn sau nhiều tuần và không phải ai
cũng mua. Dữ liệu sự kiện: VNDirect finfo, tải lại mỗi tuần và khi giá điều chỉnh của mã thay đổi.
"""
import json, time, datetime as dt, urllib.request

FINFO = "https://api-finfo.vndirect.com.vn/v4/events?q=code:{s}~type:STOCKDIV,KINDDIV&size=200"
HEADERS = {"User-Agent": "Mozilla/5.0"}
MAX_AGE = 7               # ngày

SCHEMA = """
CREATE TABLE IF NOT EXISTS corp_events (sym TEXT, d TEXT, type TEXT, ratio REAL, PRIMARY KEY (sym, d, type));
CREATE TABLE IF NOT EXISTS corp_meta (sym TEXT PRIMARY KEY, updated TEXT);
"""


def fetch(sym: str) -> list[tuple[str, str, float]]:
    """[(ngày GDKHQ, loại, tỷ lệ %)] — tỷ lệ 20 nghĩa là 100:20. Mỗi sự kiện có bản tiếng Việt và tiếng Anh: gộp."""
    req = urllib.request.Request(FINFO.format(s=sym.upper()), headers=HEADERS)
    data = json.load(urllib.request.urlopen(req, timeout=20)).get("data") or []
    out = {}
    for e in data:
        d, r = (e.get("effectiveDate") or "")[:10], e.get("ratio")
        if d and r and r > 0:
            out[(d, e["type"])] = float(r)
    return [(d, t, r) for (d, t), r in sorted(out.items())]


def sync(conn, syms: list[str], max_age: int = MAX_AGE, force: bool = False, workers: int = 6) -> list[str]:
    """Tải sự kiện cho các mã chưa tải hoặc cũ hơn max_age ngày. Trả danh sách mã lỗi."""
    from concurrent.futures import ThreadPoolExecutor
    conn.executescript(SCHEMA)
    today = dt.date.today()
    seen = dict(conn.execute("SELECT sym, updated FROM corp_meta"))
    todo = [s for s in syms if force or s not in seen
            or (today - dt.date.fromisoformat(seen[s])).days >= max_age]
    if not todo:
        return []
    errors = []

    def job(s):
        time.sleep(0.05)
        try:
            return s, fetch(s)
        except Exception:
            return s, None

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for s, ev in ex.map(job, todo):
            if ev is None:
                errors.append(s); continue
            conn.execute("DELETE FROM corp_events WHERE sym=?", (s,))
            conn.executemany("INSERT OR REPLACE INTO corp_events(sym,d,type,ratio) VALUES (?,?,?,?)",
                             [(s, d, t, r) for d, t, r in ev])
            conn.execute("INSERT OR REPLACE INTO corp_meta(sym, updated) VALUES (?,?)", (s, today.isoformat()))
    conn.commit()
    return errors


def factors(conn, sym: str) -> list[tuple[str, float]]:
    """[(ngày GDKHQ, hệ số)] tăng dần; hai sự kiện cùng ngày (cổ tức + thưởng) cộng tỷ lệ."""
    try:
        rows = conn.execute("SELECT d, sum(ratio) FROM corp_events WHERE sym=? GROUP BY d ORDER BY d", (sym,)).fetchall()
    except Exception:                         # chưa có bảng (DB cũ, chưa sync)
        return []
    return [(d, 1 + r / 100) for d, r in rows]


def adjust(rows: list[dict], fs: list[tuple[str, float]]) -> list[dict]:
    """Nhân KL mỗi phiên với tích hệ số của các ngày GDKHQ SAU phiên đó (sửa tại chỗ, trả lại rows)."""
    if not fs or not rows:
        return rows
    k, mult = len(fs) - 1, 1.0
    for r in reversed(rows):
        while k >= 0 and r["d"] < fs[k][0]:
            mult *= fs[k][1]; k -= 1
        if mult != 1.0:
            r["v"] = r["v"] * mult
    return rows
