"use client";

import Link from "next/link";
import { useEffect } from "react";

export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-2xl flex-col justify-center px-6 py-16">
      <h1 className="display-title text-3xl">Something went wrong.</h1>
      <p className="mt-4 text-sm leading-6 text-muted">
        This part of BrandStack hit an unexpected error. Your projects and saved work are unaffected.
        Try again, or head back to your projects.
      </p>
      {error.digest && <p className="mt-3 text-xs text-muted">Reference: {error.digest}</p>}
      <div className="mt-8 flex flex-wrap items-center gap-3">
        <button type="button" onClick={() => reset()} className="studio-button text-sm">
          Try again
        </button>
        <Link href="/projects" className="studio-button-secondary text-sm">
          Back to projects
        </Link>
      </div>
    </main>
  );
}
