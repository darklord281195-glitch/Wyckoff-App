"use client";
import { useCallback, useEffect, useState } from "react";
import { api, fullDate, num, price, type Trades } from "@/lib/api";
import { errText, inSession } from "@/components/PreBuyCheck";

const BIG = 500;          // lệnh lớn: giá trị ≥ 500 triệu đồng (cùng ngưỡng backend)
const TONE = { good: "var(--up)", warn: "var(--warn)", bad: "var(--down)", info: "var(--accent)" };
const SHOW = 150;         // số dòng hiện trong bảng

/** Khớp lệnh hôm nay: từng lệnh mới nhất trước, mua / bán chủ động, delta, lọc lệnh lớn. Chỉ để xem (nguồn VPS không
 *  có lịch sử nên không dùng cho luật mua). Tự tải lại mỗi phút trong giờ giao dịch khi tab đang mở. */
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
  return (
    <section className="card" style={{ display: "grid", gap: 10 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 style={{ margin: 0 }}>Khớp lệnh hôm nay</h2>
        <span className="row muted" style={{ gap: 8, fontSize: 12.5 }}>
          {d?.at && <span>{num(d.n)} lệnh · tới {d.at}</span>}
          <button className={`btn${big ? " primary" : ""}`} onClick={() => setBig(!big)} aria-pressed={big}>
            Lệnh lớn ≥ {BIG} tr</button>
          <button className="btn" onClick={load}>Tải lại</button>
        </span>
      </div>
      {err && <p className="down" style={{ margin: 0 }}>{err}</p>}
      {!d && !err && <p className="muted" style={{ margin: 0 }}>Đang tải…</p>}
      {d && d.n === 0 && <p className="muted" style={{ margin: 0 }}>Hôm nay chưa có lệnh khớp.</p>}
      {d && d.n > 0 && <>
        <div style={{ display: "grid", gap: 4 }}>
          <div className="row" style={{ justifyContent: "space-between", fontSize: 13 }}>
            <span className="up">Mua chủ động {d.buy_pct ?? "–"}% · {num(d.buy)}</span>
            <span className="down">{num(d.sell)} · {d.buy_pct == null ? "–" : 100 - d.buy_pct}% Bán chủ động</span>
          </div>
          <div style={{ display: "flex", height: 6, borderRadius: 3, overflow: "hidden", background: "var(--grid)" }}>
            <div style={{ width: `${d.buy_pct ?? 0}%`, background: "var(--up)" }} />
            <div style={{ flex: 1, background: d.buy_pct == null ? "var(--grid)" : "var(--down)" }} />
          </div>
          <div className="row muted" style={{ justifyContent: "space-between", fontSize: 12.5 }}>
            <span>Tổng KL {num(d.total)} cp · Delta <b className={d.delta >= 0 ? "up" : "down"}>{d.delta >= 0 ? "+" : ""}{num(d.delta)}</b></span>
            <span>Lệnh lớn: mua {num(d.big_buy)} · bán {num(d.big_sell)}</span>
          </div>
        </div>
        {d.review ? <div style={{ borderLeft: `3px solid ${TONE[d.review.tone]}`, background: "var(--soft)", borderRadius: 8, padding: "10px 14px" }}>
          <div className="muted" style={{ fontSize: 12.5 }}>Đánh giá cuối phiên {fullDate(d.review.date)}</div>
          <div><b style={{ color: TONE[d.review.tone] }}>{d.review.title}.</b> {d.review.text}</div>
          <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 13 }}>{d.review.points.map((x) => <li key={x}>{x}</li>)}</ul>
          <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>Suy đoán từ một phiên, chưa kiểm chứng bằng lịch sử. Không thay cho kế hoạch và đèn thị trường.</div>
        </div> : <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>Đánh giá cung cầu hiện sau 15h, khi phiên đã đóng cửa.</p>}
        <div className="tbl" style={{ maxHeight: 360, overflowY: "auto" }}>
          <table>
            <thead><tr><th>Giờ</th><th>Giá</th><th>+/−</th><th>KL</th><th>M/B</th></tr></thead>
            <tbody>
              {rows.map((x, i) => (
                <tr key={i}>
                  <td className="muted">{x.t}</td>
                  <td className={`n ${x.chg > 0 ? "up" : x.chg < 0 ? "down" : ""}`}>{price(x.p)}</td>
                  <td className={`n ${x.chg > 0 ? "up" : x.chg < 0 ? "down" : ""}`}>{x.chg > 0 ? "+" : ""}{num(x.chg, 2)}</td>
                  <td className="n">{(x.v * x.p) / 1000 >= BIG ? <b>{num(x.v)}</b> : num(x.v)}</td>
                  <td className={x.side === "B" ? "up" : x.side === "S" ? "down" : "muted"}>
                    {x.side === "B" ? "M" : x.side === "S" ? "B" : "ATO/ATC"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: 12 }}>
          M = mua chủ động (khớp ở giá bán), B = bán chủ động. Giá giảm mà toàn lệnh nhỏ là cung yếu; lệnh bán lớn dồn
          dập là đang xả. Nguồn VPS (không chính thức), chỉ có hôm nay, chỉ để xem, không dùng cho luật mua.
        </p>
      </>}
    </section>
  );
}
