"use client";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, day, fullDate, num, pct, price, type TapeSpan, type Tone, type Trades } from "@/lib/api";
import { errText, inSession } from "@/components/PreBuyCheck";
import { Empty, Icon, Note, signTone } from "./ui";

const BIG = 500;          // lệnh lớn: giá trị ≥ 500 triệu đồng (cùng ngưỡng backend)
const PANEL: Record<Tone, string> = { good: "good", warn: "mid", bad: "bad", info: "info" };
const TEXT: Record<Tone, string> = { good: "up", warn: "warn", bad: "down", info: "" };
const SHOW = 150;         // số dòng hiện trong bảng

/** Khớp lệnh hôm nay: từng lệnh mới nhất trước, mua / bán chủ động, delta, lọc lệnh lớn, và đánh giá cung cầu gộp 10 phiên
 *  + riêng phiên hôm nay. Chỉ để xem, không dùng cho luật mua. Tự tải lại mỗi phút trong giờ giao dịch khi tab đang mở. */
export default function TradesCard({ sym }: { sym: string }) {
  const [d, setD] = useState<Trades | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [big, setBig] = useState(false);
  const load = useCallback(() => {
    api<Trades>(`/api/symbols/${sym}/trades`).then((x) => { setD(x); setErr(null); }).catch((e) => setErr(errText(e)));
  }, [sym]);
  useEffect(() => {
    setD(null); load();
    const tick = () => { if (inSession() && document.visibilityState === "visible") load(); };
    const id = setInterval(tick, 60_000);
    document.addEventListener("visibilitychange", tick);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", tick); };
  }, [load]);

  const rows = (d?.items ?? []).filter((x) => !big || (x.v * x.p) / 1000 >= BIG).slice(0, SHOW);
  const some = !!d && d.n > 0;
  return (
    <section className="card stackv">
      <div className="head">
        <h2>Khớp lệnh hôm nay</h2>
        {d?.at && <span className="sub">{num(d.n)} lệnh, tới {d.at}</span>}
        <div className="tools"><button className="btn sm" onClick={load}><Icon name="refresh" size={14} />Tải lại</button></div>
      </div>
      {err && <p className="down">{err}</p>}
      {!d && !err && <p className="muted">Đang tải…</p>}
      {d && !some && <Empty>Hôm nay chưa có lệnh khớp.</Empty>}
      {d && (d.span || some) && <div className="cols tape">
        <div className="stackv">
          {d.span && <Verdict r={d.span} head={`Cung cầu ${d.span.n} phiên gần nhất (${day(d.span.start)} – ${fullDate(d.span.date)})`}
            chart={<SpanChart rows={d.span.days} />}>
            {d.span.past} Dùng để hiểu tình hình, không phải tín hiệu mua, không thay cho kế hoạch và đèn thị trường.
            <details style={{ marginTop: 4 }}><summary>Vì sao {d.span.n} phiên?</summary>{d.span.why}</details>
          </Verdict>}
        </div>
        {some && <div className="stackv">
          <div className="stackv" style={{ gap: 6 }}>
            <div className="row between"><span className="up">Mua chủ động <b className="num">{d.buy_pct ?? "–"}%</b></span>
              <span className="down"><b className="num">{d.buy_pct == null ? "–" : 100 - d.buy_pct}%</b> bán chủ động</span></div>
            <div style={{ display: "flex", gap: 2, height: 10, borderRadius: 5, overflow: "hidden", background: "var(--grid)" }}>
              <div style={{ width: `${d.buy_pct ?? 0}%`, background: "var(--up-fill)" }} />
              <div style={{ flex: 1, background: d.buy_pct == null ? "var(--grid)" : "var(--down-fill)" }} />
            </div>
            <div className="row between muted small num"><span>{num(d.buy)} cp</span><span>{num(d.sell)} cp</span></div>
          </div>
          <dl className="kv">
            <dt>Tổng khối lượng</dt><dd>{num(d.total)} cp</dd>
            <dt title="Mua chủ động trừ bán chủ động">Delta</dt><dd className={signTone(d.delta)}>{d.delta > 0 ? "+" : ""}{num(d.delta)} cp</dd>
            <dt title={`Lệnh có giá trị từ ${BIG} triệu đồng`}>Lệnh lớn</dt><dd>mua {num(d.big_buy)} · bán {num(d.big_sell)}</dd>
          </dl>
          {d.review ? <Verdict r={d.review} head={`Riêng phiên ${fullDate(d.review.date)}`}>
            Kết luận từ một phiên hay đổi ngay hôm sau: khi trái với ô {d.span?.n ?? 10} phiên thì ưu tiên ô {d.span?.n ?? 10} phiên.
          </Verdict> : <p className="muted small">Đánh giá riêng phiên hôm nay hiện sau 15h, khi phiên đã đóng cửa.</p>}
        </div>}
      </div>}
      {some && <>
        <div className="head"><h3>Từng lệnh khớp</h3>
          <button type="button" className={`chip${big ? " on" : ""}`} onClick={() => setBig(!big)} aria-pressed={big}>Chỉ lệnh lớn ≥ {BIG} triệu</button></div>
        <div className="tbl" style={{ maxHeight: 330, overflowY: "auto" }}>
          <table className="right tight" style={{ minWidth: 0 }}>
            <thead><tr><th>Giờ</th><th className="n">Giá</th><th className="n">+/−</th><th className="n">Khối lượng</th><th className="n">Giá trị (tr)</th><th>Bên chủ động</th></tr></thead>
            <tbody>
              {rows.map((x, i) => {
                const val = (x.v * x.p) / 1000;
                return (
                  <tr key={i}>
                    <td className="muted num">{x.t}</td>
                    <td className={`n ${signTone(x.chg)}`}>{price(x.p)}</td>
                    <td className={`n ${signTone(x.chg)}`}>{x.chg > 0 ? "+" : ""}{num(x.chg, 2)}</td>
                    <td className="n" style={{ fontWeight: val >= BIG ? 600 : 400 }}>{num(x.v)}</td>
                    <td className="n" style={{ fontWeight: val >= BIG ? 600 : 400 }}>{num(val, val < 10 ? 1 : 0)}</td>
                    <td className={x.side === "B" ? "up" : x.side === "S" ? "down" : "muted"}>{x.side === "B" ? "Mua" : x.side === "S" ? "Bán" : "ATO/ATC"}</td>
                  </tr>
                );
              })}
              {rows.length === 0 && <tr><td colSpan={6} className="muted">Hôm nay chưa có lệnh nào từ {BIG} triệu.</td></tr>}
            </tbody>
          </table>
        </div>
        <Note title="Cách đọc khớp lệnh" lead="Chỉ để xem, không dùng cho luật mua.">
          <p>Mua chủ động = khớp ở giá bán, bán chủ động = khớp ở giá mua. Giá giảm mà toàn lệnh nhỏ là cung yếu; lệnh bán lớn dồn dập là đang xả.
            Nguồn VPS (không chính thức) chỉ có hôm nay, nên app lưu lại tổng mua / bán chủ động sau mỗi phiên.</p>
        </Note>
      </>}
    </section>
  );
}

