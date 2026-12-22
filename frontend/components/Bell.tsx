"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, type BellData, type IntradayAlert } from "@/lib/api";
import { AlertLine } from "./IntradayCard";
import { Icon } from "./ui";

const SEEN_KEY = "wyckoff.bell";                                     // localStorage: ngày giờ của tin mới nhất đã xem
const at = (r: IntradayAlert) => `${r.date} ${r.at}`;

/** Chuông "mua đẹp" trên thanh điều hướng: mã đạt đủ điều kiện hôm nay (app quét 14h10–14h29, intraday.auto_buy).
 *  Có mã mới thì hiện số trên chuông và reo bằng thông báo của trình duyệt, kể cả khi đang mở tab hay cửa sổ khác. */
export default function Bell() {
  const router = useRouter();
  const [d, setD] = useState<BellData>({ rows: [], scanned: null, off: false, history: "" });
  const [err, setErr] = useState(false);                             // không hỏi được máy chủ
  const [seen, setSeen] = useState("");
  const [perm, setPerm] = useState<NotificationPermission | null>(null);
  const last = useRef<string | null>(null);                          // null = mới mở trang: tin đã có chỉ hiện số, không reo

  useEffect(() => {
    if ("Notification" in window) setPerm(Notification.permission);
    const load = () => api<BellData>("/api/bell").then((x) => {
      const fresh = x.rows.filter((r) => last.current !== null && at(r) > last.current);
      last.current = x.rows.length ? at(x.rows[0]) : last.current ?? "";
      setD(x); setErr(false);
      setSeen(localStorage.getItem(SEEN_KEY) ?? "");
      if (!fresh.length || !("Notification" in window) || Notification.permission !== "granted") return;
      // tag: mở nhiều tab thì vẫn chỉ hiện một thông báo cho mỗi lượt quét
      const n = new Notification(`Mua đẹp: ${fresh.map((r) => r.sym).join(", ")} · ${fresh[0].text?.split(" · ").at(-1)}`,
        { body: fresh.map((r) => r.text).join("\n"), tag: at(fresh[0]), requireInteraction: true });
      n.onclick = () => { window.focus(); router.push(fresh.length > 1 ? "/" : `/symbol/${fresh[0].sym}`); n.close(); };
    }).catch(() => setErr(true));
    load();
    const t = setInterval(load, 30_000);
    return () => clearInterval(t);
  }, [router]);

  const enable = async () => {
    const p = await Notification.requestPermission();
    setPerm(p);
    if (p === "granted") new Notification("Chuông mua đẹp đang bật", { body: "Có mã đạt đủ điều kiện thì máy sẽ báo như thế này." });
  };
  const markSeen = () => { if (d.rows.length) { localStorage.setItem(SEEN_KEY, at(d.rows[0])); setSeen(at(d.rows[0])); } };
  const n = d.rows.filter((r) => at(r) > seen).length;
  const off = err ? "Chuông không hoạt động: không kết nối được máy chủ."
    : d.off ? "Hôm nay app quét không đủ lượt: cửa sổ Wyckoff Intraday không chạy hoặc bị đóng sớm." : "";

  return (
    <>
      <button type="button" className="btn icon" popoverTarget="bell" title={off || "Mã đạt kịch bản mua đẹp hôm nay"} aria-label={`Chuông mua đẹp, ${n} mã mới. ${off}`}>
        <Icon name={off ? "bellOff" : "bell"} size={18} />{n > 0 && <span className="count">{n}</span>}
      </button>
      <div id="bell" popover="auto" className="card bell" onToggle={(e) => { if (e.newState === "open") markSeen(); }}
        onClick={(e) => { if ((e.target as HTMLElement).closest("a")) e.currentTarget.hidePopover(); }}>
        <h2>Đạt kịch bản mua đẹp hôm nay</h2>
        {off && <p className="down">{off}</p>}
        {d.rows.length ? <ul className="list">{d.rows.map((r) => <AlertLine key={r.sym} r={r} />)}</ul> : <p>Chưa có mã nào.</p>}
        <p className="muted">
          {d.scanned ? `App quét mỗi 5 phút từ 14h10 đến 14h29, lần gần nhất ${d.scanned}.`
            : "Hôm nay app chưa quét lần nào (quét từ 14h10 đến 14h29, thứ 2–6)."}
          {" "}Chuông là lời nhắc mở bảng Kiểm tra trước khi mua, không phải lệnh mua.
        </p>
        {d.history && <p className="muted">{d.history}</p>}
        {perm === "denied" ? <p className="down">Trình duyệt đang chặn thông báo: bấm biểu tượng bên trái địa chỉ trang, cho phép Thông báo.</p>
          : perm && <button className="btn" onClick={enable}>{perm === "granted" ? "Thử chuông" : "Bật thông báo trên máy tính"}</button>}
      </div>
    </>
  );
}
