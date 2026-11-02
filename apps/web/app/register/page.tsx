"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { AuthShell } from "@/components/AuthShell";

export default function RegisterPage() {
  const router = useRouter();
  const [name, setName] = useState("");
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
      await api("/auth/register", { method: "POST", body: JSON.stringify({ name: name.trim(), email: email.trim(), password }) });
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
        <h1 className="display-title mb-3 mt-10 text-5xl">Create account</h1>
        <p className="mb-8 text-sm leading-6 text-muted">Give your next brand a considered start.</p>
        <fieldset disabled={submitting} className="space-y-4">
          <div><label htmlFor="auth-name" className="label">Name</label><input id="auth-name" name="name" autoComplete="name" className="input mt-2" value={name} onChange={e => setName(e.target.value)} /></div>
          <div><label htmlFor="auth-email" className="label">Email</label><input id="auth-email" name="email" type="email" required autoComplete="username" className="input mt-2" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <div><label htmlFor="auth-password" className="label">Password</label><input id="auth-password" name="password" className="input mt-2" type="password" required minLength={8} autoComplete="new-password" aria-describedby="password-hint" value={password} onChange={e => setPassword(e.target.value)} /></div>
          <p id="password-hint" className="text-xs text-muted">Use at least 8 characters.</p>
        </fieldset>
        <div className="mt-4 space-y-4">
          {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          <button disabled={!ready || submitting} className="studio-button w-full" type="submit">{submitting ? "Creating account…" : "Create account"}</button>
          <p className="text-center text-sm text-muted">Have an account? <Link href="/login" className="text-ink underline">Log in</Link></p>
        </div>
      </form>
    </AuthShell>
  );
}