/** Ô kết luận cung cầu: tiêu đề, nhận xét, biểu đồ (nếu có), các số liệu, ghi chú (children). */
function Verdict({ r, head, chart, children }: { r: { tone: Tone; title: string; text: string; points: string[] }; head: string;
  chart?: ReactNode; children: ReactNode }) {
  return (
    <div className={`panel ${PANEL[r.tone]}`}>
      <div className="muted small">{head}</div>
      <div><b className={TEXT[r.tone]} style={{ fontSize: 17 }}>{r.title}.</b> {r.text}</div>
      {chart}
      <ul className="dots" style={{ fontSize: 14 }}>{r.points.map((x) => <li key={x}>{x}</li>)}</ul>
      <div className="muted small">{children}</div>
    </div>
  );
}

const BAR_H = 64;         // chiều cao cột KL lớn nhất (px)

/** Mỗi cột một phiên: cao = KL, màu = giá tăng / giảm, số dưới cột = % giá đổi. Rê chuột hoặc chạm để xem chi tiết. */
function SpanChart({ rows }: { rows: TapeSpan["days"] }) {
  const [hov, setHov] = useState<number | null>(null);
  const max = Math.max(...rows.map((r) => r.v)) || 1, n = rows.length;
  const h = hov == null ? null : rows[hov];
  return (
    <div style={{ margin: "4px 0" }}>
      <div className="row muted small" style={{ gap: "2px 12px" }}>
        <span>Cột = KL mỗi phiên</span>
        <Key color="var(--up-fill)" text="giá tăng" /><Key color="var(--down-fill)" text="giá giảm" />
        {rows.some((r) => r.chg === 0) && <Key color="var(--muted)" text="đứng giá" />}
        <span>Số dưới cột = % giá đổi</span>
      </div>
      <div style={{ position: "relative", marginTop: 8 }} role="img" aria-label={`KL và % giá đổi ${n} phiên: ${rows.map((r) => `${day(r.d)} ${pct(r.chg)}`).join(", ")}`}>
        <div style={{ display: "grid", gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }} onMouseLeave={() => setHov(null)}>
          {rows.map((r, i) => (
            <div key={r.d} onMouseEnter={() => setHov(i)} onClick={() => setHov(i)} className="num" style={{ textAlign: "center", fontSize: "clamp(10.5px, 3vw, 13px)", lineHeight: 1.35, whiteSpace: "nowrap", opacity: hov == null || hov === i ? 1 : .55 }}>
              <div style={{ height: BAR_H, display: "flex", alignItems: "flex-end", justifyContent: "center", borderBottom: "1px solid var(--border)" }}>
                <div style={{ width: "min(26px, 72%)", height: Math.max(2, (BAR_H * r.v) / max), borderRadius: "4px 4px 0 0",
                  background: r.chg > 0 ? "var(--up-fill)" : r.chg < 0 ? "var(--down-fill)" : "var(--muted)" }} />
              </div>
              <div style={{ marginTop: 4, fontWeight: 500 }}>{r.chg > 0 ? "+" : ""}{num(r.chg, 1)}</div>
              <div className="muted">{i && r.d.slice(5, 7) === rows[i - 1].d.slice(5, 7) ? r.d.slice(8, 10) : day(r.d)}</div>
            </div>
          ))}
        </div>
        {h && hov != null && <div className="mr-tip" style={{ top: "auto", bottom: "calc(100% + 2px)", width: "max-content", maxWidth: "100%", whiteSpace: "normal",
          left: `${(hov / (n - 1)) * 100}%`, transform: `translateX(-${(hov / (n - 1)) * 100}%)` }}>
          {fullDate(h.d)} · <b>{pct(h.chg)}</b> · KL {num(h.v, 2)} tr{h.vx != null && <> (x{num(h.vx, 1)} TB20)</>}
          {h.buy_pct != null && <> · mua chủ động {h.buy_pct}%</>}
        </div>}
      </div>
    </div>
  );
}

function Key({ color, text }: { color: string; text: string }) {
  return <span><span className="sq" style={{ background: color, marginRight: 5, width: 9, height: 9 }} />{text}</span>;
}
