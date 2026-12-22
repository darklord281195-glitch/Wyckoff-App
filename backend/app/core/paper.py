"""Sổ lệnh thử nghiệm: app tự "mua" lúc 14h10–14h29 khi mã đạt kịch bản mua đẹp (intraday.auto_buy), rồi tự bán
theo đúng luật (positions.simulate: cắt lỗ, chốt T1/T2, dời cắt lỗ, hết 20 phiên). Không có lệnh thật, không đụng
Danh mục. Mục đích: đo điểm mua nào đúng / sai theo từng điều kiện để chỉnh luật quét (và skill wyckoff).

Kết quả không lưu: mỗi lần xem tính lại từ phiên mua, nên luật bán đổi thì kết quả cũ cũng đổi theo.

  .venv\\Scripts\\python -m app.core.paper      # in báo cáo theo loại kế hoạch / đèn / KL / lời/lỗ
"""
import datetime as dt
import json

from ..fmt import num, pct
from . import topbook
from .data import get_ohlcv
from .positions import simulate
from .costs import SLIP_FIXED, net_r

# nhóm để so sánh: (tên, hàm lấy nhóm từ một lệnh)
GROUPS = (
    ("Loại kế hoạch", lambda x: x["kind"] or "–"),
    ("Đèn lúc mua", lambda x: {"green": "xanh", "yellow": "vàng", "red": "đỏ"}.get(x["light"], "?")),
    ("KL đã khớp / TB20", lambda x: "< x0,5" if x["vx"] < 0.5 else "x0,5–0,7" if x["vx"] < 0.7 else "≥ x0,7"),
    ("Lời/lỗ kế hoạch", lambda x: "2–3" if x["rr"] < 3 else "3–5" if x["rr"] < 5 else "≥ 5"),
    ("Vị trí giá trong phiên", lambda x: "nửa trên" if x["close_pos"] < 0.8 else "sát đỉnh (≥ 80%)"),
    # chỉ để đo (người dùng 30/11: chưa áp cổng sẵn sàng ≥ 60 vào luật mua, theo dõi sổ trước)
    ("Điểm sẵn sàng", lambda x: "≥ 60" if (x.get("ready") or 0) >= 60 else "< 60"),
    # khớp lệnh lúc mua (VPS, chỉ có từ 12/2026, backtest không có): để kiểm chứng mục "khớp lệnh không bị xả"
    ("Khớp lệnh lúc mua", lambda x: "chưa có" if not (x.get("tape") or {}).get("total") else
     "mua chủ động < 40%" if x["tape"]["buy_pct"] < 40 else "40–55%" if x["tape"]["buy_pct"] < 55 else "≥ 55%"),
)
FULL = "Đủ luật"                        # biến thể luật hiện tại trong backtest kịch bản mua đẹp (app.setup_bt)
BT_PERIODS = ("2019–23", "2024–26")     # hai giai đoạn kiểm chứng: luật chỉ đáng tin khi cùng chiều ở cả hai


def record(conn, rows: list[dict]) -> int:
    """rows: dict(d, at, sym, kind, entry_px, stop, targets=[...], light, rr, vx, close_pos, why, plan, slip, tape).
    slip: trượt giá mỗi chiều lúc mua (costs.slip_for), thiếu thì dùng mức cố định cũ. Trùng (ngày, mã) bỏ qua."""
    n = 0
    for r in rows:
        n += conn.execute(
            "INSERT OR IGNORE INTO paper_trades(d,at,sym,kind,entry_px,stop,targets,light,rr,vx,close_pos,why,plan,slip,tape) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (r["d"], r["at"], r["sym"], r["kind"], r["entry_px"], r["stop"], json.dumps(r["targets"]), r["light"],
             r["rr"], r["vx"], r["close_pos"], r["why"], json.dumps(r["plan"], ensure_ascii=False), r.get("slip"),
             json.dumps(r["tape"]) if r.get("tape") else None)).rowcount
    conn.commit()
    return n


def _trades(conn):
    return [dict(r, targets=json.loads(r["targets"] or "[]"), tape=json.loads(r["tape"]) if r["tape"] else None)
            for r in conn.execute("SELECT * FROM paper_trades ORDER BY d, sym")]


