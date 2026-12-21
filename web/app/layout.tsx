import type { Metadata, Viewport } from "next";
import { Baloo_2, Mukta } from "next/font/google";
import "./globals.css";

const heading = Baloo_2({ subsets: ["latin"], weight: ["600", "700"], variable: "--heading" });
const body = Mukta({ subsets: ["latin", "devanagari"], weight: ["400", "500", "700"], variable: "--body" });

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Tell Genie what you feel like eating. It finds a dish that fits your diet, allergies and budget, and asks before ordering.",
};
export const viewport: Viewport = { themeColor: "#f6b70c" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${heading.variable} ${body.variable}`}>
      <body>{children}</body>
    </html>
  );
}
