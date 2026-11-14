import { Layers2, ArrowUpRight } from "lucide-react";
import Link from "next/link";

export function AuthShell({ children }: { children: React.ReactNode }) {
  return <main className="auth-layout">
    <section className="auth-story" aria-label="About BrandStack Studio">
      <div className="auth-grid" aria-hidden="true" />
      <Link href="/" className="relative flex w-fit items-center gap-3 text-xl font-semibold"><Layers2 size={28} strokeWidth={1.5} aria-hidden="true" />BrandStack <span className="text-xs font-normal uppercase tracking-[.18em] text-paper/65">Studio</span></Link>
      <div className="relative max-w-lg py-20">
        <p className="mb-8 text-xs uppercase tracking-[.2em] text-[#C2D6B4]">Brand strategy workspace</p>
        <h2 className="display-title text-6xl xl:text-7xl">From brief<br /><em>to client deck.</em></h2>
        <p className="mt-8 max-w-sm text-base leading-7 text-paper/75">Work through each step of the brand workflow with AI agents, then send the results to your client for review.</p>
      </div>
      <div className="relative flex items-center justify-between border-t border-paper/20 pt-6 text-xs uppercase tracking-[.14em] text-paper/65"><span>For hotel, retail, and place branding</span><ArrowUpRight size={18} aria-hidden="true" /></div>
    </section>
    <section className="auth-form-panel">{children}</section>
  </main>;
}