def evaluate(t: dict, bars: list[dict], live: dict | None = None) -> dict:
    """Kết quả một lệnh thử nghiệm theo luật bán. bars: OHLCV đã chốt từ phiên mua (bars[0] = phiên mua).
    live: nến phiên đang chạy; chỉ dùng để tính lãi/lỗ phần còn giữ, không chạy luật bán (nến chưa chốt)."""
    bars = [b for b in bars if b["d"] >= t["d"]]
    if not bars or bars[0]["d"] != t["d"]:
        return dict(status="chờ dữ liệu", R=None, exit_d=None, exit_why=None, days=0, events=[])
    s = simulate(t["entry_px"], t["stop"], t["targets"], bars)
    last = live if live and live["d"] > bars[-1]["d"] else bars[-1]
    gross = sum(e["frac"] * e["px"] for e in s["exits"]) + s["left"] * last["c"]
    r, ret = net_r(t["entry_px"], t["stop"], gross, t.get("slip") or SLIP_FIXED)
    # ATC: giá đóng cửa phiên mua khác giá lúc 14h10; R nếu mua ở giá đóng cửa (như backtest) để thấy chênh lệch
    c0 = bars[0]["c"]
    s0 = simulate(c0, t["stop"], t["targets"], bars) if c0 > t["stop"] else None
    r0 = net_r(c0, t["stop"], sum(e["frac"] * e["px"] for e in s0["exits"]) + s0["left"] * last["c"],
               t.get("slip") or SLIP_FIXED)[0] if s0 else None
    return dict(status="đang giữ" if s["open"] else "đã đóng", R=r,
                ret=ret, last=last["c"], last_d=last["d"], live=last is live,   # lãi/lỗ % sau phí; giá mới nhất
                atc=c0, atc_gap=round((c0 / t["entry_px"] - 1) * 100, 2), R_close=r0,
                exit_d=None if s["open"] else s["exits"][-1]["d"], exit_why=None if s["open"] else s["exits"][-1]["why"],
                hit_t1=s["hit"] > 0, days=len(bars) - 1, cur_stop=s["stop"], events=s["events"])


def _stats(xs):
    closed = [x for x in xs if x["status"] == "đã đóng"]
    n = len(closed)
    return dict(n=len(xs), closed=n, open=sum(x["status"] == "đang giữ" for x in xs),
                win=round(100 * sum(x["R"] > 0 for x in closed) / n) if n else None,
                stop=round(100 * sum(x["exit_why"] == "Cắt lỗ" for x in closed) / n) if n else None,
                avg_r=round(sum(x["R"] for x in closed) / n, 2) if n else None)


def _bt(conn) -> tuple[dict, str | None]:
    """Backtest kịch bản mua đẹp (app.setup_bt): {(biến thể, nhóm, nhãn): {giai đoạn: dòng}} theo thứ tự đã lưu + ngày chạy."""
    out, upd = {}, None
    for r in conn.execute("SELECT * FROM setup_bt ORDER BY rowid"):
        out.setdefault((r["variant"], r["grp"], r["label"]), {})[r["period"]] = dict(r)
        upd = r["updated"]
    return out, upd


def _cell(per: dict) -> dict:
    """{giai đoạn: số lệnh, % thắng, R TB, KTC95%} của hai giai đoạn kiểm chứng."""
    return {p: {k: per[p][k] for k in ("n", "win", "avg_r", "ci_lo", "ci_hi")} for p in BT_PERIODS if p in per}


def score(conn, live: dict | None = None) -> dict:
    """Mọi lệnh thử nghiệm kèm kết quả + tổng hợp chung và theo từng nhóm điều kiện (để biết luật nào cần sửa).
    Mỗi dòng có `bt` = cùng nhóm trong backtest kịch bản mua đẹp (nhãn chỉ có ở backtest vẫn có dòng, sổ 0 lệnh);
    `variants` = các biến thể luật của backtest đó (bỏ từng điều kiện...) kèm kết luận so với Đủ luật.
    live: {mã: nến phiên đang chạy} để tính lãi/lỗ tạm tính trong phiên (nút Cập nhật)."""
    cache, items = {}, []
    for t in _trades(conn):
        bars = cache.setdefault(t["sym"], get_ohlcv(conn, t["sym"], 4000, refresh=False))
        items.append(dict({k: t[k] for k in ("id", "d", "at", "sym", "kind", "entry_px", "stop", "targets", "adj", "light",
                                              "rr", "vx", "close_pos", "why", "tape")}, **evaluate(t, bars, (live or {}).get(t["sym"])),
                          ready=(json.loads(t["plan"] or "{}").get("ready") or {}).get("score")))
    bt, updated = _bt(conn)
    groups = []
    for name, key in GROUPS:
        by = {}
        for x in items:
            by.setdefault(key(x), []).append(x)
        labels = sorted(set(by) | {lb for v, g, lb in bt if v == FULL and g == name})
        groups.append(dict(name=name, rows=[dict(label=k, **_stats(by.get(k, [])), bt=_cell(bt.get((FULL, name, k), {})))
                                            for k in labels]))
    for x in items:
        x["events"] = x["events"][-3:]
    variants = [dict(variant=v, verdict=next((r["verdict"] for r in per.values() if r["verdict"]), None), periods=_cell(per))
                for (v, g, _), per in bt.items() if g == "Tất cả"]
    return dict(summary=dict(_stats(items), bt=_cell(bt.get((FULL, "Tất cả", "Tất cả"), {}))), groups=groups,
                items=items[::-1], variants=variants, bt_updated=updated)


