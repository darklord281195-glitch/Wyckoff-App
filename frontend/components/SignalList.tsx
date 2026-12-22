"use client";
import Link from "next/link";
import { useState } from "react";
import { type Signal } from "@/lib/api";
import { Icon, type IconName } from "./ui";

/** Màu, biểu tượng và nghĩa của từng loại tín hiệu (loại sinh ở backend core/signals.py), xếp theo mức cần xem trước. */
const KIND: Record<string, { tone: "good" | "bad" | "mid" | ""; icon: IconName; note: string }> = {
  "Cắt lỗ": { tone: "bad", icon: "out", note: "mã đang giữ, cần bán" },
  "Hết thời gian": { tone: "mid", icon: "clock", note: "mã đang giữ, hết thời gian chờ" },
  "Chốt lời": { tone: "good", icon: "coins", note: "mã đang giữ, tới mục tiêu" },
  "Dời cắt lỗ": { tone: "", icon: "up", note: "mã đang giữ" },
  "LPS": { tone: "good", icon: "target", note: "đang ở điểm mua LPS" },
  "SOS mới": { tone: "good", icon: "rocket", note: "vừa vượt trần, chờ nhịp lùi" },
  "Spring": { tone: "good", icon: "sprout", note: "rũ bỏ xong, đang test lại đáy" },
  "Tiềm năng sớm": { tone: "", icon: "search", note: "sắp phá trần" },
  "D sớm": { tone: "", icon: "search", note: "mới vào Pha D" },
  "Chốt lời?": { tone: "mid", icon: "coins", note: "có dấu hiệu cung, đang giữ thì cân nhắc chốt" },
  "Rời Pha D": { tone: "bad", icon: "alert", note: "cấu trúc tăng vừa hỏng" },
  "Gãy hỗ trợ": { tone: "bad", icon: "down", note: "thủng mốc cắt lỗ" },
  "UTAD": { tone: "bad", icon: "alert", note: "vượt đỉnh giả, dấu hiệu phân phối" },
};
const ORDER = Object.keys(KIND), SHOW = 8;           // mỗi nhóm hiện sẵn 8 mã

/** Tín hiệu của phiên, gom theo loại: màu và biểu tượng nói ngay là tốt, xấu hay cần để ý. */
export default function SignalList({ sigs, at }: { sigs: Signal[]; at: string }) {
  const [all, setAll] = useState<Record<string, boolean>>({});
  const kinds = [...new Set(sigs.map((s) => s.kind))].sort((a, b) => (ORDER.indexOf(a) + 99) % 99 - (ORDER.indexOf(b) + 99) % 99);
  return kinds.map((k) => {
    const m = KIND[k] ?? { tone: "", icon: "alert", note: "" }, xs = sigs.filter((s) => s.kind === k), cut = !all[k] && xs.length > SHOW + 2;
    return (
      <div key={k} className="siggrp">
        <div className="siggrp-h"><span className={`pill ${m.tone}`}><Icon name={m.icon} size={14} />{k}</span><span>{m.note}</span><span className="num" style={{ marginLeft: "auto" }}>{xs.length} mã</span></div>
        {(cut ? xs.slice(0, SHOW) : xs).map((s) => {
          const [px, ...rest] = s.text.replace(s.sym, "").trim().split(" · "), isPx = /^[\d.,]+$/.test(px);
          return (
            <div key={s.sym} className="sigrow">
              <Link href={`/symbol/${s.sym}${at}`}><b className="sym">{s.sym}</b></Link>
              <span className="num">{isPx ? px : ""}</span>
              <span>{(isPx ? rest : [px, ...rest]).join(" · ")}</span>
              {s.is_new ? <span className="tag" title="Phiên trước chưa có tín hiệu này">mới</span> : <span />}
            </div>
          );
        })}
        {cut && <button className="btn sm" style={{ marginTop: 8 }} onClick={() => setAll({ ...all, [k]: true })}>Xem thêm {xs.length - SHOW} mã</button>}
      </div>
    );
  });
}
