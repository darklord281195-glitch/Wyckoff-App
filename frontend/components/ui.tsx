import type { ReactNode } from "react";

/* Thành phần giao diện dùng chung: biểu tượng, đèn thị trường, ô số, chú thích mở ra. */

const PATHS = {
  search: <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2" /></>,
  bell: <path d="M6 9.5a6 6 0 0 1 12 0c0 5.5 2.2 6.8 2.2 6.8H3.8S6 15 6 9.5M10 19.8a2.2 2.2 0 0 0 4 0" />,
  bellOff: <path d="M8.2 4.9A6 6 0 0 1 18 9.5c0 2.6.5 4.3 1 5.4M6.2 8C6 8.5 6 9 6 9.5c0 5.5-2.2 6.8-2.2 6.8h12.5M10 19.8a2.2 2.2 0 0 0 4 0M4 3.5l16 17" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" /></>,
  moon: <path d="M20 14.2A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.2Z" />,
  star: <path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9L3.5 9.7l5.9-.8Z" />,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  x: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
  minus: <path d="M7 12h10" />,
  alert: <path d="M12 4 2.8 19.5h18.4ZM12 10v4.5M12 17v.2" />,
  target: <><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="4.5" /><circle cx="12" cy="12" r=".8" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3.2 2" /></>,
  sprout: <path d="M12 20.5v-8M12 12.5C12 8.5 9 6.5 4 6.5c0 4 3 6 8 6M12 10.5c0-3.5 2.6-5.5 8-6 0 4-2.8 6.5-8 6.5" />,
  rocket: <path d="M5 19c.5-2.5 1.5-4 3-4.5M9 15l-2.5-2.5C8 7.5 12 4 20 4c0 8-3.5 12-8.5 13.5ZM9.5 14.5 12 12" />,
  refresh: <path d="M19.5 11a7.6 7.6 0 0 0-13.4-3.9L4 9.5M4 4.5v5h5M4.5 13a7.6 7.6 0 0 0 13.4 3.9l2.1-2.4M20 19.5v-5h-5" />,
  expand: <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />,
  shrink: <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />,
  plus: <path d="M12 5.5v13M5.5 12h13" />,
  trash: <path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12.5h9.4L17.5 7M10.2 10.5v5.5M13.8 10.5v5.5" />,
  right: <path d="M5 12h13.5M13 6.5l5.5 5.5-5.5 5.5" />,
  up: <path d="M12 19V5.5M6.5 11 12 5.5 17.5 11" />,
  down: <path d="M12 5v13.5M6.5 13l5.5 5.5 5.5-5.5" />,
  book: <path d="M5 4.5h11.5a2 2 0 0 1 2 2v13H7a2 2 0 0 1-2-2ZM5 17.5a2 2 0 0 1 2-2h11.5M9 8.5h5.5" />,
  out: <path d="M13.5 4.5h5v15h-5M14 12H4M8 7.5 3.5 12 8 16.5" />,
  coins: <><ellipse cx="12" cy="6.5" rx="7.5" ry="3" /><path d="M4.5 6.5v5.5c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6.5M4.5 12v5.5c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V12" /></>,
  parallel: <path d="M4 17 14 5M10 19 20 7" />,
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 16, fill, style }: { name: IconName; size?: number; fill?: boolean; style?: React.CSSProperties }) {
  return (
    <svg className="ico" width={size} height={size} viewBox="0 0 24 24" fill={fill ? "currentColor" : "none"} stroke="currentColor" strokeWidth={1.9}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={style}>{PATHS[name]}</svg>
  );
}

/** Dấu của app: đường giá hình chữ W có cú rũ bỏ (Spring) dưới hỗ trợ rồi bứt lên. */
export function Logo({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="logo">
      <rect width="32" height="32" rx="8.5" fill="#101c30" />
      <path d="M5 20.5h22" stroke="#5b78d6" strokeWidth="1.4" strokeDasharray="2.2 2.2" />
      <path d="M5 9.5 10 20.5l4.5-7.5 4.5 11.5L27 6.5" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="19" cy="24.5" r="2.3" fill="#2fd98b" />
    </svg>
  );
}

export type Light = "green" | "yellow" | "red";
export const LIGHT_NAME: Record<string, string> = { green: "Đèn xanh", yellow: "Đèn vàng", red: "Đèn đỏ" };

/** Đèn giao thông 3 bóng (đỏ – vàng – xanh): nhận ra bằng vị trí bóng sáng, không chỉ bằng màu. Cỡ theo font-size. */
export function Lamps({ light, tall }: { light?: string | null; tall?: boolean }) {
  return <span className={`lamps${tall ? " tall" : ""}`} data-on={light ?? ""} role="img" aria-label={LIGHT_NAME[light ?? ""] ?? "Chưa có đèn"}><i /><i /><i /></span>;
}

/** Nhãn đèn nhỏ dùng trong tiêu đề các trang. */
export function LightBadge({ light }: { light?: string | null }) {
  if (!light || !LIGHT_NAME[light]) return null;
  return <span className={`badge ${light}`}><Lamps light={light} />{LIGHT_NAME[light]}</span>;
}

/** Hàng ô số: nhãn nhỏ trên, giá trị to, dòng phụ dưới. */
export function Stats({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <dl className={`stats ${className}`}>{children}</dl>;
}
export function Stat({ label, children, sub, tone, hint }: { label: ReactNode; children: ReactNode; sub?: ReactNode; tone?: string; hint?: string }) {
  return (
    <div className="stat" title={hint}>
      <dt>{label}</dt>
      <dd className={tone}>{children}</dd>
      {sub != null && sub !== "" && <dd className="stat-sub">{sub}</dd>}
    </div>
  );
}

/** Chú thích dài: một dòng tóm tắt luôn hiện, bấm để đọc hết. */
export function Note({ title = "Cách đọc", children, lead }: { title?: string; children: ReactNode; lead?: ReactNode }) {
  return (
    <details className="note">
      <summary><span className="note-t">{title}</span>{lead && <span className="note-l">{lead}</span>}</summary>
      <div className="note-b">{children}</div>
    </details>
  );
}

/** Trống: nói rõ vì sao chưa có gì và phải làm gì. */
export function Empty({ children, icon = "clock" }: { children: ReactNode; icon?: IconName }) {
  return <div className="empty"><Icon name={icon} size={20} /><div>{children}</div></div>;
}

/** Nút phóng to thẻ chứa bảng ra toàn màn hình. */
export function FullButton({ full, onClick }: { full: boolean; onClick: () => void }) {
  const t = full ? "Thoát toàn màn hình (Esc)" : "Phóng to bảng toàn màn hình";
  return <button type="button" className="btn icon" onClick={onClick} title={t} aria-label={t}><Icon name={full ? "shrink" : "expand"} /></button>;
}

/** Màu chữ của % thay đổi giá theo bảng điện: tăng xanh, giảm đỏ, đứng giá vàng, trần tím, sàn xanh lơ. */
export const chgTone = (x: number | null | undefined, limit?: string | null) =>
  x == null ? "muted" : limit === "up" ? "ceil" : limit === "dn" ? "floor" : x > 0 ? "up" : x < 0 ? "down" : "flat";
/** Màu chữ của số có dấu (RS, mua ròng, lãi/lỗ, R…). */
export const signTone = (x: number | null | undefined) => (x == null ? "muted" : x > 0 ? "up" : x < 0 ? "down" : "");
