"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fullDate, num, pct, price, type TopBook } from "@/lib/api";

const cls = (x: number | null | undefined) => (x == null ? "muted" : x >= 0 ? "up" : "down");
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
    <section className="card" style={{ display: "grid", gap: 12 }}>
      <h2 style={{ margin: 0 }}>Sổ Top 10 · sổ giấy mua theo bảng này</h2>
      <p className="muted" style={{ margin: 0 }}>
        Mỗi thứ 6 sau lần quét 15:30, còn chỗ và đèn không đỏ thì mua mã hạng cao nhất chưa có (trong top {rule.keep}, xếp mọi mã), tối đa {rule.slots} mã,
        mỗi mã 1/{rule.slots} vốn. Giữ {rule.hold} phiên (khoảng 3 tháng); lúc đó còn trong top {rule.keep} thì giữ thêm {rule.hold} phiên, không thì bán.
        Đóng cửa thấp hơn giá mua {rule.stop}% thì bán. Mọi lệnh tính ở giá mở cửa phiên sau. Không phải lệnh thật, không tính vào Danh mục.
      </p>
      <div className="notice">
        {!d.date ? <span>Bắt đầu tính từ thứ 6 {fullDate(d.start)}. Trước ngày đó sổ chưa mua gì.</span> : <span>
          Tới phiên {fullDate(d.date)}: vốn <b className={cls(d.ret)}>{pct(d.ret, 2)}</b>, VNINDEX <b className={cls(d.vni)}>{pct(d.vni, 2)}</b>
          {" "}· đang giữ {d.held.length}/{rule.slots} mã · đã bán {s.n} lệnh{s.n > 0 && `, thắng ${num(s.win)}%, TB ${pct(s.avg)}/lệnh`}
          {s.n < rule.min_closed && ` (dưới ${rule.min_closed} lệnh đã bán: chưa kết luận)`}.
          <br /><b>{todoText(d)}</b></span>}
      </div>
      {d.held.length > 0 && <div className="tbl">
        <table className="right">
          <thead><tr><th>Đang giữ</th><th>Ngày mua</th><th className="n">Giá mua</th><th className="n">Giá mới nhất</th>
            <th className="n" title="Nếu bán ở giá mới nhất, đã trừ phí, thuế và trượt giá"><span className="tip">Lãi/lỗ</span></th>
            <th className="n">Cắt lỗ</th><th className="n">Đã giữ</th>
            <th className="n" title={`Số phiên tới lần xét giữ tiếp hay bán`}><span className="tip">Còn lại</span></th></tr></thead>
          <tbody>{d.held.map((x) => (
            <tr key={x.sym}><td><Link href={`/symbol/${x.sym}`}><b>{x.sym}</b></Link></td><td>{fullDate(x.buy_d)}</td>
              <td className="n">{price(x.buy_px)}</td><td className="n">{price(x.last)}</td><td className={`n ${cls(x.ret)}`}>{pct(x.ret)}</td>
              <td className="n">{price(x.stop)}</td><td className="n">{x.days} phiên</td><td className="n">{x.left} phiên</td></tr>
          ))}</tbody>
        </table>
      </div>}
      {d.trades.length > 0 && <details>
        <summary style={{ cursor: "pointer" }}>Lệnh đã bán ({d.trades.length})</summary>
        <div className="tbl" style={{ marginTop: 8 }}>
          <table className="right">
            <thead><tr><th>Mã</th><th>Mua</th><th>Bán</th><th className="n">Giá mua</th><th className="n">Giá bán</th><th className="n">Lãi/lỗ</th>
              <th className="n">Giữ</th><th>Lý do bán</th></tr></thead>
            <tbody>{d.trades.map((x) => (
              <tr key={x.sym + x.buy_d}><td><Link href={`/symbol/${x.sym}`}><b>{x.sym}</b></Link></td><td>{fullDate(x.buy_d)}</td><td>{fullDate(x.sell_d)}</td>
                <td className="n">{price(x.buy_px)}</td><td className="n">{price(x.sell_px)}</td><td className={`n ${cls(x.ret)}`}>{pct(x.ret)}</td>
                <td className="n">{x.days} phiên</td><td>{x.why}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>}
      {d.history.length === 0 ? <p className="muted" style={{ margin: 0 }}>
        Chưa chạy lại luật này trên lịch sử: <code>python -m app.rank_bt --book</code> (trong thư mục backend, khoảng 2 phút).</p> : <>
        <div className="tbl">
          <table className="right">
            <thead><tr><th>Cùng luật trên lịch sử</th><th>Cách chọn</th>
              <th className="n" title="Trung bình nhiều lần chạy; trong ngoặc là lần thấp nhất và cao nhất"><span className="tip">Lợi nhuận mỗi năm</span></th>
              <th className="n" title="Mức giảm lớn nhất của vốn từ đỉnh xuống đáy"><span className="tip">Sụt sâu nhất</span></th>
              <th className="n">Thắng</th><th className="n">Lãi TB mỗi lệnh</th>
              <th className="n" title="Lãi TB của lệnh thắng / lỗ TB của lệnh thua"><span className="tip">Lệnh thắng / thua</span></th><th className="n">Giữ TB</th></tr></thead>
            <tbody>{[...d.history].sort((a, b) => a.period.localeCompare(b.period)).map((x) => (
              <tr key={x.name + x.period}><td>{x.period}</td><td>{x.name === "book" ? <b>{NAME.book}</b> : NAME[x.name]}</td>
                <td className={`n ${cls(x.cagr)}`}>{pct(x.cagr)}{x.name !== "vni" && <span className="muted"> ({pct(x.lo)} … {pct(x.hi)})</span>}</td>
                <td className="n">{pct(x.mdd)}</td><td className="n">{x.win == null ? "–" : `${num(x.win)}%`}</td><td className={`n ${cls(x.avg)}`}>{pct(x.avg)}</td>
                <td className="n">{x.avg_win == null ? "–" : `${pct(x.avg_win)} / ${pct(x.avg_loss)}`}</td><td className="n">{x.days == null ? "–" : `${x.days} phiên`}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
          Cập nhật {fullDate(d.history[0].updated)} · chạy lại ngày 1 hằng tháng · đã trừ phí, thuế và trượt giá. Luật được chọn trên chính dữ liệu này
          và chỉ có mã đang niêm yết, nên thực tế có thể kém hơn: nhìn khoảng cách với dòng chọn mã bừa đáng tin hơn con số tuyệt đối.</p>
      </>}
    </section>
  );
}
