"use client";
import Link from "next/link";
import { Fragment, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import TopBookCard from "@/components/TopBookCard";
import { chgTone, Empty, FullButton, Icon, type IconName, LightBadge, Note } from "@/components/ui";
import { api, day, fullDate, num, pct, price, type RankBt, type TopItem, type TopResp, type TopRow } from "@/lib/api";

/** 3 thành phần tính điểm (backend core/rank.py FACTORS); luôn đi kèm số nên không phụ thuộc màu */
const FACTORS = [
  { k: "dry", label: "Cung cạn", color: "var(--c1)" },
  { k: "vol", label: "Biến động thấp", color: "var(--c2)" },
  { k: "ready", label: "Sẵn sàng", color: "var(--c3)" },
] as const;
/** 3 mục cũ: chỉ hiện tham khảo trong phần chi tiết */
const PILLARS = [
  { k: "wyckoff", label: "Wyckoff" },
  { k: "tech", label: "Kỹ thuật & Cơ bản" },
  { k: "flow", label: "Dòng tiền" },
] as const;
const TONE: Record<TopItem["tone"], string> = { good: "var(--up)", warn: "var(--warn)", bad: "var(--down)", info: "var(--muted)" };
const N_KEY = "wyckoff.top.n";                                   // localStorage: số mã chọn xem (10/20/30)
const S_KEY = "wyckoff.top.setup2";                              // localStorage: bộ lọc điểm vào (đổi khóa 22/12/2026: bỏ mặc định cũ đã lưu)
const ALL4 = "spring,near,sos,lps";
const SETUP_ICON: Record<string, string> = { spring: "🌱", near: "⏳", sos: "🚀", lps: "🎯" };      // trong ô chọn
const SETUP_ICO: Record<string, IconName> = { spring: "sprout", near: "clock", sos: "rocket", lps: "target" };

const TIPS: Record<string, string> = {
  "Hạng": "Thứ hạng theo điểm. ▲▼ = lên/xuống bao nhiêu bậc so với phiên đang so sánh; “mới” = trước đó chưa nằm trong top.",
  "Mã": "Mã cổ phiếu; dòng nhỏ là ngành ICB và sàn. Bấm dòng để xem chi tiết điểm, bấm mã để mở trang mã.",
  "Điểm": "Điểm % = trung bình 3 thành phần, mỗi thành phần là % số mã trong nhóm được xếp mà mã này hơn. Thanh màu: phần đóng góp của Cung cạn · Biến động thấp · Sẵn sàng.",
  "Cung cạn": "KL TB 10 phiên so với TB 60 phiên: càng thấp càng tốt (cạn cung, tinh thần Wyckoff). Số = mã này cạn hơn bao nhiêu % số mã.",
  "Biến động thấp": "Độ dao động giá ngày trong 20 phiên: càng thấp càng tốt. Số = mã này ít dao động hơn bao nhiêu % số mã.",
  "Sẵn sàng": "Điểm sẵn sàng của kế hoạch Wyckoff (0–100). Số = cao hơn bao nhiêu % số mã; chưa có kế hoạch tính 50.",
  "Trong top": "Số phiên mã nằm trong top trong tối đa 20 phiên đã lưu gần nhất.",
  "Pha": "Pha Wyckoff hiện tại (như trang Tổng quan).",
  "Vùng vào": "Vùng giá mua theo kế hoạch giao dịch. Nền xanh = giá đang nằm trong vùng.",
  "Cắt lỗ": "Giá cắt lỗ của kế hoạch.",
  "Lời/lỗ": "Lời/lỗ tới mục tiêu chính của kế hoạch.",
  "Nổi bật": "Tối đa 3 điểm mạnh nhất; ⚠ = số điểm yếu / cảnh báo (rê chuột để xem).",
};

function Bar({ v, color, w = 64 }: { v: number; color: string; w?: number }) {
  return <div className="meter" style={{ width: w, height: 5 }}><div style={{ width: `${Math.max(0, Math.min(100, v))}%`, background: color }} /></div>;
}

/** thanh chồng 3 màu: mỗi đoạn = 1/3 × phần trăm của thành phần, tổng chiều dài = điểm % */
function Stack({ r }: { r: TopRow }) {
  return (
    <div className="meter" style={{ width: 92, height: 8, display: "flex", gap: 1.5 }}
      title={FACTORS.map((f) => `${f.label} ${num(r.parts?.[f.k] ?? 0, 0)}`).join(" · ")}>
      {FACTORS.map((f) => <div key={f.k} style={{ width: `${(r.parts?.[f.k] ?? 0) / 3}%`, background: f.color, borderRadius: 1 }} />)}
    </div>
  );
}

function Move({ r, pos }: { r: TopRow; pos: number }) {
  if (r.new) return <span className="tag" title={r.prev_pos ? `trước đó #${r.prev_pos}` : "trước đó chưa có trong bảng"}>mới</span>;
  if (r.prev_pos == null) return null;
  const d = r.prev_pos - pos;
  return d === 0 ? <span className="muted small" title="giữ nguyên hạng">=</span>
    : <span className={`num ${d > 0 ? "up" : "down"}`} style={{ fontSize: 13 }} title={`trước đó #${r.prev_pos}`}>{d > 0 ? "▲" : "▼"}{Math.abs(d)}</span>;
}

/** Một dòng điểm: nhãn, giải thích, số điểm */
function Item({ x, sq, pts }: { x: TopItem; sq?: string; pts: string }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto", gap: 10, fontSize: 14, lineHeight: 1.45, padding: "5px 0", borderBottom: "1px solid var(--grid)" }}>
      <span>{sq && <span className="sq" style={{ background: sq, marginRight: 7 }} />}<b style={{ fontWeight: 600 }}>{x.label}</b> <span style={{ color: TONE[x.tone] }}>{x.text}</span></span>
      <span className="num" style={{ color: TONE[x.tone] }}>{pts}</span>
    </div>
  );
}

