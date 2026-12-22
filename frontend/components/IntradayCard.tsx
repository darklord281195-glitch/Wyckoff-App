"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type IntradayAlert } from "@/lib/api";
import { Icon, type IconName } from "./ui";

// giờ VN: 14:05–14:50 thứ 2–6 thì tải lại mỗi phút (app tự mua thử nghiệm 14:10–14:29)
const live = () => { const n = new Date(Date.now() + 7 * 3600e3), m = n.getUTCHours() * 60 + n.getUTCMinutes();
  return n.getUTCDay() >= 1 && n.getUTCDay() <= 5 && m >= 14 * 60 + 5 && m <= 14 * 60 + 50; };

/** biểu tượng trong tin (backend, dùng chung với Telegram) -> biểu tượng và màu trên web */
const LOOK: Record<string, [IconName, string]> = { "📒": ["book", "good"], "🔔": ["bell", "good"], "⛔": ["out", "bad"], "💰": ["coins", "mid"], "🎯": ["target", "good"], "⚠️": ["alert", "mid"] };

/** Một cảnh báo trong phiên: giờ, biểu tượng, mã (mở trang mã), nội dung. text = "📒 MÃ giá · ..." */
export function AlertLine({ r }: { r: IntradayAlert }) {
  const [icon, , ...rest] = (r.text ?? "").split(" ");
  const [name, tone] = LOOK[icon] ?? ["alert", "na"];
  return <li><span className="muted num">{r.at}</span><span className={`mark ${tone}`} style={{ alignSelf: "center", flex: "none" }}><Icon name={name} size={13} /></span>
    <span style={{ flex: 1, minWidth: 0 }}><Link href={`/symbol/${r.sym}`}><b className="sym">{r.sym}</b></Link> {rest.join(" ")}</span></li>;
}

/** Trong phiên hôm nay: mua thử nghiệm lúc 14h10 (📒), mã đạt điều kiện mà sổ đang giữ (🔔) và cảnh báo giá. */
export default function IntradayCard() {
  const [rows, setRows] = useState<IntradayAlert[]>([]);
  useEffect(() => {
    const load = () => api<IntradayAlert[]>("/api/intraday").then(setRows).catch(() => {});
    load();
    const t = setInterval(() => live() && load(), 60000);
    return () => clearInterval(t);
  }, []);
  if (!rows.length) return null;
  const buys = rows.filter((r) => r.text?.startsWith("📒"));

  return (
    <section className="card stackv" style={{ gap: 8 }}>
      <div className="head"><h2>Trong phiên hôm nay</h2><span className="sub">{rows.length} tin</span></div>
      <ul className="list">{rows.map((r) => <AlertLine key={r.kind + r.sym} r={r} />)}</ul>
      {buys.length > 0 && <p className="muted small">
        <Icon name="book" size={14} /> = app tự mua thử nghiệm (không phải lệnh thật), sẽ tự bán theo luật. Kết quả ở trang <Link href="/ket-qua" className="text">Kết quả</Link>.</p>}
    </section>
  );
}
