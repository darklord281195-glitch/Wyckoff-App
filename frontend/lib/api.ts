export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export type Levels = { support: number; resistance: number; invalid: number };
export type WEvent = { d: string; k: string; pos: "low" | "high"; price: number; v: number; vx: number | null };
export type Target = { k: string; price: number; basis: string; pct?: number; rr?: number; ce: boolean };
export type Plan = {
  kind: string | null; entry_lo: number | null; entry_hi: number | null; trigger: string;
  stop: number | null; stop_reason: string; time_stop: number; targets: Target[];
  rr: number | null; rr_t1?: number | null; main_target?: string; risk_pct: number | null; in_zone?: boolean;
  ready: { score: number; parts: Record<string, number>; dry?: number; pos?: number };
  cause?: { cols: number; box: number; width: number; conservative: number; aggressive: number };
  notes: string[]; exit: string;
  /** các bước mua chia 1/3, điều kiện hủy, ngày phiên bán mạnh gần đây (backend cũ có thể chưa có) */
  steps?: string[]; cancel?: string; selloff?: string | null; timing?: string; take?: string;
};
export type Analysis = {
  plan?: Plan | null; supply?: boolean;
  d: string; c: number; chg: number; v: number; vx: number | null; ma20: number; ma50: number; ma200: number | null;
  liq: number; pos52: number; rs5?: number | null; rs20?: number | null; rs60?: number | null;
  tag: string; stage: string; extra?: string; weak_drop?: boolean; drop?: number; dist?: number; limit?: "up" | "dn" | null;
  range: { start: string; sup: number; res: number; creek?: number; sc_d: string; ar_d: string } | null;
  sos?: { d: string; v: number; vx: number | null } | null;
  events: WEvent[]; levels: Levels | Record<string, never>;
  /** vùng phân phối gần nhất (BC–AR) và các mốc BC/AR/ST/UTAD/SOW/LPSY; null nếu không có */
  distrib?: { tag: string; top: number; bot: number; start: string; events: WEvent[] } | null;
  /** biến thể sơ đồ mã đang giống: acc1/acc2/dist1/dist2, "acc" = tích lũy chưa rõ mẫu */
  schema?: { variant: string | null; phase: string | null; title: string; note: string };
};
export type Row = {
  fund_good?: boolean; np_growth?: number | null; roe?: number | null;   // cơ bản tốt: có lãi, lãi tăng ≥ 15%, ROE ≥ 15%, nợ vay ≤ 1,5 lần VCSH
  sym: string; groups: string[]; floor: string | null; name: string | null; tag: string; stage: string; c: number; chg: number; liq: number;
  rs5: number | null; rs20: number | null; rs60: number | null; dist: number | null; extra: string;
  limit?: "up" | "dn" | null;                  // đóng cửa giá trần / sàn
  sup?: number | null; res?: number | null;    // đáy SC và trần AR của vùng tích lũy
  weak_drop: boolean; levels: Levels; pos52: number;
  ready: number | null; rr: number | null; plan_kind: string | null;
  entry_lo: number | null; entry_hi: number | null; stop: number | null; in_zone: boolean | null;
  sc?: number | null; vx?: number | null;   // % so với đáy SC (khi chưa SOS); KL phiên cuối / TB20
  test?: "Spring" | "ST" | null;   // Spring/ST trong 15 phiên gần nhất (kế hoạch Spring/Test)
  fx10: number | null;   // khối ngoại mua ròng 10 phiên, tỷ đồng
  banker?: number | null; banker_chg5?: number | null;   // MCDX Plus: % cột của "tay to" (đỏ) và thay đổi 5 phiên
  banker_label?: string | null; banker_tone?: "good" | "warn" | "bad" | "info" | null;   // nhãn trạng thái MCDX
};
export type Market = { date: string; light: "green" | "yellow" | "red" | "?"; text: string; c: number; chg: number; tag: string;
  breadth?: number | null };                   // % mã thanh khoản trên MA50