/** Cảnh báo riêng của mã: đèn đỏ thì mọi mã đều có cảnh báo đèn và đầu trang đã báo, nên không lặp lại từng dòng. */
const warnsOf = (r: TopRow, light?: string) => (light === "red" ? r.warnings.filter((w) => w.key !== "light") : r.warnings);

function Detail({ r, at, light }: { r: TopRow; at: string; light: string }) {
  const warns = warnsOf(r, light);
  return (
    <div className="stackv" style={{ padding: "8px 4px 10px", whiteSpace: "normal", position: "sticky", left: 0, maxWidth: "min(1236px, calc(100vw - 60px))" }}>
      {warns.length > 0 && <p className="down" style={{ fontSize: 14.5 }}><Icon name="alert" size={16} /> {warns.map((w) => w.text).join(" · ")}</p>}
      <div className="cols" style={{ gap: 28 }}>
        {r.factors.length > 0 && <div>
          <h3 style={{ marginBottom: 4 }}>Điểm {r.total}% = trung bình 3 thành phần</h3>
          {r.factors.map((x, i) => <Item key={x.key} x={x} sq={FACTORS[i]?.color} pts={`${num(x.pts, 0)}/100`} />)}
        </div>}
        <div className="stackv" style={{ gap: 8 }}>
          <h3>Mua thế nào</h3>
          <p>{r.eligible && r.entry_lo ? <>Vùng vào <b className="num">{price(r.entry_lo)}–{price(r.entry_hi)}</b>, cắt lỗ <b className="num down">{price(r.stop)}</b>
            {r.target && <>, mục tiêu chính {r.target.k} <b className="num up">{price(r.target.price)}</b> ({pct(r.target.upside)})</>}.</>
            : <>Chưa có điểm mua: chờ nhịp lùi / vùng vào theo kế hoạch.{r.target && <> Mục tiêu chính {r.target.k} <span className="num">{price(r.target.price)}</span> ({pct(r.target.upside)}).</>}</>}</p>
          {r.pct_rank != null && <p className="muted">Điểm cao hơn {r.pct_rank}% số mã được xếp.</p>}
          <Link href={`/symbol/${r.sym}${at}`} className="text">Mở trang {r.sym} <Icon name="right" size={15} /></Link>
        </div>
      </div>
      <Note title={`Điểm theo công thức cũ: ${r.ref_total}%`} lead="Tham khảo, không tính vào thứ hạng.">
        <div style={{ display: "grid", gap: "14px 28px", gridTemplateColumns: "repeat(auto-fit, minmax(270px, 1fr))", color: "var(--fg)" }}>
          {PILLARS.map((p) => (
            <div key={p.k}>
              <h3>{p.label} <span className="num muted">{r.pillars[p.k].score}/100</span></h3>
              {r.pillars[p.k].items.map((x) => <Item key={x.key} x={x} pts={x.max ? `${num(x.pts, x.pts % 1 ? 1 : 0)}/${x.max}` : x.pts ? num(x.pts) : ""} />)}
            </div>
          ))}
        </div>
      </Note>
    </div>
  );
}

