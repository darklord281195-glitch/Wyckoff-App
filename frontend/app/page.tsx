"use client";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import SectorCard from "@/components/SectorCard";
import IntradayCard from "@/components/IntradayCard";
import MarketBoard from "@/components/MarketBoard";
import SignalList from "@/components/SignalList";
import { chgTone, Empty, FullButton, Icon, Note, signTone } from "@/components/ui";
import { api, Market, Row, Signal, GROUP_LABEL, STAGE_LABEL, fullDate, num, pct, price } from "@/lib/api";

type SortKey = "sym" | "sector" | "stage" | "chg" | "rs20" | "rs60" | "liq" | "dist" | "ready" | "rr" | "fx10" | "banker";
/** trạng thái MCDX (cùng nhãn với backend core/mcdx.py STATES), xếp từ tốt tới xấu */
const BANKER_STATES: [string, string][] = [
  ["Tay to bắt đầu vào", "🟢"], ["Tay to dẫn dắt", "🟢"], ["Tay to có mặt", "⚪"], ["Tay to giảm", "🟡"],
  ["Chỉ có đầu cơ", "🟡"], ["Tay to rút ở vùng cao", "🔴"], ["Chưa ai kéo", "🔴"],
];

/** Giải thích từng cột (hiện khi rê chuột vào tên cột) */
const TIPS: Record<string, string> = {
  "Mã": "Mã cổ phiếu, sàn niêm yết và tên công ty.",
  "Ngành": "Ngành ICB của mã. Bấm tên ngành để lọc bảng theo ngành đó (giống ô chọn Ngành ICB).",
  "Pha": "Pha Wyckoff hiện tại. B/C: đang tích lũy trong vùng; sát trần: giá cách cận trên vùng ≤ 6%; D: đã bứt khỏi vùng (SOS); dưới hỗ trợ: thủng đáy vùng. Dòng nhỏ là sự kiện gần nhất (ST, Spring…); dấu * = đợt giảm trước đó yếu.",
  "Giá": "Giá đóng cửa phiên quét gần nhất (đồng).",
  "%": "Thay đổi giá so với phiên trước. Màu như bảng điện: tím = trần, xanh lá = tăng, vàng = đứng giá, đỏ = giảm, xanh lơ = sàn.",
  "Điểm": "Điểm sẵn sàng tăng 0–100 của vùng tích lũy (phát hiện sớm, trước khi bứt lên), cộng từ 5 phần, mỗi phần tối đa 20:\n• Cung cạn: KL 10 phiên gần nhất so với KL quanh đáy SC (≤ 50% = 20)\n• Đáy nâng dần (12) + có Spring KL thấp (8)\n• Vị trí trong vùng: ở 3/4 trên = 20, nửa trên = 10\n• RS: mạnh hơn VNINDEX 20 phiên (10) và 60 phiên (10)\n• Độ dài vùng tích lũy: ≥ 40 phiên = 20, ≥ 25 = 10\nTừ 70 điểm và cách trần ≤ 8% thì được đánh dấu 'sớm'. Điểm cao chưa phải tín hiệu mua: vẫn chờ điểm vào của kế hoạch.",
  "Vùng vào": "Vùng giá mua theo kế hoạch giao dịch. Nền xanh = giá hiện tại đang nằm trong vùng. Mua trên vùng = mua đuổi.",
  "Cắt lỗ": "Giá cắt lỗ của kế hoạch: thủng mức này thì kịch bản sai, bán.",
  "Lời/lỗ": "Tỷ lệ lời/lỗ = (mục tiêu Nhân–Quả − giá vào) / (giá vào − cắt lỗ). Dưới 2 thì kế hoạch không mua.",
  "So trần": "Khoảng cách từ giá hiện tại tới trần vùng tích lũy (đỉnh AR, kháng cự). −10% nghĩa là còn 10% nữa mới chạm trần; số dương là đã vượt trần. Thanh nhỏ: phần đậm = vùng từ đáy tới trần, chấm = giá.",
  "RS20": "Sức mạnh tương đối 20 phiên: % tăng giảm của mã trừ % của VNINDEX trong 20 phiên. Dương = khỏe hơn thị trường.",
  "RS60": "Sức mạnh tương đối 60 phiên (khoảng 3 tháng), cách tính như RS20.",
  "GT (tỷ)": "Giá trị giao dịch trung bình 20 phiên, tỷ đồng/ngày. Dưới 10 tỷ: khó mua bán khối lượng lớn, trượt giá cao.",
  "NN 10p": "Khối ngoại mua ròng (+) / bán ròng (−) cộng dồn 10 phiên gần nhất, tỷ đồng.",
  "Banker": "MCDX Plus: phần cột đỏ ('tay to', RSI 50 phiên) theo % cột, ▲▼ là tăng/giảm so với 5 phiên trước, dòng dưới là trạng thái. 0% = xu hướng dài hạn chưa tăng. Chỉ để tham khảo, không phải dòng tiền thật. '–': lần quét cuối chưa có số liệu MCDX.",
  "Ghi chú": "Diễn biến gần đây: bật/lùi bao nhiêu % từ đáy/đỉnh nào, KL lùi lớn, chuỗi đỉnh hạ (cầu yếu) và mức giá phá chuỗi.",
};

