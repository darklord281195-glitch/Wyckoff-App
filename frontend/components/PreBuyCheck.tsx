"use client";
import { useCallback, useEffect, useState } from "react";
import { api, day, num, pct, price, type BuyCheck } from "@/lib/api";
import PriceLadder, { type Rung } from "./PriceLadder";
import { Icon, Lamps, Note, Stat, Stats } from "./ui";

const TONE: Record<BuyCheck["verdict"], string> = { buy: "good", half: "good", red: "bad", wait: "mid", no: "na" };
const LIGHT_VN: Record<string, string> = { green: "đèn xanh", yellow: "đèn vàng", red: "đèn đỏ" };

/** Giờ Việt Nam đang trong phiên (thứ 2–6, 9:00–15:00): tự kiểm tra lại mỗi phút. */
export const inSession = () => {
  const t = new Date(Date.now() + 7 * 3600e3);
  const m = t.getUTCHours() * 60 + t.getUTCMinutes();
  return t.getUTCDay() >= 1 && t.getUTCDay() <= 5 && m >= 540 && m <= 900;
};

/** Lỗi từ api(): "Error: 502 {"detail":"..."}" -> chỉ lấy phần detail. */
export const errText = (e: unknown) => {
  const s = String(e).replace(/^Error: \d+ /, "");
  try { return JSON.parse(s).detail ?? s; } catch { return s; }
};

/** Bảng kiểm tra trước khi mua (dùng lúc 14h15–14h29): từng điều kiện "Kịch bản mua đẹp" theo nến đang chạy, kết luận,
 *  khối lượng gợi ý theo vốn / % rủi ro / đèn. Cùng luật với sổ lệnh thử nghiệm (intraday.checklist). */