export type Signal = { date: string; sym: string; kind: string; is_new: number; text: string };
export type Ohlcv = { d: string; o: number; h: number; l: number; c: number; v: number };
/** Lệnh đang giữ; các trường sau `note` do backend tính theo luật bán (positions.simulate). */
export type Position = {
  id: number; sym: string; kind: string | null; entry_d: string; entry_px: number; qty: number | null;
  stop: number; targets: number[]; note: string | null; sold: number;   // sold: số cp đã bán (bảng sales)
  adj?: number;   // hệ số đã nhân vào giá vốn, cắt lỗ, mục tiêu vì cổ tức / chia cổ phiếu; 1 = chưa quy đổi
  c?: number; d?: string; days?: number; pnl?: number; cur_stop?: number; left?: number; hit?: number;
  next?: number | null; pending?: string | null; sold_out?: string | null;   // ngày luật đã bán hết
  events?: { d: string; kind: string; text: string }[];
};
/** Một lần bán; pnl % và pnl_vnd đã trừ phí mua 0,15%, bán 0,25%. */
export type Sale = { id: number | null; d: string; px: number; qty: number | null; pos_id: number; sym: string;
  entry_d: string; entry_px: number; pnl: number; pnl_vnd: number | null };
/** Khối ngoại một phiên; buy/sell/net theo tỷ đồng, room = số cp nước ngoài còn được mua. */
export type Foreign = { d: string; buy: number; sell: number; net: number; net_vol: number | null;
  room: number | null; total_room: number | null };
/** Kết quả backtest của một loại kế hoạch (app.backtest); hit_t1/stop/timeout là %. */
export type PlanStats = { plan: string; n: number; hit_t1: number; stop: number; timeout: number; avg_r: number;
  ci_lo: number; ci_hi: number; avg_days: number; period: string; slip: number; updated: string };
/** Cài đặt vốn và ngưỡng rủi ro (backend /api/settings). capital: triệu đồng; còn lại là %. */
export type Settings = { capital: number; risk_pct: number; max_heat: number; max_pos: number; max_sector: number };
/** Rủi ro danh mục (/api/portfolio/risk); tiền tính bằng đồng, heat = % vốn. */
export type PortfolioRisk = {
  capital: number; heat: number; max_heat: number; total_risk: number; total_value: number; n: number; max_pos: number;
  items: { id: number; sym: string; held: number; risk: number; risk_pct: number; value: number; sector: string; below_stop: boolean }[];
  sectors: { name: string; value: number; pct: number }[]; no_qty: string[];
  light: string | null; factor: number; warnings: string[];
};
/** Nhật ký (/api/journal): R thật vs R theo luật, cờ vi phạm. */
export type JournalItem = { id: number; sym: string; kind: string | null; entry_d: string; entry_px: number; adj?: number; stop0: number;
  qty: number | null; status: string; last_sale: string | null; r_real: number | null; r_rule: number | null;
  diff: number | null; rule_done: boolean; flags: string[];
  /** điểm sai (ok=false, kèm cách khắc phục) và điểm làm tốt của lệnh */
  lessons?: { ok: boolean; title: string; detail: string; fix: string }[] };
export type Journal = { items: JournalItem[]; summary: { n: number; open: number; win: number | null; avg_real: number | null;
  avg_rule: number | null; backtest_avg_r: number | null; n_flagged: number; r_lost: number; flag_counts: Record<string, number> } };
/** Sức mạnh một ngành ICB tại phiên quét (/api/sectors). */
export type SectorRow = { icb: string; name: string; n: number; rs20: number | null; rs60: number | null;
  pct_d: number; fx10: number | null };
/** Một chiến lược trong backtest danh mục: % tổng, % năm, sụt giảm lớn nhất, Sharpe, % thời gian có vị thế. */
export type PfMetric = { total: number; cagr: number; mdd: number; sharpe: number | null; exposure: number;
  yearly: Record<string, number>; trades?: number };
/** Sức khỏe hệ thống (/api/health): mỗi mục ok / warn / error; level = mức tệ nhất; expected = phiên lẽ ra đã quét. */
export type HealthCheck = { key: string; label: string; level: "ok" | "warn" | "error"; detail: string };
export type Health = { at: string; expected: string; level: "ok" | "warn" | "error"; checks: HealthCheck[] };
/** Một điều kiện của "Kịch bản mua đẹp": ok = đạt / chưa đạt / null = không áp dụng cho loại kế hoạch này. */
export type CheckItem = { key: string; label: string; ok: boolean | null; detail: string; why: string;
  advisory?: boolean };   // advisory: chỉ tham khảo, không ảnh hưởng kết luận
