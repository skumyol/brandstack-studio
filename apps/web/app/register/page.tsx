"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import Link from "next/link";

export default function RegisterPage() {
  const router = useRouter();
  const [name, setName] = useState("Brand Strategist");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("password123");
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError("");
    try {
      await api<{ access_token: string }>("/auth/register", { method: "POST", body: JSON.stringify({ name, email, password }) });
      router.push("/projects");
    } catch (err: any) { setError(err.message); }
  }
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <form onSubmit={submit} className="studio-card w-full max-w-md p-8">
        <div className="label mb-4">BrandStack Studio</div>
        <h1 className="mb-6 text-3xl font-semibold">Create account</h1>
        <div className="space-y-4">
          <div><label className="label">Name</label><input className="input mt-2" value={name} onChange={e => setName(e.target.value)} /></div>
          <div><label className="label">Email</label><input className="input mt-2" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <div><label className="label">Password</label><input className="input mt-2" type="password" value={password} onChange={e => setPassword(e.target.value)} /></div>
          {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          <button className="studio-button w-full">Create account</button>
          <p className="text-center text-sm text-muted">Have an account? <Link href="/login" className="text-ink underline">Log in</Link></p>
        </div>
      </form>
    </main>
  );
}
