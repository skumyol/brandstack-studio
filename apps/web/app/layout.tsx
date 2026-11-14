import "./globals.css";
import type { Metadata } from "next";
import localFont from "next/font/local";
import { TooltipProvider } from "@/components/ui/tooltip";

const editorial = localFont({
  src: [
    { path: "./fonts/charter_regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/charter_italic.woff2", weight: "400", style: "italic" },
    { path: "./fonts/charter_bold.woff2", weight: "700", style: "normal" },
    { path: "./fonts/charter_bold_italic.woff2", weight: "700", style: "italic" },
  ],
  variable: "--font-editorial",
  display: "swap",
  fallback: ["Georgia", "Times New Roman", "serif"],
  adjustFontFallback: "Times New Roman",
  preload: false,
});

const functional = localFont({
  src: [
    { path: "./fonts/merriweather-sans-variable.woff2", weight: "300 800", style: "normal" },
    { path: "./fonts/merriweather-sans-italic-variable.woff2", weight: "300 800", style: "italic" },
  ],
  variable: "--font-functional",
  display: "swap",
  fallback: ["Arial", "Helvetica", "sans-serif"],
  adjustFontFallback: "Arial",
});

export const metadata: Metadata = {
  title: "BrandStack Studio",
  description: "AI workspace for brand strategists."
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en" className={`${editorial.variable} ${functional.variable}`}><body><TooltipProvider>{children}</TooltipProvider></body></html>;
}
