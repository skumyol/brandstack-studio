"use client";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { useRef, useState } from "react";
import { LogOut, Settings2, FolderOpen, ArrowLeft, MoreHorizontal, MonitorPlay, ArrowLeftRight } from "lucide-react";
import { BrandWordmark } from "@/components/BrandWordmark";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu";

export function TopNav({ projectName, projectId, children, viewAction }: { projectName?: string; projectId?: number; children?: ReactNode; viewAction?: { label: string; onSelect: () => void } } = {}) {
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
      setError(err instanceof Error ? `Could not log out. ${err.message}` : "Could not log out. Try again.");
      pendingRef.current = false;
      setLoggingOut(false);
    }
  }
  return (
    <header className="z-20 shrink-0 border-b border-line bg-paper">
    {projectName ? <nav aria-label="Project navigation" className="project-topbar">
      <Link href="/projects" aria-label="Back to projects" className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-stonepanel"><ArrowLeft size={18}/></Link>
      <h1 className="min-w-0 flex-1 line-clamp-2 font-serif text-base font-normal leading-5 sm:line-clamp-none sm:truncate sm:text-xl sm:leading-7" title={projectName}>{projectName}</h1>
      <div className="project-nav-actions">{viewAction && <Button variant="ghost" size="sm" className="hidden sm:inline-flex" onClick={viewAction.onSelect}>{viewAction.label}</Button>}{children}</div>
      <DropdownMenu><DropdownMenuTrigger asChild><Button variant="ghost" size="icon" aria-label="Project actions" className="h-11 w-11"><MoreHorizontal size={18}/></Button></DropdownMenuTrigger><DropdownMenuContent align="end">
        {viewAction && <DropdownMenuItem className="sm:hidden" onSelect={viewAction.onSelect}><ArrowLeftRight size={15}/>{viewAction.label}</DropdownMenuItem>}
        {projectId && <DropdownMenuItem asChild><Link href={`/projects/${projectId}/present`}><MonitorPlay size={15}/>Present live</Link></DropdownMenuItem>}
        <DropdownMenuItem asChild><Link href="/projects"><FolderOpen size={15}/>Projects</Link></DropdownMenuItem><DropdownMenuItem asChild><Link href="/settings"><Settings2 size={15}/>Settings</Link></DropdownMenuItem><DropdownMenuSeparator/><DropdownMenuItem disabled={loggingOut} onSelect={() => void logout()}><LogOut size={15}/>{loggingOut ? "Logging out…" : "Log out"}</DropdownMenuItem>
      </DropdownMenuContent></DropdownMenu>
    </nav> : <nav aria-label="Main navigation" className="studio-main-nav flex min-h-20 flex-wrap items-center justify-between gap-x-5 gap-y-1 px-5 py-2 sm:px-8">
      <Link href="/projects" className="flex min-h-11 items-center" aria-label="BrandStack Studio"><BrandWordmark /></Link>
      <div className="flex items-center gap-1 sm:gap-3">
        <Link href="/projects" className="nav-link" aria-current={pathname.startsWith("/projects") ? "page" : undefined}><FolderOpen size={16} aria-hidden="true" />Projects</Link>
        <Link href="/settings" className="nav-link" aria-current={pathname === "/settings" ? "page" : undefined}><Settings2 size={16} aria-hidden="true" />Settings</Link>
        <span className="mx-1 h-5 border-l border-line" aria-hidden="true" />
        <button disabled={loggingOut} className="nav-link" onClick={logout}><LogOut size={16} aria-hidden="true" /><span className="hidden sm:inline">{loggingOut ? "Logging out…" : "Log out"}</span><span className="sr-only sm:hidden">{loggingOut ? "Logging out…" : "Log out"}</span></button>
      </div>
    </nav>}
    {error && <p role="alert" className="px-6 pb-2 text-sm text-red-700">{error}</p>}
    </header>
  );
}