/** Bảng kiểm tra trước khi mua (/api/symbols/{mã}/check). verdict: buy / half (đèn vàng) / red (đèn đỏ) / wait / no. */
export type BuyCheck = { sym: string; at: string; d: string; live: boolean; price: number; chg: number | null; light: string;
  kind: string | null; entry_lo: number | null; entry_hi: number | null; stop: number | null; rr: number | null; t1: number | null;
  items: CheckItem[]; verdict: "buy" | "half" | "red" | "wait" | "no"; text: string; note: string;
  size: { factor: number; risk_money: number; shares: number; step1: number; value: number; stop_pct: number;
    heat: number; heat_after: number; max_heat: number } | null;
  positions: { n: number; max_pos: number } };
/** Cách chia vốn so với mua-giữ: worst = hơn/kém (điểm %/năm) ở giai đoạn tệ hơn trong 2019–23 / 2024–26. */
export type PfRank = { k: string; worst: number; both: boolean; mdd_better: boolean };
export type PortfolioRun = { created: string;
  params: { risk_pct: number; max_pos: number; max_heat: number; start: string; end: string; trades_total: number; trades_taken: number;
    names?: Record<string, string>; ranking?: PfRank[]; best?: string | null; slip?: number | null; switch_cost?: number;
    capital?: number; liq_cap?: number; capped?: number };   // giới hạn mỗi lệnh ≤ liq_cap% GT TB20 của mã
  metrics: Record<string, Record<string, PfMetric>>;          // giai đoạn -> chiến lược (app, vni, light, app_idle, cs_vni_70…)
  curves: Record<string, string | number>[] };                 // { d, app, vni, light, … } theo tuần
/** Chấm điểm tín hiệu đã báo (/api/forward). */
export type ForwardItem = { date: string; sym: string; kind: string; replay: boolean; plan: string | null;
  entry_lo: number | null; entry_hi: number | null; stop: number | null; status: string; entry_d: string | null;
  entry: number | null; exit_d: string | null; why: string | null; R: number | null };
export type Forward = { items: ForwardItem[]; summary: { n: number; filled: number; pending: number; fill_rate: number | null;
  closed: number; avg_r: number | null; win: number | null; sum_r: number | null; backtest_avg_r: number | null;
  first: string | null; last: string | null } };
/** Chỉ số cơ bản từ BCTC quý (tỷ đồng, %). */
export type Fundamentals = { fiscal?: string; np_ttm?: number | null; np_growth?: number | null; roe?: number | null;
  debt_equity?: number | null; revenue_ttm?: number | null; pe?: number | null; mcap?: number | null; error?: string | null;
  /** trung vị các mã cùng ngành ICB có BCTC (n mã) */
  sector?: { name: string | null; n: number; roe: number | null; np_growth: number | null; margin: number | null;
    debt_equity: number | null; pe: number | null } | null };
/** Dòng tiền theo ngành (/api/flow). share/d_share: %, điểm %; value: tỷ đồng/phiên; ret/rel: %. */
export type FlowRow = { icb: string; name: string; share: number; share_prev: number; d_share: number; value: number;
  value_prev: number; value_chg: number | null; ret: number; rel: number; fx: number | null; label: string;
  top: { sym: string; value: number; ret: number }[] };
export type Flow = { end: string; start: string; prev_start: string; prev_end: string; short: number; long: number;
  total: number; total_prev: number; idx_ret: number; rows: FlowRow[]; weeks: string[];
  heat: { icb: string; name: string; cells: number[] }[]; error?: string };
