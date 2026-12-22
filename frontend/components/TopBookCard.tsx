"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fullDate, num, pct, price, type TopBook } from "@/lib/api";
import { Empty, Icon, Note, signTone, Stat, Stats } from "./ui";

const NAME = { book: "Sổ Top 10", random: "Chọn mã bừa, cùng luật", vni: "Mua-giữ VNINDEX" };

/** Việc của phiên tới, một câu. */
function todoText(d: TopBook): string {
  const sell = Object.entries(d.todo.sell).map(([s, why]) => `${s} (${why})`), { buy } = d.todo;
  const all = [sell.length && `bán ${sell.join(", ")}`, buy.length && `mua ${buy.join(", ")} (mỗi mã 1/${d.rule.slots} vốn)`].filter(Boolean);
  if (all.length) return `Việc phiên tới, ở giá mở cửa: ${all.join(" · ")}.`;
  return d.light === "red" ? "Đèn đỏ: chưa mua mới. Sổ chờ thứ 6 đầu tiên đèn vàng hoặc xanh."
    : "Phiên tới không có việc. Sổ xét mua, bán vào thứ 6; riêng cắt lỗ xét mỗi phiên.";
}

/** Sổ giấy mua theo bảng xếp hạng Top 10 rồi giữ khoảng 3 tháng (backend core/topbook.py). */
export default function TopBookCard() {
  const [d, setD] = useState<TopBook | null>(null);
  useEffect(() => { api<TopBook>("/api/topbook").then(setD).catch(() => setD(null)); }, []);
  if (!d) return null;
  const { rule, stats: s } = d;

  return (
    <section className="card stackv">
      <div className="head"><h2>Sổ Top 10</h2><span className="sub">sổ giấy mua theo bảng này, không phải lệnh thật</span></div>
      {!d.date ? <Empty>Bắt đầu tính từ thứ 6 {fullDate(d.start)}. Trước ngày đó sổ chưa mua gì.</Empty> : <>
        <Stats>
          <Stat label={`Vốn tới ${fullDate(d.date)}`} tone={signTone(d.ret)} sub={<>VNINDEX <span className={signTone(d.vni)}>{pct(d.vni, 2)}</span></>}>{pct(d.ret, 2)}</Stat>
          <Stat label="Đang giữ">{d.held.length}/{rule.slots} mã</Stat>
          <Stat label="Đã bán" sub={s.n > 0 ? `thắng ${num(s.win)}% · TB ${pct(s.avg)}/lệnh` : ""}>{s.n} lệnh</Stat>
          {s.n < rule.min_closed && <Stat label="Kết luận" sub={`cần ít nhất ${rule.min_closed} lệnh đã bán`}>chưa đủ mẫu</Stat>}
        </Stats>
        <div className="notice"><Icon name={d.light === "red" ? "clock" : "right"} size={18} /><span style={{ flex: 1 }}>{todoText(d)}</span></div>
      </>}
      {d.held.length > 0 && <div className="tbl pin">
        <table className="right">
          <thead><tr><th>Đang giữ</th><th>Ngày mua</th><th className="n">Giá mua</th><th className="n">Giá mới nhất</th>
            <th className="n" title="Nếu bán ở giá mới nhất, đã trừ phí, thuế và trượt giá"><span className="tip">Lãi/lỗ</span></th>
            <th className="n">Cắt lỗ</th><th className="n">Đã giữ</th>
            <th className="n" title={`Số phiên tới lần xét giữ tiếp hay bán`}><span className="tip">Còn lại</span></th></tr></thead>
          <tbody>{d.held.map((x) => (
            <tr key={x.sym}><td><Link href={`/symbol/${x.sym}`}><b className="sym">{x.sym}</b></Link></td><td className="num">{fullDate(x.buy_d)}</td>
              <td className="n">{price(x.buy_px)}</td><td className="n">{price(x.last)}</td><td className={`n ${signTone(x.ret)}`} style={{ fontWeight: 600 }}>{pct(x.ret)}</td>
              <td className="n down">{price(x.stop)}</td><td className="n">{x.days} phiên</td><td className="n">{x.left} phiên</td></tr>
          ))}</tbody>
        </table>
      </div>}
      {d.trades.length > 0 && <details>
        <summary style={{ fontWeight: 600 }}>Lệnh đã bán ({d.trades.length})</summary>
        <div className="tbl pin" style={{ marginTop: 8 }}>
          <table className="right">
            <thead><tr><th>Mã</th><th>Mua</th><th>Bán</th><th className="n">Giá mua</th><th className="n">Giá bán</th><th className="n">Lãi/lỗ</th>
              <th className="n">Giữ</th><th>Lý do bán</th></tr></thead>
            <tbody>{d.trades.map((x) => (
              <tr key={x.sym + x.buy_d}><td><Link href={`/symbol/${x.sym}`}><b className="sym">{x.sym}</b></Link></td><td className="num">{fullDate(x.buy_d)}</td><td className="num">{fullDate(x.sell_d)}</td>
                <td className="n">{price(x.buy_px)}</td><td className="n">{price(x.sell_px)}</td><td className={`n ${signTone(x.ret)}`}>{pct(x.ret)}</td>
                <td className="n">{x.days} phiên</td><td>{x.why}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>}
      {d.history.length > 0 && <>
        <h3>Cùng luật này trên lịch sử</h3>
        <div className="tbl">
          <table className="right">
            <thead><tr><th>Giai đoạn</th><th>Cách chọn</th>
              <th className="n" title="Trung bình nhiều lần chạy; trong ngoặc là lần thấp nhất và cao nhất"><span className="tip">Lợi nhuận mỗi năm</span></th>
              <th className="n" title="Mức giảm lớn nhất của vốn từ đỉnh xuống đáy"><span className="tip">Sụt sâu nhất</span></th>
              <th className="n">Thắng</th><th className="n">Lãi TB mỗi lệnh</th>
              <th className="n" title="Lãi TB của lệnh thắng / lỗ TB của lệnh thua"><span className="tip">Lệnh thắng / thua</span></th><th className="n">Giữ TB</th></tr></thead>
            <tbody>{[...d.history].sort((a, b) => a.period.localeCompare(b.period)).map((x, i, xs) => (
              <tr key={x.name + x.period}><td>{i === 0 || xs[i - 1].period !== x.period ? <b>{x.period}</b> : ""}</td><td>{x.name === "book" ? <b>{NAME.book}</b> : <span className="muted">{NAME[x.name]}</span>}</td>
                <td className={`n ${signTone(x.cagr)}`} style={{ fontWeight: x.name === "book" ? 600 : 400 }}>{pct(x.cagr)}{x.name !== "vni" && <span className="muted" style={{ fontWeight: 400 }}> ({pct(x.lo)} … {pct(x.hi)})</span>}</td>
                <td className="n">{pct(x.mdd)}</td><td className="n">{x.win == null ? "–" : `${num(x.win)}%`}</td><td className={`n ${signTone(x.avg)}`}>{pct(x.avg)}</td>
                <td className="n">{x.avg_win == null ? "–" : `${pct(x.avg_win)} / ${pct(x.avg_loss)}`}</td><td className="n">{x.days == null ? "–" : `${x.days} phiên`}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </>}
      <Note title="Luật của sổ" lead={d.history.length > 0 ? `Lịch sử cập nhật ${fullDate(d.history[0].updated)}, chạy lại ngày 1 hằng tháng.` : <>Chưa chạy lại luật này trên lịch sử: <code>python -m app.rank_bt --book</code> (trong thư mục backend, khoảng 2 phút).</>}>
        <p>Mỗi thứ 6 sau lần quét 15:30, còn chỗ và đèn không đỏ thì mua mã hạng cao nhất chưa có (trong top {rule.keep}, xếp mọi mã), tối đa {rule.slots} mã,
          mỗi mã 1/{rule.slots} vốn. Giữ {rule.hold} phiên (khoảng 3 tháng); lúc đó còn trong top {rule.keep} thì giữ thêm {rule.hold} phiên, không thì bán.
          Đóng cửa thấp hơn giá mua {rule.stop}% thì bán. Mọi lệnh tính ở giá mở cửa phiên sau. Không tính vào Danh mục.</p>
        {d.history.length > 0 && <p>Đã trừ phí, thuế và trượt giá. Luật được chọn trên chính dữ liệu này và chỉ có mã đang niêm yết, nên thực tế có thể kém hơn:
          nhìn khoảng cách với dòng chọn mã bừa đáng tin hơn con số tuyệt đối.</p>}
      </Note>
    </section>
  );
}
