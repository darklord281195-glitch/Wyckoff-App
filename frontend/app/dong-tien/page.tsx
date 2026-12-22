"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, day, fullDate, num, pct, type Flow, type FlowRow } from "@/lib/api";
import { Icon, type IconName, Note, signTone, Stat, Stats } from "@/components/ui";
import { useWidth } from "@/lib/useWidth";

const WINDOWS = [{ s: 5, l: 20, t: "5 phiên so với 20 phiên trước" }, { s: 10, l: 20, t: "10 phiên so với 20 phiên trước" },
  { s: 20, l: 60, t: "20 phiên so với 60 phiên trước" }];
/** trạng thái dòng tiền: màu chữ, màu chấm, biểu tượng, nghĩa; luôn đi kèm chữ nên không phụ thuộc màu */
const LABEL: Record<string, { tone: string; fill: string; icon: IconName; note: string }> = {
  "Tiền vào": { tone: "good", fill: "var(--up-fill)", icon: "up", note: "tỷ trọng tăng, giá mạnh hơn VNINDEX" },
  "Bị xả": { tone: "mid", fill: "var(--warn-fill)", icon: "alert", note: "tỷ trọng tăng nhưng giá yếu hơn VNINDEX: giao dịch nhiều do bán ra" },
  "Tăng thiếu lực": { tone: "na", fill: "var(--muted)", icon: "minus", note: "giá mạnh hơn VNINDEX nhưng tỷ trọng giảm" },
  "Tiền rút ra": { tone: "bad", fill: "var(--down-fill)", icon: "down", note: "tỷ trọng giảm, giá yếu hơn VNINDEX" },
};
const ORDER = Object.keys(LABEL);
const short = (s: string) => s.replace("Hàng hóa và dịch vụ công nghiệp", "HH & DV công nghiệp")
  .replace("Đồ dùng cá nhân và đồ gia dụng", "Đồ dùng cá nhân").replace("Phương tiện truyền thông", "Truyền thông");
const signed = (v: number, d = 2) => (v > 0 ? "+" : "") + num(v, d);

/** 1) Chênh lệch tỷ trọng giá trị giao dịch: thanh lệch hai phía quanh 0, số ở cột riêng. */
function ShareBars({ rows }: { rows: FlowRow[] }) {
  const max = Math.max(...rows.map((r) => Math.abs(r.d_share)), 0.5);
  return (
    <div role="img" aria-label="Chênh lệch tỷ trọng giá trị giao dịch theo ngành">
      {rows.map((r) => {
        const w = (Math.abs(r.d_share) / max) * 50, up = r.d_share >= 0;
        return (
          <div key={r.icb} className="share" title={`${r.name}: ${signed(r.d_share)} điểm % (từ ${num(r.share_prev, 1)}% thành ${num(r.share, 1)}%)`}>
            <span>{short(r.name)}</span>
            <div className="bi-track" style={{ display: "block", height: 14 }}><div style={{ left: `${up ? 50 : 50 - w}%`, width: `${w}%`, background: up ? "var(--up-fill)" : "var(--down-fill)" }} /></div>
            <span className={`num ${signTone(r.d_share)}`}>{signed(r.d_share)}</span>
          </div>
        );
      })}
      <div className="share muted small"><span /><span className="row between" style={{ flexWrap: "nowrap", whiteSpace: "nowrap" }}><span>← tiền rút ra</span><span>tiền chảy vào →</span></span><span /></div>
    </div>
  );
}

