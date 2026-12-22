"use client";
import Link from "next/link";
import dynamic from "next/dynamic";
import { use, useEffect, useState } from "react";
import { api, SymbolData, type Analysis, GROUP_LABEL, day, fullDate, idxText, num, pct, price } from "@/lib/api";

const WyckoffChart = dynamic(() => import("@/components/WyckoffChart"), { ssr: false });
import PlanCard from "@/components/PlanCard";
import ForeignCard from "@/components/ForeignCard";
import FundamentalsCard from "@/components/FundamentalsCard";
import SymbolSearch from "@/components/SymbolSearch";
import SubNav from "@/components/SubNav";
import PreBuyCheck from "@/components/PreBuyCheck";
import TradesCard from "@/components/TradesCard";
import MarketReviewCard from "@/components/MarketReviewCard";
import WyckoffSchematic, { WYCKOFF_NOTES, DIST_NOTES } from "@/components/WyckoffSchematic";
import { chgTone, Empty, Icon, signTone, Stat, Stats } from "@/components/ui";

const STAGE_HINT: Record<string, string> = {
  "D-LPS": "Đang lùi với KL thấp sau SOS: vùng mua LPS. Đặt cắt lỗ dưới mốc Hỏng.",
  "D-LPS?": "Đang lùi nhưng KL chưa cạn: chờ KL giảm hẳn rồi mới tính.",
  "D-SOS": "Vừa bật lên sau SOS: không đuổi giá, chờ Backup/LPS về gần trần cũ.",
  "D sớm": "Bật từ Spring/ST lên sát trần: chờ vượt trần với KL lớn (SOS).",
  "sát trần": "Chưa có SOS: theo dõi phiên vượt trần với KL ≥ 1,5 lần TB20.",
  "E?": "Đã chạy xa trần (Pha E?): không mua đuổi, chờ nền tái tích lũy.",
  "SOS hỏng": "Vượt trần rồi rơi sâu lại vào vùng: cấu trúc yếu.",
  "B/C": "Đang trong vùng (Pha B/C): chưa có điểm mua theo Wyckoff.",
  "dưới hỗ trợ": "Giá đóng cửa dưới đáy vùng: chưa mua. Chờ phiên đóng cửa trở lại trên hỗ trợ với KL thấp (Spring).",
};

/** Vị trí A–E trong chu kỳ Wyckoff (backend classify); mẫu phân phối tô đỏ. */
function Phases({ a }: { a: Analysis }) {
  const s = a.schema, at = "ABCDE".indexOf(s?.phase ?? "-");
  if (!s?.phase || at < 0) return null;
  const dist = /^(dist|redist)/.test(s.variant ?? "");
  return (
    <span className={`phases${dist ? " dist" : ""}`} title={s.title} role="img" aria-label={`Pha ${s.phase}: ${s.title}`}>
      {[..."ABCDE"].map((p, i) => <i key={p} className={i === at ? "on" : i < at ? "past" : ""}>{p}</i>)}
    </span>
  );
}

