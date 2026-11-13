"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, Project, Organization, DashboardStats, StyleProfile, ProjectTemplate, listStyleProfiles, listOrgTemplates, listGlobalTemplates, createProjectFromTemplate } from "@/lib/api";
import { ArrowRight, Search, Plus, FolderOpen, X } from "lucide-react";
import { TopNav } from "@/components/TopNav";
import { MyWork } from "@/components/MyWork";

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
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [creating, setCreating] = useState(false);
  const creatingRef = useRef(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [name, setName] = useState("");
  const [projectType, setProjectType] = useState("hotel");
  const [market, setMarket] = useState("");
  const [client, setClient] = useState("");
  const [operatorName, setOperatorName] = useState("");
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [orgId, setOrgId] = useState<number | null>(null);
  const [filterType, setFilterType] = useState<string>("all");
  const [query, setQuery] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);
  const [sortBy, setSortBy] = useState<"activity" | "progress" | "name">("activity");
  const [styleProfiles, setStyleProfiles] = useState<StyleProfile[]>([]);
  const [orgTemplates, setOrgTemplates] = useState<ProjectTemplate[]>([]);
  const [globalTemplates, setGlobalTemplates] = useState<ProjectTemplate[]>([]);
  const [styleProfileId, setStyleProfileId] = useState<number | null>(null);
  const [templateId, setTemplateId] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    listGlobalTemplates().then(t => { if (!cancelled) setGlobalTemplates(t); }).catch(() => {});
    if (!orgId) {
      setStyleProfiles([]); setOrgTemplates([]);
      return () => { cancelled = true; };
    }
    Promise.all([listStyleProfiles(orgId), listOrgTemplates(orgId)])
      .then(([s, t]) => {
        if (cancelled) return;
        setStyleProfiles(s);
        setOrgTemplates(t);
      })
      .catch(() => { if (!cancelled) { setStyleProfiles([]); setOrgTemplates([]); } });
    return () => { cancelled = true; };
  }, [orgId]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    api<Project[]>("/projects").then(p => {
      if (!cancelled) setProjects(p);
    }).catch(err => {
      if (cancelled) return;
      setError(err.message);
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
    }).finally(() => { if (!cancelled) setLoading(false); });
    api<DashboardStats>("/projects/dashboard/stats").then(s => {
      if (!cancelled) setStats(s);
    }).catch(() => { if (!cancelled) setStats(null); });
    api<Organization[]>("/organizations").then(o => {
      if (!cancelled) setOrgs(o);
    }).catch(() => { if (!cancelled) setOrgs([]); });
    return () => { cancelled = true; };
  }, [loadAttempt, router]);

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    if (creatingRef.current) return;
    setError("");
    if (!name.trim()) { setError("Enter a project name."); return; }
    creatingRef.current = true;
    setCreating(true);
    try {
      const payload = { name: name.trim(), project_type: projectType, market, client_name: client, operator_name: activeFields.includes("operator_name") ? operatorName : "", stage: "strategy", org_id: orgId, style_profile_id: styleProfileId };
      const project = templateId
        ? await createProjectFromTemplate({ ...payload, template_id: templateId })
        : await api<Project>("/projects", { method: "POST", body: JSON.stringify(payload) });
      router.push(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the project. Please try again.");
      creatingRef.current = false;
      setCreating(false);
    }
  }

  const activeFields = projectTypes.find(t => t.value === projectType)?.fields || [];

  const summaries = projects.map(p => ({ ...p, summary: stats?.projects.find(s => s.id === p.id) }));
  const filtered = summaries.filter(s => (filterType === "all" || s.project_type === filterType) && `${s.name} ${s.client_name} ${s.market}`.toLowerCase().includes(query.trim().toLowerCase()));
  const sorted = [...filtered].sort((a, b) => {
    if (sortBy === "progress") return (b.summary?.progress_pct ?? -1) - (a.summary?.progress_pct ?? -1);
    if (sortBy === "name") return a.name.localeCompare(b.name);
    return (b.summary?.last_activity || "").localeCompare(a.summary?.last_activity || "");
  });

  return (
    <main className="flex min-h-screen flex-col">
      <TopNav />
      <div className="page-container flex-1">
        <div className="mb-10 flex flex-wrap items-end justify-between gap-6">
          <div><p className="label mb-4">Your studio / Projects</p><h1 className="display-title text-5xl sm:text-6xl">Good brands start here.</h1><p className="mt-4 text-sm leading-6 text-muted">A place for every brief. A clear path from strategy to handover.</p></div>
          <button className={showForm ? "studio-button-secondary" : "studio-button"} aria-label={showForm ? "Cancel" : "+ New project"} aria-expanded={showForm} aria-controls="new-project-form" disabled={creating} onClick={() => { setShowForm(!showForm); setError(""); }}>{showForm ? <><X size={16} aria-hidden="true" />Cancel</> : <><span aria-hidden="true">+</span><span>New project</span></>}</button>
        </div>

        {error && <div role="alert" className="mb-4 rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}{!showForm && <button className="ml-3 underline" onClick={() => setLoadAttempt(attempt => attempt + 1)}>Retry</button>}</div>}

        {!loading && !error && <dl className="mb-10 grid grid-cols-2 gap-y-6 border-y border-line py-6 sm:grid-cols-4">
          {[{ label: "Projects in the studio", value: projects.length }, { label: "Saved outputs", value: stats?.total_outputs }, { label: "Conversations", value: stats?.total_messages }, { label: "Critiques", value: stats?.total_critiques }].map(item => <div key={item.label} className="border-l border-line pl-5 first:border-l-0 first:pl-0 sm:pl-8"><dt className="text-xs text-muted">{item.label}</dt><dd className="mt-2 text-3xl font-medium tabular-nums">{item.value ?? "—"}</dd></div>)}
        </dl>}

        {!loading && !error && projects.length > 0 && <MyWork />}

        {showForm && (
          <form id="new-project-form" className="studio-card mb-8 p-6 sm:p-8" onSubmit={createProject}>
            <div className="mb-6"><p className="label mb-2">A new beginning</p><h2 className="text-xl font-medium">Set the scene.</h2><p className="mt-2 text-sm text-muted">Start with a name. You can develop the brief inside your workspace.</p></div>
            <fieldset disabled={creating} className="grid gap-5 sm:grid-cols-2">
              <div><label htmlFor="project-type" className="label">Type</label><select id="project-type" className="input mt-1" value={projectType} onChange={e => setProjectType(e.target.value)}>{projectTypes.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}</select></div>
              <div><label htmlFor="project-name" className="label">Name</label><input id="project-name" autoFocus placeholder="e.g. Morrow House Singapore" required maxLength={255} className="input mt-1" value={name} onChange={e => setName(e.target.value)} /></div>
              {orgs.length > 0 && (
                <div><label htmlFor="project-organization" className="label">Organization</label><select id="project-organization" className="input mt-1" value={orgId ?? ""} onChange={e => { setOrgId(e.target.value ? Number(e.target.value) : null); setStyleProfileId(null); setTemplateId(null); }}><option value="">Personal</option>{orgs.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select></div>
              )}
              {(globalTemplates.length > 0 || orgTemplates.length > 0) && (
                <div><label htmlFor="project-template" className="label">Start from template</label><select id="project-template" className="input mt-1" value={templateId ?? ""} onChange={e => { const id = e.target.value ? Number(e.target.value) : null; setTemplateId(id); const t = [...orgTemplates, ...globalTemplates].find(x => x.id === id); if (t && projectTypes.some(pt => pt.value === t.project_type)) setProjectType(t.project_type); }}>
                  <option value="">Blank project</option>
                  {globalTemplates.length > 0 && <optgroup label="Built-in">{globalTemplates.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</optgroup>}
                  {orgTemplates.length > 0 && <optgroup label="Studio">{orgTemplates.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</optgroup>}
                </select></div>
              )}
              {styleProfiles.length > 0 && (
                <div><label htmlFor="project-style" className="label">Deck style</label><select id="project-style" className="input mt-1" value={styleProfileId ?? ""} onChange={e => setStyleProfileId(e.target.value ? Number(e.target.value) : null)}><option value="">Default style</option>{styleProfiles.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
              )}
              {activeFields.includes("market") && <div><label htmlFor="project-market" className="label">Market</label><input id="project-market" placeholder="e.g. Singapore" className="input mt-1" value={market} onChange={e => setMarket(e.target.value)} /></div>}
              {activeFields.includes("client_name") && <div><label htmlFor="project-client" className="label">Client</label><input id="project-client" placeholder="Client or company name" className="input mt-1" value={client} onChange={e => setClient(e.target.value)} /></div>}
              {activeFields.includes("operator_name") && <div><label htmlFor="project-operator" className="label">Operator</label><input id="project-operator" className="input mt-1" value={operatorName} onChange={e => setOperatorName(e.target.value)} /></div>}
            </fieldset>
            <button disabled={creating} className="studio-button mt-6 text-sm" type="submit">{creating ? "Creating…" : "Create"}</button>
          </form>
        )}

        <div className="mb-5 flex items-center justify-between gap-4"><h2 className="text-lg font-medium">Project collection <span className="ml-2 text-sm font-normal text-muted">{loading ? "" : String(projects.length).padStart(2, "0")}</span></h2><span className="hidden text-xs text-muted sm:block">Brief. Explore. Define. Deliver.</span></div>
        {projects.length > 0 && (
          <div className="mb-5 flex flex-wrap items-center gap-3">
            <div className="relative min-w-[180px] flex-1"><Search size={16} className="pointer-events-none absolute left-3 top-3.5 text-muted" aria-hidden="true" /><input ref={searchRef} aria-label="Search projects" type="search" className="input pl-10" placeholder="Search projects, clients, markets…" value={query} onChange={e => setQuery(e.target.value)} /></div>
            <select aria-label="Filter projects by type" className="input w-auto flex-1 sm:flex-none" value={filterType} onChange={e => setFilterType(e.target.value)}>
              <option value="all">All types</option><option value="hotel">Hotel</option><option value="retail">Retail</option><option value="place">Place</option>
            </select>
            <select aria-label="Sort projects" className="input w-auto flex-1 sm:flex-none" value={sortBy} onChange={e => setSortBy(e.target.value as typeof sortBy)}>
              <option value="activity">Sort: Recent activity</option><option value="progress">Sort: Progress</option><option value="name">Sort: Name</option>
            </select>
          </div>
        )}
        <div className="grid gap-3" aria-busy={loading}>
          {loading && <div role="status" className="space-y-3"><span className="sr-only">Loading projects…</span>{[0,1,2].map(i => <div key={i} className="h-32 animate-pulse rounded-lg border border-line bg-stonepanel/60" />)}</div>}
          {sorted.map(p => (
            <Link key={p.id} href={`/projects/${p.id}`} className="project-row group">
              <div className="min-w-0"><div className="mb-2 flex items-center gap-3 text-xs text-muted"><span className="capitalize">{p.project_type} branding</span><span aria-hidden="true">/</span><span className="capitalize">{p.stage.replace(/_/g, " ")}</span></div><h3 className="break-words text-xl font-medium tracking-tight">{p.name}</h3><p className="mt-2 truncate text-sm text-muted">{[p.client_name, p.market].filter(Boolean).join(" · ") || "Ready for your brief"}</p></div>
              <div className="text-sm"><p className="text-xs text-muted">Current focus</p><p className="mt-2 font-medium capitalize">{p.summary?.active_step?.replace(/_/g, " ") || "Project brief"}</p><p className="mt-1 text-xs text-muted">{p.summary ? `${p.summary.output_count} outputs · ${timeAgo(p.summary.last_activity)}` : "Open workspace"}</p></div>
              <div>{p.summary ? <><div className="mb-2 flex justify-between text-xs"><span className="text-muted">{p.summary.completed_steps}/{p.summary.total_steps} steps</span><span className="font-medium tabular-nums">{Math.round(p.summary.progress_pct)}%</span></div><div role="progressbar" aria-label={`${p.name} progress`} aria-valuenow={p.summary.progress_pct} aria-valuemin={0} aria-valuemax={100} className="h-1.5 overflow-hidden rounded-full bg-stonepanel"><div className="h-full rounded-full bg-accent" style={{width: `${Math.max(0, Math.min(100, p.summary.progress_pct))}%`}} /></div></> : <span className="text-xs text-muted">Progress unavailable</span>}</div>
              <ArrowRight size={20} aria-hidden="true" className="project-arrow hidden text-accent transition-transform lg:block" />
            </Link>
          ))}
          {!loading && !error && sorted.length === 0 && <div className="rounded-lg border border-dashed border-line px-6 py-16 text-center"><FolderOpen size={32} strokeWidth={1.25} className="mx-auto mb-5 text-accent" aria-hidden="true" /><h3 className="display-title text-3xl">{projects.length ? "A little too specific?" : "Your next brand starts with a brief."}</h3><p className="mt-3 text-sm text-muted">{projects.length ? "No projects match this filter." : 'No projects yet. Click "New project" to get started.'}</p><button className="studio-button-secondary mt-6" onClick={() => { if (projects.length) { setQuery(""); setFilterType("all"); searchRef.current?.focus(); } else setShowForm(true); }}>{projects.length ? "Clear filters" : "Start a project"}</button></div>}
        </div>
        <p className="mt-10 border-t border-line pt-5 text-xs text-muted">BrandStack Studio <span className="mx-2">/</span> Thoughtfully built for the work behind the brand.</p>
      </div>
    </main>
  );
}
