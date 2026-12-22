"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, day, fullDate, num, pct, price, type Market, type Ohlcv, type SymbolData } from "@/lib/api";
import { chgTone, Icon, Lamps, LIGHT_NAME } from "./ui";

const SPAN = 130;                                     // số phiên vẽ trên đường VNINDEX (khoảng 6 tháng)
/** "Không mua mới, siết cắt lỗ (lý do 1 · lý do 2)" -> câu lệnh + các lý do */
const split = (t = "") => {
  const i = t.indexOf(" (");
  return i > 0 && t.endsWith(")") ? { act: t.slice(0, i), why: t.slice(i + 2, -1).split(" · ") } : { act: t, why: [] };
};

/** Bảng điện đầu trang: đèn + việc được làm hôm nay, VNINDEX trong vùng SC–AR, và các số bấm được để lọc bảng mã. */
export default function MarketBoard({ market, date, dates, old, scanning, onPick, onRescan, stats }: {
  market: Market | null; date: string | null; dates: string[]; old: boolean; scanning: boolean;
  onPick: (d: string) => void; onRescan: () => void;
  stats: { v: number; l: string; on?: boolean; hint: string; go: () => void }[];
}) {
  const [idx, setIdx] = useState<SymbolData | null>(null);
  useEffect(() => {                                   // nến VNINDEX tới đúng phiên đang xem; lỗi thì chỉ ẩn đường giá
    if (!date) return;
    api<SymbolData>("/api/symbols/VNINDEX" + (old ? "?at=" + date : "")).then(setIdx).catch(() => setIdx(null));
  }, [date, old]);
  const { act, why } = split(market?.text);
  const b = market?.breadth;

  return (
    <section className="board">
      <div className="board-main">
        <div className="rule">
          <Lamps light={market?.light} tall />
          <div>
            <h1>{LIGHT_NAME[market?.light ?? ""] ?? "Thị trường"}</h1>
            <p className="act">{act}</p>
            {why.length > 0 && <ul>{why.map((w) => <li key={w}>{w.replace(/^(trên|dưới|giữa)/, "VNINDEX $1")}</li>)}</ul>}
            <Link href={`/symbol/VNINDEX${old ? "?at=" + date : ""}`} className="text">Cần gì để đổi màu đèn <Icon name="right" size={15} /></Link>
          </div>
        </div>
        <div>
          <div className="idx-head">
            <div>
              <div className="muted">VNINDEX</div>
              <span className="idx">{price(market?.c, "pt")}</span>
              <span className={`chg ${chgTone(market?.chg)}`}>{pct(market?.chg, 2)}</span>
            </div>
            <div className="row">
              <select id="session" className="btn" aria-label="Phiên đang xem" value={date ?? ""} onChange={(e) => onPick(e.target.value)}
                disabled={dates.length < 2} title={dates.length < 2 ? "Mới có 1 phiên đã quét" : "Xem lại phiên đã quét"}>
                {!date && <option value="">–</option>}
                {dates.map((x, i) => <option key={x} value={x}>{fullDate(x)}{i === 0 ? " (mới nhất)" : ""}</option>)}
              </select>
              {!old && <button className="btn" onClick={onRescan} disabled={scanning}
                title="Tải giá mới và quét lại (không gửi Telegram). Quét trong phiên thì nến hôm nay chưa chốt.">
                <Icon name="refresh" />{scanning ? "Đang quét…" : "Quét lại"}</button>}
            </div>
          </div>
          <IndexLine d={idx} end={date} />
        </div>
      </div>
      <div className="board-stats">
        {stats.map((s) => (
          <button key={s.l} type="button" onClick={s.go} aria-pressed={!!s.on} title={s.hint}>
            <span className="v">{num(s.v)}</span><span className="l">{s.l}</span></button>
        ))}
        <div title="Phần trăm mã đủ thanh khoản đang nằm trên đường trung bình 50 phiên. Dưới 30% là đỏ, từ 50% là xanh.">
          <span className="v">{b == null ? "–" : num(b) + "%"}</span>
          <span className="l">mã nằm trên MA50</span>
          {b != null && <span className="b">
            <span style={{ position: "absolute", inset: 0, right: `${100 - b}%`, borderRadius: 3, background: b < 30 ? "var(--down)" : b < 50 ? "var(--warn)" : "var(--up)" }} />
            {[30, 50].map((x) => <span key={x} style={{ position: "absolute", left: `${x}%`, top: -3, bottom: -3, width: 1.5, background: "var(--muted)" }} />)}
          </span>}
        </div>
      </div>
    </section>
  );
}

