"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ClipboardList, PanelRight, Upload } from "lucide-react";
import { OutputDocument, Project, WorkflowStep } from "@/lib/api";
import { AgentEvent } from "@/lib/api";
import { describeEvent, useAgentEvents } from "@/lib/use-agent-events";
import { TopNav } from "@/components/TopNav";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ChatPanel } from "@/components/workspace/ChatPanel";
import { ClientSharing } from "@/components/workspace/ClientSharing";
import { DeckPreview } from "@/components/workspace/DeckPreview";
import { IntelligencePanel, reviewCount, useIntelligence } from "@/components/workspace/IntelligencePanel";
import { UploadTray, useUploadTray } from "@/components/workspace/UploadTray";

/**
 * Chat-first workspace: the conversation is the main surface. Project intelligence
 * (decisions, research, deliverables, items to review) lives in a collapsible panel
 * that fills itself in as the conversation and background agents progress.
 */
export function ChatFirstWorkspace({ project, steps, activeStep, onSaveOutput, onSwitchView }: { project: Project; steps: WorkflowStep[]; activeStep: string; outputs?: OutputDocument[]; onSaveOutput: (content: string) => Promise<void>; onSwitchView: () => void }) {
  const projectId = project.id;
  const [panelOpen, setPanelOpen] = useState(true);
  const [mobilePanel, setMobilePanel] = useState(false);
  const mobilePanelTrigger = useRef<HTMLButtonElement>(null);
  const [dragging, setDragging] = useState(false);
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const onEvents = useCallback((fresh: AgentEvent[]) => {
    setEvents(prev => [...prev, ...fresh]);
    const lines = fresh.map(e => ({ id: e.id, text: describeEvent(e) })).filter(t => t.text);
    if (lines.length) setToasts(prev => [...prev, ...lines].slice(-3));
  }, []);
  useAgentEvents(projectId, { onEvents });
  const { data, error, loading, refresh } = useIntelligence(projectId, events);
  const tray = useUploadTray(projectId);
  const review = reviewCount(data);
  const label = steps.find(s => s.step_key === activeStep)?.label;
  const canEdit = project.can_edit !== false;

  useEffect(() => { if (!toasts.length) return; const t = window.setTimeout(() => setToasts(prev => prev.slice(1)), 8000); return () => window.clearTimeout(t); }, [toasts]);
  // Any file a user drops or pastes becomes a project source, not a one-message attachment.
  const hasFiles = (e: React.DragEvent | React.ClipboardEvent) => Array.from(("dataTransfer" in e ? e.dataTransfer : e.clipboardData)?.types || []).includes("Files");
  const toolbar = <div className="flex min-w-0 flex-1 items-center gap-2 text-xs text-muted"><span className="min-w-0 truncate" title={label}>{label ? `Focus: ${label}` : ""}</span></div>;

  return (
    <main className="workspace flex flex-col overflow-hidden"
      onDragOverCapture={e => { if (canEdit && hasFiles(e)) { e.preventDefault(); setDragging(true); } }}
      onDragLeaveCapture={e => { if (e.currentTarget === e.target) setDragging(false); }}
      onDropCapture={e => { if (canEdit && hasFiles(e)) { e.preventDefault(); e.stopPropagation(); setDragging(false); void tray.add(Array.from(e.dataTransfer.files)); } }}
      onPasteCapture={e => { const files = Array.from(e.clipboardData.files || []); if (canEdit && files.length) { e.preventDefault(); e.stopPropagation(); void tray.add(files); } }}>
      <TopNav projectName={project.name} projectId={projectId} viewAction={{ label: "Classic view", onSelect: onSwitchView }}>
        <ClientSharing projectId={projectId} /><DeckPreview projectId={projectId} compact />
        <Button ref={mobilePanelTrigger} variant="ghost" size="sm" className="relative min-h-11 gap-1.5 lg:hidden" onClick={() => setMobilePanel(true)} aria-label="Project panel"><ClipboardList size={16} />{review > 0 && <span className="rounded-full bg-accent px-1.5 text-[11px] text-white">{review}</span>}</Button>
        <Button variant="ghost" size="sm" className="hidden min-h-11 gap-1.5 lg:inline-flex" aria-pressed={panelOpen} onClick={() => setPanelOpen(o => !o)}><PanelRight size={16} /><span>{panelOpen ? "Hide panel" : "Project panel"}</span>{!panelOpen && review > 0 && <span className="rounded-full bg-accent px-1.5 text-[11px] text-white">{review}</span>}</Button>
      </TopNav>
      <div className={`grid min-h-0 flex-1 grid-cols-1 ${panelOpen ? "lg:grid-cols-[minmax(0,1fr)_380px]" : ""}`}>
        <div className="relative flex min-h-0 min-w-0 flex-col bg-white">
          {dragging && <div className="pointer-events-none absolute inset-2 z-10 flex items-center justify-center rounded-lg border-2 border-dashed border-accent bg-white/90 text-sm font-medium text-accent" role="status"><Upload size={18} className="mr-2" />Drop to add to this project</div>}
          <ChatPanel key={projectId} projectId={projectId} activeStep={activeStep} toolbar={toolbar} onSaveOutput={onSaveOutput} />
          <UploadTray items={tray.items} onRetry={i => void tray.retry(i)} onDismiss={tray.dismiss} />
          <div aria-live="polite" className="pointer-events-none absolute bottom-24 left-3 right-3 z-10 flex flex-col items-start gap-2 sm:left-6">
            {toasts.map(t => <p key={t.id} className="pointer-events-auto max-w-md rounded-md border border-line bg-paper px-3 py-2 text-sm shadow-sm">{t.text}</p>)}
          </div>
        </div>
        {panelOpen && <aside aria-label="Project panel" className="hidden min-h-0 border-l border-line bg-paper lg:block"><IntelligencePanel projectId={projectId} canEdit={canEdit} data={data} error={error} loading={loading} refresh={refresh} /></aside>}
      </div>
      <Dialog open={mobilePanel} onOpenChange={setMobilePanel}><DialogContent onCloseAutoFocus={event => { event.preventDefault(); mobilePanelTrigger.current?.focus(); }} className="flex h-[min(900px,calc(100dvh-24px))] max-h-[calc(100dvh-24px)] flex-col gap-0 overflow-hidden p-0 sm:max-w-md"><DialogHeader className="shrink-0 border-b border-line px-4 py-3 pr-14"><DialogTitle>Project panel</DialogTitle><DialogDescription className="sr-only">Decisions, research, deliverables and items to review.</DialogDescription></DialogHeader><IntelligencePanel projectId={projectId} canEdit={canEdit} data={data} error={error} loading={loading} refresh={refresh} /></DialogContent></Dialog>
    </main>
  );
}
