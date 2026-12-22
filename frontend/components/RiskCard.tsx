"use client";
import { useEffect, useState } from "react";
import { api, num, type PortfolioRisk, type Settings } from "@/lib/api";
import { Icon, LightBadge, Note, Stat, Stats } from "./ui";

const JSON_HDR = { "Content-Type": "application/json" };

/** Rủi ro danh mục: tổng rủi ro mở so với ngưỡng, số lệnh, tỷ trọng ngành, cảnh báo; sửa vốn và ngưỡng tại chỗ. */
export default function RiskCard({ reload }: { reload: number }) {
  const [r, setR] = useState<PortfolioRisk | null>(null);
  const [st, setSt] = useState<Settings | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => Promise.all([api<PortfolioRisk>("/api/portfolio/risk"), api<Settings>("/api/settings")])
    .then(([a, b]) => { setR(a); setSt(b); setErr(null); }).catch((e) => setErr(String(e)));
  useEffect(() => { load(); }, [reload]);

  const save = async (k: keyof Settings, v: number) => {
    if (!st || !(v > 0) || v === st[k]) return;
    try { await api("/api/settings", { method: "PUT", headers: JSON_HDR, body: JSON.stringify({ [k]: v }) }); load(); }
    catch (e) { setErr(String(e)); }
  };
  const field = (k: keyof Settings, label: string, unit: string, w = 70, step = 1) => st && (
    <label className="field">{label}<input type="number" defaultValue={st[k]} key={`${k}-${st[k]}`} min={0} step={step}
      style={{ width: w }} onBlur={(e) => save(k, +e.target.value)}
      onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />{unit}</label>
  );

  if (err) return <section className="card stackv"><h2>Rủi ro danh mục</h2><p className="muted">Lỗi: {err}</p></section>;
  if (!r || !st) return null;
  const over = r.heat > r.max_heat;
  const fill = Math.min(100, r.heat / r.max_heat * 100);

  return (
    <section className="card stackv" style={{ gap: 18 }}>
      <div className="head"><h2>Rủi ro danh mục</h2><LightBadge light={r.light} />
        {r.warnings.length === 0 && r.n > 0 && <span className="pill good"><Icon name="check" size={14} />Trong ngưỡng an toàn</span>}</div>

      <div>
        <div className="row between" style={{ marginBottom: 6, alignItems: "baseline" }}>
          <span><b className={`num ${over ? "down" : ""}`} style={{ fontSize: 26, lineHeight: 1.1 }}>{num(r.heat, 1)}%</b> vốn sẽ mất nếu mọi lệnh cùng về cắt lỗ{" "}
            <span className="muted">({num(r.total_risk / 1e6, 2)} triệu)</span></span>
          <span className="muted">ngưỡng <span className="num">{num(r.max_heat, 1)}%</span></span>
        </div>
        <div className="meter" role="meter" aria-valuenow={r.heat} aria-valuemin={0} aria-valuemax={r.max_heat} style={{ height: 10, borderRadius: 5 }}
          aria-label="Tổng rủi ro mở so với ngưỡng">
          <div style={{ width: `${fill}%`, background: over ? "var(--down-fill)" : r.heat > r.max_heat * 0.75 ? "var(--warn-fill)" : "var(--up-fill)" }} />
        </div>
      </div>

      <Stats>
        <Stat label="Số lệnh" sub={`tối đa ${r.max_pos}`} tone={r.n > r.max_pos ? "down" : ""}>{r.n}</Stat>
        <Stat label="Giá trị đang giữ" sub={`${num(r.total_value / (r.capital * 1e6) * 100)}% vốn`}>{num(r.total_value / 1e6, 1)} triệu</Stat>
        <Stat label="Rủi ro mỗi lệnh mới" sub={r.factor === 0 ? "đèn đỏ không mở lệnh mới" : r.factor < 1 ? `đã nhân ${num(r.factor, 1)} theo đèn` : "đèn xanh, không giảm"}>
          {num(st.capital * st.risk_pct * r.factor / 100, 2)} triệu</Stat>
        <Stat label="Bằng % vốn" sub={`cài đặt ${num(st.risk_pct, 1)}%/lệnh`}>{num(st.risk_pct * r.factor, 2)}%</Stat>
      </Stats>

      {r.sectors.length > 0 && <div className="stackv" style={{ gap: 7 }}>
        <h3>Tỷ trọng theo ngành <span className="muted" style={{ fontWeight: 400 }}>(giá trị đang giữ, vạch = ngưỡng {num(st.max_sector)}%)</span></h3>
        {r.sectors.map((s) => (
          <div key={s.name} className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
            <span title={s.name} style={{ width: "min(180px, 38%)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: "none", fontSize: 14 }}>{s.name}</span>
            <div className="meter" style={{ flex: 1, overflow: "visible" }}>
              <div style={{ width: `${s.pct}%`, background: s.pct > st.max_sector ? "var(--down-fill)" : "var(--accent)" }} />
              <span style={{ position: "absolute", left: `${st.max_sector}%`, top: -3, bottom: -3, width: 2, background: "var(--muted)" }} />
            </div>
            <span className={`num ${s.pct > st.max_sector ? "down" : ""}`} style={{ width: 56, textAlign: "right" }}>{num(s.pct, 1)}%</span>
          </div>
        ))}
      </div>}

      {r.no_qty.length > 0 && <p className="muted small">Chưa tính được {r.no_qty.join(", ")}: lệnh chưa nhập số lượng.</p>}
      {r.warnings.length > 0 && <ul className="mr-list">{r.warnings.map((w) => <li key={w}><span className="mark mid"><Icon name="alert" size={14} /></span><span>{w}</span></li>)}</ul>}

      <div className="panel" style={{ padding: "12px 16px" }}>
        <div className="row" style={{ gap: "10px 20px" }}>
          <b style={{ fontSize: 14 }}>Cài đặt</b>
          {field("capital", "Vốn", "triệu", 92)}
          {field("risk_pct", "Rủi ro", "%/lệnh", 66, 0.1)}
          {field("max_heat", "Tổng rủi ro ≤", "% vốn", 66, 0.5)}
          {field("max_pos", "Tối đa", "lệnh", 60)}
          {field("max_sector", "Một ngành ≤", "%", 66, 5)}
        </div>
      </div>
      <Note title="Cách tính" lead="Cảnh báo cũng được gửi kèm tin Telegram cuối ngày.">
        <p>Rủi ro mở = số cp còn giữ × (giá hiện tại − cắt lỗ hiện tại). Đèn vàng giảm rủi ro/lệnh còn ½, đèn đỏ không mở lệnh mới
          (backtest: đèn đỏ kỳ vọng âm).</p>
      </Note>
    </section>
  );
}