export default function PreBuyCheck({ sym }: { sym: string }) {
  const [d, setD] = useState<BuyCheck | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    setBusy(true);
    api<BuyCheck>(`/api/symbols/${sym}/check`).then((x) => { setD(x); setErr(null); })
      .catch((e) => setErr(errText(e))).finally(() => setBusy(false));
  }, [sym]);
  useEffect(() => {
    setD(null); load();
    const id = setInterval(() => { if (inSession() && document.visibilityState === "visible") load(); }, 60_000);
    // quay lại tab thì kiểm tra ngay, không chờ tới lượt 1 phút
    const onShow = () => { if (inSession() && document.visibilityState === "visible") load(); };
    document.addEventListener("visibilitychange", onShow);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", onShow); };
  }, [load]);

  const s = d?.size;
  const friday = d ? new Date(d.d + "T00:00:00Z").getUTCDay() === 5 : false;
  const used = d?.items.filter((x) => x.ok !== null) ?? [], skip = d?.items.filter((x) => x.ok === null) ?? [];
  const must = used.filter((x) => !x.advisory), pass = must.filter((x) => x.ok).length;
  const gap = (v: number) => (d ? pct((v / d.price - 1) * 100) : "");
  const rungs: Rung[] = !d ? [] : [
    { k: "Giá", kind: "now", lo: d.price, right: <>{pct(d.chg, 2)} hôm nay</> },
    ...(d.t1 != null ? [{ k: "T1", kind: "target", lo: d.t1, right: gap(d.t1) } as Rung] : []),
    ...(d.entry_lo != null && d.entry_hi != null ? [{ k: "Vùng mua", kind: "zone", lo: d.entry_lo, hi: d.entry_hi,
      right: d.price < d.entry_lo ? gap(d.entry_lo) : d.price > d.entry_hi ? gap(d.entry_hi) : "giá đang ở đây" } as Rung] : []),
    ...(d.stop != null ? [{ k: "Cắt lỗ", kind: "stop", lo: d.stop, right: gap(d.stop) } as Rung] : []),
  ];

  return (
    <section className="card stackv">
      <div className="head">
        <h2>Kiểm tra trước khi mua</h2>
        {d && <span className="sub">{d.live ? "phiên đang chạy" : `phiên ${day(d.d)}`} · lúc {d.at}</span>}
        <div className="tools"><button className="btn sm" onClick={load} disabled={busy}><Icon name="refresh" size={14} />{busy ? "Đang kiểm tra…" : "Kiểm tra lại"}</button></div>
      </div>
      {err && <p className="down">Không kiểm tra được: {err}</p>}
      {!d && !err && <p className="muted">Đang lấy giá hôm nay…</p>}
      {d && <div className="check-grid">
        <div className="stackv">
          <div className={`verdict ${TONE[d.verdict]}`}><span style={{ flex: 1 }}>{d.text}</span>
            <span className="num nowrap" style={{ fontWeight: 500 }} title="Số điều kiện bắt buộc đã đạt">đạt {pass}/{must.length}</span></div>
          <ul className="checks">
            {used.map((x) => (
              <li key={x.key}>
                <span className={`mark ${x.ok ? "good" : x.advisory ? "mid" : "bad"}`} aria-label={x.ok ? "đạt" : x.advisory ? "lưu ý" : "chưa đạt"}>
                  <Icon name={x.ok ? "check" : x.advisory ? "alert" : "x"} size={14} /></span>
                <span><span style={{ fontWeight: x.ok ? 500 : 600 }}>{x.label.replace(" (tham khảo)", "")}</span>
                  <span className="sub2">{x.advisory ? "Tham khảo · " : ""}{x.detail}</span></span>
              </li>
            ))}
          </ul>
          {skip.length > 0 && <p className="muted small">Không xét với {d.kind ?? "kế hoạch này"}: {skip.map((x, i) => <span key={x.key} title={x.detail}>{i ? " · " : ""}{x.label}</span>)}.</p>}
        </div>
        <div className="stackv">
          <PriceLadder rungs={rungs} small />
          <p className="muted small">% bên phải tính từ giá <span className="num">{price(d.price)}</span>, thị trường đang <span className="nowrap"><Lamps light={d.light} /> {LIGHT_VN[d.light] ?? d.light}</span>.</p>
          {s && s.factor === 0 && <div className="panel bad"><p><b>Khối lượng: 0 cp.</b> Đèn đỏ: hệ số rủi ro 0, không mở lệnh mới.</p></div>}
        </div>
      </div>}
      {d && s && s.factor !== 0 && <Stats>
        <Stat label="Mua bước 1" sub={`khoảng ${num(s.step1 * d.price / 1000, 1)} triệu`}>{num(s.step1)} cp</Stat>
        <Stat label="Đủ vị thế" sub="nếu các bước sau đạt">{num(s.shares)} cp</Stat>
        <Stat label="Rủi ro tối đa" sub={`vốn × % rủi ro${s.factor < 1 ? ` × ${num(s.factor, 1)} theo đèn` : ""}`}>{num(s.risk_money / 1e6, 2)} triệu</Stat>
        <Stat label="Cắt lỗ" sub="so với giá hiện tại" tone="down">{pct(s.stop_pct)}</Stat>
        <Stat label="Rủi ro danh mục sau khi mua đủ" tone={s.heat_after > s.max_heat ? "down" : ""}
          sub={<>ngưỡng {num(s.max_heat, 1)}%{d.positions.n >= d.positions.max_pos && <span className="down"> · đã giữ {d.positions.n}/{d.positions.max_pos} lệnh</span>}</>}>{num(s.heat_after, 1)}%</Stat>
      </Stats>}
      {d && <Note title="Lưu ý khi vào lệnh" lead={d.note}>
        <p>Hàng về chiều T+2: bị đạp ngay thì lỗ thực tế có thể gấp đôi khoảng cắt lỗ{friday ? "; mua thứ 6 còn thêm rủi ro qua cuối tuần" : ""}.
          {" "}Cùng luật với sổ lệnh thử nghiệm (app tự mua 14h10–14h29).</p>
      </Note>}
    </section>
  );
}
