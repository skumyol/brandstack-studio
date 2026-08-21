"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import Link from "next/link";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("demo@brandstack.dev");
  const [password, setPassword] = useState("password123");
  const [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError("");
    try {
      await api<{ access_token: string }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      router.push("/projects");
    } catch (err: any) { setError(err.message); }
  }
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <form onSubmit={submit} className="studio-card w-full max-w-md p-8">
        <div className="label mb-4">BrandStack Studio</div>
        <h1 className="mb-6 text-3xl font-semibold">Log in</h1>
        <div className="space-y-4">
          <div><label className="label">Email</label><input className="input mt-2" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <div><label className="label">Password</label><input className="input mt-2" type="password" value={password} onChange={e => setPassword(e.target.value)} /></div>
          {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          <button className="studio-button w-full">Log in</button>
          <p className="text-center text-sm text-muted">No account? <Link href="/register" className="text-ink underline">Register</Link></p>
        </div>
      </form>
    </main>
  );
}
