"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fullDate, num, paid, price, type Journal } from "@/lib/api";
import { Empty, Icon, Note, signTone, Stat, Stats } from "./ui";

const r = (x: number | null | undefined) => (x == null ? "–" : (x > 0 ? "+" : "") + num(x, 2) + "R");

/** Nhật ký: R thật của bạn so với R nếu làm đúng luật, cờ vi phạm kỷ luật lúc mua và lúc bán. */
export default function JournalCard({ reload }: { reload: number }) {
  const [j, setJ] = useState<Journal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<Journal>("/api/journal").then((x) => { setJ(x); setErr(null); }).catch((e) => setErr(String(e))); }, [reload]);

  if (err) return <section className="card stackv"><h2>Nhật ký và kỷ luật</h2><p className="muted">Lỗi: {err}</p></section>;
  if (!j) return null;
  const s = j.summary;

  return (
    <section className="card stackv" style={{ gap: 16 }}>
      <div className="head"><h2>Nhật ký và kỷ luật</h2><span className="sub">kết quả của bạn so với làm đúng luật</span></div>
      {j.items.length === 0 ? <Empty icon="book">Chưa có lệnh. Ghi nhận lệnh mua ở trang mã và các lần bán ở bảng trên, nhật ký sẽ so kết quả của bạn với luật.</Empty> : <>
        <Stats>
          <Stat label="Lệnh đã đóng" sub={`đang mở ${s.open}`}>{s.n}</Stat>
          <Stat label="Thắng">{s.win == null ? "–" : num(s.win) + "%"}</Stat>
          <Stat label="R trung bình của bạn" tone={signTone(s.avg_real)}>{r(s.avg_real)}</Stat>
          <Stat label="Nếu làm đúng luật" tone={signTone(s.avg_rule)} sub={s.backtest_avg_r != null ? `backtest ${r(s.backtest_avg_r)}` : ""}>{r(s.avg_rule)}</Stat>
          <Stat label="R mất do vi phạm" tone={signTone(s.r_lost)} sub={`${s.n_flagged} lệnh có vi phạm`}>{r(s.r_lost)}</Stat>
        </Stats>
        {Object.keys(s.flag_counts).length > 0 && <div className="row" style={{ gap: 8 }}><span className="muted">Hay mắc:</span>
          {Object.entries(s.flag_counts).map(([k, v]) => <span key={k} className="pill mid">{k} ×{v}</span>)}
        </div>}
        <div className="tbl pin">
          <table className="right">
            <thead><tr><th>Mã</th><th>Mua</th><th className="n">Giá</th><th className="n">Cắt lỗ đầu</th><th>Trạng thái</th>
              <th className="n">R thật</th><th className="n">R theo luật</th><th className="n">Chênh</th><th>Vi phạm</th></tr></thead>
            <tbody>
              {j.items.map((x) => (
                <tr key={x.id}>
                  <td><Link href={`/symbol/${x.sym}`}><b className="sym">{x.sym}</b></Link>{x.kind && <span className="sub2">{x.kind}</span>}</td>
                  <td className="num">{fullDate(x.entry_d)}</td>
                  <td className="n">{price(x.entry_px)}<span className="muted small">{paid(x.entry_px, x.adj)}</span></td>
                  <td className="n down">{price(x.stop0)}</td>
                  <td>{x.status === "open" ? <span className="pill">đang mở</span> : <span className="muted">đã bán {x.last_sale ? fullDate(x.last_sale) : ""}</span>}</td>
                  <td className={`n ${signTone(x.r_real)}`} style={{ fontWeight: 600 }}>{r(x.r_real)}</td>
                  <td className={`n ${signTone(x.r_rule)}`}>{r(x.r_rule)}{x.rule_done ? "" : "*"}</td>
                  <td className={`n ${signTone(x.diff)}`}>{r(x.diff)}</td>
                  <td style={{ whiteSpace: "normal" }}>{x.flags.length ? <span className="row" style={{ gap: 5 }}>{x.flags.map((f) => <span key={f} className="pill bad">{f}</span>)}</span> : <span className="up"><Icon name="check" size={15} /> không</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {j.items.some((x) => x.lessons?.length) && <h3>Điểm sai và cách khắc phục</h3>}
        <div className="cols">
          {j.items.filter((x) => x.lessons?.length).map((x) => {
            const bad = x.lessons!.filter((l) => !l.ok), good = x.lessons!.filter((l) => l.ok);
            return (
              <div key={x.id} className="tile" style={{ gap: 10 }}>
                <div className="row between">
                  <span><Link href={`/symbol/${x.sym}`}><b className="sym">{x.sym}</b></Link> <span className="muted small">mua {fullDate(x.entry_d)} giá {price(x.entry_px)}{paid(x.entry_px, x.adj)}
                    {x.status === "open" ? " · đang mở" : x.last_sale ? ` · bán ${fullDate(x.last_sale)}` : ""}</span></span>
                  <span className="num"><b className={signTone(x.r_real)}>{r(x.r_real)}</b>
                    <span className="muted"> · luật {r(x.r_rule)}{x.rule_done ? "" : "*"}</span></span>
                </div>
                {bad.length === 0 && <p className="up"><Icon name="check" size={15} /> Không có điểm sai: lệnh làm đúng kỷ luật.</p>}
                {bad.map((l, i) => (
                  <div key={"b" + i} style={{ display: "grid", gridTemplateColumns: "22px minmax(0, 1fr)", gap: 9 }}>
                    <span className="mark bad"><Icon name="x" size={14} /></span>
                    <div><b>{l.title}</b><span className="sub2">{l.detail}</span>
                      <div style={{ marginTop: 3, fontSize: 14 }}><span style={{ fontWeight: 600 }}>Lần sau:</span> {l.fix}</div></div>
                  </div>
                ))}
                {good.length > 0 && <div className="muted small"><span className="up"><Icon name="check" size={13} /></span> Làm tốt: {good.map((l) => l.title.toLowerCase()).join(" · ")}</div>}
              </div>
            );
          })}
        </div>
      </>}
      <Note title="Cách tính R" lead="R = lãi/lỗ sau phí chia rủi ro lúc mua (giá mua − cắt lỗ đầu).">
        <p>Lệnh đang mở tính phần chưa bán theo giá hiện tại. R theo luật = cùng điểm mua, bán đúng luật (cắt lỗ, chốt T1/T2, dời cắt lỗ, hết 20 phiên);
          * = luật chưa bán hết.</p>
        <p>Vi phạm lúc mua: ngoài vùng vào, đèn đỏ, lời/lỗ &lt; 2. Vi phạm lúc bán: cắt lỗ trễ (quá 2 phiên sau tín hiệu), giữ quá hạn, bán sớm.
          Điểm sai tính lại kế hoạch tại ngày mua theo luật hiện tại; “phiên mua chưa đạt kịch bản mua đẹp” xét theo nến cả ngày
          (cùng luật với bảng Kiểm tra trước khi mua), khối lượng so với vốn và % rủi ro ở thẻ Rủi ro danh mục.</p>
      </Note>
    </section>
  );
}
