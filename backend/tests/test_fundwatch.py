"""Gợi ý mã cơ bản tốt: đang nén nền (coil) và bùng nổ (burst), kiểu KLB 25/11/2026."""
import datetime as dt

from app import intraday as it
from app.core import fundwatch as W


def base(n=70, v=1.0, last_v=None):
    """n phiên đi ngang 10,0–10,4; 10 phiên cuối KL last_v (cạn)."""
    R = [dict(d=(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat(), o=10.2, h=10.4, l=10.0, c=10.2, v=v)
         for i in range(n)]
    for b in R[-10:]:
        b["v"] = last_v if last_v is not None else v
    return R


def test_coil_needs_tight_range_and_dry_volume():
    assert W.coil(base(last_v=0.5))["dry"] == 0.5
    assert W.coil(base(last_v=0.9)) is None                      # KL chưa cạn
    R = base(last_v=0.5); R[-3]["h"] = 11.5
    assert W.coil(R) is None                                     # nền rộng hơn 8%


def test_burst_after_tight_base():
    up = lambda **k: base() + [dict(dict(d="2026-12-01", o=10.2, h=10.95, l=10.2, c=10.9, v=3.0), **k)]
    b = W.burst(up())
    assert b and b["chg"] == 6.9 and b["vx"] == 3.0 and b["base_hi"] == 10.4
    assert W.burst(up(v=2.2)) is None and W.burst(up(v=2.2), live=True)      # trong phiên: ngưỡng KL 2,0
    assert W.burst(up(c=10.5, h=10.6)) is None                   # tăng < 4%
    assert W.burst(up(h=11.6)) is None                           # đóng xa đỉnh phiên
    R = up(); R[-5]["l"] = 8.5
    assert W.burst(R) is None                                    # nền không hẹp


def test_burst_alert_once_per_day(tmp_path, monkeypatch):
    from app.db import connect
    conn = connect(tmp_path / "t.db")
    conn.execute("INSERT INTO scan_results(date, sym, data) VALUES ('2026-11-28','KLB','{}')"); conn.commit()
    monkeypatch.setattr(W, "good_syms", lambda c, d: {"KLB": 2.0})
    hist = base()
    monkeypatch.setattr(it, "get_ohlcv", lambda c, s, d, refresh: hist)
    today = dict(d="2026-11-30", o=10.2, h=10.95, l=10.2, c=10.9, v=2.5)
    fetch = lambda s, days: [today]
    now = dt.datetime(2026, 11, 30, 14, 10, tzinfo=it.VN)
    out = it.burst_alert(conn, fetch=fetch, now=now, log=lambda *a: None)
    assert len(out) == 1 and out[0].startswith("🚀 KLB +6,9%")
    assert it.burst_alert(conn, fetch=fetch, now=now, log=lambda *a: None) == []    # đã báo hôm nay
