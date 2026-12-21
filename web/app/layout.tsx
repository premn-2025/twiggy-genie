import type { Metadata, Viewport } from "next";
import { Inter, Manrope, Noto_Sans_Devanagari } from "next/font/google";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/chat.css";
import "./styles/pages.css";
import "./styles/table.css";

const heading = Manrope({ subsets: ["latin"], variable: "--heading" });
const body = Inter({ subsets: ["latin"], variable: "--body" });
const hindi = Noto_Sans_Devanagari({ subsets: ["devanagari"], variable: "--hindi", preload: false });

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Your cravings. Your rules. Tell Genie what you feel like, and it finds food that fits your diet, allergies and budget.",
};
export const dynamic = "force-dynamic"; // a page built in advance could not carry the nonce from proxy.ts
export const viewport: Viewport = { themeColor: "#FAF8F4", viewportFit: "cover", interactiveWidget: "resizes-content" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${heading.variable} ${body.variable} ${hindi.variable}`}>
      <body>{children}</body>
    </html>
  );
}
