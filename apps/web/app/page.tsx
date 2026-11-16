import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { BrandWordmark } from "@/components/BrandWordmark";
import { PublicHeader } from "@/components/PublicHeader";

const process = [
  { number: "01", title: "Begin with the brief.", text: "Bring the place, people, and ambition into focus. Keep client references, research, and decisions together." },
  { number: "02", title: "Find a point of view.", text: "Work through positioning, story, naming, and identity with AI agents. Compare routes and decide what to keep." },
  { number: "03", title: "Make it ready to share.", text: "Save the strongest work, invite client feedback, and export your strategy as PDF, PowerPoint, Word, or InDesign." },
];

export default function Home() {
  return (
    <main className="entry-page">
      <PublicHeader solid />
      <section id="studio" className="entry-hero editorial-container">
        <p className="entry-hero-kicker">Brand strategy workspace</p>
        <h1>Run brand strategy<br /><em>from brief to handover.</em></h1>
        <div className="entry-hero-detail">
          <p className="editorial-lead">Bring the brief, the thinking, and the decisions into one place. Develop a point of view, then shape it into work you can share.</p>
          <div className="entry-actions">
            <Link href="/register" className="studio-button">Create studio account <ArrowRight size={17} aria-hidden="true" /></Link>
            <Link href="/login" className="editorial-link">Log in <ArrowRight size={17} aria-hidden="true" /></Link>
          </div>
        </div>
        <p className="entry-project-index">For hotel, retail, and place branding.</p>
      </section>
      <section id="process" className="entry-process">
        <div className="editorial-container">
          <h2 className="editorial-section-title">The process</h2>
          <ol className="entry-process-grid">{process.map(step => <li key={step.number}>
            <span className="entry-step-number">{step.number}</span>
            <h3 className="editorial-section-title">{step.title}</h3><p>{step.text}</p>
          </li>)}</ol>
        </div>
      </section>
      <section id="handover" className="entry-handover editorial-container">
        <div><h2 className="editorial-section-title">From thinking to handover.</h2><p className="editorial-lead">Clear directions.<br />Considered decisions.<br />Work ready to leave the studio.</p></div>
        <div className="entry-handover-copy">
          <p>Each project holds its brief, sources, conversations, and saved outputs. Later steps build on what came before, with your judgment guiding the work.</p>
          <p>Send a review link to your client, gather feedback, and keep a record of approvals. Download a PDF for reading or an editable file for the final presentation.</p>
          <Link href="/register" className="editorial-link">Start your first project <ArrowRight size={17} aria-hidden="true" /></Link>
        </div>
      </section>
      <footer className="entry-footer"><div className="editorial-container"><span>For hotel, retail, and place branding.</span><Link href="/" aria-label="BrandStack Studio"><BrandWordmark /></Link></div></footer>
    </main>
  );
}