type Box = [x0: number, y0: number, x1: number, y1: number];
const hit = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/** 2) Bốn ô: trục ngang = chênh tỷ trọng, trục dọc = giá so với VNINDEX; cỡ chấm = tỷ trọng hiện tại. */
function Quadrant({ rows }: { rows: FlowRow[] }) {
  const [hov, setHov] = useState<string | null>(null);
  const [box, W] = useWidth(600);
  const H = Math.max(380, Math.min(530, W * 0.88)), P = W < 480 ? 22 : 34;
  const mx = Math.max(...rows.map((r) => Math.abs(r.d_share)), 0.5) * 1.18;
  const my = Math.max(...rows.map((r) => Math.abs(r.rel)), 1) * 1.18;
  const X = (v: number) => P + (v + mx) / (2 * mx) * (W - 2 * P), Y = (v: number) => H - P - (v + my) / (2 * my) * (H - 2 * P);
  const maxShare = Math.max(...rows.map((r) => r.share));
  const pts = [...rows].sort((a, b) => b.share - a.share).map((r) => ({ r, x: X(r.d_share), y: Y(r.rel), rad: 5 + (W < 480 ? 11 : 14) * Math.sqrt(r.share / maxShare) }));
  // đặt nhãn: thử trên, dưới, phải, trái; đè lên nhãn hoặc chấm khác thì bỏ (rê chuột vẫn xem được)
  const taken: Box[] = [[0, 0, 124, 32], [W - 84, 0, W, 32], [0, H - 30, 100, H], [W - 64, H - 30, W, H]];
  const dots: Box[] = pts.map((p) => [p.x - p.rad, p.y - p.rad, p.x + p.rad, p.y + p.rad]);
  const labels = pts.map((p, i) => {
    const t = short(p.r.name), w = t.length * 6.5;
    const opts: [number, number, "middle" | "start" | "end"][] = [[p.x, p.y - p.rad - 6, "middle"], [p.x, p.y + p.rad + 14, "middle"], [p.x + p.rad + 6, p.y + 4, "start"], [p.x - p.rad - 6, p.y + 4, "end"]];
    for (const [x, y, a] of opts) {
      const x0 = a === "middle" ? x - w / 2 : a === "start" ? x : x - w, b: Box = [x0, y - 11, x0 + w, y + 3];
      if (b[0] < 4 || b[2] > W - 4 || taken.some((q) => hit(q, b)) || dots.some((q, j) => j !== i && hit(q, b))) continue;
      taken.push(b);
      return { t, x, y, a };
    }
    return null;
  });
  const corner = (x: number, y: number, t: string, a: "start" | "end") =>
    <text x={x} y={y} textAnchor={a} fontSize="13.5" fontWeight={600} fill={`var(--${{ good: "up", mid: "warn", na: "muted", bad: "down" }[LABEL[t].tone]})`}>{t}</text>;
  const h = pts.find((p) => p.r.icb === hov);
  return (
    <div ref={box} style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label="Tỷ trọng giao dịch so với giá theo ngành" style={{ display: "block" }} onMouseLeave={() => setHov(null)}>
        <rect x={0} y={0} width={W} height={H} rx={12} fill="var(--soft)" />
        <line x1={X(0)} x2={X(0)} y1={0} y2={H} stroke="var(--border)" /><line x1={0} x2={W} y1={Y(0)} y2={Y(0)} stroke="var(--border)" />
        {corner(W - 14, 24, "Tiền vào", "end")}{corner(W - 14, H - 12, "Bị xả", "end")}
        {corner(14, 24, "Tăng thiếu lực", "start")}{corner(14, H - 12, "Tiền rút ra", "start")}

        {pts.map((p, i) => (
          <g key={p.r.icb} onMouseEnter={() => setHov(p.r.icb)} onClick={() => setHov(p.r.icb)} style={{ cursor: "pointer" }} opacity={hov && hov !== p.r.icb ? 0.45 : 1}>
            <circle cx={p.x} cy={p.y} r={p.rad} fill={LABEL[p.r.label]?.fill} fillOpacity={0.85} stroke="var(--surface)" strokeWidth={2} />
            {labels[i] && <text x={labels[i].x} y={labels[i].y} textAnchor={labels[i].a} fontSize="12" fill="var(--fg)">{labels[i].t}</text>}
          </g>
        ))}
      </svg>
      <p className="muted small" style={{ marginTop: 8 }}>Ngang: chênh tỷ trọng giao dịch (điểm %). Dọc: giá ngành so với VNINDEX (%).</p>
      {h && <div className="tipbox" style={{ left: h.x, top: h.y, transform: `translate(${h.x > W / 2 ? "calc(-100% - 20px)" : "20px"}, -50%)` }}>
        <b>{h.r.name}</b> · {h.r.label}
        <div className="num">Tỷ trọng {num(h.r.share_prev, 1)}% → {num(h.r.share, 1)}% ({signed(h.r.d_share)} điểm)</div>
        <div className="num">Giá {pct(h.r.ret, 1)}, so VNINDEX {pct(h.r.rel, 1)}</div>
        <div className="num muted">Khối ngoại {h.r.fx == null ? "–" : `${signed(h.r.fx, 0)} tỷ`}</div>
      </div>}
    </div>
  );
}

