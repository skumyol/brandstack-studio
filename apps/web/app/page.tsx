import Link from "next/link";
export default function Home() {
  return (
    <main className="min-h-screen p-8">
      <section className="mx-auto flex max-w-5xl flex-col gap-8 py-20">
        <div className="label">BrandStack Studio</div>
        <h1 className="max-w-3xl text-6xl font-semibold leading-[1.02] tracking-tight">The AI project studio for serious brand strategy work.</h1>
        <p className="max-w-2xl text-xl leading-8 text-muted">Build hotel, retail, and place-branding projects from brief to positioning, story, experience, critique, deck, and InDesign-ready export.</p>
        <div className="flex gap-3">
          <Link className="studio-button" href="/login">Enter Studio</Link>
          <Link className="studio-button-secondary" href="/register">Create Account</Link>
        </div>
      </section>
    </main>
  );
}
