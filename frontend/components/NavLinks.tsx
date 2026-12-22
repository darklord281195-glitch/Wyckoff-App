"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, pct, price, type Market } from "@/lib/api";
import HealthDot from "./HealthDot";
import { chgTone, Lamps } from "./ui";

const LINKS = [
  { href: "/", label: "Tổng quan" },
  { href: "/top", label: "Top 10" },
  { href: "/watchlist", label: "Danh mục" },
  { href: "/dong-tien", label: "Dòng tiền" },
  { href: "/ket-qua", label: "Kết quả" },
];

/** Thanh điều hướng: gạch dưới mục đang mở; bên phải là đèn + VNINDEX (thấy ở mọi trang) và sức khỏe hệ thống. */
export default function NavLinks() {
  const path = usePathname() ?? "/";
  const on = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));
  const [m, setM] = useState<Market | null>(null);
  useEffect(() => {
    const load = () => api<Market>("/api/market").then(setM).catch(() => {});
    load();
    const id = setInterval(load, 600_000);
    return () => clearInterval(id);
  }, []);
  const idx = on("/symbol/VNINDEX");
  return (
    <div className="links">
      {LINKS.map((l) => (
        <Link key={l.href} href={l.href} className={`link${on(l.href) ? " on" : ""}`} aria-current={on(l.href) ? "page" : undefined}>
          {l.label}
        </Link>
      ))}
      <Link href="/symbol/VNINDEX" className={`link push${idx ? " on" : ""}`} aria-current={idx ? "page" : undefined} title="Đèn thị trường và đánh giá VNINDEX">
        <Lamps light={m?.light} />VNINDEX
        {m?.c != null && <span className="num">{price(m.c, "pt")} <span className={chgTone(m.chg)}>{pct(m.chg, 2)}</span></span>}
      </Link>
      <HealthDot active={path.startsWith("/he-thong")} />
    </div>
  );
}
