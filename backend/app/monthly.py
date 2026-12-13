"""Chuẩn bị dữ liệu cho review hàng tháng (scripts/monthly-review.bat): sổ thử nghiệm và thống kê tác vụ tự động
trong tháng, ghi vào logs\\. Chạy: .venv\\Scripts\\python -m app.monthly"""
import json

from .config import LOG_DIR
from .db import connect
from .core.paper import review_data


def main():
    conn = connect()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / "review-data.txt").write_text(review_data(conn), encoding="utf-8")
    rows = conn.execute("SELECT job, status, count(*) AS n, max(started) AS last FROM job_runs "
                        "WHERE started >= date('now', '-1 month') GROUP BY job, status ORDER BY job, status").fetchall()
    errs = conn.execute("SELECT job, started, detail FROM job_runs WHERE status = 'error' "
                        "AND started >= date('now', '-1 month') ORDER BY started").fetchall()
    lines = ["# Số lần chạy theo tác vụ và trạng thái (1 tháng gần nhất)"]
    lines += [json.dumps(dict(r), ensure_ascii=False) for r in rows] or ["(không có)"]
    lines += ["", "# Các lần lỗi"] + ([json.dumps(dict(r), ensure_ascii=False) for r in errs] or ["(không có)"])
    (LOG_DIR / "monthly-jobs.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"Đã ghi {LOG_DIR / 'review-data.txt'} và {LOG_DIR / 'monthly-jobs.txt'}")


if __name__ == "__main__":
    main()