/** RS = giá mã ÷ VNINDEX, thang 100 = đỉnh 120 phiên tới phiên d (v, hi: từng phiên của ohlcv); dry = KL TB 10 / TB 60 phiên */
export type Rs = { d: string; now: number; peak: string; v: (number | null)[]; hi: (number | null)[]; dry: number | null };
export type SymbolData = {
  sym: string; groups: string[]; name: string | null; floor: string | null; sector: string | null; unit: "pt" | "k"; ohlcv: Ohlcv[]; analysis: Analysis | null;
  rs?: Rs | null;   // chỉ cổ phiếu có đủ 120 phiên
  signals: Signal[]; in_watchlist: boolean;
  at: string | null;   // ngày đang xem (null = phiên mới nhất)
  start: string | null; // đầu khoảng phân tích tự chọn (null = dò mặc định 190 phiên)
  foreign: Foreign[]; foreign_error: string | null;
  /** tự doanh CTCK theo phiên (tỷ đồng, nguồn CafeF ~1 năm); phiên không giao dịch = 0 */
  proprietary?: { d: string; buy: number; sell: number; net: number }[]; proprietary_error?: string | null;
  plan_stats: PlanStats | null;
  /** tỷ lệ kịch bản lịch sử của loại kế hoạch hiện tại theo đèn ('*' = mọi đèn); light = đèn phiên đang xem */
  scenario_stats?: { light: string | null; rows: ScenarioStat[] };
  fundamentals: Fundamentals | null;
  /** chỉ VNINDEX: đánh giá thị trường tại phiên quét đang xem (null nếu phiên đó chưa quét) */
  market_review?: MarketReview | null;
};
/** Đánh giá VNINDEX (backend core/market.py market_review). gap: % VNINDEX còn cách mốc (dương = phải tăng). */
export type ReviewCheck = { label: string; ok: boolean; now: string; gap: number | null; short: string | null };
export type ReviewStep = { text: string; level: number; gap: number };
export type ReviewSector = { name: string; n: number; rs20: number; pct_d: number };
export type MarketReview = {
  date: string; c: number; light: string; action: string; head: string; note: string | null;
  checks: { yellow: ReviewCheck[]; green: ReviewCheck[] };
  structure: { sup: number; res: number; start: string; pos: number | null; floor: number; floor_k: string; floor_d: string;
    lh: number[]; extra: string | null } | null;
  up: ReviewStep[]; down: ReviewStep[];
  breadth: { now: number | null; d5: number | null; d20: number | null; trend: string | null; hist: { d: string; b: number | null }[] };
  vol: { v: number | null; vx: number | null; avg20: number };
  strong: ReviewSector[]; weak: ReviewSector[];
};
/** Tỷ lệ trên các lệnh backtest đã khớp vùng vào và đã đóng: up = chạm T1, down = cắt lỗ khi chưa tới T1,
 *  flat = hết `horizon` phiên chưa tới T1 (%); *_days = số phiên TB từ lúc khớp; avg_r/ci_*: R TB sau phí + trượt giá, KTC95%.
 *  avg_r null: bản backtest cũ (đếm theo phiên), cần chạy lại app.backtest. */
export type ScenarioStat = { plan: string; light: string; n: number; up: number; flat: number; down: number;
  up_days: number | null; down_days: number | null; horizon: number; period: string; updated: string;
  avg_r: number | null; ci_lo: number | null; ci_hi: number | null };

/** Một phần điểm của Top tiềm năng (backend core/rank.py): pts/max, tone tô màu; max = 0 là trừ điểm hoặc thông tin. */
export type TopItem = { key: string; label: string; text: string; pts: number; max: number; tone: "good" | "warn" | "bad" | "info" };
export type TopPillar = { score: number; items: TopItem[] };
export type TopRow = {
  sym: string; name: string | null; icb_name: string | null; floor: string | null; c: number; chg: number; tag: string; stage: string;
  plan_kind: string | null; entry_lo: number | null; entry_hi: number | null; stop: number | null; rr: number | null; in_zone: boolean | null;
  target: { k: string; price: number; upside: number } | null; liq: number; eligible: boolean; total: number; pct_rank: number | null;
  /** 3 thành phần tính điểm (pts = phần trăm 0–100 trong nhóm được xếp); excluded = nhóm bị loại (không có điểm) */
  factors: TopItem[]; excluded: boolean; parts: { dry: number; vol: number; ready: number } | null;
  /** loại điểm vào Wyckoff (spring / near / sos / lps) và nhãn chi tiết, null nếu không thuộc loại nào */
  setup: string | null; setup_label: string | null;
  /** 3 mục cũ: chỉ để tham khảo, không tính điểm; ref_total = điểm theo công thức cũ */
  pillars: { wyckoff: TopPillar; tech: TopPillar; flow: TopPillar }; ref_total: number; highlights: TopItem[]; warnings: TopItem[];
  prev_pos: number | null; new: boolean; in_top: number; in_top_of: number;
};
/** Kiểm chứng lịch sử theo giai đoạn (python -m app.rank_bt); lợi nhuận là % / hold phiên, chưa trừ phí. */
export type RankBt = { period: string; months: number; top_n: number; hold: number; top_ret: number | null; elig_ret: number | null;
  liq_ret: number | null; vni_ret: number | null; beat_pct: number; top_win: number; ic: number | null; ic_w: number | null;
  ic_t: number | null; ic_f: number | null; updated: string };
