"use client";
import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api, OutputDocument, Project, WorkflowStep } from "@/lib/api";
import { TopNav } from "@/components/TopNav";
import { WorkflowSidebar } from "@/components/workspace/WorkflowSidebar";
import { ChatPanel } from "@/components/workspace/ChatPanel";
import { OutputLibrary } from "@/components/workspace/OutputLibrary";
import { BriefEditor } from "@/components/workspace/BriefEditor";
import { BrainstormPanel } from "@/components/workspace/BrainstormPanel";
import { DeckPreview } from "@/components/workspace/DeckPreview";
import { StepReview } from "@/components/workspace/StepReview";
import { SourceMaterials } from "@/components/workspace/SourceMaterials";

type Tab = "brainstorm" | "chat";

export default function ProjectWorkspace() {
  const params = useParams<{ projectId: string }>();
  const projectId = Number(params.projectId);
  const [project, setProject] = useState<Project | null>(null);
  const [steps, setSteps] = useState<WorkflowStep[]>([]);
  const [activeStep, setActiveStep] = useState("intake");
  const [outputs, setOutputs] = useState<OutputDocument[]>([]);
  const [tab, setTab] = useState<Tab>("brainstorm");
  const [mobilePanel, setMobilePanel] = useState<"workflow" | "workspace" | "outputs">("workspace");
  const [completing, setCompleting] = useState(false);
  const load = useCallback(async (preferredStep?: string) => {
    const [p, s, o] = await Promise.all([api<Project>(`/projects/${projectId}`), api<WorkflowStep[]>(`/projects/${projectId}/workflow`), api<OutputDocument[]>(`/projects/${projectId}/outputs`)]);
    setProject(p); setSteps(s); setOutputs(o);
    const current = s.find(step => step.step_key === (preferredStep || activeStep));
    if (!current || current.status === "blocked") {
      setActiveStep((s.find(step => step.status === "active") || s.find(step => step.status !== "blocked") || s[0])?.step_key || "intake");
    }
  }, [projectId, activeStep]);
  useEffect(() => { load().catch(console.error); }, [load]);
  async function saveOutput(content: string) {
    await api(`/projects/${projectId}/outputs`, { method: "POST", body: JSON.stringify({ title: activeStep.replace(/_/g, " "), output_type: activeStep, content_markdown: content, content_json: {} }) });
    await load();
  }
  async function saveBrainstormContext(content: string) {
    await api(`/projects/${projectId}/outputs`, { method: "POST", body: JSON.stringify({ title: "Brainstorm Context", output_type: "brainstorm_context", content_markdown: content, content_json: {} }) });
    await load();
  }
  async function updateStepStatus(stepKey: string, status: "active" | "completed" | "skipped") {
    if (status === "completed") setCompleting(true);
    try {
      const nextSteps = await api<WorkflowStep[]>(`/projects/${projectId}/workflow/${stepKey}`, { method: "PATCH", body: JSON.stringify({ status }) });
      setSteps(nextSteps);
      setActiveStep((nextSteps.find(step => step.status === "active") || nextSteps.find(step => step.status !== "blocked") || nextSteps[0])?.step_key || "intake");
      await load();
    } finally {
      setCompleting(false);
    }
  }
  if (!project) return <main className="p-8">Loading...</main>;

  const tabs: { key: Tab; label: string; accent: string }[] = [
    { key: "brainstorm", label: "Brainstorm", accent: "bg-amber-600" },
    { key: "chat", label: "Chat", accent: "bg-blue-600" },
  ];

  const currentStep = steps.find(s => s.step_key === activeStep);
  const showStepReview = currentStep && (currentStep.status === "completed" || currentStep.status === "skipped");

  return (
    <main className="flex h-screen flex-col overflow-hidden">
      <TopNav />
      <div className="shrink-0 border-b border-line bg-paper px-4 py-2 sm:px-6"><div className="flex items-center justify-between gap-3"><div className="min-w-0"><div className="label">{project.project_type} · {project.stage}</div><h1 className="truncate text-lg font-semibold">{project.name}</h1></div><DeckPreview projectId={projectId} /></div></div>
      <div className="flex shrink-0 border-b border-line bg-paper p-1 xl:hidden">
        {(["workflow", "workspace", "outputs"] as const).map(panel => <button key={panel} className={`flex-1 rounded-md px-2 py-1.5 text-xs font-medium capitalize ${mobilePanel === panel ? "bg-ink text-paper" : "text-muted"}`} onClick={() => setMobilePanel(panel)}>{panel}</button>)}
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-1 xl:grid-cols-[240px_minmax(0,1fr)_360px]">
        <div className={`${mobilePanel === "workflow" ? "block" : "hidden"} min-h-0 overflow-hidden xl:block`}><WorkflowSidebar steps={steps} activeStep={activeStep} setActiveStep={setActiveStep} onStatusChange={updateStepStatus} projectId={projectId} onStepsChanged={() => load()} /></div>
        <section className={`${mobilePanel === "workspace" ? "flex" : "hidden"} min-w-0 flex-col overflow-hidden xl:flex`}>
          <BriefEditor projectId={projectId} onSaved={() => load()} />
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
              <div className="flex shrink-0 gap-1 border-b border-line bg-stonepanel/30 px-3 py-1.5">
                {tabs.map(t => (
                  <button
                    key={t.key}
                    className={`rounded-md px-3 py-1 text-xs font-medium transition ${tab === t.key ? "bg-ink text-paper" : "text-muted hover:text-ink hover:bg-white/50"}`}
                    onClick={() => setTab(t.key)}
                  >{t.label}</button>
                ))}
              </div>
              <div className={tab === "brainstorm" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
                <BrainstormPanel projectId={projectId} onSaveContext={saveBrainstormContext} />
              </div>
              <div className={tab === "chat" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
                <ChatPanel projectId={projectId} activeStep={activeStep} onSaveOutput={saveOutput} />
              </div>
            </>
          )}
        </section>
        <div className={`${mobilePanel === "outputs" ? "flex" : "hidden"} min-h-0 flex-col overflow-hidden xl:flex`}>
          <OutputLibrary projectId={projectId} outputs={outputs} reload={load} />
          <SourceMaterials projectId={projectId} />
        </div>
      </div>
    </main>
  );
}
