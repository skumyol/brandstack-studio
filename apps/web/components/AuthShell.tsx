import { PublicHeader } from "@/components/PublicHeader";

export function AuthShell({ children }: { children: React.ReactNode }) {
  return <main className="auth-layout">
    <PublicHeader solid />
    <div className="auth-content editorial-container">
      <section className="auth-story" aria-label="About BrandStack Studio">
        <p className="editorial-section-title text-accent">Brand strategy workspace</p>
        <h2 className="editorial-heading">From brief<br /><em>to client deck.</em></h2>
        <p>Work through each step of the brand workflow with AI agents, then send the results to your client for review.</p>
        <p className="auth-story-note">For hotel, retail, and place branding.</p>
      </section>
      <section className="auth-form-panel">{children}</section>
    </div>
  </main>;
}
