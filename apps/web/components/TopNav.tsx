"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export function TopNav() {
  const router = useRouter();
  async function logout() {
    try { await api("/auth/logout", { method: "POST" }); } catch {}
    router.push("/login");
  }
  return (
    <div className="flex shrink-0 items-center justify-between border-b border-line bg-paper/80 px-6 py-2.5 backdrop-blur">
      <Link href="/projects" className="text-base font-semibold tracking-tight">BrandStack Studio</Link>
      <div className="flex items-center gap-4 text-sm">
        <Link href="/projects" className="text-muted hover:text-ink">Projects</Link>
        <Link href="/settings" className="text-muted hover:text-ink">Settings</Link>
        <button className="text-muted hover:text-ink" onClick={logout}>Log out</button>
      </div>
    </div>
  );
}
