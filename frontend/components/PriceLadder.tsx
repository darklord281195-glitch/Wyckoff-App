import type { ReactNode } from "react";
import { price } from "@/lib/api";

/** Một bậc trên thang giá: mục tiêu, vùng vào (lo–hi), giá hiện tại hoặc cắt lỗ. right = số bên phải, note = dòng giải thích. */
export type Rung = { k: string; kind: "target" | "zone" | "now" | "stop"; lo: number; hi?: number | null; right?: ReactNode; note?: ReactNode };

/** Thang giá của kế hoạch, xếp từ cao xuống thấp như trục giá: nhìn là biết giá đang ở đâu so với vùng vào, cắt lỗ, mục tiêu. */
export default function PriceLadder({ rungs, unit = "k", small }: { rungs: Rung[]; unit?: "pt" | "k"; small?: boolean }) {
  const mid = (r: Rung) => (r.hi != null ? (r.lo + r.hi) / 2 : r.lo);
  const rows = [...rungs].sort((a, b) => mid(b) - mid(a));
  return (
    <ol className={`ladder${small ? " sm" : ""}`}>
      {rows.map((r) => (
        <li key={r.kind + r.k} className={r.kind}>
          <span className="k">{r.k}</span>
          <span className="v">{price(r.lo, unit)}{r.hi != null && r.hi !== r.lo ? `–${price(r.hi, unit)}` : ""}</span>
          <span className="p">{r.right}</span>
          {r.note && <span className="d">{r.note}</span>}
        </li>
      ))}
    </ol>
  );
}
