"use client";
import { ReactNode } from "react";

type Branding = { logo_url?: string; primary_color?: string; secondary_color?: string; font?: string };
export function ClientPortalLayout({ branding, children }: { branding?: Branding; children: ReactNode }) {
  const style = {
    "--portal-primary": branding?.primary_color || "#111111",
    "--portal-secondary": branding?.secondary_color || "#FFFFFF",
    fontFamily: branding?.font || "inherit",
  } as React.CSSProperties;
  return <div style={style} className="min-h-screen bg-[var(--portal-secondary)] text-[var(--portal-primary)]">{children}</div>;
}
