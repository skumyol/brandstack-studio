import "./globals.css";
import type { Metadata } from "next";
import { TooltipProvider } from "@/components/ui/tooltip";

export const metadata: Metadata = {
  title: "BrandStack Studio",
  description: "AI workspace for brand strategists."
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><TooltipProvider>{children}</TooltipProvider></body></html>;
}