/** Hàng thông số ngay dưới tên mã: vùng, hỗ trợ / kháng cự, MA, RS, khối lượng, vị trí 52 tuần. */
function KeyStats({ a, u }: { a: Analysis; u: "pt" | "k" }) {
  const lv = a.levels as { support?: number; resistance?: number; invalid?: number }, rg = a.range;
  const mas = ([["MA20", a.ma20], ["MA50", a.ma50], ["MA200", a.ma200]] as [string, number | null][]).filter((x) => x[1] != null);
  const above = mas.filter((x) => a.c >= x[1]!).map((x) => x[0]), under = mas.filter((x) => a.c < x[1]!).map((x) => x[0]);
  const pos = rg && rg.res > rg.sup ? ((a.c - rg.sup) / (rg.res - rg.sup)) * 100 : null;
  return (
    <Stats className="flow">
      <Stat label="Vùng SC–AR" sub={pos == null ? undefined : pos > 100 ? "giá đã vượt trần vùng" : pos < 0 ? "giá đang dưới đáy vùng" : `giá ở ${num(pos)}% vùng`}>
        {rg ? `${price(rg.sup, u)}–${price(rg.res, u)}` : "–"}</Stat>
      <Stat label="Hỗ trợ / kháng cự" sub={<>mốc hỏng <span className="num down">{price(lv.invalid, u)}</span></>}>{price(lv.support, u)} / {price(lv.resistance, u)}</Stat>
      <Stat label="MA20 / 50 / 200" sub={[above.length && `giá trên ${above.join(", ")}`, under.length && `dưới ${under.join(", ")}`].filter(Boolean).join(" · ")}>
        {price(a.ma20, u)} / {price(a.ma50, u)} / {price(a.ma200, u)}</Stat>
      {u === "k" && <Stat label="RS 5 / 20 / 60 phiên" sub="so với VNINDEX">
        <span className={signTone(a.rs5)}>{pct(a.rs5)}</span> / <span className={signTone(a.rs20)}>{pct(a.rs20)}</span> / <span className={signTone(a.rs60)}>{pct(a.rs60)}</span></Stat>}
      <Stat label="KL phiên cuối" sub={[a.vx && `x${num(a.vx, 1)} TB20`, u === "k" && `GT TB20 ${num(a.liq, a.liq < 10 ? 1 : 0)} tỷ/ngày`].filter(Boolean).join(" · ")}>{num(a.v, 2)} tr</Stat>
      <Stat label="Vị trí 52 tuần" hint="0% = thấp nhất 52 tuần, 100% = cao nhất" sub={<span className="meter" style={{ display: "block", height: 5, width: 96, marginTop: 7 }}>
        <span style={{ display: "block", height: "100%", width: `${a.pos52}%`, background: "var(--accent)", borderRadius: 3 }} /></span>}>{num(a.pos52)}%</Stat>
    </Stats>
  );
}

