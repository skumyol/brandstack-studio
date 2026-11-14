"use client";
import { humanize } from "@/lib/utils";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, Project, Organization, DashboardStats, StyleProfile, ProjectTemplate, listStyleProfiles, listOrgTemplates, listGlobalTemplates, createProjectFromTemplate } from "@/lib/api";
import { ArrowRight, Search, Plus, FolderOpen, ChartNoAxesColumn, ChevronLeft, ChevronRight } from "lucide-react";
import { TopNav } from "@/components/TopNav";
import { MyWork } from "@/components/MyWork";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

const projectTypes = [
  { value: "hotel", label: "Hotel branding", fields: ["market", "client_name", "operator_name"] },
  { value: "retail", label: "Retail branding", fields: ["market", "client_name"] },
  { value: "place", label: "Place branding", fields: ["market", "client_name"] },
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
  const [createError, setCreateError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const createTrigger = useRef<HTMLButtonElement>(null);
  const listViewport = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(6);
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

  useLayoutEffect(() => {
    const viewport = listViewport.current;
    if (!viewport) return;
    const fitRows = () => {
      const rowHeight = parseFloat(getComputedStyle(viewport).getPropertyValue("--project-row-height")) || 72;
      setPageSize(Math.max(1, Math.floor(viewport.clientHeight / rowHeight)));
    };
    fitRows();
    const observer = new ResizeObserver(fitRows);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, []);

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
    setCreateError("");
    if (!name.trim()) { setCreateError("Enter a project name."); return; }
    creatingRef.current = true;
    setCreating(true);
    try {
      const payload = { name: name.trim(), project_type: projectType, market, client_name: client, operator_name: activeFields.includes("operator_name") ? operatorName : "", stage: "strategy", org_id: orgId, style_profile_id: styleProfileId };
      const project = templateId
        ? await createProjectFromTemplate({ ...payload, template_id: templateId })
        : await api<Project>("/projects", { method: "POST", body: JSON.stringify(payload) });
      router.push(`/projects/${project.id}`);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Could not create the project. Try again.");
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
  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const currentPage = Math.min(page, pageCount);
  const firstIndex = (currentPage - 1) * pageSize;
  const visibleProjects = sorted.slice(firstIndex, firstIndex + pageSize);
  useEffect(() => { setPage(previous => Math.min(previous, pageCount)); }, [pageCount]);

  return (
    <main className="flex h-dvh min-h-0 flex-col overflow-hidden">
      <TopNav />
      <div className="mx-auto flex min-h-0 w-full max-w-[1240px] flex-1 flex-col px-4 py-4 sm:px-8 sm:py-6">
        <div className="mb-4 flex shrink-0 flex-wrap items-center justify-between gap-2 sm:mb-5">
          <div className="flex min-w-0 items-center gap-3"><h1 className="page-title">Projects</h1><span className="hidden text-sm tabular-nums text-muted sm:inline">{loading ? "" : projects.length}</span></div>
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            {!loading && projects.length > 0 && <MyWork />}
            <Popover><PopoverTrigger asChild><button className="studio-button-secondary min-w-11 px-3" aria-label="Studio overview" title="Studio overview"><ChartNoAxesColumn size={16}/><span className="hidden md:inline">Overview</span></button></PopoverTrigger><PopoverContent align="end" className="max-w-[calc(100vw-2rem)]"><h2 className="text-sm font-medium">Studio overview</h2><dl className="mt-3 divide-y divide-line">
              {[{ label: "Projects in the studio", value: projects.length }, { label: "Saved outputs", value: stats?.total_outputs }, { label: "Conversations", value: stats?.total_messages }, { label: "Critiques", value: stats?.total_critiques }].map(item => <div key={item.label} className="flex items-center justify-between gap-4 py-2 text-sm"><dt className="text-muted">{item.label}</dt><dd className="font-medium tabular-nums">{item.value ?? "—"}</dd></div>)}
            </dl></PopoverContent></Popover>
            <button ref={createTrigger} className="studio-button px-3 sm:px-4" aria-label="+ New project" aria-haspopup="dialog" disabled={creating} onClick={() => { setShowForm(true); setCreateError(""); }}><Plus size={16} aria-hidden="true"/><span>New project</span></button>
          </div>
        </div>

        {error && <div role="alert" className="mb-4 shrink-0 rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}<button className="ml-3 underline" onClick={() => setLoadAttempt(attempt => attempt + 1)}>Retry</button></div>}

        <Dialog open={showForm} onOpenChange={open => { if (!creatingRef.current) setShowForm(open); }}><DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-xl" onCloseAutoFocus={event => { event.preventDefault(); createTrigger.current?.focus(); }} onEscapeKeyDown={event => { if (creatingRef.current) event.preventDefault(); }} onPointerDownOutside={event => { if (creatingRef.current) event.preventDefault(); }}>
          <DialogHeader><DialogTitle>New project</DialogTitle><DialogDescription>Give your project a name and choose a starting point.</DialogDescription></DialogHeader>
          <form id="new-project-form" onSubmit={createProject}>
            {createError && <p role="alert" className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{createError}</p>}
            <fieldset disabled={creating} className="grid gap-4 sm:grid-cols-2">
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
            <div className="mt-6 flex justify-end gap-2"><button type="button" className="studio-button-secondary" disabled={creating} onClick={() => setShowForm(false)}>Cancel</button><button disabled={creating} className="studio-button text-sm" type="submit">{creating ? "Creating…" : "Create"}</button></div>
          </form>
        </DialogContent></Dialog>

        {projects.length > 0 && (
          <div className="mb-4 flex shrink-0 flex-wrap items-center gap-2">
            <div className="relative min-w-0 basis-full sm:basis-0 sm:flex-1"><Search size={16} className="pointer-events-none absolute left-3 top-3.5 text-muted" aria-hidden="true" /><input ref={searchRef} aria-label="Search projects" type="search" className="input pl-10" placeholder="Search projects, clients, markets…" value={query} onChange={e => { setQuery(e.target.value); setPage(1); }} /></div>
            <select aria-label="Filter projects by type" className="input w-auto flex-1 sm:flex-none" value={filterType} onChange={e => { setFilterType(e.target.value); setPage(1); }}>
              <option value="all">All types</option><option value="hotel">Hotel</option><option value="retail">Retail</option><option value="place">Place</option>
            </select>
            <select aria-label="Sort projects" className="input w-auto flex-1 sm:flex-none" value={sortBy} onChange={e => { setSortBy(e.target.value as typeof sortBy); setPage(1); }}>
              <option value="activity">Recent activity</option><option value="progress">Most progress</option><option value="name">Name A–Z</option>
            </select>
          </div>
        )}
        <section aria-label="Project collection" className="project-collection flex min-h-0 flex-1 flex-col overflow-hidden border-y border-line bg-white">
          <div className="projects-columns hidden shrink-0 border-b border-line bg-paper/60 px-4 py-3 text-xs font-medium text-muted sm:grid" aria-hidden="true"><span>Project</span><span className="hidden lg:block">Type</span><span>Current focus</span><span>Progress</span><span className="hidden lg:block">Updated</span><span/></div>
          <div ref={listViewport} className="min-h-0 flex-1 overflow-hidden" aria-busy={loading}>
          {loading && <div role="status"><span className="sr-only">Loading projects…</span>{Array.from({length: pageSize}, (_, i) => <div key={i} className="project-row animate-pulse"><div className="h-3 w-2/3 rounded bg-stonepanel"/></div>)}</div>}
          {visibleProjects.map(p => (
            <Link key={p.id} href={`/projects/${p.id}`} className="project-row group">
              <div className="min-w-0"><h2 className="truncate text-sm font-medium" title={p.name}>{p.name}</h2><p className="mt-1 truncate text-xs text-muted" title={[p.client_name, p.market].filter(Boolean).join(" · ")}>{[p.client_name, p.market].filter(Boolean).join(" · ") || "Ready for your brief"}</p><p className="mt-1 truncate text-xs capitalize text-muted sm:hidden">{p.project_type} · {humanize(p.summary?.active_step) || humanize(p.stage)}</p></div>
              <span className="hidden text-xs capitalize text-muted lg:block">{p.project_type}</span>
              <div className="hidden min-w-0 text-sm sm:block"><p className="truncate capitalize" title={humanize(p.summary?.active_step)}>{humanize(p.summary?.active_step) || "Project brief"}</p><p className="mt-1 text-xs text-muted">{p.summary ? `${p.summary.output_count} outputs` : "Open workspace"}</p></div>
              <div>{p.summary ? <><div className="mb-2 flex justify-between text-xs"><span className="hidden text-muted sm:inline">{p.summary.completed_steps}/{p.summary.total_steps} steps</span><span className="font-medium tabular-nums">{Math.round(p.summary.progress_pct)}%</span></div><div role="progressbar" aria-label={`${p.name} progress`} aria-valuenow={p.summary.progress_pct} aria-valuemin={0} aria-valuemax={100} aria-valuetext={`${p.summary.completed_steps} of ${p.summary.total_steps} steps, ${Math.round(p.summary.progress_pct)}%`} className="h-1 overflow-hidden rounded-full bg-stonepanel"><div className="h-full rounded-full bg-accent" style={{width: `${Math.max(0, Math.min(100, p.summary.progress_pct))}%`}} /></div></> : <span className="text-xs text-muted">Progress unavailable</span>}</div>
              <span className="hidden text-xs text-muted lg:block">{timeAgo(p.summary?.last_activity ?? null)}</span>
              <ArrowRight size={16} aria-hidden="true" className="project-arrow text-muted transition-transform group-hover:text-accent" />
            </Link>
          ))}
          {!loading && !error && sorted.length === 0 && <div className="flex h-full flex-col items-center justify-center px-6 py-6 text-center"><FolderOpen size={28} strokeWidth={1.25} className="mb-4 text-accent" aria-hidden="true" /><h2 className="text-xl font-medium">{projects.length ? "No matches" : "No projects yet"}</h2><p className="mt-2 max-w-sm text-sm text-muted">{projects.length ? "No projects match this filter." : 'Create a project to write its brief and start the workflow.'}</p><button className="studio-button-secondary mt-5" onClick={() => { if (projects.length) { setQuery(""); setFilterType("all"); setPage(1); searchRef.current?.focus(); } else { setShowForm(true); setCreateError(""); } }}>{projects.length ? "Clear filters" : "Start a project"}</button></div>}
          </div>
          <footer className="flex shrink-0 items-center justify-between gap-2 border-t border-line px-3 py-2 sm:px-4">
            <p aria-live="polite" aria-atomic="true" className="text-xs tabular-nums text-muted">{loading ? "Loading…" : sorted.length ? `${firstIndex + 1}–${Math.min(firstIndex + pageSize, sorted.length)} of ${sorted.length} projects` : "0 projects"}</p>
            <nav aria-label="Project pages" className="flex items-center gap-1"><button aria-label="Previous page" title="Previous page" className="flex min-h-11 min-w-11 items-center justify-center rounded-md hover:bg-stonepanel" disabled={currentPage <= 1 || loading} onClick={() => setPage(currentPage - 1)}><ChevronLeft size={16}/></button><span className="min-w-12 text-center text-xs tabular-nums text-muted">{currentPage} / {pageCount}</span><button aria-label="Next page" title="Next page" className="flex min-h-11 min-w-11 items-center justify-center rounded-md hover:bg-stonepanel" disabled={currentPage >= pageCount || loading} onClick={() => setPage(currentPage + 1)}><ChevronRight size={16}/></button></nav>
          </footer>
        </section>
      </div>
    </main>
  );
}