def events_on(conn, d: str) -> list[str]:
    """Việc luật bán làm trong phiên d với các lệnh thử nghiệm (cho tin Telegram cuối ngày)."""
    out, cache = [], {}
    for t in _trades(conn):
        if t["d"] > d:
            continue
        bars = [b for b in cache.setdefault(t["sym"], get_ohlcv(conn, t["sym"], 4000, refresh=False)) if b["d"] <= d]
        for e in evaluate(t, bars)["events"]:
            if e["d"] == d:
                out.append(f"{t['sym']} (mua {t['d'][8:]}/{t['d'][5:7]} giá {t['entry_px']:g}): {e['text']}")
    return out


def open_syms(conn) -> set[str]:
    """Mã đang có lệnh thử nghiệm chưa bán hết (không mua chồng)."""
    cache = {}
    return {t["sym"] for t in _trades(conn)
            if evaluate(t, cache.setdefault(t["sym"], get_ohlcv(conn, t["sym"], 4000, refresh=False)))["status"]
            in ("đang giữ", "chờ dữ liệu")}


def history_line(conn) -> str:
    """Lịch sử của luật mua đẹp hiện tại (setup_bt), gắn vào tin tự mua và bảng kiểm tra để không mua theo bằng tiền thật
    khi luật chưa có lãi. Rỗng nếu chưa chạy app.setup_bt."""
    c = _cell(_bt(conn)[0].get((FULL, "Tất cả", "Tất cả"), {}))
    if not c:
        return ""
    txt = " · ".join(f"{p}: thắng {num(x['win'])}%, R TB {'+' if x['avg_r'] > 0 else ''}{num(x['avg_r'], 2)}" for p, x in c.items())
    return f"⚠️ Lịch sử luật mua đẹp: {txt}." + (" Chưa nên mua theo bằng tiền thật." if any(x["avg_r"] <= 0 for x in c.values()) else "")


def _bt_text(bt: dict) -> str:
    return " · lịch sử " + " / ".join(f"{p}: {c['n']} lệnh, thắng {c['win']:.0f}%, R TB {c['avg_r']:+.2f}"
                                      for p, c in bt.items()) if bt else ""


def report(conn) -> str:
    s = score(conn)
    fmt = lambda st: (f"{st['n']} lệnh, đã đóng {st['closed']}, thắng {st['win'] if st['win'] is not None else '–'}%, "
                      f"cắt lỗ {st['stop'] if st['stop'] is not None else '–'}%, R TB {st['avg_r'] if st['avg_r'] is not None else '–'}"
                      + _bt_text(st.get("bt")))
    lines = ["Sổ lệnh thử nghiệm: " + fmt(s["summary"])]
    for g in s["groups"]:
        lines.append(f"\n{g['name']}:")
        lines += [f"  {r['label']:<28} {fmt(r)}" for r in g["rows"]]
    lines.append("\nLệnh gần nhất:")
    lines += [f"  {x['d']} {x['sym']:<5} {x['kind']:<26} giá {x['entry_px']:g} · {x['status']}"
              + (f" · {x['exit_why']}" if x["exit_why"] else "") + (f" · {x['R']:+.2f}R" if x["R"] is not None else "")
              for x in s["items"][:20]]
    return "\n".join(lines)


