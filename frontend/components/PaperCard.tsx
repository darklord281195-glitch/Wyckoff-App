"use client";
import Link from "next/link";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { errText } from "./PreBuyCheck";
import { api, fullDate, num, paid, price, type BtCell, type Paper, type PaperReview, type PaperStats } from "@/lib/api";
import { Empty, Icon, Lamps, signTone, Stat, Stats } from "./ui";

const r = (x: number | null | undefined) => (x == null ? "–" : (x > 0 ? "+" : "") + num(x, 2) + "R");
const p = (x: number | null) => (x == null ? "–" : num(x) + "%");
const PERIODS = ["2019–23", "2024–26"];       // hai giai đoạn kiểm chứng của backtest cùng luật

// markdown tối giản của báo cáo: **đậm**, `mã`, tiêu đề #/##, gạch đầu dòng lồng nhau
const inline = (t: string): ReactNode[] => t.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((x, i) =>
  x.startsWith("**") ? <b key={i}>{x.slice(2, -2)}</b> : x.startsWith("`") ? <code key={i}>{x.slice(1, -1)}</code> : x);

function Md({ text }: { text: string }) {
  return <div style={{ display: "grid", gap: 4 }}>{text.split("\n").map((l, i) => {
    const h = /^(#+)\s+(.*)/.exec(l), li = /^(\s*)[-*]\s+(.*)/.exec(l), ol = /^(\s*)\d+\.\s+(.*)/.exec(l);
    if (h) return <div key={i} style={{ fontWeight: 600, marginTop: h[1].length > 1 ? 8 : 0 }}>{inline(h[2])}</div>;
    const m = li || ol;
    if (m) return <div key={i} style={{ paddingLeft: 12 + m[1].length * 8 }}>{li ? "• " : ""}{inline(ol ? l.trim() : m[2])}</div>;
    return l.trim() ? <div key={i}>{inline(l)}</div> : <Fragment key={i} />;
  })}</div>;
}

/** R TB cùng nhóm trong backtest cùng luật, hai giai đoạn; rê chuột xem số lệnh và % thắng. */
function Bt({ c }: { c?: BtCell }) {
  return <td className="n">{PERIODS.map((k, i) => {
    const x = c?.[k];
    return <Fragment key={k}>{i > 0 && " · "}<span className={x ? signTone(x.avg_r) : "muted"}
      title={x ? `${k}: ${x.n} lệnh, thắng ${num(x.win)}%` : undefined}>{x ? r(x.avg_r) : "–"}</span></Fragment>;
  })}</td>;
}

function Cells({ s }: { s: PaperStats }) {
  return <><td className="n">{s.n}</td><td className="n">{s.closed}</td><td className="n">{p(s.win)}</td>
    <td className="n">{p(s.stop)}</td><td className={`n ${signTone(s.avg_r)}`} style={{ fontWeight: 600 }}>{r(s.avg_r)}</td><Bt c={s.bt} /></>;
}

/** Backtest cùng luật mua đẹp: bỏ / thêm từng điều kiện rồi so với Đủ luật ở cả hai giai đoạn. */
function Variants({ d }: { d: Paper }) {
  return (
    <div className="stackv" style={{ gap: 8 }}>
      <div className="head"><h3>Điều kiện nào giúp thắng?</h3><span className="sub">backtest 2019–2026 cùng luật{d.bt_updated ? `, chạy ${fullDate(d.bt_updated)}` : ""}</span></div>
      <p className="muted small" style={{ maxWidth: "110ch" }}>
        App chạy lại đúng luật mua đẹp trên dữ liệu cũ: mua giá đóng cửa phiên đạt đủ điều kiện (KL cả ngày dưới TB20), bán
        theo luật, mọi màu đèn. Bỏ một điều kiện mà kết quả <b>kém hơn ở cả hai giai đoạn</b> thì điều kiện đó có ích. Chỉ để
        đề xuất, luật chưa đổi.
      </p>
      <div className="tbl">
        <table className="right tight">
          <thead><tr><th>Luật</th>{PERIODS.map((k) => <th key={k} className="n">{k}: lệnh · thắng · R TB</th>)}<th>So với Đủ luật</th></tr></thead>
          <tbody>
            {d.variants.map((v, i) => (
              <tr key={v.variant}>
                <td>{i === 0 ? <b>{v.variant}</b> : v.variant}</td>
                {PERIODS.map((k) => {
                  const x = v.periods[k];
                  return <td key={k} className="n" title={x ? `KTC95% ${num(x.ci_lo, 2)}…${num(x.ci_hi, 2)}` : undefined}>
                    {x ? <><span className="muted">{x.n} · {num(x.win)}% ·</span> <span className={signTone(x.avg_r)} style={{ fontWeight: 600 }}>{r(x.avg_r)}</span></> : "–"}</td>;
                })}
                <td style={{ whiteSpace: "normal" }} className="muted">{v.verdict ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Sổ lệnh thử nghiệm: app tự mua lúc 14h10–14h29 khi đạt kịch bản mua đẹp, tự bán theo luật; so theo từng điều kiện. */
export default function PaperCard() {
  const [d, setD] = useState<Paper | null>(null);
  const [rv, setRv] = useState<PaperReview>(null);
  const [busy, setBusy] = useState(false);
  const [upd, setUpd] = useState("");
  const refresh = () => {   // giá phiên đang chạy cho lệnh đang giữ (lãi/lỗ tạm tính)
    setBusy(true); setUpd("");
    api<Paper>("/api/paper?live=1").then((x) => { setD(x); setUpd(`cập nhật ${new Date().toTimeString().slice(0, 5)}`); })
      .catch((e) => setUpd(errText(e))).finally(() => setBusy(false));
  };
  useEffect(() => {
    api<Paper>("/api/paper").then(setD).catch(() => setD(null));
    api<PaperReview>("/api/paper/review").then(setRv).catch(() => setRv(null));
  }, []);
  if (!d) return null;
  const hasBt = d.variants.length > 0;

  return (
    <section className="card stackv" style={{ gap: 18 }}>
      <div className="head"><h2>Sổ lệnh thử nghiệm</h2><span className="sub">app tự mua lúc 14h10, không phải lệnh thật</span></div>
      <p className="lead">
        Mã đạt đủ điều kiện kịch bản mua đẹp lúc 14h10–14h29 được ghi “mua” ở giá lúc đó, rồi tự bán đúng luật (cắt lỗ, chốt T1/T2,
        dời cắt lỗ, hết 20 phiên, có T+2). Không tính vào Danh mục. R đã trừ phí, thuế và trượt giá.
      </p>
      {d.summary.n > 0 && <Stats>
        <Stat label="Lệnh thử" sub={`đang giữ ${d.summary.open}`}>{d.summary.n}</Stat>
        <Stat label="Đã đóng">{d.summary.closed}</Stat>
        <Stat label="Thắng">{p(d.summary.win)}</Stat>
        <Stat label="Bị cắt lỗ">{p(d.summary.stop)}</Stat>
        <Stat label="R trung bình" tone={signTone(d.summary.avg_r)}>{r(d.summary.avg_r)}</Stat>
      </Stats>}
      {rv && <div className="panel info">
        <h3><Icon name="book" />Xem lại gần nhất, {fullDate(`${rv.date.slice(0, 4)}-${rv.date.slice(4, 6)}-${rv.date.slice(6)}`)}</h3>
        {rv.summary && <ul className="dots">
          {rv.summary.split("\n").slice(1).filter((l) => l.trim() && !l.startsWith("Báo cáo đầy đủ")).map((l, i) => <li key={i}>{l}</li>)}
        </ul>}
        <details>
          <summary style={{ color: "var(--accent)", fontWeight: 600 }}>Báo cáo đầy đủ</summary>
          <div style={{ marginTop: 8 }}><Md text={rv.report} /></div>
        </details>
      </div>}
      {d.summary.n === 0 && <Empty>Chưa có lệnh thử nghiệm nào. Cần task “Wyckoff Intraday” chạy trong giờ giao dịch.</Empty>}
      {(d.summary.n > 0 || hasBt) && <div className="tbl">
        <table className="right tight">
          <thead><tr><th>Nhóm</th><th className="n">Lệnh</th><th className="n">Đã đóng</th><th className="n">Thắng</th><th className="n">Cắt lỗ</th><th className="n">R TB</th>
            <th className="n" title="Backtest 2019–2026 cùng luật mua đẹp: R TB của giai đoạn 2019–23 · 2024–26 (rê chuột xem số lệnh, % thắng)">
              <span className="tip">Lịch sử 19–23 · 24–26</span></th></tr></thead>
          <tbody>
            <tr><td><b>Tất cả</b></td><Cells s={d.summary} /></tr>
            {d.groups.map((g) => g.rows.map((x, i) => (
              <tr key={g.name + x.label}>
                <td>{i === 0 ? <b style={{ fontWeight: 600 }}>{g.name}: </b> : <span style={{ paddingLeft: 14 }} />}{x.label}</td><Cells s={x} />
              </tr>
            )))}
          </tbody>
        </table>
      </div>}
      {hasBt ? <Variants d={d} /> : <p className="muted small">
        Chưa có backtest cùng luật để so: chạy <code>python -m app.setup_bt</code> trong thư mục backend (khoảng 5 phút), hoặc
        chờ buổi xem lại thứ 6.</p>}
      {d.summary.n > 0 && <>
        <div className="head"><h3>Từng lệnh</h3>
          <button className="btn sm" onClick={refresh} disabled={busy}><Icon name="refresh" size={14} />{busy ? "Đang cập nhật…" : "Cập nhật giá trong phiên"}</button>
          <span className="muted small">{upd || "Lãi/lỗ tạm tính theo giá lúc bấm; luật bán vẫn chạy theo giá đóng cửa."}</span>
        </div>
        <div className="tbl pin">
          <table className="right">
            <thead><tr><th>Mã</th><th>Mua</th><th className="n">Giá</th>
              <th className="n" title="Giá đóng cửa (sau ATC) phiên mua, lệch % so với giá mua lúc 14h10. Rê chuột: R nếu mua ở giá đóng cửa"><span className="tip">Đóng cửa</span></th><th className="n">Cắt lỗ</th><th>Đèn</th><th className="n">KL</th><th className="n">Lời/lỗ</th>
              <th>Trạng thái</th><th className="n" title="Giá đóng cửa phiên mới nhất"><span className="tip">Giá mới nhất</span></th>
              <th className="n" title="Lãi/lỗ sau phí, thuế, trượt giá; lệnh đang giữ tính theo giá mới nhất"><span className="tip">Lãi/lỗ %</span></th><th className="n">R</th>
              <th>Việc gần nhất</th></tr></thead>
            <tbody>
              {d.items.map((x) => {
                const e = x.events[x.events.length - 1];
                return (
                  <tr key={x.id}>
                    <td><Link href={`/symbol/${x.sym}`}><b className="sym">{x.sym}</b></Link><span className="sub2">{x.kind ?? ""}</span></td>
                    <td className="num">{fullDate(x.d)} <span className="muted">{x.at}</span></td>
                    <td className="n">{price(x.entry_px)}<span className="muted small">{paid(x.entry_px, x.adj)}</span></td>
                    <td className="n" title={x.R_close != null ? `Nếu mua ở giá đóng cửa: ${r(x.R_close)}` : undefined}>
                      {x.atc == null ? "–" : price(x.atc)}{x.atc_gap != null && x.atc_gap !== 0 &&
                        <span className={`small ${signTone(x.atc_gap)}`}> {x.atc_gap > 0 ? "+" : ""}{num(x.atc_gap, 1)}%</span>}</td>
                    <td className="n down">{price(x.stop)}</td>
                    <td><Lamps light={x.light} /></td>
                    <td className="n">{x.vx == null ? "–" : "x" + num(x.vx, 1)}</td>
                    <td className="n">{x.rr == null ? "–" : num(x.rr, 1)}</td>
                    <td>{x.status}{x.exit_why ? ` · ${x.exit_why}` : ""}{x.exit_d ? ` ${fullDate(x.exit_d)}` : ""}</td>
                    <td className="n">{x.last == null ? "–" : price(x.last)}
                      {x.last_d && <span className="muted small"> {x.live ? "trong phiên" : fullDate(x.last_d).slice(0, 5)}</span>}</td>
                    <td className={`n ${signTone(x.ret)}`}>{x.ret == null ? "–" : (x.ret > 0 ? "+" : "") + num(x.ret, 2) + "%"}</td>
                    <td className={`n ${signTone(x.R)}`} style={{ fontWeight: 600 }}>{r(x.R)}</td>
                    <td style={{ whiteSpace: "normal", minWidth: 220, lineHeight: 1.4 }} className="muted">{e ? `${fullDate(e.d)}: ${e.text}` : ""}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </>}
    </section>
  );
}