const isEarly = (r: Row) => (r.stage === "BC" || r.stage === "near") && (r.ready ?? 0) >= 70 && (r.dist ?? -99) >= -8;
const inStage = (r: Row, stage: string) => stage === "all" || (stage === "early" ? isEarly(r) || r.tag === "D sớm"
  : stage === "zone" ? !!r.in_zone : stage === "spring" ? r.test === "Spring"
  : stage === "test" ? r.test === "ST"
  : stage === "nearsc" ? r.sc != null && Math.abs(r.sc) <= 5 && !r.test : r.stage === stage);
const STAGE_ORDER: Record<string, number> = { D: 0, near: 1, E: 2, BC: 3, below: 4, failed: 5, new: 6 };
const BANKER_TONE: Record<string, string> = { good: "up", bad: "down", warn: "warn", info: "muted" };

/** Vị trí giá so với vùng đáy–trần: vùng chiếm khoảng giữa thanh, ngoài vùng thì chấm nằm ngoài. */
function Gauge({ r }: { r: Row }) {
  const s = r.sup, t = r.res;
  if (s == null || t == null || t <= s) return null;
  const x = 18 + ((r.c - s) / (t - s)) * 64;
  return <span className="gauge" aria-hidden><i style={{ left: "18%", right: "18%" }} /><b style={{ left: `${Math.max(4, Math.min(96, x))}%` }} /></span>;
}

