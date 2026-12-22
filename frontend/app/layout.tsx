import type { Metadata } from "next";
import Link from "next/link";
import Bell from "@/components/Bell";
import NavLinks from "@/components/NavLinks";
import ThemeToggle from "@/components/ThemeToggle";
import { Logo } from "@/components/ui";
import { THEME_SCRIPT } from "@/lib/themeScript";
import "./globals.css";

export const metadata: Metadata = {
  title: "Wyckoff Scanner",
  description: "Quét cổ phiếu Việt Nam theo phương pháp Wyckoff mỗi cuối ngày",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=IBM+Plex+Sans+Condensed:wght@400;500;600&display=swap"
        />
      </head>
      <body>
        <header className="topbar">
          <nav className="nav">
            <Link href="/" className="brand"><Logo />Wyckoff Scanner</Link>
            <NavLinks />
            <ThemeToggle />
            <Bell />
          </nav>
        </header>
        <div className="wrap">
          {children}
          <p className="foot">
            Bộ lọc tự động theo Wyckoff, cần xem lại biểu đồ trước khi quyết định. Không phải khuyến nghị đầu tư.
          </p>
        </div>
      </body>
    </html>
  );
}
