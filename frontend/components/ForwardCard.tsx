"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fullDate, num, price, type Forward } from "@/lib/api";
import { Empty, Note, signTone, Stat, Stats } from "./ui";

const r = (x: number | null | undefined) => (x == null ? "–" : (x > 0 ? "+" : "") + num(x, 2) + "R");

/** Tín hiệu mua đã báo, chấm theo đúng luật backtest: khớp lệnh trong 10 phiên, bán theo luật, R sau phí + trượt giá. */
export default function ForwardCard() {
  const [all, setAll] = useState(false);                 // gồm cả tín hiệu tạo lại bằng scan --from
  const [f, setF] = useState<Forward | null>(null);
  useEffect(() => { api<Forward>("/api/forward?live=" + (all ? 0 : 1)).then(setF).catch(() => setF(null)); }, [all]);
  if (!f) return null;
  const s = f.summary;

  return (
    <section className="card stackv" style={{ gap: 16 }}>
      <div className="head">
        <h2>Tín hiệu đã báo, chấm điểm thật</h2>
        <div className="tools"><label className="field"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
          gồm tín hiệu tạo lại (scan --from)</label></div>
      </div>
      {s.n === 0 ? <Empty>
        Chưa có tín hiệu mua {all ? "" : "thật "}nào. Mỗi tín hiệu mua được báo từ các lần quét cuối ngày sẽ được chấm tự động:
        có khớp vùng vào trong 10 phiên không, rồi bán theo luật thì được bao nhiêu R. Khi đèn đỏ, app ẩn mọi tín hiệu mua nên sẽ không có gì để chấm.
      </Empty> : <>
        <Stats>
          <Stat label="Tín hiệu" sub={s.first && s.last ? `${fullDate(s.first)} → ${fullDate(s.last)}` : ""}>{s.n}</Stat>
          <Stat label="Khớp lệnh" sub={`chờ khớp ${s.pending}`}>{s.filled}{s.fill_rate != null ? ` (${s.fill_rate}%)` : ""}</Stat>
          <Stat label="Đã đóng" sub={s.win != null ? `thắng ${s.win}%` : ""}>{s.closed}</Stat>
          <Stat label="R trung bình đã đóng" tone={signTone(s.avg_r)} sub={s.backtest_avg_r != null ? `backtest ${r(s.backtest_avg_r)}` : ""}>{r(s.avg_r)}</Stat>
          <Stat label="Tổng R" tone={signTone(s.sum_r)} sub="kể cả đang giữ">{r(s.sum_r)}</Stat>
        </Stats>
        <div className="tbl pin">
          <table className="right">
            <thead><tr><th>Mã</th><th>Ngày báo</th><th>Tín hiệu</th><th className="n">Vùng vào</th><th className="n">Cắt lỗ</th>
              <th>Trạng thái</th><th>Khớp</th><th>Thoát</th><th className="n">R</th></tr></thead>
            <tbody>
              {f.items.map((x) => (
                <tr key={x.date + x.sym + x.kind}>
                  <td><Link href={`/symbol/${x.sym}?at=${x.date}`}><b className="sym">{x.sym}</b></Link></td>
                  <td className="num">{fullDate(x.date)}{x.replay ? <span className="muted" title="tạo lại bằng scan --from"> ↺</span> : ""}</td>
                  <td><span className="pill">{x.kind}</span></td>
                  <td className="n">{x.entry_lo ? `${price(x.entry_lo)}–${price(x.entry_hi)}` : "–"}</td>
                  <td className="n down">{price(x.stop)}</td>
                  <td>{x.status}</td>
                  <td className="num">{x.entry_d ? `${fullDate(x.entry_d)} · ${price(x.entry)}` : "–"}</td>
                  <td>{x.exit_d ? <><span className="num">{fullDate(x.exit_d)}</span> · {x.why}</> : "–"}</td>
                  <td className={`n ${signTone(x.R)}`} style={{ fontWeight: 600 }}>{r(x.R)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </>}
      <Note title="Cách chấm" lead="Luật giống hệt backtest, nên sau vài chục tín hiệu thật có thể so trực tiếp với R backtest.">
        <p>Chỉ tính lần báo đầu của mỗi tín hiệu mua (không tính các ngày lặp lại). So với R TB backtest để biết hệ thống còn hoạt động như kỳ vọng không. ↺ = phiên tạo lại.</p>
      </Note>
    </section>
  );
}
