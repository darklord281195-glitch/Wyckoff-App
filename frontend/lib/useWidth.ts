"use client";
import { useEffect, useRef, useState } from "react";

/** Bề rộng thật (px) của khung chứa, để biểu đồ SVG vẽ đúng cỡ chữ trên cả máy tính và điện thoại. */
export function useWidth(init = 600) {
  const ref = useRef<HTMLDivElement>(null), [w, setW] = useState(init);
  useEffect(() => {
    if (!ref.current) return;
    const o = new ResizeObserver(([e]) => { const x = Math.round(e.contentRect.width); if (x > 0) setW(x); });
    o.observe(ref.current);
    return () => o.disconnect();
  }, []);
  return [ref, w] as const;
}
