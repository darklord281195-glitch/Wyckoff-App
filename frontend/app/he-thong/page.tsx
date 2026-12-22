"use client";
import { useCallback, useEffect, useState } from "react";
import { api, day, type Health, type HealthCheck } from "@/lib/api";
import { Icon, type IconName, Note } from "@/components/ui";

const ICON: Record<Health["level"], IconName> = { ok: "check", warn: "alert", error: "x" };
const TONE: Record<Health["level"], string> = { ok: "good", warn: "mid", error: "bad" };
const NAME: Record<Health["level"], string> = { ok: "bình thường", warn: "cần xem", error: "lỗi" };
const TEXT: Record<Health["level"], string> = { ok: "Mọi thứ bình thường", warn: "Có mục cần xem", error: "Có lỗi cần xử lý" };

function List({ rows }: { rows: HealthCheck[] }) {
  return (
    <ul className="mr-list" style={{ gap: 12, overflowWrap: "anywhere" }}>
      {rows.map((c) => (
        <li key={c.key}><span className={`mark ${TONE[c.level]}`} aria-label={NAME[c.level]}><Icon name={ICON[c.level]} size={14} /></span>
          <span><b style={{ fontWeight: 600 }}>{c.label}</b><span className={`sub2 ${c.level === "error" ? "down" : ""}`} style={{ fontSize: 13.5 }}>{c.detail}</span></span></li>
      ))}
    </ul>
  );
}

/** Sức khỏe hệ thống: quét cuối ngày, dữ liệu, lỗi tải, nguồn dự phòng, task Windows, sao lưu, Telegram. */
export default function SystemHealth() {
  const [h, setH] = useState<Health | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    setBusy(true);
    api<Health>("/api/health").then((x) => { setH(x); setErr(null); })
      .catch((e) => setErr(String(e))).finally(() => setBusy(false));
  }, []);
  useEffect(() => { load(); }, [load]);
  const todo = h?.checks.filter((c) => c.level !== "ok").sort((a, b) => (a.level === "error" ? 0 : 1) - (b.level === "error" ? 0 : 1)) ?? [];
  const fine = h?.checks.filter((c) => c.level === "ok") ?? [];

  return (
    <>
      <header className="page-head">
        <div><h1>Hệ thống</h1>{h && <p>Kiểm tra lúc {h.at.slice(11, 16)} ngày {day(h.at.slice(0, 10))}. Phiên cần đã quét: {day(h.expected)}.</p>}</div>
        <button className="btn" onClick={load} disabled={busy}><Icon name="refresh" />{busy ? "Đang kiểm tra…" : "Kiểm tra lại"}</button>
      </header>
      {err && <div className="notice red"><Icon name="x" size={18} /><span>Không gọi được backend ({err}). Backend ở cổng 8000 có đang chạy không?</span></div>}
      {h && <>
        <div className={`verdict ${TONE[h.level]}`}><Icon name={ICON[h.level]} size={19} /><span>{TEXT[h.level]}{todo.length > 0 && `: ${todo.length} trên ${h.checks.length} mục`}</span></div>
        <div className="cols">
          {todo.length > 0 && <section className="card stackv"><h2>Cần xem</h2><List rows={todo} /></section>}
          <section className="card stackv"><h2>Đang ổn</h2><List rows={fine} /></section>
        </div>
        <Note title="Kiểm tra này chạy khi nào" lead="Task “Wyckoff Watchdog” chạy 16:30 thứ 2–6 và gửi Telegram khi có mục lỗi, tối đa 1 lần/ngày.">
          <p>Đăng ký các task: <code>scripts\register-task.ps1</code> trên máy chạy quét. Kiểm tra tay: <code>scripts\health.bat</code>.
            Khi VNDirect lỗi, app tự lấy giá từ nguồn dự phòng DNSE (chỉ nối thêm phiên mới, phải khớp giá các phiên đã có).</p>
        </Note>
      </>}
    </>
  );
}