function summary(v: RankBt[]): string {
  const a = v.find((x) => x.period === "2019–23"), b = v.find((x) => x.period === "2024–26"), all = v.find((x) => x.period === "Tất cả");
  if (!a || !b) return "Chưa đủ hai giai đoạn để kết luận.";
  const n = a.top_n, win = (x: RankBt) => (x.top_ret ?? -99) > (x.liq_ret ?? 99);
  const ex = (x: RankBt) => pct((x.top_ret ?? 0) - (x.liq_ret ?? 0), 2);
  const head = win(a) && win(b) ? `Top ${n} có lợi nhuận cao hơn TB mọi mã đủ thanh khoản ở cả hai giai đoạn (${ex(a)} và ${ex(b)} mỗi ${a.hold} phiên, chưa trừ phí).`
    : win(a) || win(b) ? `Chưa có lợi thế ổn định: top ${n} chỉ hơn TB thị trường ở giai đoạn ${win(a) ? "2019–23" : "2024–26"}.`
    : `Chưa có lợi thế: top ${n} không hơn TB thị trường ở giai đoạn nào.`;
  const ic = all?.ic;
  const tail = ic == null ? "" : Math.abs(ic) < 0.03 ? " Điểm gần như không tương quan với lợi nhuận 20 phiên sau (IC ≈ 0)."
    : ic > 0 ? ` IC tổng ${num(ic, 3)}: điểm cao có xu hướng lời hơn.` : ` IC tổng ${num(ic, 3)}: điểm cao không đi kèm lợi nhuận cao hơn.`;
  return head + tail;
}

