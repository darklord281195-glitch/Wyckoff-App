"use client";
import { useEffect, useState, type ReactNode } from "react";

/** Thanh nhảy nhanh tới từng phần của trang mã, dính dưới thanh trên cùng; tô sáng phần đang đọc.
 *  who: mã + giá, chỉ hiện khi đã cuộn qua đầu trang. */
export default function SubNav({ items, who }: { items: [id: string, label: string][]; who: ReactNode }) {
  const [on, setOn] = useState("");
  const [past, setPast] = useState(false);
  const ids = items.map(([id]) => id).join();
  useEffect(() => {
    const f = () => {
      let cur = "";
      for (const id of ids.split(",")) if ((document.getElementById(id)?.getBoundingClientRect().top ?? 1e9) <= 170) cur = id;
      setOn(cur); setPast(window.scrollY > 200);
    };
    f();
    window.addEventListener("scroll", f, { passive: true });
    return () => window.removeEventListener("scroll", f);
  }, [ids]);
  return (
    <nav className="subnav" aria-label="Các phần của trang">
      {items.map(([id, label]) => <a key={id} href={`#${id}`} className={on === id ? "on" : ""}>{label}</a>)}
      {past && <span className="who">{who}</span>}
    </nav>
  );
}
