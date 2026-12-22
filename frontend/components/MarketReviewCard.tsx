"use client";
import { useState } from "react";
import { MarketReview, ReviewCheck, ReviewStep, day, fullDate, idxText, num, pct } from "@/lib/api";
import { useWidth } from "@/lib/useWidth";
import { Icon, LightBadge } from "./ui";

/** Đánh giá VNINDEX (backend core/market.py market_review): đèn và điều kiện chuyển màu, vị trí trong vùng Wyckoff,
 *  kịch bản với mốc giá, xu hướng độ rộng 60 phiên, ngành mạnh / yếu. */
export default function MarketReviewCard({ r }: { r: MarketReview }) {
  const c = r.c;
  const s = r.structure;
  return (
    <section className="card stackv" style={{ gap: 20 }}>
      <div className="head">
        <h2>Đánh giá thị trường</h2><LightBadge light={r.light} />
        <span className="sub">phiên {fullDate(r.date)}</span>
      </div>
      <div><p className="lead" style={{ fontWeight: 500 }}>{r.head}</p>{r.note && <p className="muted">{r.note}</p>}</div>

      <div className="cols eq">
        <Checks title="Để đèn lên vàng" light="yellow" rows={r.checks.yellow} />
        <Checks title="Để đèn xanh" light="green" rows={r.checks.green} />
      </div>

      <div className="cols" style={{ gap: 28 }}>
        <div className="stackv">
          {s && <div>
            <h3>Vị trí trong vùng Wyckoff</h3>
            <RangeBar s={s} c={c} />
            {s.extra && <p className="muted small">{idxText(s.extra)}</p>}
          </div>}
          <div>
            <h3 style={{ marginBottom: 8 }}>Độ rộng: % mã thanh khoản trên MA50</h3>
            <BreadthChart hist={r.breadth.hist} />
            <p className="muted small" style={{ marginTop: 6 }}>
              Hiện {num(r.breadth.now)}%
              {r.breadth.d5 != null && <> · 5 phiên {r.breadth.d5 > 0 ? "+" : ""}{num(r.breadth.d5)} điểm</>}
              {r.breadth.d20 != null && <> · 20 phiên {r.breadth.d20 > 0 ? "+" : ""}{num(r.breadth.d20)} điểm</>}
              {r.breadth.trend && <> · <b>{r.breadth.trend}</b></>}.
              {" "}Dưới 30% là đa số cổ phiếu còn trong xu hướng giảm: tín hiệu mua đơn lẻ dễ hỏng.
            </p>
          </div>
        </div>
        <div className="stackv" style={{ gap: 18 }}>
          <Steps title="Kịch bản tích cực, chờ lần lượt" rows={r.up} tone="up" />
          <Steps title="Kịch bản tiêu cực" rows={r.down} tone="down" />
          <div>
            <h3 style={{ marginBottom: 6 }}>Ngành theo RS 20 phiên</h3>
            <div className="cols" style={{ gap: 24 }}>
              <Sectors title="Mạnh nhất" rows={r.strong} />
              <Sectors title="Yếu nhất" rows={r.weak} />
            </div>
            {r.vol.v != null && <p className="muted small" style={{ marginTop: 10 }}>
              KL phiên cuối {num(r.vol.v)} triệu cp (x{num(r.vol.vx, 2)} TB20 {num(r.vol.avg20)} triệu).</p>}
          </div>
        </div>
      </div>
    </section>
  );
}