/** 3) Bản đồ nhiệt: tỷ trọng mỗi tuần trừ tỷ trọng bình quân 12 tuần của ngành (điểm %). */
function Heat({ flow }: { flow: Flow }) {
  const max = Math.max(...flow.heat.flatMap((h) => h.cells.map(Math.abs)), 0.3);
  const mix = (k: number, up: boolean) => `color-mix(in srgb, var(--${up ? "up" : "down"}-fill) ${Math.round(k * 88)}%, var(--soft))`;
  return (
    <div className="tbl">
      <div className="heat" style={{ gridTemplateColumns: `168px repeat(${flow.weeks.length}, minmax(46px, 1fr))` }} role="img" aria-label="Tỷ trọng theo tuần so với bình quân 12 tuần">
        <span />{flow.weeks.map((w) => <span key={w} className="num muted small" style={{ textAlign: "center" }}>{day(w)}</span>)}
        {flow.heat.map((h) => [
          <span key={h.icb} className="n1">{short(h.name)}</span>,
          ...h.cells.map((v, j) => {
            const k = Math.min(1, Math.abs(v) / max);
            return <i key={h.icb + j} className="num" style={{ background: mix(k, v >= 0), color: k > 0.62 ? "#fff" : undefined }}
              title={`${h.name} · tuần tới ${fullDate(flow.weeks[j])}: ${signed(v)} điểm % so với bình quân 12 tuần`}>{Math.abs(v) >= max * 0.22 ? signed(v, 1) : ""}</i>;
          }),
        ])}
      </div>
      <div className="row muted small" style={{ gap: 8, marginTop: 10 }}>tiền rời đi
        <span style={{ width: 150, height: 9, borderRadius: 5, background: `linear-gradient(90deg, ${mix(1, false)}, var(--soft), ${mix(1, true)})` }} />tiền dồn vào</div>
    </div>
  );
}

