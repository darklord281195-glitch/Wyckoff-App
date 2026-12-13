"use client";
import { useState } from "react";
import { MarketReview, ReviewCheck, ReviewStep, day, fullDate, num, pct } from "@/lib/api";

const LIGHT_VN: Record<string, string> = { green: "Đèn xanh", yellow: "Đèn vàng", red: "Đèn đỏ" };

/** Đánh giá VNINDEX (backend core/market.py market_review): đèn và điều kiện chuyển màu, vị trí trong vùng Wyckoff,
 *  kịch bản với mốc giá, xu hướng độ rộng 60 phiên, ngành mạnh / yếu. */
export default function MarketReviewCard({ r }: { r: MarketReview }) {
  const c = r.c;
  const s = r.structure;
  return (
    <section className="card">
      <div className="row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
        <h2 style={{ margin: 0 }}>Đánh giá thị trường</h2>
        <div className="row">
          {LIGHT_VN[r.light] && <span className={`badge ${r.light}`}>
            <span className={`light ${r.light}`} style={{ width: 8, height: 8, boxShadow: "none" }} />{LIGHT_VN[r.light]}</span>}
          <span className="muted" style={{ fontSize: 12.5 }}>phiên {fullDate(r.date)}</span>
        </div>
      </div>
      <p style={{ margin: "0 0 4px", fontWeight: 500 }}>{r.head}</p>
      {r.note && <p className="muted" style={{ margin: 0, fontSize: 13 }}>{r.note}</p>}

      <div className="mr-grid">
        <div>
          <Checks title="Để đèn lên vàng (cần đủ cả)" rows={r.checks.yellow} />
          <Checks title="Để đèn xanh (cần đủ cả)" rows={r.checks.green} />
        </div>
        <div>
          {s && <>
            <h3 className="mr-h">Vị trí trong vùng Wyckoff</h3>
            <RangeBar s={s} c={c} />
            {s.extra && <p className="muted" style={{ margin: "4px 0 0", fontSize: 12.5 }}>{s.extra}</p>}
          </>}
          <Steps title="Kịch bản tích cực – chờ lần lượt" rows={r.up} tone="up" />
          <Steps title="Kịch bản tiêu cực" rows={r.down} tone="down" />
        </div>
      </div>

      <div className="mr-grid">
        <div>
          <h3 className="mr-h">Độ rộng: % mã thanh khoản trên MA50</h3>
          <BreadthChart hist={r.breadth.hist} />
          <p className="muted" style={{ margin: "4px 0 0", fontSize: 12.5 }}>
            Hiện {num(r.breadth.now)}%
            {r.breadth.d5 != null && <> · 5 phiên {r.breadth.d5 > 0 ? "+" : ""}{num(r.breadth.d5)} điểm</>}
            {r.breadth.d20 != null && <> · 20 phiên {r.breadth.d20 > 0 ? "+" : ""}{num(r.breadth.d20)} điểm</>}
            {r.breadth.trend && <> · <b>{r.breadth.trend}</b></>}.
            {" "}Dưới 30% là đa số cổ phiếu còn trong xu hướng giảm: tín hiệu mua đơn lẻ dễ hỏng.
          </p>
        </div>
        <div>
          <h3 className="mr-h">Ngành theo RS 20 phiên</h3>
          <Sectors title="Mạnh nhất" rows={r.strong} />
          <Sectors title="Yếu nhất" rows={r.weak} />
          {r.vol.v != null && <p className="muted" style={{ margin: "8px 0 0", fontSize: 12.5 }}>
            KL phiên cuối {num(r.vol.v)} triệu cp (x{num(r.vol.vx, 2)} TB20 {num(r.vol.avg20)} triệu).</p>}
        </div>
      </div>
    </section>
  );
}

