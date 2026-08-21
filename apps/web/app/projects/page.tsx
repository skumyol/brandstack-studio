"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Project, Organization, DashboardStats, ProjectSummary } from "@/lib/api";
import { TopNav } from "@/components/TopNav";

const projectTypes = [
  { value: "hotel", label: "Hotel Branding", fields: ["market", "client_name", "operator_name"] },
  { value: "retail", label: "Retail Branding", fields: ["market", "client_name"] },
  { value: "place", label: "Place Branding", fields: ["market", "client_name"] },
];

function timeAgo(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  const now = new Date();
  const diff = Math.floor((now.getTime() - d.getTime()) / 1000);
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
  return d.toLocaleDateString();
}

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [name, setName] = useState("New Hotel Brand");
  const [projectType, setProjectType] = useState("hotel");
  const [market, setMarket] = useState("");
  const [client, setClient] = useState("");
  const [operatorName, setOperatorName] = useState("");
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [orgId, setOrgId] = useState<number | null>(null);
  const [filterType, setFilterType] = useState<string>("all");
  const [sortBy, setSortBy] = useState<"activity" | "progress" | "name">("activity");

  async function load() {
    const [p, s] = await Promise.all([
      api<Project[]>("/projects"),
      api<DashboardStats>("/projects/dashboard/stats").catch(() => null),
    ]);
    setProjects(p);
    setStats(s);
    try { setOrgs(await api<Organization[]>("/organizations")); } catch {}
  }
  useEffect(() => { load().catch(err => setError(err.message)); }, []);

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    const project = await api<Project>("/projects", { method: "POST", body: JSON.stringify({ name, project_type: projectType, market, client_name: client, operator_name: operatorName, stage: "strategy", org_id: orgId }) });
    window.location.href = `/projects/${project.id}`;
  }

  const activeFields = projectTypes.find(t => t.value === projectType)?.fields || [];

  const summaries = stats?.projects || [];
  const filtered = summaries.filter(s => filterType === "all" || s.project_type === filterType);
  const sorted = [...filtered].sort((a, b) => {
    if (sortBy === "progress") return b.progress_pct - a.progress_pct;
    if (sortBy === "name") return a.name.localeCompare(b.name);
    return (b.last_activity || "").localeCompare(a.last_activity || "");
  });

  return (
    <main className="flex min-h-screen flex-col">
      <TopNav />
      <div className="mx-auto w-full max-w-5xl flex-1 p-6">
        <div className="mb-4 flex items-center justify-between">
          <h1 className="text-xl font-semibold">Projects</h1>
          <button className="studio-button text-sm" onClick={() => setShowForm(!showForm)}>{showForm ? "Cancel" : "+ New Project"}</button>
        </div>

        {error && <p className="mb-4 rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}</p>}

        {stats && (
          <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="studio-card p-3">
              <div className="text-[10px] uppercase tracking-wider text-muted">Projects</div>
              <div className="mt-1 text-2xl font-semibold">{stats.total_projects}</div>
            </div>
            <div className="studio-card p-3">
              <div className="text-[10px] uppercase tracking-wider text-muted">Outputs</div>
              <div className="mt-1 text-2xl font-semibold">{stats.total_outputs}</div>
            </div>
            <div className="studio-card p-3">
              <div className="text-[10px] uppercase tracking-wider text-muted">Messages</div>
              <div className="mt-1 text-2xl font-semibold">{stats.total_messages}</div>
            </div>
            <div className="studio-card p-3">
              <div className="text-[10px] uppercase tracking-wider text-muted">Critiques</div>
              <div className="mt-1 text-2xl font-semibold">{stats.total_critiques}</div>
            </div>
          </div>
        )}

        {showForm && (
          <form className="studio-card mb-4 p-4" onSubmit={createProject}>
            <div className="grid gap-3 sm:grid-cols-2">
              <div><label className="label">Type</label><select className="input mt-1" value={projectType} onChange={e => setProjectType(e.target.value)}>{projectTypes.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}</select></div>
              <div><label className="label">Name</label><input className="input mt-1" value={name} onChange={e => setName(e.target.value)} /></div>
              {orgs.length > 0 && (
                <div><label className="label">Organization</label><select className="input mt-1" value={orgId ?? ""} onChange={e => setOrgId(e.target.value ? Number(e.target.value) : null)}><option value="">Personal</option>{orgs.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select></div>
              )}
              {activeFields.includes("market") && <div><label className="label">Market</label><input className="input mt-1" value={market} onChange={e => setMarket(e.target.value)} /></div>}
              {activeFields.includes("client_name") && <div><label className="label">Client</label><input className="input mt-1" value={client} onChange={e => setClient(e.target.value)} /></div>}
              {activeFields.includes("operator_name") && <div><label className="label">Operator</label><input className="input mt-1" value={operatorName} onChange={e => setOperatorName(e.target.value)} /></div>}
            </div>
            <button className="studio-button mt-3 text-sm" type="submit">Create</button>
          </form>
        )}

        {sorted.length > 0 && (
          <div className="mb-3 flex items-center gap-2 text-xs">
            <select className="input flex-1 text-xs" value={filterType} onChange={e => setFilterType(e.target.value)}>
              <option value="all">All Types</option>
              <option value="hotel">Hotel</option>
              <option value="retail">Retail</option>
              <option value="place">Place</option>
            </select>
            <select className="input flex-1 text-xs" value={sortBy} onChange={e => setSortBy(e.target.value as any)}>
              <option value="activity">Sort: Recent Activity</option>
              <option value="progress">Sort: Progress</option>
              <option value="name">Sort: Name</option>
            </select>
          </div>
        )}

        <div className="grid gap-2">
          {sorted.map(p => (
            <Link key={p.id} href={`/projects/${p.id}`} className="studio-card block p-3 hover:bg-white/85">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="font-medium">{p.name}</div>
                  <div className="mt-0.5 text-xs text-muted">
                    {p.project_type} · {p.market || "No market"} · {p.client_name || "No client"}
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  <div className="text-xs text-muted">{timeAgo(p.last_activity)}</div>
                  {p.active_step && <div className="mt-0.5 text-[10px] text-accent">{p.active_step}</div>}
                </div>
              </div>
              <div className="mt-2 flex items-center gap-2">
                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-stonepanel">
                  <div
                    className="h-full rounded-full bg-accent transition-all"
                    style={{ width: `${p.progress_pct}%` }}
                  />
                </div>
                <span className="text-[10px] tabular-nums text-muted">
                  {p.completed_steps}/{p.total_steps} · {p.progress_pct}%
                </span>
              </div>
              <div className="mt-1.5 flex items-center gap-3 text-[10px] text-muted">
                <span>{p.output_count} outputs</span>
                <span>{p.message_count} messages</span>
                <span className="rounded-full bg-stonepanel/60 px-1.5 py-0.5">{p.stage}</span>
              </div>
            </Link>
          ))}
          {sorted.length === 0 && projects.length === 0 && (
            <p className="text-sm text-muted">No projects yet. Click &quot;New Project&quot; to get started.</p>
          )}
          {sorted.length === 0 && projects.length > 0 && (
            <p className="text-sm text-muted">No projects match this filter.</p>
          )}
        </div>
      </div>
    </main>
  );
}
