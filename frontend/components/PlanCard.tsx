"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Plan, api, num, pct, price, type PortfolioRisk, type ScenarioStat, type Settings } from "@/lib/api";
import PriceLadder, { type Rung } from "./PriceLadder";
import ScenarioOdds from "./ScenarioOdds";
import { Icon } from "./ui";

const LS_KEY = "wyckoff-sizing";

/** Văn bản backend ngăn ý bằng xuống dòng -> gạch đầu dòng (bản quét cũ không có xuống dòng thì thành 1 dòng). */
const bullets = (s: string) => <ul className="dots">{s.split("\n").map((x, i) => <li key={i}>{x}</li>)}</ul>;

/** Kế hoạch giao dịch: vùng vào, cắt lỗ, mục tiêu Nhân–Quả, điểm sẵn sàng, tính khối lượng và ghi nhận lệnh mua. */
/** readOnly: đang xem phiên cũ -> ẩn phần ghi nhận lệnh mua */
export default function PlanCard({ sym, plan, c, unit, readOnly, odds }: { sym: string; plan: Plan; c: number; unit: "pt" | "k"; readOnly?: boolean;
  odds?: { light: string | null; rows: ScenarioStat[] } }) {
  const [capital, setCapital] = useState(100);      // triệu đồng
  const [riskPct, setRiskPct] = useState(1);        // % vốn chấp nhận mất mỗi lệnh
  const [buyVnd, setBuyVnd] = useState(Math.round(c * 1000));   // giá mua thực tế (đồng)
  const [buyDate, setBuyDate] = useState("");                    // trống = phiên mới nhất
  const [buyQty, setBuyQty] = useState("");                      // trống = dùng số cp gợi ý
  const [buyStop, setBuyStop] = useState("");                    // đồng; trống = cắt lỗ theo kế hoạch
  const [msg, setMsg] = useState<string | null>(null);
  const [risk, setRisk] = useState<PortfolioRisk | null>(null);   // rủi ro danh mục hiện tại + hệ số theo đèn
  const [loaded, setLoaded] = useState(false);
  // vốn / % rủi ro dùng chung với trang Danh mục (backend /api/settings);
  // lần đầu: nếu backend còn mặc định mà trình duyệt có giá trị cũ (localStorage) thì chuyển lên backend
  useEffect(() => {
    (async () => {
      try {
        let s = await api<Settings>("/api/settings");
        let old: { capital?: number; riskPct?: number } = {};
        try { old = JSON.parse(localStorage.getItem(LS_KEY) ?? "{}"); } catch { /* không có storage */ }
        if (s.capital === 100 && s.risk_pct === 1 && (old.capital || old.riskPct)) {
          s = await api<Settings>("/api/settings", { method: "PUT", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ capital: old.capital ?? s.capital, risk_pct: old.riskPct ?? s.risk_pct }) });
        }
        try { localStorage.removeItem(LS_KEY); } catch { /* bỏ qua */ }
        setCapital(s.capital); setRiskPct(s.risk_pct);
        setRisk(await api<PortfolioRisk>("/api/portfolio/risk"));
      } catch { /* backend cũ chưa có API: giữ mặc định */ }
      setLoaded(true);
    })();
  }, []);
  // ghi lại khi người dùng sửa (chờ 0,6 giây sau lần gõ cuối)
  useEffect(() => {
    if (!loaded || !(capital > 0) || !(riskPct > 0)) return;
    const t = setTimeout(() => api("/api/settings", { method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ capital, risk_pct: riskPct }) }).catch(() => {}), 600);
    return () => clearTimeout(t);
  }, [capital, riskPct, loaded]);

  const entry = plan.entry_lo && plan.entry_hi ? (plan.entry_lo + plan.entry_hi) / 2 : null;
  const perShare = entry && plan.stop ? (entry - plan.stop) * 1000 : null;               // đồng/cp
  const factor = risk?.factor ?? 1;                     // đèn xanh 1 · vàng 0,5 · đỏ 0
  const effPct = riskPct * factor;
  const maxLoss = capital * 1e6 * effPct / 100;
  const heatAfter = risk ? risk.heat + effPct : null;   // tổng rủi ro mở (% vốn) nếu vào thêm lệnh này
  const shares = perShare && perShare > 0 ? Math.floor(maxLoss / perShare / 100) * 100 : 0;  // lô 100
  const value = entry ? shares * entry * 1000 : 0;
  const qty = +buyQty > 0 ? Math.floor(+buyQty) : shares;   // số cp thực mua; không nhập thì lấy gợi ý
  const parts = Object.entries(plan.ready?.parts ?? {});
  // cắt lỗ + mục tiêu được chốt theo kế hoạch tại ngày mua; sau đó trang Danh mục và Telegram báo khi cần bán
  const record = async () => {
    try {
      await api("/api/positions", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sym, entry_px: buyVnd / 1000, entry_d: buyDate || null, qty: qty || null, stop: +buyStop > 0 ? +buyStop / 1000 : null }) });
      setMsg("Đã ghi nhận.");
    } catch (e) { setMsg(String(e)); }
  };
  const lo = plan.entry_lo, hi = plan.entry_hi;
  const rungs: Rung[] = [
    { k: "Giá", kind: "now", lo: c, right: lo == null || hi == null ? "" : c < lo ? `còn ${pct((lo / c - 1) * 100)} tới vùng vào` : c > hi ? `trên vùng vào ${pct((c / hi - 1) * 100)}` : "đang trong vùng vào" },
    ...plan.targets.map((t): Rung => ({ k: t.k, kind: "target", lo: t.price, note: t.basis,
      right: <>{t.k === plan.main_target && <span className="tag" style={{ marginRight: 8 }}>mục tiêu chính</span>}{pct(t.pct)} · lời/lỗ {t.rr != null ? num(t.rr, 1) : "–"}</> })),
    ...(lo != null && hi != null ? [{ k: "Vùng vào", kind: "zone", lo, hi } as Rung] : []),
    ...(plan.stop != null ? [{ k: "Cắt lỗ", kind: "stop", lo: plan.stop, right: pct(plan.risk_pct), note: plan.stop_reason } as Rung] : []),
  ];

  return (
    <section className="card stackv" style={{ gap: 20 }}>
      <div className="head"><h2>Kế hoạch giao dịch</h2>{plan.kind && <span className="pill lg">{plan.kind}</span>}</div>
      <p className="lead">{plan.trigger}</p>

      <div className="cols" style={{ gap: 28 }}>
        <div className="stackv" style={{ gap: 8 }}>
          <PriceLadder rungs={rungs} unit={unit} />
          <p className="muted small">
            {entry && <>% của mục tiêu và cắt lỗ tính từ giữa vùng vào ({price(entry, unit)}). </>}
            Cắt lỗ theo thời gian: sau {plan.time_stop} phiên mà giá chưa chạm T1.
          </p>
          {plan.cause && <p className="muted small">
            Nhân: {plan.cause.cols} cột P&F (ô {num(plan.cause.box, 2)}, đảo 3 ô) → Quả ≈ {price(plan.cause.width, unit)}.</p>}
        </div>
        <div className="stackv" style={{ gap: 16 }}>
          {plan.steps?.length ? <div className="stackv" style={{ gap: 10 }}>
            <h3>Kịch bản mua đẹp</h3>
            <ol className="steps">{plan.steps.map((s, i) => <li key={i}><span className={i === 0 && plan.selloff ? "down" : ""}>{s}</span></li>)}</ol>
          </div> : null}
          {plan.cancel && <div className="stackv" style={{ gap: 6 }}><h3>Hủy kịch bản khi có một trong các điều sau</h3>{bullets(plan.cancel)}</div>}
          {plan.timing && <div className="stackv" style={{ gap: 6 }}><h3>Giờ vào lệnh</h3>{bullets(plan.timing)}</div>}
        </div>
      </div>

      <div className="cols eq">
        {plan.take && <div className="panel good"><h3 className="up"><Icon name="coins" />Chốt lời</h3>{bullets(plan.take)}</div>}
        <div className="panel bad"><h3 className="down"><Icon name="out" />Cắt lỗ / thoát</h3>{bullets(plan.exit)}</div>
      </div>

      {odds && <ScenarioOdds plan={plan} light={odds.light} rows={odds.rows} />}

      <div className="cols eq">
        <div className="panel">
          <h3>Tính khối lượng</h3>
          <div className="row">
            <label className="field">Vốn <input id="capital" type="number" value={capital} min={1}
              onChange={(e) => setCapital(+e.target.value)} style={{ width: 92 }} /> triệu</label>
            <label className="field">Rủi ro <input id="risk" type="number" value={riskPct} min={0.1} step={0.1}
              onChange={(e) => setRiskPct(+e.target.value)} style={{ width: 72 }} /> %/lệnh</label>
          </div>
          {unit === "k" && entry && perShare && factor === 0 ? <p><b className="down">Đèn đỏ: không mở lệnh mới</b> <span className="muted">(backtest kỳ vọng âm). Số cp gợi ý hiện lại khi đèn chuyển vàng hoặc xanh.</span></p>
          : unit === "k" && entry && perShare ? (
            <dl className="kv" style={{ marginTop: 4 }}>
              {factor < 1 && <><dt>Theo đèn</dt><dd className="warn txt">Đèn vàng: rủi ro giảm còn {num(effPct, 2)}%/lệnh</dd></>}
              <dt>Lỗ tối đa</dt><dd>{num(maxLoss / 1e6, 2)} triệu</dd>
              <dt>Số cp gợi ý</dt><dd><b>{num(shares)} cp</b> · bước đầu 1/3: {num(Math.floor(shares / 300) * 100)} cp</dd>
              <dt>Nếu dính T+2</dt><dd className="muted txt">
                bị đạp gấp đôi khoảng cắt lỗ khi chưa bán được: lỗ ≈ {num(maxLoss * 2 / 1e6, 2)} triệu</dd>
              <dt>Giá trị lệnh</dt><dd>{num(value / 1e6, 1)} triệu ({num(value / (capital * 1e6) * 100)}% vốn)</dd>
              {risk && heatAfter != null && factor > 0 && <><dt>Rủi ro danh mục</dt>
                <dd className={heatAfter > risk.max_heat ? "down" : ""}>
                  {num(risk.heat, 1)}% → {num(heatAfter, 1)}% vốn (ngưỡng {num(risk.max_heat, 1)}%)
                  {heatAfter > risk.max_heat ? " · vượt ngưỡng, nên không vào" : ""}</dd></>}
            </dl>
          ) : <p className="muted">Chưa có điểm vào để tính.</p>}
        </div>
        {!readOnly && <div className="panel">
            <h3>Đã mua? Ghi lại để app theo dõi và báo khi cần bán</h3>
            <div className="buy-form">
              <label className="field">Giá mua <input id="buy-px" type="number" value={buyVnd} min={1} step={10} onChange={(e) => setBuyVnd(+e.target.value)} /> đ</label>
              <label className="field">Số lượng <input id="buy-qty" type="number" value={buyQty} min={1} step={100}
                placeholder={shares ? String(shares) : ""} onChange={(e) => setBuyQty(e.target.value)} /> cp</label>
              <label className="field">Cắt lỗ <input id="buy-stop" type="number" value={buyStop} min={1} step={10}
                placeholder={plan.stop ? String(Math.round(plan.stop * 1000)) : ""} onChange={(e) => setBuyStop(e.target.value)} /> đ</label>
              <label className="field">Ngày <input id="buy-d" type="date" value={buyDate} onChange={(e) => setBuyDate(e.target.value)} /></label>
            </div>
            <div className="row">
              <button className="btn primary" onClick={record} disabled={!plan.stop && !(+buyStop > 0)}>
                Ghi nhận đã mua{qty ? ` ${num(qty)} cp` : ""}</button>
              {msg && <span className="muted">{msg} {msg.startsWith("Đã") && <Link href="/watchlist" className="text">Xem ở Danh mục</Link>}</span>}
            </div>
          </div>}
      </div>

      {parts.length > 0 && <div className="stackv" style={{ gap: 8 }}>
        <h3>Điểm sẵn sàng <span className="num" style={{ fontSize: 19 }}>{plan.ready?.score ?? "–"}<span className="muted" style={{ fontSize: 14, fontWeight: 400 }}>/100</span></span></h3>
        <div className="parts">
          {parts.map(([k, v]) => <div key={k} title={`${k}: ${v}/20 điểm`}><span className="small">{k}</span><b className="num">{v}<span className="muted" style={{ fontWeight: 400 }}>/20</span></b>
            <span className="meter" style={{ height: 6 }}><span style={{ display: "block", height: "100%", width: `${(v / 20) * 100}%`, borderRadius: 4, background: "var(--accent)" }} /></span></div>)}
        </div>
      </div>}

      {plan.notes.length > 0 && <ul className="dots muted">{plan.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      <p className="muted small">Ước lượng tự động theo Wyckoff, không phải khuyến nghị đầu tư. Giá {price(c, unit)} tại phiên gần nhất.</p>
    </section>
  );
}
