"use client";
import { setTheme, useTheme } from "@/lib/theme";
import { Icon } from "./ui";

/** Đổi nền sáng / tối. Mặc định theo Windows; chỉ nhớ khi chọn khác máy. */
export default function ThemeToggle() {
  const dark = useTheme() === "dark", t = dark ? "Chuyển sang nền sáng" : "Chuyển sang nền tối";
  return (
    <button type="button" className="btn icon" onClick={() => setTheme(dark ? "light" : "dark")} title={t} aria-label={t}>
      <Icon name={dark ? "sun" : "moon"} size={18} />
    </button>
  );
}
