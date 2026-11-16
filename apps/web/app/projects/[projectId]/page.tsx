"use client";
import { humanize } from "@/lib/utils";
import { useEffect, useState, useCallback, useRef } from "react";
import Link from "next/link";
import { useRouter, useParams } from "next/navigation";
import { api, ApiError, getFeatures, OutputDocument, Project, WorkflowStep } from "@/lib/api";
import { PanelLeft, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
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
import { ChatFirstWorkspace } from "@/components/workspace/ChatFirstWorkspace";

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
  const [view, setView] = useState("workspace");
  const workspaceRef = useRef<HTMLElement>(null);
  const workflowTrigger = useRef<HTMLButtonElement>(null);
  const [workflowOpen, setWorkflowOpen] = useState(false);
  const [activity, setActivity] = useState({chat:false,brainstorm:false});
  const stopActions = useRef<Record<Tab, () => void>>({chat:()=>{},brainstorm:()=>{}});
  const onChatActivity = useCallback((active: boolean, stop: () => void) => { stopActions.current.chat=stop; setActivity(previous => previous.chat===active ? previous : {...previous,chat:active}); }, []);
  const onBrainstormActivity = useCallback((active: boolean, stop: () => void) => { stopActions.current.brainstorm=stop; setActivity(previous => previous.brainstorm===active ? previous : {...previous,brainstorm:active}); }, []);
  const [completing, setCompleting] = useState(false);
  // null = still deciding. Precedence: ?view= in the URL, then the saved choice, then the server feature flag.
  const [chatFirst, setChatFirst] = useState<boolean | null>(null);
  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("view");
    let saved: string | null = null;
    try { saved = window.localStorage.getItem("bs:workspace-view"); } catch { /* storage unavailable */ }
    const explicit = fromUrl === "chat" ? true : fromUrl === "classic" ? false : saved === "chat" ? true : saved === "classic" ? false : null;
    if (explicit !== null) { setChatFirst(explicit); return; }
    getFeatures().then(f => setChatFirst(!!f.chat_first_workspace)).catch(() => setChatFirst(false));
  }, []);
  const switchView = useCallback((chat: boolean) => {
    setChatFirst(chat);
    try { window.localStorage.setItem("bs:workspace-view", chat ? "chat" : "classic"); } catch { /* storage unavailable */ }
  }, []);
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
      setLoadError(err instanceof Error ? err.message : "Could not load the project. Try again.");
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
    return steps.find(step => step.step_key === activeStep)?.label || humanize(activeStep);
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

  if (chatFirst === null) return <main className="flex min-h-screen flex-col"><TopNav /><p role="status" className="p-8">Loading project…</p></main>;
  if (chatFirst) return <ChatFirstWorkspace project={project} steps={steps} activeStep={activeStep} outputs={outputs} onSaveOutput={saveOutput} onSwitchView={() => switchView(false)} />;

  const currentStep = steps.find(s => s.step_key === activeStep);
  const showStepReview = currentStep && (currentStep.status === "completed" || currentStep.status === "skipped");
  const thinkingModes = <div className="flex min-w-0 flex-1 items-center gap-3"><div role="group" aria-label="Thinking mode" className="flex shrink-0 items-center gap-0.5 rounded-md bg-paper p-0.5">{(["chat","brainstorm"] as const).map(mode => <Button key={mode} data-mode={mode} variant="ghost" size="sm" className={`h-8 min-h-8 px-3 text-xs ${tab === mode ? "bg-stonepanel font-medium text-accent" : "text-muted"}`} aria-pressed={tab===mode} onClick={() => { setVisitedTabs(previous => previous.includes(mode) ? previous : [...previous,mode]); setTab(mode); requestAnimationFrame(() => workspaceRef.current?.querySelector<HTMLButtonElement>(`[data-work-mode="${mode}"] [data-mode="${mode}"]`)?.focus()); }}>{mode === "chat" ? "Chat" : "Brainstorm"}</Button>)}</div><span className="hidden min-w-0 truncate text-xs text-muted md:block" title={currentStep?.label}>{currentStep?.label}</span></div>;
  const sidebar = (mobile = false) => <WorkflowSidebar steps={steps} activeStep={activeStep} setActiveStep={step => { setActiveStep(step); setView("workspace"); }} onOpenWorkspace={mobile ? () => { setWorkflowOpen(false); setView("workspace"); } : undefined} busy={completing} onStatusChange={updateStepStatus} projectId={projectId} onStepsChanged={updated => { setSteps(updated); setActiveStep(previous => updated.some(step => step.step_key === previous) ? previous : (updated.find(step => step.status === "active") || updated[0])?.step_key || "intake"); }} />;

  return (
    <main ref={workspaceRef} className="workspace flex flex-col overflow-hidden">
      <TopNav projectName={project.name} projectId={projectId} viewAction={{ label: "Chat-first view", onSelect: () => switchView(true) }}><ClientSharing projectId={projectId}/><DeckPreview projectId={projectId} compact/></TopNav>
      {(loadError || actionError) && <div role="alert" className="shrink-0 bg-red-50 px-4 py-2 text-sm text-red-700">{loadError || actionError}{loadError && <button className="ml-3 underline" disabled={loading} onClick={() => void load()}>Retry</button>}</div>}
      <Tabs value={view} onValueChange={setView} className="min-h-0 flex-1 gap-0">
      <div className="workspace-view-bar flex min-h-12 shrink-0 items-center gap-2 border-b border-line bg-white px-3 sm:px-5">
        <Button ref={workflowTrigger} variant="ghost" className="min-h-11 min-w-11 px-2 lg:hidden" onClick={() => setWorkflowOpen(true)} aria-label="Workflow"><PanelLeft size={16}/><span className="hidden sm:inline">Workflow</span></Button>
        <TabsList variant="line" aria-label="Project views" className="workspace-view-tabs"><TabsTrigger value="workspace" className="px-3">Work</TabsTrigger><TabsTrigger value="brief" className="px-3">Brief</TabsTrigger><TabsTrigger value="outputs" className="px-3">Outputs<span className="hidden text-xs text-muted sm:inline">{outputs.length}</span></TabsTrigger><TabsTrigger value="sources" className="px-3">Sources</TabsTrigger></TabsList>
      </div>
      {(["chat","brainstorm"] as const).filter(mode => activity[mode] && (view !== "workspace" || tab !== mode)).map(mode => <div key={mode} role="status" className="flex shrink-0 items-center gap-2 border-b border-line bg-paper px-4 py-2 text-xs"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent"/><button className="min-h-9 text-left text-accent underline" onClick={() => { setView("workspace"); setTab(mode); }}>{mode === "chat" ? "Step response" : "Brainstorm response"} in progress</button><Button variant="ghost" size="sm" className="ml-auto" onClick={() => stopActions.current[mode]()}><Square size={13}/>Stop</Button></div>)}
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[256px_minmax(0,1fr)]">
        <div className="hidden min-h-0 overflow-hidden lg:block">{sidebar()}</div>
        <div className="flex min-h-0 min-w-0 flex-col overflow-hidden bg-white">
          <TabsContent forceMount value="workspace" className={view === "workspace" ? "flex min-h-0 flex-1 flex-col" : "hidden"} aria-label="Work">
            {completing && <p role="status" className="shrink-0 bg-paper px-4 py-2 text-xs text-muted">Summarizing step…</p>}
            {showStepReview ? <StepReview projectId={projectId} step={currentStep!} onReopen={() => updateStepStatus(currentStep!.step_key,"active")}/> : <>
              <div data-work-mode="brainstorm" className={tab==="brainstorm" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>{visitedTabs.includes("brainstorm") && <BrainstormPanel key={projectId} projectId={projectId} toolbar={thinkingModes} onSaveContext={saveBrainstormContext} onActivityChange={onBrainstormActivity}/>}</div>
              <div data-work-mode="chat" className={tab==="chat" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>{visitedTabs.includes("chat") && <ChatPanel key={projectId} projectId={projectId} activeStep={activeStep} toolbar={thinkingModes} onSaveOutput={saveOutput} onActivityChange={onChatActivity}/>}</div>
            </>}
          </TabsContent>
          <TabsContent forceMount value="brief" className={view==="brief" ? "workspace-scroll min-h-0 flex-1 overflow-y-auto py-4 sm:py-6" : "hidden"} aria-label="Brief"><BriefEditor key={projectId} projectId={projectId} onSaved={() => load()} standalone/></TabsContent>
          <TabsContent forceMount value="outputs" className={view==="outputs" ? "flex min-h-0 flex-1 flex-col" : "hidden"} aria-label="Outputs"><OutputLibrary projectId={projectId} outputs={outputs} reload={load}/></TabsContent>
          <TabsContent forceMount value="sources" className={view==="sources" ? "workspace-scroll min-h-0 flex-1 overflow-y-auto p-4 sm:p-8" : "hidden"} aria-label="Sources"><div className="mx-auto max-w-4xl"><h2 className="display-title mb-2 text-2xl">Source materials</h2><p className="mb-6 text-sm text-muted">References, research, and visual boards for this project.</p><SourceMaterials projectId={projectId} onOutputSaved={() => load()}/></div></TabsContent>
        </div>
      </div>
      </Tabs>
      <Dialog open={workflowOpen} onOpenChange={setWorkflowOpen}><DialogContent onCloseAutoFocus={event => { event.preventDefault(); workflowTrigger.current?.focus(); }} className="flex h-[min(900px,calc(100dvh-24px))] max-h-[calc(100dvh-24px)] flex-col gap-0 overflow-hidden p-0 sm:max-w-sm"><DialogHeader className="sr-only"><DialogTitle>Project workflow</DialogTitle><DialogDescription>Choose a step or update its progress.</DialogDescription></DialogHeader>{sidebar(true)}</DialogContent></Dialog>
    </main>
  );
}