export default function MoneyFlow() {
  const [w, setW] = useState(0);
  const [f, setF] = useState<Flow | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const x = WINDOWS[w];
    api<Flow>(`/api/flow?short=${x.s}&long=${x.l}`).then((r) => { setF(r); setErr(null); }).catch((e) => setErr(String(e)));
  }, [w]);
  const byLabel = useMemo(() => {
    const g: Record<string, FlowRow[]> = {};
    (f?.rows ?? []).forEach((r) => { (g[r.label] ??= []).push(r); });
    return g;
  }, [f]);

  if (err) return <div className="card">Lỗi: {err}</div>;
  if (!f) return <div className="card">Đang tải…</div>;
  if (!f.rows.length) return <div className="card">{f.error ?? "Chưa có dữ liệu."}</div>;
  const chg = (f.total / f.total_prev - 1) * 100;

  return (
    <>
      <header className="page-head">
        <div><h1>Dòng tiền theo ngành</h1>
          <p>Kỳ gần {fullDate(f.start)} → {fullDate(f.end)}, so với {fullDate(f.prev_start)} → {fullDate(f.prev_end)}.</p></div>
        <select className="btn" aria-label="Khoảng so sánh" value={w} onChange={(e) => setW(+e.target.value)}>
          {WINDOWS.map((x, i) => <option key={i} value={i}>{x.t}</option>)}
        </select>
      </header>

      <section className="card stackv" style={{ gap: 18 }}>
        <Stats>
          <Stat label="Giá trị giao dịch toàn thị trường" sub="so với kỳ trước">{num(f.total)} tỷ/phiên <span className={signTone(chg)} style={{ fontSize: 16 }}>{pct(chg, 1)}</span></Stat>
          <Stat label="VNINDEX kỳ gần" tone={signTone(f.idx_ret)}>{pct(f.idx_ret, 2)}</Stat>
          <Stat label="Ngành hút tiền nhất" sub={`${signed(f.rows[0].d_share)} điểm % tỷ trọng`}>{short(f.rows[0].name)}</Stat>
          <Stat label="Ngành mất tiền nhất" sub={`${signed(f.rows[f.rows.length - 1].d_share)} điểm % tỷ trọng`}>{short(f.rows[f.rows.length - 1].name)}</Stat>
        </Stats>
        <div className="tiles four">
          {ORDER.filter((k) => byLabel[k]?.length).map((k) => (
            <div key={k} className={`panel ${LABEL[k].tone === "na" ? "" : LABEL[k].tone}`}>
              <h3><span className={`mark ${LABEL[k].tone}`}><Icon name={LABEL[k].icon} size={14} /></span>{k}<span className="num muted" style={{ marginLeft: "auto", fontWeight: 400 }}>{byLabel[k].length} ngành</span></h3>
              <p style={{ fontWeight: 500 }}>{byLabel[k].map((r) => short(r.name)).join(", ")}</p>
              <p className="muted small">{LABEL[k].note}</p>
            </div>
          ))}
        </div>
      </section>

      <div className="cols eq">
        <section className="card stackv">
          <h2>Tỷ trọng giao dịch thay đổi (điểm %)</h2>
          <ShareBars rows={f.rows} />
        </section>
        <section className="card stackv">
          <div className="head"><h2>Tiền vào thật hay bị xả?</h2><span className="sub">chấm càng to, tỷ trọng càng lớn</span></div>
          <Quadrant rows={f.rows} />
        </section>
      </div>

      <section className="card stackv">
        <div className="head"><h2>Xoay vòng 12 tuần</h2><span className="sub">tỷ trọng từng tuần so với bình quân 12 tuần của chính ngành</span></div>
        <Heat flow={f} />
        <p className="muted small">Một ngành chuyển từ đỏ sang xanh qua các tuần là dấu hiệu dòng tiền xoay vòng sang.</p>
      </section>

      <section className="card stackv">
        <h2>Chi tiết từng ngành</h2>
        <div className="tbl pin">
          <table className="right">
            <thead><tr><th>Ngành</th><th>Trạng thái</th><th className="n">Tỷ trọng</th><th className="n">Chênh</th><th className="n">GT/phiên</th><th className="n">Giá</th>
              <th className="n">So VNINDEX</th><th className="n">NN ròng</th><th>Mã giao dịch nhiều nhất</th></tr></thead>
            <tbody>
              {f.rows.map((r) => (
                <tr key={r.icb}>
                  <td className="name" title={r.name}>{r.name}</td>
                  <td><span className={`pill ${LABEL[r.label]?.tone}`}>{r.label}</span></td>
                  <td className="n"><span className="muted">{num(r.share_prev, 1)}% →</span> {num(r.share, 1)}%</td>
                  <td className={`n ${signTone(r.d_share)}`} style={{ fontWeight: 600 }}>{signed(r.d_share)}</td>
                  <td className="n">{num(r.value)} tỷ <span className="muted">({r.value_chg == null ? "–" : pct(r.value_chg, 0)})</span></td>
                  <td className={`n ${signTone(r.ret)}`}>{pct(r.ret, 1)}</td>
                  <td className={`n ${signTone(r.rel)}`}>{pct(r.rel, 1)}</td>
                  <td className={`n ${signTone(r.fx)}`}>{r.fx == null ? "–" : signed(r.fx, 0)}</td>
                  <td>{r.top.map((t, i) => <span key={t.sym}>{i ? " · " : ""}<Link href={`/symbol/${t.sym}`}><b style={{ fontWeight: 600 }}>{t.sym}</b></Link>{" "}
                    <span className={`num small ${signTone(t.ret)}`}>{pct(t.ret, 1)}</span></span>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Note title="Cách tính" lead="Ẩn các ngành tỷ trọng dưới 0,3%.">
          <p>Tỷ trọng = giá trị giao dịch (KL × giá) của ngành / toàn thị trường HOSE + HNX. Giá ngành = bình quân thay đổi giá các mã, trọng số theo
            giá trị giao dịch. NN ròng = khối ngoại mua ròng trong kỳ gần (tỷ đồng; chỉ mã có dữ liệu khối ngoại).</p>
        </Note>
      </section>
    </>
  );
}