/** Đường VNINDEX ~6 tháng và vùng SC–AR (khung đứt nét). Rê chuột hoặc chạm để xem từng phiên. */
function IndexLine({ d, end }: { d: SymbolData | null; end: string | null }) {
  const [hov, setHov] = useState<number | null>(null);
  const H = 150;
  const rows: Ohlcv[] = (d?.ohlcv ?? []).filter((r) => !end || r.d <= end).slice(-SPAN);
  if (rows.length < 20) return <div style={{ height: H + 22 }} />;
  const n = rows.length, rg = d?.analysis?.range;
  const vals = [...rows.map((r) => r.c), ...(rg ? [rg.sup, rg.res] : [])];
  const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * 0.07;
  const X = (i: number) => (i / (n - 1)) * 100, Y = (v: number) => (1 - (v - lo + pad) / (hi - lo + 2 * pad)) * 100;
  const path = rows.map((r, i) => `${i ? "L" : "M"}${X(i).toFixed(2)},${Y(r.c).toFixed(2)}`).join("");
  const i0 = rg ? Math.max(0, rows.findIndex((r) => r.d >= rg.start)) : -1;
  const last = rows[n - 1], tone = last.c >= rows[n - 2].c ? "var(--up)" : "var(--down)";
  const h = hov == null ? null : rows[hov];
  const move = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setHov(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width) * (n - 1)))));
  };
  const lvl = (v: number, t: string, below: boolean) => (
    <span className="mr-tick" style={{ left: `${X(i0)}%`, top: `calc(${Y(v)}% ${below ? "+ 4px" : "- 19px"})`, transform: X(i0) > 70 ? "translateX(-100%)" : "none", color: "var(--accent)" }}>{t} {num(v)}</span>
  );
  return (
    <div style={{ marginTop: 14 }}>
      <div style={{ position: "relative", height: H, touchAction: "pan-y" }} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setHov(null)}
        role="img" aria-label={`VNINDEX ${n} phiên tới ${fullDate(last.d)}: ${num(last.c, 2)}${rg ? `, vùng ${num(rg.sup)}–${num(rg.res)}` : ""}`}>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" width="100%" height="100%" style={{ display: "block", overflow: "visible" }}>
          {rg && <>
            <rect x={X(i0)} width={100 - X(i0)} y={Y(rg.res)} height={Y(rg.sup) - Y(rg.res)} fill="var(--accent)" opacity=".1" />
            {[rg.res, rg.sup].map((v) => <line key={v} x1={X(i0)} x2={100} y1={Y(v)} y2={Y(v)} stroke="var(--accent)" strokeWidth="1.3" strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />)}
          </>}
          <path d={path} fill="none" stroke="#fff" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          {h && hov != null && <line x1={X(hov)} x2={X(hov)} y1="0" y2="100" stroke="var(--muted)" strokeWidth="1" vectorEffect="non-scaling-stroke" />}
        </svg>
        {rg && <>{lvl(rg.res, "Trần vùng", false)}{lvl(rg.sup, "Đáy vùng", true)}</>}
        <span style={{ position: "absolute", left: `${X(hov ?? n - 1)}%`, top: `${Y((h ?? last).c)}%`, width: 11, height: 11, margin: "-5.5px 0 0 -5.5px", borderRadius: "50%",
          background: h ? "#fff" : tone, boxShadow: h ? "0 0 0 3px rgba(255,255,255,.25)" : `0 0 0 4px color-mix(in srgb, ${tone} 28%, transparent)` }} />
        {h && hov != null && <div className="mr-tip" style={{ top: -8, left: `${X(hov)}%`, transform: `translateX(-${X(hov)}%)`, background: "#0a1322" }}>
          {fullDate(h.d)} · <b className="num">{num(h.c, 2)}</b>{hov > 0 && <> · <span className={`num ${chgTone(h.c - rows[hov - 1].c)}`}>{pct((h.c / rows[hov - 1].c - 1) * 100, 2)}</span></>}
        </div>}
      </div>
      <div className="row between muted small" style={{ marginTop: 5 }}>
        <span className="num">{day(rows[0].d)}</span><span className="num">{day(rows[Math.floor(n / 2)].d)}</span><span className="num">{day(last.d)}</span></div>
    </div>
  );
}
