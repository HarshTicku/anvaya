import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-jakarta", display: "swap" });

export const metadata: Metadata = {
  title: "Anvaya — voice companion for long-term treatment",
  description: "Calls patients in their language, checks medicines, records symptoms, alerts caregivers.",
};

export const viewport: Viewport = { themeColor: "#eef1ec" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={jakarta.variable}>
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
