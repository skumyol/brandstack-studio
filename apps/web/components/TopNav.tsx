"use client";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { useRef, useState } from "react";
import { Layers2, LogOut, Settings2, FolderOpen } from "lucide-react";

export function TopNav() {
  const router = useRouter();
  const pathname = usePathname();
  const [loggingOut, setLoggingOut] = useState(false);
  const [error, setError] = useState("");
  const pendingRef = useRef(false);
  async function logout() {
    if (pendingRef.current) return;
    pendingRef.current = true;
    setLoggingOut(true);
    setError("");
    try {
      await api("/auth/logout", { method: "POST" });
      router.replace("/login");
    } catch (err) {
      setError(err instanceof Error ? `Could not log out. ${err.message}` : "Could not log out. Please try again.");
      pendingRef.current = false;
      setLoggingOut(false);
    }
  }
  return (
    <header className="z-20 shrink-0 border-b border-line bg-paper">
    <nav aria-label="Main navigation" className="flex min-h-[76px] flex-wrap items-center justify-between gap-x-5 gap-y-1 px-5 py-2 sm:px-8">
      <Link href="/projects" className="flex min-h-11 items-center gap-3" aria-label="BrandStack Studio">
        <span className="flex h-9 w-9 items-center justify-center rounded-md bg-ink text-paper"><Layers2 size={21} strokeWidth={1.5} aria-hidden="true" /></span>
        <span className="hidden text-lg font-semibold tracking-tight min-[480px]:inline">BrandStack<span className="ml-2 hidden text-xs font-normal uppercase tracking-[.16em] text-muted sm:inline">Studio</span></span>
      </Link>
      <div className="flex items-center gap-1 sm:gap-3">
        <Link href="/projects" className="nav-link" aria-current={pathname.startsWith("/projects") ? "page" : undefined}><FolderOpen size={16} aria-hidden="true" />Projects</Link>
        <Link href="/settings" className="nav-link" aria-current={pathname === "/settings" ? "page" : undefined}><Settings2 size={16} aria-hidden="true" />Settings</Link>
        <span className="mx-1 h-5 border-l border-line" aria-hidden="true" />
        <button disabled={loggingOut} className="nav-link" onClick={logout}><LogOut size={16} aria-hidden="true" /><span className="hidden sm:inline">{loggingOut ? "Logging out…" : "Log out"}</span><span className="sr-only sm:hidden">{loggingOut ? "Logging out…" : "Log out"}</span></button>
      </div>
    </nav>
    {error && <p role="alert" className="px-6 pb-2 text-sm text-red-700">{error}</p>}
    </header>
  );
}
