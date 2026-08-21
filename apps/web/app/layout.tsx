import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "BrandStack Studio",
  description: "AI workspace for serious brand strategy work."
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