function Checks({ title, light, rows }: { title: string; light: "yellow" | "green"; rows: ReviewCheck[] }) {
  const done = rows.filter((x) => x.ok).length;
  return (
    <div className="panel" style={{ gap: 12 }}>
      <h3><span className="sq" style={{ borderRadius: "50%", width: 11, height: 11, background: light === "yellow" ? "var(--warn-fill)" : "var(--up-fill)" }} />{title}
        <span className="muted" style={{ fontWeight: 400 }}>cần đủ cả, đạt <span className="num">{done}/{rows.length}</span></span></h3>
      <ul className="mr-list">
        {rows.map((x) => (
          <li key={x.label}>
            <span className={`mark ${x.ok ? "good" : "bad"}`} aria-label={x.ok ? "đạt" : "chưa đạt"}><Icon name={x.ok ? "check" : "x"} size={14} /></span>
            <span style={{ flex: 1 }}>{x.label}<span className="sub2">hiện {x.now}</span></span>
            {x.short && <span className="pill mid" style={{ whiteSpace: "normal", textAlign: "right" }}>{x.short}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Steps({ title, rows, tone }: { title: string; rows: ReviewStep[]; tone: "up" | "down" }) {
  if (!rows.length) return null;
  return (
    <div>
      <h3 style={{ marginBottom: 8 }}>{title}</h3>
      <ul className="mr-list">
        {rows.map((x) => (
          <li key={x.text}>
            <span className={`mark ${tone === "up" ? "good" : "bad"}`}><Icon name={tone} size={14} /></span>
            <span style={{ flex: 1 }}>{x.text}</span>
            <span className="num muted nowrap" title="VNINDEX còn cách mốc này">{pct(x.gap, 1)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Thanh vùng: từ đáy thấp nhất (Spring/SC) tới trần AR; vạch đỏ nhạt = đỉnh hạ, chấm = giá hiện tại. */
function RangeBar({ s, c }: { s: NonNullable<MarketReview["structure"]>; c: number }) {
  const lo = Math.min(s.floor, s.sup, c), hi = Math.max(s.res, c);
  const x = (v: number) => ((v - lo) / (hi - lo)) * 100;
  // nhãn giá không tràn mép: sát trái thì canh trái, sát phải thì canh phải
  const at = (v: number) => ({ left: `${x(v)}%`, transform: x(v) < 12 ? "none" : x(v) > 88 ? "translateX(-100%)" : "translateX(-50%)" });
  return (
    <div style={{ margin: "34px 0 34px", position: "relative", height: 12 }} role="img"
      aria-label={`Giá ${num(c)} ở ${s.pos}% vùng ${num(s.sup)}–${num(s.res)}`}>
      <div style={{ position: "absolute", left: 0, right: 0, top: 5, height: 2, background: "var(--border)" }} />
      <div style={{ position: "absolute", left: `${x(s.sup)}%`, width: `${x(s.res) - x(s.sup)}%`, top: 0, bottom: 0,
        background: "color-mix(in srgb, var(--accent) 22%, var(--surface))", borderRadius: 4 }} />
      {s.lh.map((h) => <div key={h} title={`Đỉnh hạ ${num(h)}`} style={{ position: "absolute", left: `${x(h)}%`, top: -4, bottom: -4,
        width: 2, background: "var(--down-fill)", opacity: .7 }} />)}
      <div title={`Giá ${num(c)}`} style={{ position: "absolute", left: `calc(${x(c)}% - 8px)`, top: -2, width: 16, height: 16,
        borderRadius: "50%", background: "var(--fg)", border: "3px solid var(--surface)", boxShadow: "0 0 0 1px var(--border)" }} />
      <span className="mr-tick" style={{ ...at(c), bottom: 20, color: "var(--fg)", fontWeight: 600, fontSize: 15 }}>{num(c)}</span>
      <span className="mr-tick" style={{ ...at(s.floor), top: 20 }}>{s.floor_k} {num(s.floor)}</span>
      <span className="mr-tick" style={{ ...at(s.res), top: 20 }}>Trần {num(s.res)}</span>
      {s.lh.length > 0 && <span className="mr-tick" style={{ left: "50%", top: 20 }}><span className="sq" style={{ width: 2, height: 10, borderRadius: 0, background: "var(--down-fill)", marginRight: 5 }} />đỉnh hạ</span>}
    </div>
  );
}

/** Đường độ rộng 60 phiên, 2 vạch ngưỡng 30% (đỏ → vàng) và 50% (vàng → xanh); rê chuột hiện từng phiên. */
function BreadthChart({ hist }: { hist: MarketReview["breadth"]["hist"] }) {
  const [hov, setHov] = useState<number | null>(null);
  const [box, W] = useWidth(600);
  const pts = hist.map((h, i) => ({ ...h, i })).filter((h) => h.b != null) as { d: string; b: number; i: number }[];
  if (pts.length < 2) return <div ref={box}><p className="muted">Chưa đủ dữ liệu.</p></div>;
  const H = 168, L = 26, R = 8, T = 8, B = 22;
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
  const ticks = [0, Math.floor(n / 2), n], txt = { fontSize: 13, fontFamily: "var(--num)", fill: "var(--muted)" } as const;
  return (
    <div ref={box} style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} style={{ display: "block", overflow: "visible" }}
        onMouseMove={onMove} onMouseLeave={() => setHov(null)} role="img" aria-label="Độ rộng thị trường 60 phiên">
        {[0, top].map((v) => <text key={v} x={L - 6} y={Y(v) + 4} textAnchor="end" {...txt}>{v}</text>)}
        <line x1={L} x2={W - R} y1={Y(0)} y2={Y(0)} stroke="var(--grid)" />
        {[30, 50].map((v) => <g key={v}>
          <line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} stroke={v === 30 ? "var(--down-fill)" : "var(--up-fill)"} strokeDasharray="4 4" opacity=".75" />
          <text x={W - R} y={Y(v) - 5} textAnchor="end" {...txt}>{v === 30 ? "30%: thoát đỏ" : "50%: đèn xanh"}</text>
        </g>)}
        <path d={path} fill="none" stroke="var(--accent)" strokeWidth="2.2" strokeLinejoin="round" />
        {ticks.map((i) => hist[i] && <text key={i} x={X(i)} y={H - 4} {...txt}
          textAnchor={i === 0 ? "start" : i === n ? "end" : "middle"}>{day(hist[i].d)}</text>)}
        {h && <g>
          <line x1={X(h.i)} x2={X(h.i)} y1={T} y2={Y(0)} stroke="var(--muted)" opacity=".4" />
          <circle cx={X(h.i)} cy={Y(h.b)} r="4.5" fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" />
        </g>}
        {!h && <circle cx={X(pts[pts.length - 1].i)} cy={Y(pts[pts.length - 1].b)} r="4.5" fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" />}
      </svg>
      {h && <div className="mr-tip" style={{ left: `${(X(h.i) / W) * 100}%` }}>{fullDate(h.d)} · <b>{num(h.b)}%</b></div>}
    </div>
  );
}

function Sectors({ title, rows }: { title: string; rows: MarketReview["strong"] }) {
  if (!rows.length) return null;
  return (
    <div>
      <div className="muted small">{title}</div>
      {rows.map((x) => (
        <div key={x.name} className="row between" style={{ gap: 8, flexWrap: "nowrap", padding: "4px 0", borderBottom: "1px solid var(--grid)", fontSize: 14 }}>
          <span title={`${x.n} mã`} style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{x.name}</span>
          <span className={`num ${x.rs20 >= 0 ? "up" : "down"}`}>{pct(x.rs20, 1)}</span>
        </div>
      ))}
    </div>
  );
}
