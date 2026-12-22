import sqlite3
from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS ohlcv (
  sym TEXT NOT NULL, d TEXT NOT NULL,
  o REAL, h REAL, l REAL, c REAL, v REAL,          -- giá nghìn đồng (chỉ số: điểm), KL triệu cp
  PRIMARY KEY (sym, d)
);
CREATE TABLE IF NOT EXISTS scan_results (
  date TEXT NOT NULL, sym TEXT NOT NULL, stage TEXT, data TEXT,
  PRIMARY KEY (date, sym)
);
CREATE TABLE IF NOT EXISTS signals (
  date TEXT NOT NULL, sym TEXT NOT NULL, kind TEXT NOT NULL, is_new INTEGER, text TEXT,
  replay INTEGER DEFAULT 0,                        -- 1 = tạo lại bằng scan --from, 0 = báo thật lúc quét thường
  PRIMARY KEY (date, sym, kind)
);
CREATE TABLE IF NOT EXISTS telegram_sent (        -- phiên đã gửi Telegram: ngày lễ quét lại phiên cũ thì không gửi trùng
  date TEXT PRIMARY KEY, at TEXT DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS intraday_alerts (      -- cảnh báo giá trong phiên đã gửi: mỗi (ngày, mã, loại) 1 lần
  date TEXT NOT NULL, sym TEXT NOT NULL, kind TEXT NOT NULL, text TEXT, at TEXT, PRIMARY KEY (date, sym, kind)
);
CREATE TABLE IF NOT EXISTS foreign_trade (        -- khối ngoại theo phiên, giá trị tỷ đồng (core/foreign.py)
  sym TEXT NOT NULL, d TEXT NOT NULL, buy REAL, sell REAL, net REAL, net_vol REAL, room REAL, total_room REAL,
  PRIMARY KEY (sym, d)
);
CREATE TABLE IF NOT EXISTS backtest_stats (       -- kết quả backtest theo loại kế hoạch (app.backtest); hit_t1/stop/timeout là %
  plan TEXT PRIMARY KEY, n INTEGER, hit_t1 REAL, stop REAL, timeout REAL, avg_r REAL, ci_lo REAL, ci_hi REAL,
  avg_days REAL, period TEXT, slip REAL, updated TEXT
);
CREATE TABLE IF NOT EXISTS scenario_stats (       -- tỷ lệ 3 kịch bản trên lệnh backtest đã khớp, theo loại kế hoạch × đèn (app.backtest)
  plan TEXT NOT NULL, light TEXT NOT NULL, n INTEGER, up REAL, flat REAL, down REAL, up_days REAL, down_days REAL,
  horizon INTEGER, period TEXT, updated TEXT, avg_r REAL, ci_lo REAL, ci_hi REAL,  -- up/flat/down là %; R TB + KTC95%
  PRIMARY KEY (plan, light)
);
CREATE TABLE IF NOT EXISTS settings (             -- cài đặt người dùng (JSON theo key), vd vốn và ngưỡng rủi ro
  key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS sector_stats (         -- sức mạnh ngành ICB mỗi phiên quét (core/sectors.py)
  date TEXT NOT NULL, icb TEXT NOT NULL, name TEXT, n INTEGER, rs20 REAL, rs60 REAL, pct_d REAL, fx10 REAL,
  PRIMARY KEY (date, icb)
);
CREATE TABLE IF NOT EXISTS backtest_runs (        -- backtest cấp danh mục (portfolio_bt.py): chỉ số + đường vốn theo tuần
  id INTEGER PRIMARY KEY, created TEXT, params TEXT, metrics TEXT, curves TEXT
);
CREATE TABLE IF NOT EXISTS fin_quarter (          -- BCTC quý (core/fundamentals.py), giá trị tỷ đồng; created = ngày công bố
  sym TEXT NOT NULL, fiscal TEXT NOT NULL, created TEXT, item TEXT NOT NULL, value REAL,
  PRIMARY KEY (sym, fiscal, item)
);
CREATE TABLE IF NOT EXISTS fin_meta (             -- lần tải BCTC gần nhất + P/E theo ngày
  sym TEXT PRIMARY KEY, fetched TEXT, pe REAL, mcap REAL, pe_date TEXT
);
CREATE TABLE IF NOT EXISTS paper_trades (         -- sổ lệnh thử nghiệm: app tự "mua" lúc 14h10–14h29 khi đạt kịch bản mua đẹp
  id INTEGER PRIMARY KEY, d TEXT NOT NULL, at TEXT, sym TEXT NOT NULL, kind TEXT,
  entry_px REAL NOT NULL, stop REAL NOT NULL, targets TEXT,   -- targets: JSON [giá T1, T2, ...]; kết quả tính bằng positions.simulate
  light TEXT, rr REAL, vx REAL, close_pos REAL,   -- đèn, lời/lỗ kế hoạch, KL đã khớp / TB20, vị trí giá trong biên độ phiên (0–1)
  why TEXT, plan TEXT,                             -- plan: JSON kế hoạch lúc mua (để phân tích lại điều kiện)
  slip REAL,                                       -- trượt giá mỗi chiều lúc mua (tỷ lệ, costs.slip_for); NULL = mức cố định cũ
  tape TEXT,                                       -- JSON khớp lệnh lúc mua (mua chủ động %, lệnh lớn) để kiểm chứng sau; NULL = chưa có
  UNIQUE (d, sym)
);
CREATE TABLE IF NOT EXISTS tape_daily (           -- khớp lệnh mỗi phiên đã đóng cửa (core/tape.py): KL chủ động, KL lệnh lớn; nguồn chỉ giữ phiên gần nhất
  sym TEXT NOT NULL, d TEXT NOT NULL, total INTEGER, buy INTEGER, sell INTEGER, big_buy INTEGER, big_sell INTEGER,
  PRIMARY KEY (sym, d)
);
CREATE TABLE IF NOT EXISTS job_runs (             -- mỗi lần chạy tác vụ tự động (scan / auto_buy / backup) cho trang Hệ thống
  id INTEGER PRIMARY KEY, job TEXT NOT NULL, started TEXT, finished TEXT,
  status TEXT,                                     -- ok / skipped (nghỉ lễ) / error
  detail TEXT                                      -- JSON: phiên, số mã, mã lỗi, mã dùng nguồn dự phòng, lỗi...
);
CREATE TABLE IF NOT EXISTS rank_daily (           -- Top tiềm năng mỗi phiên quét (core/rank.py): mọi mã đủ thanh khoản
  date TEXT NOT NULL, sym TEXT NOT NULL, total INT, w INT, t INT, f INT, eligible INT,   -- điểm % tổng + 3 mục; eligible = có điểm mua
  PRIMARY KEY (date, sym)
);
CREATE TABLE IF NOT EXISTS rank_daily_ref (       -- như rank_daily nhưng theo công thức cũ 3 mục (chạy song song để so)
  date TEXT NOT NULL, sym TEXT NOT NULL, total INT, w INT, t INT, f INT, eligible INT,   -- w/t/f = Wyckoff / KT&CB / Dòng tiền
  PRIMARY KEY (date, sym)
);
CREATE TABLE IF NOT EXISTS rank_bt_ref (          -- như rank_bt nhưng cho công thức cũ 3 mục
  period TEXT PRIMARY KEY, months INT, top_n INT, hold INT, top_ret REAL, elig_ret REAL, liq_ret REAL, vni_ret REAL,
  beat_pct REAL, top_win REAL, ic REAL, ic_w REAL, ic_t REAL, ic_f REAL, updated TEXT
);
CREATE TABLE IF NOT EXISTS setup_bt (             -- backtest kịch bản mua đẹp (app.setup_bt): biến thể luật × nhóm của sổ thử nghiệm × giai đoạn
  variant TEXT NOT NULL, grp TEXT NOT NULL, label TEXT NOT NULL, period TEXT NOT NULL,
  n INTEGER, win REAL, avg_r REAL, ci_lo REAL, ci_hi REAL, stop REAL, hit_t1 REAL, timeout REAL,   -- win/stop/hit_t1/timeout là %
  verdict TEXT, updated TEXT,                      -- verdict: so với "Đủ luật" ở cả 2019–23 lẫn 2024–26 (dòng tổng của biến thể)
  PRIMARY KEY (variant, grp, label, period)
);
CREATE TABLE IF NOT EXISTS rank_bt (              -- kiểm chứng lịch sử Top tiềm năng theo giai đoạn (app.rank_bt); lợi nhuận %/hold phiên
  period TEXT PRIMARY KEY, months INT, top_n INT, hold INT, top_ret REAL, elig_ret REAL, liq_ret REAL, vni_ret REAL,
  beat_pct REAL, top_win REAL, ic REAL, ic_w REAL, ic_t REAL, ic_f REAL, updated TEXT
);
CREATE TABLE IF NOT EXISTS topbook_bt (           -- Sổ Top 10 chạy lại trên lịch sử (app.rank_bt --book), TB nhiều lần chạy; name: book / random / vni
  period TEXT NOT NULL, name TEXT NOT NULL, cagr REAL, lo REAL, hi REAL, mdd REAL,      -- %/năm (TB, thấp nhất, cao nhất), sụt sâu nhất %
  n REAL, win REAL, avg REAL, avg_win REAL, avg_loss REAL, days REAL, updated TEXT,       -- n = số lệnh mỗi lần chạy; avg... = % sau phí
  PRIMARY KEY (period, name)
);
CREATE TABLE IF NOT EXISTS watchlist (
  sym TEXT PRIMARY KEY, note TEXT, added TEXT DEFAULT (date('now'))
);
CREATE TABLE IF NOT EXISTS positions (            -- lệnh đã mua; cắt lỗ + mục tiêu chốt cố định lúc mua
  id INTEGER PRIMARY KEY, sym TEXT NOT NULL, kind TEXT, entry_d TEXT NOT NULL, entry_px REAL NOT NULL,
  qty INTEGER, stop REAL NOT NULL, targets TEXT,  -- targets: JSON [giá T1, T2, ...] (nghìn đồng)
  stop0 REAL,                                      -- cắt lỗ lúc mua (stop có thể bị sửa sau); nhật ký tính R theo stop0
  status TEXT NOT NULL DEFAULT 'open', exit_d TEXT, exit_px REAL, note TEXT
);
CREATE TABLE IF NOT EXISTS sales (                -- từng lần bán thực tế của một lệnh (bán từng phần được)
  id INTEGER PRIMARY KEY, pos_id INTEGER NOT NULL, d TEXT NOT NULL, px REAL NOT NULL, qty INTEGER
);
"""


def connect(path=None, init: bool = True) -> sqlite3.Connection:
    """init=False: bỏ qua tạo bảng / nâng cấp (đã làm một lần lúc khởi động), dùng cho kết nối riêng của từng luồng API.
    timeout 30 giây: chờ khóa ghi (vd lúc đang quét) thay vì báo "database is locked" ngay."""
    conn = sqlite3.connect(str(path or DB_PATH), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    if init:
        conn.executescript(SCHEMA)
        _migrate(conn)
    return conn


def _migrate(conn):
    """Nâng cấp DB tạo từ bản cũ: thêm cột mới, điền giá trị mặc định."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(positions)")}
    if "stop0" not in cols:
        conn.execute("ALTER TABLE positions ADD COLUMN stop0 REAL")
        conn.execute("UPDATE positions SET stop0 = stop WHERE stop0 IS NULL")
        conn.commit()
    ia = {r[1] for r in conn.execute("PRAGMA table_info(intraday_alerts)")}
    if "text" not in ia:                   # nội dung + giờ báo, để trang chủ hiện lại các cảnh báo trong phiên
        conn.execute("ALTER TABLE intraday_alerts ADD COLUMN text TEXT")
        conn.execute("ALTER TABLE intraday_alerts ADD COLUMN at TEXT")
        conn.commit()
    sc = {r[1] for r in conn.execute("PRAGMA table_info(scenario_stats)")}
    if sc and "avg_r" not in sc:           # tỷ lệ kịch bản tính trên lệnh đã khớp: thêm R TB + KTC95%
        for c in ("avg_r", "ci_lo", "ci_hi"):
            conn.execute(f"ALTER TABLE scenario_stats ADD COLUMN {c} REAL")
        conn.commit()
    pt = {r[1] for r in conn.execute("PRAGMA table_info(paper_trades)")}
    if pt and "slip" not in pt:
        conn.execute("ALTER TABLE paper_trades ADD COLUMN slip REAL")
        conn.commit()
    if pt and "tape" not in pt:
        conn.execute("ALTER TABLE paper_trades ADD COLUMN tape TEXT")
        conn.commit()
    for t in ("positions", "sales", "paper_trades"):     # hệ số đã nhân vào giá khi có cổ tức / chia cổ phiếu (data._rescale)
        if "adj" not in {r[1] for r in conn.execute(f"PRAGMA table_info({t})")}:
            conn.execute(f"ALTER TABLE {t} ADD COLUMN adj REAL NOT NULL DEFAULT 1")
            conn.commit()
    # bản cũ ghi chú cố định "đang giữ" khi ghi nhận mua (không đổi khi bán): bỏ, trạng thái giờ tính từ Danh mục
    if conn.execute("SELECT 1 FROM watchlist WHERE note='đang giữ' LIMIT 1").fetchone():   # chỉ ghi khi còn cần dọn
        conn.execute("UPDATE watchlist SET note=NULL WHERE note='đang giữ'")
        conn.commit()
    for t in ("rank_daily", "rank_daily_ref"):           # Top tiềm năng: loại điểm vào + thuộc nhóm được xếp mặc định
        rc = {r[1] for r in conn.execute(f"PRAGMA table_info({t})")}
        if rc and "setup" not in rc:
            conn.execute(f"ALTER TABLE {t} ADD COLUMN setup TEXT")
            conn.execute(f"ALTER TABLE {t} ADD COLUMN pool INTEGER DEFAULT 1")
            conn.commit()
    if "light" not in {r[1] for r in conn.execute("PRAGMA table_info(rank_daily)")}:      # màu đèn lúc quét, cho Sổ Top 10
        conn.execute("ALTER TABLE rank_daily ADD COLUMN light TEXT")
        conn.commit()
    if "replay" not in {r[1] for r in conn.execute("PRAGMA table_info(signals)")}:
        # tín hiệu có trước cột này không biết là báo thật hay tạo lại: coi là tạo lại để không làm đẹp kết quả
        conn.execute("ALTER TABLE signals ADD COLUMN replay INTEGER DEFAULT 0")
        conn.execute("UPDATE signals SET replay = 1")
        conn.commit()
