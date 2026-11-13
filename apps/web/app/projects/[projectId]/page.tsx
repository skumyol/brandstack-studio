"use client";
import { useEffect, useState, useCallback, useRef } from "react";
import Link from "next/link";
import { useRouter, useParams } from "next/navigation";
import { api, ApiError, OutputDocument, Project, WorkflowStep } from "@/lib/api";
import { ArrowLeft, MonitorPlay } from "lucide-react";
import { ClientSharing } from "@/components/workspace/ClientSharing";
import { TopNav } from "@/components/TopNav";
import { WorkflowSidebar } from "@/components/workspace/WorkflowSidebar";
import { ChatPanel } from "@/components/workspace/ChatPanel";
import { OutputLibrary } from "@/components/workspace/OutputLibrary";
import { BriefEditor } from "@/components/workspace/BriefEditor";
import { BrainstormPanel } from "@/components/workspace/BrainstormPanel";
import { DeckPreview } from "@/components/workspace/DeckPreview";
import { StepReview } from "@/components/workspace/StepReview";
import { SourceMaterials } from "@/components/workspace/SourceMaterials";
import { ReadOnlyWorkspace } from "@/components/workspace/ReadOnlyWorkspace";

type Tab = "brainstorm" | "chat";

export default function ProjectWorkspace() {
  const params = useParams<{ projectId: string }>();
  const projectId = Number(params.projectId);
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const loadRequest = useRef(0);
  const currentProject = useRef(projectId);
  currentProject.current = projectId;
  const [project, setProject] = useState<Project | null>(null);
  const [steps, setSteps] = useState<WorkflowStep[]>([]);
  const [activeStep, setActiveStep] = useState("intake");
  const [outputs, setOutputs] = useState<OutputDocument[]>([]);
  const [tab, setTab] = useState<Tab>("brainstorm");
  const [visitedTabs, setVisitedTabs] = useState<Tab[]>(["brainstorm"]);
  const [mobilePanel, setMobilePanel] = useState<"workflow" | "workspace" | "outputs">("workspace");
  const [completing, setCompleting] = useState(false);
  const load = useCallback(async (preferredStep?: string) => {
    const request = ++loadRequest.current;
    setLoadError("");
    setLoading(true);
    if (!Number.isSafeInteger(projectId) || projectId <= 0) {
      setLoadError("This project link is invalid.");
      setLoading(false);
      return;
    }
    try {
      const [p, s, o] = await Promise.all([api<Project>(`/projects/${projectId}`), api<WorkflowStep[]>(`/projects/${projectId}/workflow`), api<OutputDocument[]>(`/projects/${projectId}/outputs`)]);
      if (request !== loadRequest.current || currentProject.current !== projectId) return;
      setProject(p); setSteps(s); setOutputs(o);
      // Workflow-first: once a project is under way, open on the step chat.
      if (preferredStep === "__active__" && s.some(step => step.status === "completed")) {
        setTab("chat"); setVisitedTabs(previous => previous.includes("chat") ? previous : [...previous, "chat"]);
      }
      setActiveStep(previous => {
        const current = s.find(step => step.step_key === (preferredStep || previous));
        // Keep an explicitly chosen step (upcoming steps are viewable); "__active__" goes to the main focus.
        return current ? current.step_key
          : (s.find(step => step.status === "active") || s.find(step => step.status !== "blocked") || s[0])?.step_key || "intake";
      });
    } catch (err) {
      if (request !== loadRequest.current || currentProject.current !== projectId) return;
      setLoadError(err instanceof Error ? err.message : "Could not load the project. Please try again.");
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
    } finally {
      if (request === loadRequest.current) setLoading(false);
    }
  }, [projectId, router]);
  useEffect(() => {
    setProject(null); setSteps([]); setOutputs([]); setActiveStep("intake"); setActionError(""); setCompleting(false);
    // Deep link from "My work": /projects/12?step=naming opens that step's chat.
    const linkedStep = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("step") : null;
    if (linkedStep) { setTab("chat"); setVisitedTabs(["brainstorm", "chat"]); }
    else { setTab("brainstorm"); setVisitedTabs(["brainstorm"]); }
    void load(linkedStep || "__active__");
    return () => { loadRequest.current++; };
  }, [load]);
  function outputTitle(content: string) {
    const heading = content.match(/^#{1,2}\s+(.+?)\s*#*\s*$/m)?.[1]?.replace(/[*_`]/g, "").trim();
    if (heading && heading.length <= 120) return heading;
    return steps.find(step => step.step_key === activeStep)?.label || activeStep.replace(/_/g, " ");
  }
  async function saveOutput(content: string) {
    await api(`/projects/${projectId}/outputs`, { method: "POST", body: JSON.stringify({ title: outputTitle(content), output_type: activeStep, content_markdown: content, content_json: {} }) });
    if (currentProject.current === projectId) await load();
  }
  async function saveBrainstormContext(content: string) {
    await api(`/projects/${projectId}/outputs`, { method: "POST", body: JSON.stringify({ title: "Brainstorm context", output_type: "brainstorm_context", content_markdown: content, content_json: {} }) });
    if (currentProject.current === projectId) await load();
  }
  async function updateStepStatus(stepKey: string, status: "active" | "completed" | "skipped") {
    if (status === "completed") setCompleting(true);
    setActionError("");
    try {
      const nextSteps = await api<WorkflowStep[]>(`/projects/${projectId}/workflow/${stepKey}`, { method: "PATCH", body: JSON.stringify({ status }) });
      if (currentProject.current !== projectId) return;
      setSteps(nextSteps);
      // Starting or reopening a step keeps you on it; finishing one moves you to the main focus.
      const nextStep = status === "active" ? stepKey
        : (nextSteps.find(step => step.status === "active") || nextSteps.find(step => step.status !== "blocked") || nextSteps[0])?.step_key || "intake";
      setActiveStep(nextStep);
      await load(nextStep);
    } catch (err) {
      if (currentProject.current === projectId) setActionError(err instanceof Error ? err.message : "Could not update this workflow step.");
    } finally {
      if (currentProject.current === projectId) setCompleting(false);
    }
  }
  if (!project || project.id !== projectId) return (
    <main className="flex min-h-screen flex-col">
      <TopNav />
      <div className="mx-auto w-full max-w-xl p-8">
        {loading ? <p role="status">Loading project…</p> : <>
          <h1 className="mb-3 text-xl font-semibold">Unable to open project</h1>
          <p role="alert" className="mb-4 text-sm text-red-700">{loadError || "This project is unavailable."}</p>
          <div className="flex items-center gap-4">
            <button className="studio-button" onClick={() => void load()}>Retry</button>
            <Link className="underline" href="/projects">Back to projects</Link>
          </div>
        </>}
      </div>
    </main>
  );

  if (project.can_edit === false) return <ReadOnlyWorkspace key={project.id} project={project} outputs={outputs} steps={steps} onRefresh={load} error={loadError} />;

  const tabs: { key: Tab; label: string; accent: string }[] = [
    { key: "brainstorm", label: "Brainstorm", accent: "bg-amber-600" },
    { key: "chat", label: "Chat", accent: "bg-blue-600" },
  ];

  const currentStep = steps.find(s => s.step_key === activeStep);
  const showStepReview = currentStep && (currentStep.status === "completed" || currentStep.status === "skipped");

  return (
    <main className="workspace flex flex-col overflow-hidden">
      <TopNav />
      {(loadError || actionError) && <div role="alert" className="shrink-0 bg-red-50 px-4 py-2 text-sm text-red-700">{loadError || actionError}{loadError && <button className="ml-3 underline" disabled={loading} onClick={() => void load()}>Retry</button>}</div>}
      <div className="shrink-0 border-b border-line bg-white px-5 py-4 sm:px-8"><div className="flex flex-wrap items-center justify-between gap-4"><div className="flex min-w-0 items-center gap-4"><Link href="/projects" aria-label="Back to projects" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-line text-muted hover:bg-paper"><ArrowLeft size={18} /></Link><div className="min-w-0"><div className="label mb-1">{project.project_type} branding <span className="mx-1">/</span> {project.stage}</div><h1 className="truncate text-xl font-medium sm:text-2xl">{project.name}</h1></div></div><div className="flex flex-wrap justify-end gap-2"><Link aria-label="Present live" className="studio-button-secondary px-3" href={`/projects/${projectId}/present`}><MonitorPlay size={16} aria-hidden="true"/><span className="hidden sm:inline">Present live</span></Link><ClientSharing projectId={projectId} /><DeckPreview projectId={projectId} /></div></div></div>
      <div className="flex shrink-0 border-b border-line bg-white p-2 xl:hidden" aria-label="Workspace panels">
        {(["workflow", "workspace", "outputs"] as const).map(panel => <button key={panel} aria-pressed={mobilePanel === panel} className={`flex-1 min-h-11 rounded-md px-2 py-1.5 text-sm font-medium capitalize ${mobilePanel === panel ? "bg-ink text-paper" : "text-muted"}`} onClick={() => setMobilePanel(panel)}>{panel}</button>)}
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-1 xl:grid-cols-[270px_minmax(0,1fr)_340px]">
        <div className={`${mobilePanel === "workflow" ? "block" : "hidden"} min-h-0 overflow-hidden xl:block`}><WorkflowSidebar steps={steps} activeStep={activeStep} setActiveStep={setActiveStep} onOpenWorkspace={() => setMobilePanel("workspace")} busy={completing} onStatusChange={updateStepStatus} projectId={projectId} onStepsChanged={() => load()} /></div>
        <section className={`${mobilePanel === "workspace" ? "flex" : "hidden"} min-w-0 flex-col overflow-hidden xl:flex`}>
          <BriefEditor key={projectId} projectId={projectId} onSaved={() => load()} />
          {completing && (
            <div className="flex items-center gap-2 border-b border-emerald-200 bg-emerald-50/50 px-3 py-2 text-xs text-emerald-700">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-600"></span>
              Summarizing step with AI...
            </div>
          )}
          {showStepReview ? (
            <StepReview projectId={projectId} step={currentStep!} onReopen={() => updateStepStatus(currentStep!.step_key, "active")} />
          ) : (
            <>
              <div className="workspace-tabs" aria-label="Thinking mode">
                {tabs.map(t => (
                  <button
                    key={t.key}
                    aria-pressed={tab === t.key}
                    className={`rounded-md px-3 py-1 text-xs font-medium transition ${tab === t.key ? "bg-ink text-paper" : "text-muted hover:text-ink hover:bg-white/50"}`}
                    onClick={() => {
                      setVisitedTabs(previous => previous.includes(t.key) ? previous : [...previous, t.key]);
                      setTab(t.key);
                    }}
                  >{t.label}</button>
                ))}
              </div>
              <div className={tab === "brainstorm" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
                {visitedTabs.includes("brainstorm") && <BrainstormPanel projectId={projectId} onSaveContext={saveBrainstormContext} />}
              </div>
              <div className={tab === "chat" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
                {visitedTabs.includes("chat") && <ChatPanel projectId={projectId} activeStep={activeStep} onSaveOutput={saveOutput} />}
              </div>
            </>
          )}
        </section>
        <div className={`${mobilePanel === "outputs" ? "flex" : "hidden"} min-h-0 flex-col overflow-hidden xl:flex`}>
          <OutputLibrary projectId={projectId} outputs={outputs} reload={load} />
          <SourceMaterials projectId={projectId} onOutputSaved={() => load()} />
        </div>
      </div>
    </main>
  );
}
