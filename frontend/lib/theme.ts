"use client";
import { useSyncExternalStore } from "react";
import { THEME_KEY } from "./themeScript";

export type Theme = "light" | "dark";
const EVT = "wyckoff:theme";
const sys = () => matchMedia("(prefers-color-scheme: dark)");
const now = (): Theme => (document.documentElement.dataset.theme as Theme) || (sys().matches ? "dark" : "light");
const subscribe = (f: () => void) => {
  const m = sys();
  m.addEventListener("change", f); addEventListener(EVT, f);
  return () => { m.removeEventListener("change", f); removeEventListener(EVT, f); };
};

/** Giao diện đang dùng (sáng / tối). Biểu đồ vẽ bằng canvas cần đưa giá trị này vào deps để vẽ lại khi đổi. */
export const useTheme = () => useSyncExternalStore(subscribe, now, () => "light" as Theme);

/** Chọn sáng / tối; trùng giao diện của máy thì quay về "theo máy" (không lưu gì). */
export function setTheme(t: Theme) {
  const follow = t === (sys().matches ? "dark" : "light"), el = document.documentElement;
  if (follow) delete el.dataset.theme; else el.dataset.theme = t;
  try { if (follow) localStorage.removeItem(THEME_KEY); else localStorage.setItem(THEME_KEY, t); } catch { /* chế độ riêng tư */ }
  dispatchEvent(new Event(EVT));
}