export default function Home() {
  const [market, setMarket] = useState<Market | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [date, setDate] = useState<string | null>(null);
  const [sigs, setSigs] = useState<Signal[]>([]);
  const [group, setGroup] = useState("all");
  const [sectorList, setSectorList] = useState<Record<string, string>>({});
  const [stage, setStage] = useState("all");
  const [fg, setFg] = useState(false);            // chỉ mã cơ bản tốt
  const [bk, setBk] = useState("");                // lọc trạng thái MCDX: "" = tất cả, "has" = có đỏ, còn lại = nhãn
  const [minLiq, setMinLiq] = useState(10);
  const [q, setQ] = useState("");                 // tìm mã: lọc theo tiền tố, Enter mở trang mã
  // phóng to bảng toàn màn hình (Fullscreen API); Esc để thoát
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
  };
  const router = useRouter();
  const [sort, setSort] = useState<{ k: SortKey; desc: boolean }>({ k: "stage", desc: false });
  const [err, setErr] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [dates, setDates] = useState<string[]>([]);   // các phiên đã quét, mới nhất trước
  const [sel, setSel] = useState<string>("");          // phiên đang xem; "" = mới nhất (lưu ở URL ?date=)
  const old = !!sel && sel !== dates[0];

  const load = (d = sel) => {
    const qd = d ? "date=" + d : "";
    return Promise.all([
      api<Market>("/api/market?" + qd),
      api<{ date: string; rows: Row[]; sectors: Record<string, string> }>("/api/scan/latest?" + qd),
      api<Signal[]>("/api/signals?days=0" + (d ? "&until=" + d : "")),
      api<string[]>("/api/scan/dates"),
    ])
      .then(([m, s, g, ds]) => {
        setMarket(m); setRows(s.rows); setDate(s.date); setSigs(g); setSectorList(s.sectors ?? {}); setDates(ds); setErr(null);
      })
      .catch((e) => setErr(String(e)));
  };

  // đổi phiên: ghi vào URL (?date=) để tải lại / chia sẻ link vẫn đúng phiên
  const pick = (d: string) => {
    const v = d === dates[0] ? "" : d;
    setSel(v); load(v);
    router.replace(v ? "/?date=" + v : "/", { scroll: false });
  };

  useEffect(() => {
    const d = new URLSearchParams(window.location.search).get("date") ?? "";
    setSel(d); load(d);
  }, []);
  const at = old ? "?at=" + sel : "";

  const rescan = async () => {
    setScanning(true);
    try { await api("/api/scan/run?dry_run=true", { method: "POST" }); }
    catch (e) { setScanning(false); window.alert(String(e)); return; }
    const t = setInterval(async () => {
      const s = await api<{ running: boolean }>("/api/scan/status");
      if (!s.running) { clearInterval(t); setScanning(false); load(""); }
    }, 4000);
  };

  /** ngành ICB của mã (rỗng nếu chưa có trong danh sách niêm yết) */
  const secOf = (r: Row) => sectorList[r.groups.find((g) => g.startsWith("icb:")) ?? ""] ?? "";
  const view = useMemo(() => {
    const v = q ? rows.filter((r) => r.sym.startsWith(q)) : rows.filter((r) =>   // đang tìm mã: bỏ qua các bộ lọc khác
      (group === "all" || r.groups.includes(group)) && inStage(r, stage) && r.liq >= minLiq &&
      (!bk || (bk === "has" ? (r.banker ?? 0) > 0 : r.banker_label === bk)) && (!fg || !!r.fund_good));
    const val = (r: Row): number | string =>
      sort.k === "sym" ? r.sym : sort.k === "sector" ? (secOf(r) || "￿") + r.sym : sort.k === "stage" ? STAGE_ORDER[r.stage] * 1000 - (r.rs20 ?? -99) : (r[sort.k] ?? -1e9);
    return v.sort((a, b) => {
      const x = val(a), y = val(b);
      const c = x < y ? -1 : x > y ? 1 : 0;
      return sort.desc ? -c : c;
    });
  }, [rows, group, stage, minLiq, sort, q, sectorList, bk, fg]);

  const filtered = group !== "all" || stage !== "all" || !!bk || fg || !!q || minLiq !== 10;
  const clear = () => { setGroup("all"); setStage("all"); setBk(""); setFg(false); setQ(""); setMinLiq(10); };
  const toTable = () => tblBox.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  // ô số trên bảng điện: bấm để lọc bảng đúng nhóm đó (bấm lại để bỏ lọc)
  const quick = (s: string, l: string, hint: string) => ({ v: rows.filter((r) => r.liq >= minLiq && inStage(r, s)).length, l, hint, on: stage === s,
    go: () => { const off = stage === s; clear(); setMinLiq(minLiq); setStage(off ? "all" : s); if (!off) toTable(); } });
  const stats = [
    { v: sigs.length, l: "tín hiệu phiên này", hint: "Xem danh sách tín hiệu", go: () => document.getElementById("tin-hieu")?.scrollIntoView({ behavior: "smooth", block: "start" }) },
    quick("zone", "mã đang trong vùng vào", "Lọc bảng: giá đang nằm trong vùng mua của kế hoạch"),
    quick("early", "mã tiềm năng sớm", "Lọc bảng: điểm sẵn sàng ≥ 70 và sát trần, hoặc vừa vào Pha D sớm"),
  ];

  const th = (k: SortKey, label: string, n = false) => (
    <th className={`sort${n ? " n" : ""}`} title={TIPS[label] + "\n(Bấm để sắp xếp)"} aria-sort={sort.k === k ? (sort.desc ? "descending" : "ascending") : undefined}
      onClick={() => setSort((s) => ({ k, desc: s.k === k ? !s.desc : k !== "sym" && k !== "stage" && k !== "sector" }))}>
      <span className="tip">{label}</span>{sort.k === k && <span className="arr">{sort.desc ? "▼" : "▲"}</span>}
    </th>
  );
  const plain = (label: string, n = false) => (
    <th className={n ? "n" : undefined} title={TIPS[label]}><span className="tip">{label}</span></th>
  );

  if (err) return <div className="card">Không kết nối được backend ({err}). Hãy chạy <code>scripts\start.bat</code>.</div>;

  return (
    <>
      <MarketBoard market={market} date={date} dates={dates} old={old} scanning={scanning} onPick={pick} onRescan={rescan} stats={stats} />

      {old && date && <div className="notice"><Icon name="clock" size={18} />
        <span>Đang xem phiên cũ {fullDate(date)}: bảng, đèn và tín hiệu là kết quả quét của phiên này.</span>
        <button className="btn sm" onClick={() => pick(dates[0])}>Về phiên mới nhất</button>
      </div>}

      {!old && <IntradayCard />}

      <div className="cols eq home">
        <section className="card stackv" id="tin-hieu">
          <div className="head"><h2>Tín hiệu phiên {date ? fullDate(date) : ""}</h2></div>
          {sigs.length === 0 ? <Empty>Phiên này không có tín hiệu nào.{market?.light === "red" && " Khi đèn đỏ, app ẩn mọi tín hiệu mua."}</Empty>
            : <div><SignalList sigs={sigs} at={at} /></div>}
        </section>
        <SectorCard date={date} active={group} onPick={(g) => { setGroup(g); if (g !== "all") toTable(); }} />
      </div>

      <section ref={tblBox} className="card stackv">
        <div className="head">
          <h2>Bảng mã</h2><span className="sub">{view.length}/{rows.length} mã</span>
          {filtered && <button className="btn sm" onClick={clear}><Icon name="x" size={14} />Bỏ lọc</button>}
          <div className="tools">
            <div className="tabs scroll-x">
              {["all", ...Object.keys(GROUP_LABEL)].map((g) => (
                <button key={g} className={group === g ? "on" : ""} onClick={() => setGroup(g)}>
                  {g === "all" ? "Tất cả" : GROUP_LABEL[g]}
                </button>
              ))}
            </div>
            <FullButton full={full} onClick={toggleFull} />
          </div>
        </div>
        <div className="filters one">
          <form className="search wide" style={{ width: 170 }} onSubmit={(e) => { e.preventDefault(); if (q) router.push(`/symbol/${q}${at}`); }}>
            <Icon name="search" />
            <input id="search" type="search" placeholder="Tìm mã" title="Gõ mã để lọc bảng, Enter để mở trang mã" value={q} autoComplete="off"
              aria-label="Tìm mã cổ phiếu" maxLength={10} onChange={(e) => setQ(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))} />
          </form>
          <select id="sector" className="btn" style={{ width: 190 }} aria-label="Lọc theo ngành ICB" value={group.startsWith("icb:") ? group : ""}
            onChange={(e) => setGroup(e.target.value || "all")}>
            <option value="">Mọi ngành ICB</option>
            {Object.entries(sectorList).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select id="stage" value={stage} onChange={(e) => setStage(e.target.value)} className="btn" style={{ width: 215 }} aria-label="Lọc theo pha">
            <option value="all">Mọi pha</option>
            <option value="early">🔭 Tiềm năng sớm</option>
            <option value="zone">🎯 Đang trong vùng vào</option>
            <option value="spring">🌱 Spring: thủng đáy rồi đóng lại trên (15 phiên)</option>
            <option value="test">🌱 ST về đáy, chưa Spring (15 phiên)</option>
            <option value="nearsc">⏳ Sát đáy SC ±5%, chưa test (chờ Spring)</option>
            {Object.entries(STAGE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select id="banker" value={bk} onChange={(e) => setBk(e.target.value)} className="btn" style={{ width: 215 }} aria-label="Lọc theo trạng thái Banker"
            title="Lọc theo trạng thái MCDX Plus (cột Banker). Số trong ngoặc = số mã ở phiên này (chưa tính các bộ lọc khác).">
            <option value="">Mọi trạng thái Banker</option>
            <option value="has">🟥 Có tay to (đỏ &gt; 0) ({rows.filter((r) => (r.banker ?? 0) > 0).length})</option>
            {BANKER_STATES.map(([l, icon]) => <option key={l} value={l}>{icon} {l} ({rows.filter((r) => r.banker_label === l).length})</option>)}
          </select>
          <select id="fund" value={fg ? "good" : ""} onChange={(e) => setFg(!!e.target.value)} className="btn" style={{ width: 180 }} aria-label="Lọc theo cơ bản"
            title="Cơ bản tốt: có lãi, lãi 4 quý tăng ≥ 15% so với năm trước, ROE ≥ 15%, nợ vay ≤ 1,5 lần vốn chủ (ngưỡng Tốt của thẻ Cơ bản; không xét P/E). Chỉ để hiểu doanh nghiệp, không phải điều kiện mua.">
            <option value="">Mọi cơ bản</option>
            <option value="good">💎 Cơ bản tốt ({rows.filter((r) => r.fund_good).length})</option>
          </select>
          <label className="field">GT ≥ <input id="minliq" type="number" value={minLiq} onChange={(e) => setMinLiq(+e.target.value)} style={{ width: 72 }} /> tỷ</label>
        </div>
        <div className="tbl fixed pin">
          <table className="right">
            <thead>
              <tr>
                {th("sym", "Mã")}{th("banker", "Banker", true)}{th("sector", "Ngành")}{th("stage", "Pha")}{plain("Giá", true)}{th("chg", "%", true)}{th("ready", "Điểm", true)}
                {plain("Vùng vào", true)}{plain("Cắt lỗ", true)}{th("rr", "Lời/lỗ", true)}
                {th("dist", "So trần", true)}{th("rs20", "RS20", true)}{th("rs60", "RS60", true)}{th("liq", "GT (tỷ)", true)}{th("fx10", "NN 10p", true)}{plain("Ghi chú")}
              </tr>
            </thead>
            <tbody>
              {view.map((r) => (
                <tr key={r.sym}>
                  <td title={r.name ?? ""}><Link href={`/symbol/${r.sym}${at}`}><b className="sym">{r.sym}</b></Link>
                    <span className="sub2" style={{ maxWidth: 124, overflow: "hidden", textOverflow: "ellipsis" }}>{[r.floor, r.name].filter(Boolean).join(" · ")}</span></td>
                  <td className="n" title="MCDX Plus: % cột của banker (đỏ); mũi tên = thay đổi 5 phiên"
                    style={{ color: r.banker == null ? "var(--muted)" : r.banker >= 50 ? "var(--down)" : undefined, fontWeight: (r.banker ?? 0) >= 50 ? 600 : 400 }}>
                    {r.banker == null ? "–" : num(r.banker, 0) + "%"}
                    {r.banker_chg5 ? <span className={r.banker_chg5 > 0 ? "up" : "down"} style={{ fontSize: 10.5 }}> {r.banker_chg5 > 0 ? "▲" : "▼"}</span> : null}
                    {r.banker_label && <span className={`sub2 ${BANKER_TONE[r.banker_tone ?? "info"]}`}>{r.banker_label}</span>}</td>
                  <td style={{ maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", fontSize: 13.5 }} className="muted">
                    {secOf(r) ? <button className="link-btn" onClick={() => setGroup(r.groups.find((g) => g.startsWith("icb:"))!)} title={`${secOf(r)} · bấm để lọc ngành này`}>{secOf(r)}</button> : "–"}</td>
                  <td><span className={`pill ${r.stage}`}>{r.tag}</span>{r.weak_drop ? <span className="muted" title="Đợt giảm trước đó dưới 20%"> *</span> : null}
                    {r.test && <span className="sub2" title={r.test === "Spring" ? "Thủng đáy thấp nhất trước đó rồi đóng cửa lại trên đáy vùng (Pha C) trong 15 phiên" : "Quay về chạm/gần đáy vùng nhưng không thủng đáy cũ (ST) trong 15 phiên"}>
                      <Icon name="sprout" size={12} /> {r.test}</span>}
                    {stage === "nearsc" && r.sc != null && <span className="sub2" title="KL < 1 lần TB20 khi thủng/chạm đáy là dấu hiệu Spring thật; KL ≥ 1,5 lần mà đóng dưới đáy là gãy thật">
                      SC {pct(r.sc)} · KL x{num(r.vx, 1)}</span>}</td>
                  <td className="n" style={{ fontWeight: 600 }}>{price(r.c)}</td>
                  <td className={`n ${chgTone(r.chg, r.limit)}`} title={r.limit === "up" ? "Đóng cửa giá trần" : r.limit === "dn" ? "Đóng cửa giá sàn" : undefined}>{pct(r.chg, 2)}</td>
                  <td className="n" style={{ fontWeight: (r.ready ?? 0) >= 70 ? 600 : 400 }}>{num(r.ready)}
                    {r.ready != null && <span className="meter" style={{ display: "block", width: 38, height: 4, margin: "3px 0 0 auto" }}>
                      <span style={{ display: "block", height: "100%", width: `${r.ready}%`, borderRadius: 4, background: r.ready >= 70 ? "var(--accent)" : "color-mix(in srgb, var(--muted) 55%, transparent)" }} /></span>}</td>
                  <td className="n" title={(r.plan_kind ?? "") + (r.in_zone ? " · giá đang trong vùng vào" : "")}>
                    {r.entry_lo ? r.in_zone ? <span className="pill good num" style={{ fontSize: "1em" }}>{price(r.entry_lo)}–{price(r.entry_hi)}</span>
                      : `${price(r.entry_lo)}–${price(r.entry_hi)}` : <span className="muted">–</span>}</td>
                  <td className={`n ${r.stop == null ? "muted" : "down"}`}>{price(r.stop)}</td>
                  <td className={`n ${(r.rr ?? 0) >= 2 ? "up" : ""}`}>{r.rr != null ? num(r.rr, 1) : "–"}</td>
                  <td className="n">{pct(r.dist)}<span style={{ display: "block", lineHeight: 0, marginTop: 6 }}><Gauge r={r} /></span></td>
                  <td className={`n ${signTone(r.rs20)}`}>{pct(r.rs20)}</td>
                  <td className={`n ${signTone(r.rs60)}`}>{pct(r.rs60)}</td>
                  <td className="n">{num(r.liq)}</td>
                  <td className={`n ${signTone(r.fx10)}`}>{r.fx10 == null ? "–" : (r.fx10 > 0 ? "+" : "") + num(r.fx10, 1)}</td>
                  <td className="muted" style={{ whiteSpace: "normal", minWidth: 230, fontSize: 13.5, lineHeight: 1.4 }}>{r.extra}</td>
                </tr>
              ))}
              {rows.length > 0 && view.length === 0 && <tr><td colSpan={16} className="muted">Không có mã nào thỏa bộ lọc.</td></tr>}
            </tbody>
          </table>
        </div>
        <Note title="Cách đọc bảng" lead="Rê chuột vào tên cột để xem giải thích, bấm để sắp xếp.">
          <p>Điểm = mức sẵn sàng tăng 0–100 · Vùng vào nền xanh = giá đang trong vùng · Lời/lỗ tính tới mục tiêu Nhân–Quả · RS = chênh lệch % so với VNINDEX ·
            So trần = khoảng cách tới trần (AR), chấm trên thanh là vị trí giá so với vùng · NN 10p = khối ngoại mua ròng 10 phiên, tỷ đồng ·
            Banker = MCDX Plus, % cột của “tay to” (RSI 50 phiên tách tầng; ▲▼ so với 5 phiên trước) · * = đợt giảm trước đó yếu.</p>
        </Note>
      </section>
    </>
  );
}