def review_data(conn, before: int = 20) -> str:
    """Dữ liệu cho buổi xem lại hằng tuần (scripts/weekly-review): báo cáo nhóm + từng lệnh kèm kế hoạch lúc mua
    và nến từ `before` phiên trước khi mua tới nay, để đọc lại vì sao lệnh thắng / thua."""
    today = dt.date.today()
    last_friday = today.weekday() == 4 and (today + dt.timedelta(days=7)).month != today.month
    s = score(conn)
    out = [f"Hôm nay: {today:%d/%m/%Y} · thứ 6 cuối tháng: {'CÓ – làm mục Tổng kết tháng' if last_friday else 'không'}\n",
           report(conn), "\n\n# Backtest kịch bản mua đẹp (app.setup_bt): CÙNG LUẬT với sổ, bằng chứng chính"]
    if s["variants"]:
        out.append(f"Chạy {s['bt_updated']}. Mua giá đóng cửa phiên đạt đủ điều kiện (KL cả ngày < TB20), bán theo luật, "
                   "mọi màu đèn. Từng nhóm của sổ đã có dòng 'lịch sử' ở trên. Biến thể luật (bỏ / thêm điều kiện):")
        out += [f"  {v['variant']}{_bt_text(v['periods'])}" + (f" · {v['verdict']}" if v["verdict"] else "")
                for v in s["variants"]]
    else:
        out.append("  (chưa chạy: python -m app.setup_bt)")
    rets = [x["ret"] for x in s["items"] if x["status"] == "đã đóng"]
    out.append("\n" + topbook.report(conn))
    if rets:
        out.append(f"Để so: sổ thử nghiệm đã đóng {len(rets)} lệnh, TB {pct(sum(rets) / len(rets))}/lệnh.")
    out.append("\n# Backtest cũ (app.backtest: khớp lệnh giới hạn theo tín hiệu, KHÁC luật mua đẹp, chỉ tham khảo): "
               "loại · số lệnh · % chạm T1 · % cắt lỗ · R TB")
    out += [f"  {r['plan']} · {r['n']} · {r['hit_t1']}% · {r['stop']}% · {r['avg_r']:+.2f}R"
            for r in conn.execute("SELECT plan, n, hit_t1, stop, avg_r FROM backtest_stats ORDER BY n DESC")]
    out.append("\n\n# Chi tiết từng lệnh (nến: ngày O H L C KL-triệu-cp)")
    trades = {t["id"]: t for t in _trades(conn)}
    for x in s["items"]:
        t = trades[x["id"]]
        bars = get_ohlcv(conn, t["sym"], 4000, refresh=False)
        i = next((k for k, b in enumerate(bars) if b["d"] >= t["d"]), len(bars))
        plan = json.loads(t["plan"] or "{}")
        out.append(f"\n## {t['sym']} mua {t['d']} {t['at']} giá {t['entry_px']:g} · {t['kind']} · {x['status']}"
                   + (f" · {x['exit_why']} {x['exit_d']}" if x["exit_why"] else "") + (f" · {x['R']:+.2f}R" if x["R"] is not None else ""))
        out.append(f"cắt lỗ {t['stop']:g} · mục tiêu {t['targets']} · đèn {t['light']} · lời/lỗ {t['rr']} · KL x{t['vx']} · "
                   f"vị trí giá {t['close_pos']} · {t['why']}")
        if x.get("atc") is not None:
            out.append(f"đóng cửa phiên mua {x['atc']:g} (lệch {x['atc_gap']:+.2f}% so với giá mua) · R nếu mua giá đóng cửa: "
                       + (f"{x['R_close']:+.2f}" if x.get("R_close") is not None else "–"))
        tp = t.get("tape") or {}
        out.append("khớp lệnh lúc mua: " + (f"mua chủ động {tp['buy_pct']}% · lệnh lớn mua {tp['big_buy'] / 1e6:.2f} / bán "
                                           f"{tp['big_sell'] / 1e6:.2f} triệu cp" if tp.get("total") else "chưa có"))
        out.append("kế hoạch: " + " | ".join(str(plan.get(k)) for k in ("trigger", "selloff", "ready") if plan.get(k)))
        out.append("sự kiện luật bán: " + "; ".join(f"{e['d']} {e['text']}" for e in x["events"]) if x["events"] else "sự kiện luật bán: –")
        out += [f"  {b['d']} {b['o']:g} {b['h']:g} {b['l']:g} {b['c']:g} {b['v']:.2f}" + (" ← mua" if b["d"] == t["d"] else "")
                for b in bars[max(0, i - before):]]
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    from ..db import connect
    print(review_data(connect()) if "--review" in sys.argv else report(connect()))