export default function TopPage() {
  const router = useRouter();
  const [data, setData] = useState<TopResp | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [dates, setDates] = useState<string[]>([]);
  const [sel, setSel] = useState<string | null>(null);              // null = chưa đọc URL; "" = phiên mới nhất
  const [n, setN] = useState(10);
  const [vs, setVs] = useState<"prev" | "week">("prev");
  const [minLiq, setMinLiq] = useState(10);
  const [liqIn, setLiqIn] = useState("10");
  const [onlyBuy, setOnlyBuy] = useState(false);
  const [setup, setSetup] = useState("");
  // phóng to bảng toàn màn hình (như trang Tổng quan); Esc để thoát
  const tblBox = useRef<HTMLElement>(null);
  const [full, setFull] = useState(false);
  useEffect(() => {
    const on = () => setFull(document.fullscreenElement === tblBox.current);
    document.addEventListener("fullscreenchange", on);
    return () => document.removeEventListener("fullscreenchange", on);
  }, []);
  const toggleFull = () => {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    else tblBox.current?.requestFullscreen?.().catch(() => {});
  };                      // "" = mọi mã; "spring,near,..." = chỉ các điểm vào này
  const [open, setOpen] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setSel(new URLSearchParams(window.location.search).get("date") ?? "");
    try {
      const v = Number(localStorage.getItem(N_KEY)); if ([10, 20, 30].includes(v)) setN(v);
      setSetup(localStorage.getItem(S_KEY) ?? "");                 // mặc định: mọi mã
    } catch { /* chế độ riêng tư */ }
    api<string[]>("/api/scan/dates").then(setDates).catch(() => {});
  }, []);
  useEffect(() => {                                               // gõ ô GT: chờ 400 ms rồi mới tải
    const t = setTimeout(() => { const v = Number(liqIn); if (liqIn !== "" && v >= 0) setMinLiq(v); }, 400);
    return () => clearTimeout(t);
  }, [liqIn]);
  useEffect(() => {
    if (sel == null) return;
    setLoading(true);
    const q = new URLSearchParams({ n: String(n), vs, min_liq: String(minLiq), all: String(!onlyBuy), setup: setup || "all" });
    if (sel) q.set("date", sel);
    api<TopResp>("/api/top?" + q).then((d) => { setData(d); setErr(null); }).catch((e) => setErr(String(e))).finally(() => setLoading(false));
  }, [sel, n, vs, minLiq, onlyBuy, setup]);

  const pickS = (v: string) => { setSetup(v); setOpen(null); try { localStorage.setItem(S_KEY, v); } catch { /* bỏ qua */ } };
  const pickN = (v: number) => { setN(v); try { localStorage.setItem(N_KEY, String(v)); } catch { /* bỏ qua */ } };
  const pick = (d: string) => {
    const v = d === dates[0] ? "" : d;
    setSel(v); router.replace(v ? "/top?date=" + v : "/top", { scroll: false });
  };
  const past = !!sel && sel !== dates[0];
  const at = past ? "?at=" + sel : "";
  const th = (label: string, cls?: string) => <th className={cls} title={TIPS[label]}><span className="tip">{label}</span></th>;

  if (err) return <div className="card">Không tải được Top tiềm năng ({err}).</div>;
  const d = data;
  const showIn = !!d && d.rows.some((r) => r.in_top_of >= 2);
  const cols = showIn ? 12 : 11;
  const v = d?.validation;

  return (
    <>
      <header className="page-head">
        <div>
          <div className="row"><h1>Top {n} tiềm năng</h1><LightBadge light={d?.light} /></div>
          <p>Các mã đủ thanh khoản được chấm theo {FACTORS.map((f, i) => <span key={f.k} className="nowrap">{i ? (i === 2 ? " và " : ", ") : ""}<span className="sq" style={{ background: f.color, marginRight: 5 }} />{f.label.toLowerCase()}</span>)}.
            {" "}Hợp để chọn mã nắm 1–3 tháng, tự tính lại sau lần quét 15:30.</p>
        </div>
        <label className="field">Phiên
          <select id="session" className="btn" value={d?.date ?? ""} onChange={(e) => pick(e.target.value)} disabled={dates.length < 2}>
            {!d && <option value="">–</option>}
            {dates.map((x, i) => <option key={x} value={x}>{fullDate(x)}{i === 0 ? " (mới nhất)" : ""}</option>)}
          </select></label>
      </header>

      {d?.light === "red" && <div className="notice red"><Icon name="alert" size={19} />
        <span><b>Đèn đỏ:</b> luật app không mở lệnh mới. Danh sách chỉ để theo dõi, chờ đèn chuyển vàng hoặc xanh.</span></div>}
      {d?.light === "yellow" && <div className="notice yellow"><Icon name="alert" size={19} />
        <span><b>Đèn vàng:</b> luật app ẩn tín hiệu LPS và D sớm (backtest kỳ vọng âm ở đèn vàng); các mã đó có cảnh báo.</span></div>}
      {past && d && <div className="notice"><Icon name="clock" size={18} /><span>Đang xem phiên cũ {fullDate(d.date)}: điểm tính bằng dữ liệu tới phiên này.</span>
        <button className="btn sm" onClick={() => pick(dates[0])}>Về phiên mới nhất</button></div>}

      <section ref={tblBox} className="card stackv">
        <div className="row" style={{ gap: 10 }}>
          <div className="tabs" role="group" aria-label="Số mã">
            {[10, 20, 30].map((x) => <button key={x} className={n === x ? "on" : ""} onClick={() => pickN(x)}>Top {x}</button>)}
          </div>
          <div className="tabs" role="group" aria-label="So với">
            <span className="lbl">So với</span>
            <button className={vs === "prev" ? "on" : ""} onClick={() => setVs("prev")}>Phiên trước</button>
            <button className={vs === "week" ? "on" : ""} onClick={() => setVs("week")}>1 tuần trước</button>
          </div>
          <select id="setup" className="btn" value={setup} onChange={(e) => pickS(e.target.value)} style={{ width: 236 }} aria-label="Lọc theo điểm vào"
            title="Chỉ xếp hạng trong các điểm vào Wyckoff: Spring / chuẩn bị Spring (ST, sát đáy SC), sát trần (chờ SOS), vừa SOS phá trần, D-LPS">
            <option value="">Điểm vào: mọi mã</option>
            <option value={ALL4}>⭐ Cả 4 điểm vào đẹp ({d ? Object.values(d.n_setup).reduce((a, b) => a + b, 0) : "…"})</option>
            {Object.entries(d?.setups ?? { spring: "Spring / chuẩn bị Spring", near: "Sát trần", sos: "SOS phá trần", lps: "D-LPS" }).map(([k, v]) =>
              <option key={k} value={k}>{SETUP_ICON[k]} {v} ({d?.n_setup[k] ?? "…"})</option>)}
          </select>
          <label className="field">GT ≥ <input id="minliq" type="number" min={0} value={liqIn} onChange={(e) => setLiqIn(e.target.value)} style={{ width: 72 }} /> tỷ</label>
          <label className="field"><input id="onlybuy" type="checkbox" checked={onlyBuy} onChange={(e) => setOnlyBuy(e.target.checked)} />Chỉ mã có điểm mua</label>
          <span style={{ marginLeft: "auto" }} className="row">{loading && <span className="muted small">Đang tải…</span>}<FullButton full={full} onClick={toggleFull} /></span>
        </div>
        <div className="tbl pin">
          <table className="right compact">
            <thead>
              <tr>
                {th("Hạng")}{th("Mã")}{th("Điểm")}{FACTORS.map((f) => <Fragment key={f.k}>{th(f.label, "n")}</Fragment>)}
                {showIn && th("Trong top", "n")}{th("Pha")}{th("Vùng vào", "n")}{th("Cắt lỗ", "n")}{th("Lời/lỗ", "n")}{th("Nổi bật")}
              </tr>
            </thead>
            <tbody>
              {d?.rows.map((r, i) => {
                const warns = warnsOf(r, d.light);
                return <Fragment key={r.sym}>
                  <tr className={open === r.sym ? "on" : ""} style={{ cursor: "pointer" }} onClick={() => setOpen(open === r.sym ? null : r.sym)}
                    aria-expanded={open === r.sym}>
                    <td><span className="row" style={{ gap: 7, flexWrap: "nowrap" }}><b className={`rank${i < 3 ? " top" : ""}`}>{i + 1}</b><Move r={r} pos={i + 1} /></span></td>
                    <td title={r.name ?? ""}>
                      <Link href={`/symbol/${r.sym}${at}`} onClick={(e) => e.stopPropagation()}><b className="sym">{r.sym}</b></Link>
                      <span className={`num small ${chgTone(r.chg)}`} style={{ marginLeft: 8 }}>{pct(r.chg, 1)}</span>
                      <span className="sub2" style={{ maxWidth: 146, overflow: "hidden", textOverflow: "ellipsis" }}>{[r.icb_name, r.floor].filter(Boolean).join(" · ")}</span></td>
                    <td><div style={{ display: "grid", gap: 5 }}><b className="num" style={{ fontSize: 18, lineHeight: 1 }}>{r.total}%</b><Stack r={r} /></div></td>
                    {FACTORS.map((f, k) => (
                      <td key={f.k} className="n" title={r.factors[k]?.text}><div style={{ display: "grid", gap: 5, justifyItems: "end" }}>
                        {num(r.parts?.[f.k] ?? 0, 0)}<Bar v={r.parts?.[f.k] ?? 0} color={f.color} w={48} /></div></td>
                    ))}
                    {showIn && <td className="n">{r.in_top}/{r.in_top_of}<span className="sub2">phiên</span></td>}
                    <td><span className={`pill ${r.stage}`}>{r.tag}</span>
                      {r.setup && r.setup_label !== r.tag && <span className="sub2" title="Loại điểm vào Wyckoff"><Icon name={SETUP_ICO[r.setup] ?? "target"} size={12} /> {r.setup_label}</span>}</td>
                    <td className="n" title={(r.plan_kind ?? "") + (r.in_zone ? " · giá đang trong vùng vào" : "")}>{!r.entry_lo ? <span className="muted small" style={{ fontFamily: "var(--font)" }}>chưa có điểm mua</span>
                      : r.in_zone ? <span className="pill good num" style={{ fontSize: "1em" }}>{price(r.entry_lo)}–{price(r.entry_hi)}</span> : `${price(r.entry_lo)}–${price(r.entry_hi)}`}</td>
                    <td className={`n ${r.stop == null ? "muted" : "down"}`}>{price(r.stop)}</td>
                    <td className={`n ${(r.rr ?? 0) >= 2 ? "up" : ""}`}>{r.rr != null ? num(r.rr, 1) : "–"}</td>
                    <td style={{ whiteSpace: "normal", minWidth: 164, fontSize: 13.5, lineHeight: 1.4 }}>
                      <span title={r.highlights.map((h) => h.text).join("\n")}>{r.highlights.map((h) => h.label).join(", ") || <span className="muted">–</span>}</span>
                      {warns.length > 0 && <span className="down" style={{ display: "block" }} title={warns.map((w) => `${w.label}: ${w.text}`).join("\n")}><Icon name="alert" size={13} /> {warns.map((w) => w.label).join(", ")}</span>}</td>
                  </tr>
                  {open === r.sym && <tr className="on detail"><td colSpan={cols}><Detail r={r} at={at} light={d.light} /></td></tr>}
                </Fragment>;
              })}
              {d && d.rows.length === 0 && <tr><td colSpan={cols} className="muted">Không có mã nào thỏa bộ lọc.</td></tr>}
            </tbody>
          </table>
        </div>
        {d && d.compare.date && d.dropped.length > 0 && <p>
          <span className="muted">Rời top so với {day(d.compare.date)}:</span>{" "}
          {d.dropped.map((x, i) => <span key={x.sym}>{i ? " · " : ""}<Link href={`/symbol/${x.sym}${at}`}><b>{x.sym}</b></Link>{" "}
            <span className="muted">({x.reason ?? `nay #${x.pos}, ${x.total}%`})</span></span>)}</p>}
        {d && <p className="muted small">
          Bấm một dòng để xem chi tiết điểm. {d.n_liquid} mã GT ≥ {num(d.min_liq)} tỷ, {d.n_pool} mã được xếp (trừ nhóm {d.exclude.join(", ")}), trong đó {d.n_eligible} mã có điểm mua
          {d.compare.date ? `; so với phiên ${day(d.compare.date)}` : "; chưa có phiên trước để so sánh"}.</p>}
        {d && d.setup.length > 0 && <Note title="Đang lọc điểm vào" lead={`${d.setup.map((k) => d.setups[k]).join(", ")}.`}>
          <p>Mã Spring ở Pha B/C / dưới hỗ trợ được chấm theo thang của nhóm được xếp.
            Kiểm chứng 2019–2026 (top 10 trong 4 điểm vào, vượt TB thị trường mỗi 20 phiên): +0,71% / +0,98% (2019–23 / 2024–26).
            Theo nhóm: sát trần và SOS phá trần tốt hơn TB ở cả hai giai đoạn; Spring và D-LPS đứng riêng thì không hơn TB.
            Giữ khoảng 3 tháng như Sổ Top 10 thì xếp mọi mã tốt hơn chỉ xếp 4 điểm vào (+18,4% so với +12,0% mỗi năm).</p></Note>}
      </section>

      <TopBookCard />

      <section className="card stackv">
        <h2>Kiểm chứng lịch sử</h2>
        {!v ? <Empty icon="book">Máy này chưa chạy kiểm chứng. Chạy <code>python -m app.rank_bt</code> trong thư mục backend (khoảng 1 phút).</Empty> : <>
          <p className="lead">{summary(v.rows)}</p>
          <div className="tbl pin">
            <table className="right compact" style={{ minWidth: 820 }}>
              <thead><tr>
                <th>Giai đoạn</th><th className="n">Số tháng</th>
                <th className="n" title="Lợi nhuận TB 20 phiên của top N đầu mỗi tháng (mua giá mở cửa phiên sau)"><span className="tip">Top {v.rows[0]?.top_n}</span></th>
                <th className="n" title="Lợi nhuận TB của nhóm được xếp (mã đủ thanh khoản trừ B/C, SOS hỏng, dưới hỗ trợ)"><span className="tip">Nhóm được xếp</span></th>
                <th className="n" title="Lợi nhuận TB của mọi mã GT ≥ 10 tỷ"><span className="tip">Đủ thanh khoản</span></th>
                <th className="n">VNINDEX</th>
                <th className="n" title="% số tháng top thắng TB mọi mã đủ thanh khoản"><span className="tip">Top thắng</span></th>
                <th className="n" title="% lượt chọn của top có lời sau 20 phiên"><span className="tip">Lượt có lời</span></th>
                <th className="n" title="IC: tương quan hạng (Spearman) giữa điểm và lợi nhuận 20 phiên sau trong nhóm được xếp, TB các tháng. > 0,05 là có ích, ≈ 0 là không dự báo được."><span className="tip">IC tổng</span></th>
                <th className="n">IC cung cạn</th><th className="n">IC biến động</th><th className="n">IC sẵn sàng</th>
              </tr></thead>
              <tbody>
                {v.rows.map((x) => (
                  <tr key={x.period}>
                    <td style={{ fontWeight: 600 }}>{x.period}</td><td className="n">{x.months}</td>
                    <td className={`n ${(x.top_ret ?? 0) > (x.liq_ret ?? 0) ? "up" : "down"}`} style={{ fontWeight: 600 }}>{pct(x.top_ret, 2)}</td>
                    <td className="n">{pct(x.elig_ret, 2)}</td><td className="n">{pct(x.liq_ret, 2)}</td><td className="n">{pct(x.vni_ret, 2)}</td>
                    <td className="n">{num(x.beat_pct, 0)}%</td><td className="n">{num(x.top_win, 0)}%</td>
                    <td className="n">{num(x.ic, 3)}</td><td className="n">{num(x.ic_w, 3)}</td><td className="n">{num(x.ic_t, 3)}</td><td className="n">{num(x.ic_f, 3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Note title="Cách đọc kiểm chứng" lead={`Lợi nhuận %/${v.rows[0]?.hold} phiên, chưa trừ phí. Cập nhật ${fullDate(v.updated)}.`}>
            <p>Tự chạy lại mỗi thứ 6 · chỉ có mã đang niêm yết (kết quả có thể đẹp hơn thực tế) · phí + thuế + trượt giá khoảng 1% mỗi lần mua–bán,
              nên không đổi danh sách liên tục.</p></Note>
        </>}
      </section>

      <details className="card">
        <summary style={{ fontWeight: 600 }}>Cách chấm điểm</summary>
        <div className="stackv" style={{ marginTop: 12, fontSize: 14.5, maxWidth: "100ch" }}>
          <p><b>Điểm xếp hạng (từ 28/11/2026).</b> Mỗi phiên, các mã đủ thanh khoản trừ nhóm B/C (đang chờ),
            SOS hỏng và dưới hỗ trợ được so với nhau theo 3 thành phần; mỗi thành phần là % số mã mà mã này hơn (0–100), điểm % là trung bình 3 thành phần:</p>
          <p>• <b>Cung cạn</b>: KL TB 10 phiên chia KL TB 60 phiên, càng thấp càng tốt (người bán cạn dần, đúng tinh thần Wyckoff).
            <br />• <b>Biến động thấp</b>: độ dao động giá ngày trong 20 phiên, càng thấp càng tốt.
            <br />• <b>Điểm sẵn sàng</b> của kế hoạch Wyckoff, càng cao càng tốt (chưa có kế hoạch tính 50).</p>
          <p>Cách chấm này được chọn sau khi đo riêng từng tiêu chí trên lịch sử 2019–2026: 3 thành phần trên và việc loại nhóm
            B/C · SOS hỏng · dưới hỗ trợ cho kết quả cùng chiều ở cả hai giai đoạn; RSI, MACD, khối ngoại, lời/lỗ của kế hoạch thì đổi chiều
            hoặc ngược chiều nên không tính. Danh sách có thể gồm mã chưa có điểm mua (vd đang tăng Pha E): khi đó chờ nhịp lùi theo kế hoạch.</p>
          <p className="muted" style={{ fontWeight: 600 }}>Tham khảo – công thức cũ (3 mục, mỗi mục 1/3): vẫn hiện trong phần chi tiết
            mỗi mã và được lưu mỗi phiên để đối chứng, không tính vào thứ hạng:</p>
          <p><b>1. Wyckoff.</b> Pha: Pha D ở LPS 40, D sớm 36, LPS chưa chắc 34, vừa SOS 30, sát trần 28,
            Pha B/C 18 (+12 nếu có Spring trong 15 phiên, +6 nếu có ST), dưới hỗ trợ 8–12, Pha E 10, SOS hỏng 6, mới tạo đáy 4.
            Điểm sẵn sàng: ≥ 80 được 20, 70–79 được 16, 60–69 được 12, dưới 60 chỉ 4 (backtest: R TB âm).
            Giá trong vùng vào 15, dưới vùng nhưng trên cắt lỗ 10, trên vùng ≤ 3% được 6. Lời/lỗ ≥ 3 được 15, ≥ 2 được 10, ≥ 1,5 được 5.
            Dư địa tới mục tiêu chính ≥ 25% được 10, ≥ 15% được 7, ≥ 8% được 4. Trừ 8 nếu có chuỗi đỉnh hạ, trừ 10 nếu đang có vùng phân phối.</p>
          <p><b>2. Kỹ thuật & Cơ bản</b> (5 phần × 20). RSI 14: 50–65 là 20, 65–75 là 14, 45–50 là 12, 35–45 là 8,
            trên 75 là 6, dưới 35 là 4. MACD: trên đường tín hiệu 8, histogram tăng 6, trên 0 được 6. MCDX: tay to bắt đầu vào 20,
            dẫn dắt 18, có mặt 12, giảm 7, chỉ đầu cơ 5, rút/không có 0. Ichimoku: trên mây 8 (trong mây 4), Tenkan &gt; Kijun 6,
            mây phía trước xanh 3, giá trên giá 26 phiên trước 3. BCTC: lãi 4 quý, tăng trưởng, ROE, biên lãi, nợ vay/VCSH
            (cùng ngưỡng thẻ Cơ bản; tốt = 1, trung bình = ½), không tính P/E vì không có số liệu theo từng thời điểm.</p>
          <p><b>3. Dòng tiền</b> (khối ngoại 50 + tự doanh 50): mua ròng 20 phiên so với giá trị giao dịch 20 phiên.
            Khối ngoại ±10% đạt tối đa/tối thiểu, tự doanh ±3%; không mua không bán = 25. Thiếu dữ liệu tính trung tính 25.
            Tự doanh tải lúc quét, chấp nhận trễ tối đa 2 phiên.</p>
          <p className="muted">Đây là bảng xếp hạng tham khảo, không phải luật mua mới: tín hiệu, luật ẩn theo đèn và
            kế hoạch giao dịch không đổi. Không phải khuyến nghị đầu tư.</p>
        </div>
      </details>
    </>
  );
}
