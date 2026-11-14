import { Layers2, ArrowUpRight } from "lucide-react";
import Link from "next/link";

export function AuthShell({ children }: { children: React.ReactNode }) {
  return <main className="auth-layout">
    <header className="brand-field flex items-center gap-3 px-6 py-6 lg:hidden"><Layers2 size={22} strokeWidth={1.5} aria-hidden="true"/><Link href="/" className="wordmark">BrandStack <span className="ml-2 font-sans text-xs tracking-normal">Studio</span></Link></header>
    <section className="auth-story" aria-label="About BrandStack Studio">
      <div className="auth-art brand-field" aria-hidden="true" />
      <Link href="/" className="wordmark relative flex w-fit items-center gap-3"><Layers2 size={26} strokeWidth={1.5} aria-hidden="true" />BrandStack <span className="font-sans text-xs tracking-normal">Studio</span></Link>
      <div className="relative max-w-lg py-20">
        <p className="mb-8 text-xs">Brand strategy workspace</p>
        <h2 className="display-title text-[40px] xl:text-5xl">From brief<br /><em>to client deck.</em></h2>
        <p className="mt-8 max-w-sm text-sm leading-7">Work through each step of the brand workflow with AI agents, then send the results to your client for review.</p>
      </div>
      <div className="relative flex items-center justify-between border-t border-ink/30 pt-6 text-xs"><span>For hotel, retail, and place branding</span><ArrowUpRight size={18} aria-hidden="true" /></div>
    </section>
    <section className="auth-form-panel">{children}</section>
  </main>;
}