export default function SymbolPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = use(params);
  const [d, setD] = useState<SymbolData | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [at, setAt] = useState<string | null>(null);     // ngày đang xem (?at=); null = phiên mới nhất
  const [start, setStart] = useState<string | null>(null); // đầu khoảng chọn trên biểu đồ (?from=), cuối khoảng = at
  const [ready, setReady] = useState(false);              // đã đọc ?at=&from= từ URL

  const qs = (a: string | null, s: string | null) =>
    a ? "?" + (s ? "from=" + s + "&" : "") + "at=" + a : "";
  const load = () => api<SymbolData>("/api/symbols/" + code + qs(at, start))
    .then((x) => { setD(x); setErr(null); }).catch((e) => setErr(String(e)));
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    setAt(p.get("at")); setStart(p.get("at") ? p.get("from") : null); setReady(true);
  }, [code]);
  useEffect(() => { if (ready) load(); }, [code, at, start, ready]);

  // đổi ngày / khoảng: ghi vào URL để tải lại / chia sẻ vẫn đúng
  const pick = (a: string | null, s: string | null = null) => {
    setAt(a || null); setStart(a ? s : null);
    window.history.replaceState(null, "", qs(a || null, s) || window.location.pathname);
  };
  const pickDay = (v: string | null) => pick(v);

  const toggleWl = async () => {
    if (!d) return;
    if (d.in_watchlist) await api(`/api/watchlist/${d.sym}`, { method: "DELETE" });
    else await api(`/api/watchlist`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sym: d.sym }) });
    load();
  };

  if (err) return <div className="card row">Lỗi: {err}{at && <button className="btn" onClick={() => pickDay(null)}>Về phiên mới nhất</button>}
    <SymbolSearch current={code} /></div>;
  if (!d) return <div className="card row">Đang tải {code}… <SymbolSearch current={code} /></div>;
  const a = d.analysis, u = d.unit, stock = u === "k";
  const check = !at && stock && a?.plan?.entry_lo != null;
  const flow = stock && (d.foreign?.length || d.proprietary?.length || d.foreign_error);
  const nav = ([[check, "kiem-tra", "Kiểm tra mua"], [true, "bieu-do", "Biểu đồ"], [d.market_review, "danh-gia", "Đánh giá"], [a?.plan && stock, "ke-hoach", "Kế hoạch"],
    [!at && stock, "khop-lenh", "Khớp lệnh"], [stock && d.fundamentals, "co-ban", "Cơ bản"], [flow, "khoi-ngoai", "Khối ngoại"], [a, "moc", "Các mốc"], [true, "so-do", "Sơ đồ mẫu"]] as [unknown, string, string][])
    .filter((x) => x[0]).map((x) => [x[1], x[2]] as [string, string]);
  // giá đầu trang: từ phân tích; mã mới niêm yết chưa đủ nến để phân tích thì lấy nến cuối
  const n = d.ohlcv.length, end = d.ohlcv[n - 1], prev = d.ohlcv[n - 2];
  const now = a ? { d: a.d, c: a.c, chg: a.chg, limit: a.limit } : end ? { d: end.d, c: end.c, chg: prev ? (end.c / prev.c - 1) * 100 : null, limit: null } : null;
  const px = now && <><span className="num">{price(now.c, u)}</span> <span className={`num ${chgTone(now.chg, now.limit)}`}>{pct(now.chg, 2)}</span></>;

  return (
    <>
      <section className="card symhead">
        <div className="symhead-top">
          <div>
            <div className="row">
              <h1>{d.sym}</h1>
              {a && <span className={`pill lg ${a.stage}`}>{a.tag}</span>}
              {a && <Phases a={a} />}
            </div>
            <p className="muted" style={{ marginTop: 4 }}>
              {[d.name, d.floor, d.sector, ...d.groups.filter((g) => GROUP_LABEL[g] && GROUP_LABEL[g] !== d.sector).map((g) => GROUP_LABEL[g])]
                .filter(Boolean).join(" · ") || "Chỉ số thị trường HOSE"}
            </p>
          </div>
          {now && <div>
            <div className="px">{price(now.c, u)}<span className={`chg ${chgTone(now.chg, now.limit)}`}>{pct(now.chg, 2)}{now.limit ? (now.limit === "up" ? " trần" : " sàn") : ""}</span></div>
            <p className="muted small">đóng cửa phiên {fullDate(now.d)}</p>
          </div>}
          <div className="row" style={{ gap: 8 }}>
            <SymbolSearch current={d.sym} />
            <input id="at" type="date" aria-label="Xem tại ngày" title="Xem lại phân tích tại một ngày cũ" value={at ?? a?.d ?? ""} max={new Date().toISOString().slice(0, 10)}
              onChange={(e) => pickDay(e.target.value)} />
            {stock && <button className={`btn${d.in_watchlist ? " star" : ""}`} onClick={toggleWl} aria-pressed={d.in_watchlist}
              title={d.in_watchlist ? "Bỏ khỏi danh sách theo dõi" : "Thêm vào danh sách theo dõi"}>
              <Icon name="star" fill={d.in_watchlist} />{d.in_watchlist ? "Đang theo dõi" : "Theo dõi"}</button>}
          </div>
        </div>
        {a ? <KeyStats a={a} u={u} /> : <p className="muted">Chưa đủ dữ liệu để phân tích Wyckoff{n ? ` (mới có ${n} phiên)` : ""}.</p>}
      </section>

      <SubNav items={nav} who={<>{d.sym} {px}</>} />

      {at && a && <div className="notice"><Icon name="clock" size={18} />
        <span style={{ flex: "1 1 320px" }}>{start
          ? <>Phân tích Wyckoff trong khoảng {fullDate(start)} – {fullDate(a.d)}: chỉ dò vùng trong khoảng này và chỉ dùng dữ liệu tới {fullDate(a.d)}.</>
          : <>Đang xem {d.sym} tại phiên {fullDate(a.d)}: phân tích và kế hoạch chỉ dùng dữ liệu tới phiên này.</>}
        {" "}Nến sau đó trên biểu đồ là diễn biến thực tế.</span>
        <button className="btn sm" onClick={() => pickDay(null)}>Về phiên mới nhất</button>
      </div>}

      {check && <div id="kiem-tra"><PreBuyCheck sym={d.sym} /></div>}

      <section className="card" id="bieu-do"><WyckoffChart sym={d.sym} data={d.ohlcv} rs={d.rs} light={d.scenario_stats?.light} analysis={a} unit={u} stats={d.plan_stats}
        sel={at ? { from: start ?? at, to: at } : null} onRange={(f, t) => pick(t, f)} /></section>

      {d.market_review && <div id="danh-gia"><MarketReviewCard r={d.market_review} /></div>}

      {a?.plan && stock && <div id="ke-hoach"><PlanCard sym={d.sym} plan={a.plan} c={a.c} unit={u} readOnly={!!at} odds={d.scenario_stats} /></div>}

      {!at && stock && <div id="khop-lenh"><TradesCard sym={d.sym} /></div>}

      {stock && <div id="co-ban"><FundamentalsCard f={d.fundamentals ?? null} at={at} /></div>}

      {stock && <div id="khoi-ngoai"><ForeignCard rows={d.foreign ?? []} error={d.foreign_error} prop={d.proprietary}
        propError={d.proprietary_error ?? null} rangeStart={a?.range?.start ?? null} /></div>}

      {a && (
        <div className="grid2" id="moc">
          <section className="card stackv">
            <h2>Các mốc Wyckoff</h2>
            <p>{STAGE_HINT[a.tag] ?? ""} {a.extra ? <span className="muted">({stock ? a.extra : idxText(a.extra)})</span> : null}</p>
            <div className="tbl">
              <table className="right tight" style={{ minWidth: 420 }}>
                <thead><tr><th>Sự kiện</th><th>Ngày</th><th className="n">Giá</th><th className="n">KL (tr)</th><th className="n">KL so TB20</th></tr></thead>
                <tbody>
                  {a.events.map((e) => {
                    const note = WYCKOFF_NOTES[e.k], vi = e.k === "Test" ? "Kiểm tra lại đáy" : note?.name.split(" – ")[1]?.replace(/ \(.*\)$/, "");
                    return (
                      <tr key={e.d + e.k} title={note ? `${note.name}: ${note.what}` : undefined} style={{ cursor: note ? "help" : undefined }}>
                        <td><b>{e.k}</b>{vi && <span className="muted small"> · {vi}</span>}</td>
                        <td className="num">{fullDate(e.d)}</td>
                        <td className="n">{price(e.price, u)}</td><td className="n">{num(e.v, 2)}</td>
                        <td className="n">{e.vx ? "x" + num(e.vx, 1) : "–"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {a.distrib && (
              <div className="panel bad">
                <p><b className="down">Phân phối: {a.distrib.tag}</b>{" "}
                  <span className="muted">vùng <span className="num">{price(a.distrib.bot, u)}–{price(a.distrib.top, u)}</span> từ {fullDate(a.distrib.start)} · </span>
                  {a.distrib.events.map((e, i) => (
                    <span key={e.d + e.k} title={DIST_NOTES[e.k] ? `${DIST_NOTES[e.k].name}: ${DIST_NOTES[e.k].what}` : undefined}
                      style={{ cursor: DIST_NOTES[e.k] ? "help" : undefined }}>
                      {i ? " · " : ""}<b>{e.k}</b> {day(e.d)}</span>
                  ))}</p>
                <p className="muted small">Kiểm chứng 2019–2026: chỉ UTAD có tác dụng (yếu). Mã đang giữ/theo dõi gặp UTAD sẽ được báo; SOW/LPSY chỉ để tham khảo.</p>
              </div>
            )}
          </section>

          <section className="card stackv">
            <h2>Lịch sử tín hiệu</h2>
            {d.signals.length === 0 ? <Empty>App chưa báo tín hiệu nào cho mã này.</Empty> : (
              <ul className="list">
                {d.signals.map((s) => <li key={s.date + s.kind}><span className="num muted">{day(s.date)}</span><span><span className="pill">{s.kind}</span> {s.text.replace(d.sym, "")}</span></li>)}
              </ul>
            )}
          </section>
        </div>
      )}
      <section className="card stackv" id="so-do">
        <div className="head"><h2>Sơ đồ mẫu Wyckoff</h2>
          {a?.schema && <span>{d.sym} đang giống <b style={{ color: "var(--accent)" }}>{a.schema.title}</b>{a.schema.phase && <> · <b>Pha {a.schema.phase}</b></>}</span>}</div>
        {a?.schema && <p className="muted">{a.schema.note}</p>}
        <WyckoffSchematic key={d.sym} variant={a?.schema?.variant} phase={a?.schema?.phase} />
      </section>
      <Link href="/" className="text">← Về tổng quan</Link>
    </>
  );
}
