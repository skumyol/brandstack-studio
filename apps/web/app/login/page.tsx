"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { AuthShell } from "@/components/AuthShell";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [ready, setReady] = useState(false);
  const pendingRef = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    setReady(true);
    return () => { mounted.current = false; };
  }, []);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (pendingRef.current) return;
    pendingRef.current = true;
    setSubmitting(true);
    setError("");
    try {
      await api("/auth/login", { method: "POST", body: JSON.stringify({ email: email.trim(), password }) });
      if (mounted.current) router.replace("/projects");
    } catch (err) {
      if (!mounted.current) return;
      setError(err instanceof TypeError ? "Could not connect. Check your connection and try again." : err instanceof Error ? err.message : "Please try again.");
      pendingRef.current = false;
      setSubmitting(false);
    }
  }
  return (
    <AuthShell>
      <form onSubmit={submit} className="w-full" aria-busy={submitting}>
        <Link href="/" className="label mb-4 block">BrandStack Studio</Link>
        <h1 className="display-title mb-3 mt-10 text-5xl">Log in</h1>
        <p className="mb-8 text-sm leading-6 text-muted">Pick up where your thinking left off.</p>
        <fieldset disabled={submitting} className="space-y-4">
          <div><label htmlFor="auth-email" className="label">Email</label><input id="auth-email" name="email" type="email" required autoComplete="username" className="input mt-2" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <div><label htmlFor="auth-password" className="label">Password</label><input id="auth-password" name="password" className="input mt-2" type="password" required autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} /></div>
        </fieldset>
        <div className="mt-4 space-y-4">
          {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          <button disabled={!ready || submitting} className="studio-button w-full" type="submit">{submitting ? "Logging in…" : "Log in"}</button>
          <p className="text-center text-sm text-muted">No account? <Link href="/register" className="text-ink underline">Register</Link></p>
        </div>
      </form>
    </AuthShell>
  );
}