function Checks({ title, rows }: { title: string; rows: ReviewCheck[] }) {
  const done = rows.filter((x) => x.ok).length;
  return (
    <>
      <h3 className="mr-h">{title} <span className="muted" style={{ fontWeight: 400 }}>· đạt {done}/{rows.length}</span></h3>
      <ul className="mr-list">
        {rows.map((x) => (
          <li key={x.label}>
            <span className={x.ok ? "up" : "down"} aria-label={x.ok ? "đạt" : "chưa đạt"} style={{ fontWeight: 700, width: 14, flex: "none" }}>
              {x.ok ? "✓" : "✗"}</span>
            <span>{x.label} <span className="muted">({x.now})</span>
              {x.short && <><br /><span style={{ color: "var(--warn)", fontSize: 12.5 }}>{x.short}</span></>}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function Steps({ title, rows, tone }: { title: string; rows: ReviewStep[]; tone: "up" | "down" }) {
  if (!rows.length) return null;
  return (
    <>
      <h3 className="mr-h">{title}</h3>
      <ul className="mr-list">
        {rows.map((x) => (
          <li key={x.text}>
            <span className={tone} style={{ width: 14, flex: "none" }}>{tone === "up" ? "▲" : "▼"}</span>
            <span style={{ flex: 1 }}>{x.text}</span>
            <span className="mono muted" style={{ fontSize: 12.5, whiteSpace: "nowrap" }} title="VNINDEX còn cách mốc này">{pct(x.gap, 1)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

/** Thanh vùng: từ đáy thấp nhất (Spring/SC) tới trần AR; vạch đỏ nhạt = đỉnh hạ, chấm = giá hiện tại. */
function RangeBar({ s, c }: { s: NonNullable<MarketReview["structure"]>; c: number }) {
  const lo = Math.min(s.floor, s.sup, c), hi = Math.max(s.res, c);
  const x = (v: number) => ((v - lo) / (hi - lo)) * 100;
  return (
    <div style={{ margin: "26px 0 30px", position: "relative", height: 8 }} role="img"
      aria-label={`Giá ${num(c)} ở ${s.pos}% vùng ${num(s.sup)}–${num(s.res)}`}>
      <div style={{ position: "absolute", left: `${x(s.sup)}%`, width: `${x(s.res) - x(s.sup)}%`, top: 0, bottom: 0,
        background: "var(--accent-soft)", border: "1px solid var(--accent-ring)", borderRadius: 4 }} />
      {s.lh.map((h) => <div key={h} title={`Đỉnh hạ ${num(h)}`} style={{ position: "absolute", left: `${x(h)}%`, top: -4, bottom: -4,
        width: 2, background: "var(--down)", opacity: .55 }} />)}
      <div title={`Giá ${num(c)}`} style={{ position: "absolute", left: `calc(${x(c)}% - 6px)`, top: -2, width: 12, height: 12,
        borderRadius: "50%", background: "var(--fg)", border: "2px solid var(--surface)" }} />
      <span className="mr-tick" style={{ left: `${x(c)}%`, bottom: 14 }}><b>{num(c)}</b></span>
      <span className="mr-tick" style={{ left: `${x(s.floor)}%`, top: 14, transform: x(s.floor) < 15 ? "none" : undefined }}>
        {s.floor_k} {num(s.floor)}</span>
      <span className="mr-tick" style={{ left: `${x(s.res)}%`, top: 14, transform: "translateX(-100%)" }}>Trần {num(s.res)}</span>
    </div>
  );
}

/** Đường độ rộng 60 phiên, 2 vạch ngưỡng 30% (đỏ → vàng) và 50% (vàng → xanh); rê chuột hiện từng phiên. */
function BreadthChart({ hist }: { hist: MarketReview["breadth"]["hist"] }) {
  const [hov, setHov] = useState<number | null>(null);
  const pts = hist.map((h, i) => ({ ...h, i })).filter((h) => h.b != null) as { d: string; b: number; i: number }[];
  if (pts.length < 2) return <p className="muted">Chưa đủ dữ liệu.</p>;
  const W = 600, H = 150, L = 28, R = 8, T = 8, B = 20;
  const n = hist.length - 1 || 1;
  // trục 0 → trần vừa đủ (luôn thấy vạch 50%), để đường không bị dẹt khi độ rộng chỉ quanh 20–50%
  const top = Math.min(100, Math.max(60, Math.ceil((Math.max(...pts.map((p) => p.b)) + 5) / 10) * 10));
  const X = (i: number) => L + (i / n) * (W - L - R), Y = (b: number) => T + (1 - b / top) * (H - T - B);
  const path = pts.map((p, k) => `${k ? "L" : "M"}${X(p.i).toFixed(1)},${Y(p.b).toFixed(1)}`).join("");
  const h = hov == null ? null : pts.reduce((a, p) => (Math.abs(p.i - hov) < Math.abs(a.i - hov) ? p : a));
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setHov(Math.round((((e.clientX - r.left) / r.width) * W - L) / (W - L - R) * n));
  };
  const ticks = [0, Math.floor(n / 2), n];
  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block", overflow: "visible" }}
        onMouseMove={onMove} onMouseLeave={() => setHov(null)} role="img" aria-label="Độ rộng thị trường 60 phiên">
        {[0, top].map((v) => <text key={v} x={L - 6} y={Y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{v}</text>)}
        <line x1={L} x2={W - R} y1={Y(0)} y2={Y(0)} stroke="var(--grid)" />
        {[30, 50].map((v) => <g key={v}>
          <line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} stroke={v === 30 ? "var(--red)" : "var(--green)"} strokeDasharray="4 4" opacity=".7" />
          <text x={W - R} y={Y(v) - 4} textAnchor="end" fontSize="11" fill="var(--muted)">{v === 30 ? "30% – thoát đỏ" : "50% – đèn xanh"}</text>
        </g>)}
        <path d={path} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
        {ticks.map((i) => hist[i] && <text key={i} x={X(i)} y={H - 4} fontSize="11" fill="var(--muted)"
          textAnchor={i === 0 ? "start" : i === n ? "end" : "middle"}>{day(hist[i].d)}</text>)}
        {h && <g>
          <line x1={X(h.i)} x2={X(h.i)} y1={T} y2={Y(0)} stroke="var(--muted)" opacity=".4" />
          <circle cx={X(h.i)} cy={Y(h.b)} r="4.5" fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" />
        </g>}
        {!h && <circle cx={X(pts[pts.length - 1].i)} cy={Y(pts[pts.length - 1].b)} r="4" fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" />}
      </svg>
      {h && <div className="mr-tip" style={{ left: `${(X(h.i) / W) * 100}%` }}>{fullDate(h.d)} · <b>{num(h.b)}%</b></div>}
    </div>
  );
}

function Sectors({ title, rows }: { title: string; rows: MarketReview["strong"] }) {
  if (!rows.length) return null;
  return (
    <div style={{ marginBottom: 8 }}>
      <div className="eyebrow" style={{ marginBottom: 2 }}>{title}</div>
      {rows.map((x) => (
        <div key={x.name} className="row" style={{ justifyContent: "space-between", fontSize: 13.5, gap: 8 }}>
          <span>{x.name} <span className="muted">({x.n} mã)</span></span>
          <span className={`mono ${x.rs20 >= 0 ? "up" : "down"}`}>{pct(x.rs20, 1)}</span>
        </div>
      ))}
    </div>
  );
}