export type TopResp = {
  date: string; light: "green" | "yellow" | "red" | "?"; light_text: string; min_liq: number;
  factors: { key: string; label: string }[]; exclude: string[];
  n_liquid: number; n_pool: number; n_eligible: number; compare: { vs: "prev" | "week"; date: string | null }; rows: TopRow[];
  /** formula: trang luôn dùng "new" ("old" = 3 mục cũ, đối chứng, chỉ xem qua API); only: chỉ mã có điểm mua */
  formula: "new" | "old"; only: boolean;
  /** bộ lọc điểm vào: tên các loại, loại đang lọc, số mã mỗi loại */
  setups: Record<string, string>; setup: string[]; n_setup: Record<string, number>;
  dropped: { sym: string; prev_pos: number; pos?: number; total?: number; reason?: string }[];
  validation: { rows: RankBt[]; updated: string } | null;
};
/** Sổ Top 10 (giấy, /api/topbook). ret / vni: % từ ngày bắt đầu; date null = chưa tới ngày bắt đầu; todo: việc phiên tới (mã bán -> lý do);
 *  history: cùng luật trên lịch sử (python -m app.rank_bt --book), cagr/lo/hi = %/năm TB, thấp nhất, cao nhất các lần chạy. */
export type TopBook = {
  start: string; date: string | null; light: string | null; ret: number | null; vni: number | null;
  rule: { slots: number; hold: number; keep: number; stop: number; min_closed: number };
  stats: { n: number; win: number | null; avg: number | null; avg_win: number | null; avg_loss: number | null; days: number | null };
  held: { sym: string; buy_d: string; buy_px: number; last: number; stop: number; days: number; left: number; ret: number }[];
  trades: { sym: string; buy_d: string; buy_px: number; sell_d: string; sell_px: number; why: string; days: number; ret: number }[];
  todo: { sell: Record<string, string>; buy: string[] };
  history: { period: string; name: "book" | "random" | "vni"; cagr: number; lo: number; hi: number; mdd: number; n: number;
    win: number | null; avg: number | null; avg_win: number | null; avg_loss: number | null; days: number | null; updated: string }[];
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API}${path}`, { cache: "no-store", ...init });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json() as Promise<T>;
}

/* ---- định dạng kiểu Việt Nam ---- */
const nf = (d: number) => new Intl.NumberFormat("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
export const num = (x: number | null | undefined, d = 0) => (x == null ? "–" : nf(d).format(x));
/** giá nghìn đồng -> đồng (12.65 -> 12.650); chỉ số giữ 2 số lẻ */
export const price = (x: number | null | undefined, unit: "pt" | "k" = "k") =>
  x == null ? "–" : unit === "pt" ? nf(2).format(x) : nf(0).format(Math.round(x * 1000));
/** Giá thật lúc mua, khi giá đang hiện đã quy đổi theo cổ tức / chia cổ phiếu; chưa quy đổi thì rỗng. */
export const paid = (px: number, adj?: number) => (adj && Math.abs(adj - 1) > 1e-6 ? ` (lúc mua ${price(px / adj)})` : "");
export const pct = (x: number | null | undefined, d = 1) => (x == null ? "–" : (x > 0 ? "+" : "") + nf(d).format(x) + "%");
/** Câu chữ của backend ghi mọi giá theo đồng; với chỉ số thì "1.679.170" thật ra là 1.679 điểm. */
export const idxText = (s: string | null | undefined) => (s ?? "").replace(/\d{1,3}(?:\.\d{3}){2,}/g, (x) => num(+x.replace(/\./g, "") / 1000));
export const day = (d: string) => `${d.slice(8, 10)}/${d.slice(5, 7)}`;
export const fullDate = (d: string) => `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}`;

export const STAGE_LABEL: Record<string, string> = {
  D: "Pha D", near: "Sát trần", E: "Pha E?", failed: "SOS hỏng", BC: "Pha B/C", below: "Dưới hỗ trợ", new: "Mới tạo đáy",
};
export const GROUP_LABEL: Record<string, string> = {
  ck: "Chứng khoán", bds: "Bất động sản", nh: "Ngân hàng", dtc: "Đầu tư công", thep: "Thép", wl: "Watchlist",
};
/** Cảnh báo trong phiên (/api/intraday): kind buy = đạt kịch bản mua đẹp (📒 app mua thử, 🔔 sổ đang giữ), stop/target/zone = cảnh báo giá. */
export type IntradayAlert = { date: string; sym: string; kind: string; text: string | null; at: string | null };
/** Chuông (/api/bell): mã đạt kịch bản mua đẹp hôm nay, mới nhất trước; scanned = giờ quét gần nhất, null = hôm nay chưa quét;
 *  off = lẽ ra đã quét mà không có lượt nào xong. */
export type BellData = { rows: IntradayAlert[]; scanned: string | null; off: boolean; history: string };
/** Backtest kịch bản mua đẹp (app.setup_bt) theo giai đoạn "2019–23" / "2024–26": số lệnh, % thắng, R TB, KTC95%. */
export type BtCell = Record<string, { n: number; win: number; avg_r: number; ci_lo: number; ci_hi: number }>;
/** Thống kê một nhóm lệnh thử nghiệm; win/stop là % trên số lệnh đã đóng; bt = cùng nhóm trong backtest cùng luật. */
export type PaperStats = { n: number; closed: number; open: number; win: number | null; stop: number | null; avg_r: number | null;
  bt?: BtCell };
/** Một biến thể luật trong backtest cùng luật (bỏ / thêm điều kiện), verdict = so với Đủ luật ở cả hai giai đoạn. */
export type PaperVariant = { variant: string; verdict: string | null; periods: BtCell };
/** Một lệnh trong sổ thử nghiệm (/api/paper) kèm kết quả theo luật bán. */
export type PaperItem = { id: number; d: string; at: string | null; sym: string; kind: string | null; entry_px: number; stop: number; adj?: number;
  targets: number[]; light: string | null; rr: number | null; vx: number | null; close_pos: number | null; why: string | null;
  status: string; R: number | null; ret?: number; last?: number; last_d?: string; live?: boolean; atc?: number; atc_gap?: number; R_close?: number | null; exit_d: string | null; exit_why: string | null; hit_t1?: boolean; days: number;
  events: { d: string; kind: string; text: string }[] };
export type Paper = { summary: PaperStats; groups: { name: string; rows: (PaperStats & { label: string })[] }[]; items: PaperItem[];
  variants: PaperVariant[]; bt_updated: string | null };
/** Khớp lệnh hôm nay (/api/symbols/{mã}/trades, nguồn VPS): v = cp, side B/S = mua/bán chủ động, rỗng = ATO/ATC. */
export type Trade = { t: string; p: number; chg: number; v: number; side: string };
export type Trades = { at: string | null; n: number; total: number; buy: number; sell: number; buy_pct: number | null;
  delta: number; big_buy: number; big_sell: number; items: Trade[];
  /** đánh giá cung cầu cuối phiên (backend core/tape.py); null khi phiên chưa đóng cửa */
  review: { date: string; tone: Tone; title: string; text: string; points: string[] } | null;
  /** cung cầu gộp n phiên đã đóng cửa gần nhất (cùng file, span); null khi chưa đủ nến */
  span: TapeSpan | null };
export type Tone = "good" | "warn" | "bad" | "info";
/** past = kết luận này trước đây dẫn tới gì, why = vì sao gộp n phiên; days: v triệu cp, vx = KL / TB20, buy_pct null khi chưa lưu khớp lệnh. */
export type TapeSpan = { n: number; start: string; date: string; tone: Tone; title: string; text: string; points: string[]; past: string; why: string;
  days: { d: string; chg: number; v: number; vx: number | null; buy_pct: number | null }[] };
/** Bản xem lại sổ thử nghiệm mới nhất (/api/paper/review): date = YYYYMMDD, summary = tóm tắt Telegram, report = markdown. */
export type PaperReview = { date: string; summary: string | null; report: string } | null;
