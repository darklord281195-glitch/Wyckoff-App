"use client";
import { useEffect, useMemo, useState } from "react";
import { api, num, pct, type SectorRow } from "@/lib/api";
import { Note, signTone } from "./ui";

type Key = "name" | "n" | "rs20" | "rs60" | "pct_d" | "fx10";

/** Sức mạnh ngành ICB tại phiên đang xem; bấm một ngành để lọc bảng mã theo ngành đó. */
export default function SectorCard({ date, active, onPick }: {
  date: string | null; active: string; onPick: (group: string) => void;
}) {
  const [rows, setRows] = useState<SectorRow[]>([]);
  const [sort, setSort] = useState<{ k: Key; desc: boolean }>({ k: "rs20", desc: true });
  useEffect(() => {
    if (!date) return;
    api<{ rows: SectorRow[] }>("/api/sectors?date=" + date).then((x) => setRows(x.rows)).catch(() => setRows([]));
  }, [date]);
  const view = useMemo(() => [...rows].sort((a, b) => {
    const x = a[sort.k] ?? -1e9, y = b[sort.k] ?? -1e9;
    const c = x < y ? -1 : x > y ? 1 : 0;
    return sort.desc ? -c : c;
  }), [rows, sort]);
  if (!rows.length) return null;
  const max = Math.max(...rows.map((r) => Math.abs(r.rs20 ?? 0)), 1);
  const th = (k: Key, label: string, tip?: string) => (
    <th className={`sort${k === "name" ? "" : " n"}`} title={tip} aria-sort={sort.k === k ? (sort.desc ? "descending" : "ascending") : undefined}
      onClick={() => setSort((s) => ({ k, desc: s.k === k ? !s.desc : k !== "name" }))}>
      {label}{sort.k === k && <span className="arr">{sort.desc ? "▼" : "▲"}</span>}</th>
  );

  return (
    <section className="card stackv">
      <div className="head"><h2>Ngành dẫn dắt</h2><span className="sub">bấm một ngành để lọc bảng mã bên dưới</span></div>
      <div className="tbl">
        <table className="right compact tight" style={{ minWidth: 0 }}>
          <thead><tr>{th("name", "Ngành")}{th("n", "Mã", "Số mã GT ≥ 10 tỷ của ngành")}{th("rs20", "RS20", "RS20: trung vị chênh lệch % so với VNINDEX trong 20 phiên. Dương = khỏe hơn thị trường")}
            {th("rs60", "RS60", "RS60: trung vị chênh lệch % so với VNINDEX trong 60 phiên")}{th("pct_d", "Pha D", "% số mã ở Pha D hoặc sát trần")}
            {th("fx10", "NN 10p", "Khối ngoại mua ròng 10 phiên, tỷ đồng")}</tr></thead>
          <tbody>
            {view.map((r) => {
              const g = "icb:" + r.icb, v = r.rs20 ?? 0, w = (Math.abs(v) / max) * 50;
              return (
                <tr key={r.icb} onClick={() => onPick(active === g ? "all" : g)} style={{ cursor: "pointer" }}
                  className={active === g ? "on" : ""} title="Bấm để lọc bảng mã theo ngành này (bấm lại để bỏ lọc)">
                  <td className="name" title={r.name}>{r.name}</td>
                  <td className="n muted">{r.n}</td>
                  <td className="n" style={{ width: "36%" }}><div className="bi">
                    <div className="bi-track"><div style={{ left: `${v >= 0 ? 50 : 50 - w}%`, width: `${w}%`, background: v >= 0 ? "var(--up-fill)" : "var(--down-fill)" }} /></div>
                    <span className={signTone(r.rs20)}>{pct(r.rs20)}</span></div></td>
                  <td className={`n ${signTone(r.rs60)}`}>{pct(r.rs60)}</td>
                  <td className="n">{num(r.pct_d)}%</td>
                  <td className={`n ${signTone(r.fx10)}`}>{r.fx10 == null ? "–" : (r.fx10 > 0 ? "+" : "") + num(r.fx10, Math.abs(r.fx10) >= 100 ? 0 : 1)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <Note lead="Chỉ để xem bối cảnh, không phải lý do mua.">
        <p>Tính trên các mã GT ≥ 10 tỷ, ngành có ít nhất 3 mã. RS = trung vị chênh lệch % so với VNINDEX.</p>
        <p>Backtest 2019–2026 không thấy mua mã thuộc ngành mạnh cho kết quả tốt hơn (2024–26 còn kém hơn).</p>
      </Note>
    </section>
  );
}
