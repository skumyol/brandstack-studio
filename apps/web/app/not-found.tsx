import Link from "next/link";
import { PublicHeader } from "@/components/PublicHeader";

export default function NotFound() {
  return (
    <main>
      <PublicHeader solid />
      <section className="editorial-container flex min-h-[60dvh] flex-col justify-center py-16">
        <h1 className="display-title text-4xl">This page is not here.</h1>
        <p className="mt-4 max-w-xl text-sm leading-6 text-muted">
          The link may be old, or the page may have moved. Your projects are where you left them.
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-3">
          <Link href="/" className="studio-button text-sm">
            BrandStack Studio home
          </Link>
          <Link href="/login" className="editorial-link text-sm">
            Log in
          </Link>
        </div>
      </section>
    </main>
  );
}
