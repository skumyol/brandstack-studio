"use client";
import { useEffect, useRef, useState } from "react";
import { WorkflowStep, ProjectMember, api, formatDue } from "@/lib/api";
import { createWorkflowStepKey } from "@/lib/workflow";
import { DndContext, closestCenter, PointerSensor, KeyboardSensor, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { SortableContext, verticalListSortingStrategy, useSortable, arrayMove, sortableKeyboardCoordinates } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { Plus, Trash2, GripVertical, ArrowUp, ArrowDown, Check, Minus, Pencil, ChevronDown, X } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem } from "@/components/ui/dropdown-menu";

const statusLabels: Record<WorkflowStep["status"], string> = {
  active: "Active", in_progress: "In progress", blocked: "Upcoming", completed: "Done", not_started: "Ready", skipped: "Skipped"
};

const isDone = (status: WorkflowStep["status"]) => status === "completed" || status === "skipped";

/** Rail node: filled check = done, ringed number = current, hollow number = upcoming, dashed = skipped. */
function StepNode({ status, number }: { status: WorkflowStep["status"]; number: number }) {
  const base = "relative z-10 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs leading-none";
  if (status === "completed") return <span aria-hidden="true" className={`${base} bg-accent text-white`}><Check size={12} strokeWidth={3}/></span>;
  if (status === "skipped") return <span aria-hidden="true" className={`${base} border border-dashed border-control bg-paper text-muted`}><Minus size={11}/></span>;
  if (status === "active" || status === "in_progress") return <span aria-hidden="true" className={`${base} border-2 border-accent bg-paper font-semibold tabular-nums text-accent ring-4 ring-brand/20`}>{number}</span>;
  return <span aria-hidden="true" className={`${base} border border-control bg-paper tabular-nums text-muted`}>{number}</span>;
}

function SortableStep({ step, index, count, selected, busy, onMove, onRemove }: {
  step: WorkflowStep; index: number; count: number; selected: boolean; busy: boolean;
  onMove: (direction: -1 | 1) => void; onRemove: () => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: step.step_key, disabled: busy });
  return <div ref={setNodeRef} data-step-key={step.step_key} style={{ transform: CSS.Transform.toString(transform), transition }}
    className={`flex min-h-11 items-center gap-1 border-b border-line py-1 text-sm ${isDragging ? "relative z-10 bg-paper shadow-md" : "bg-white"}`}>
    <button {...attributes} {...listeners} aria-label={`Reorder ${step.label}`} title="Drag to reorder" disabled={busy} className="flex min-h-11 w-7 shrink-0 touch-none cursor-grab items-center justify-center rounded text-muted active:cursor-grabbing sm:min-h-8"><GripVertical size={15}/></button>
    <span className="w-5 shrink-0 text-xs tabular-nums text-muted">{String(index + 1).padStart(2, "0")}</span>
    <span className={`min-w-0 flex-1 line-clamp-2 ${selected ? "font-medium" : ""}`} title={step.label}>{step.label}</span>
    <button type="button" className="workflow-edit-action" aria-label={`Move ${step.label} up`} title="Move up" disabled={busy || index === 0} onClick={() => onMove(-1)}><ArrowUp size={14}/></button>
    <button type="button" className="workflow-edit-action" aria-label={`Move ${step.label} down`} title="Move down" disabled={busy || index === count - 1} onClick={() => onMove(1)}><ArrowDown size={14}/></button>
    <button type="button" className="workflow-edit-action hover:bg-red-50 hover:text-red-700" aria-label={`Remove ${step.label}`} title={step.status === "active" ? "The active step must stay in the workflow" : "Remove step"} disabled={busy || step.status === "active"} onClick={onRemove}><Trash2 size={14}/></button>
  </div>;
}

export function WorkflowSidebar({ steps, activeStep, setActiveStep, onOpenWorkspace, onStatusChange, projectId, busy = false, onStepsChanged }: {
  steps: WorkflowStep[]; activeStep: string; setActiveStep: (key: string) => void; onOpenWorkspace?: () => void;
  onStatusChange: (key: string, status: "active" | "completed" | "skipped") => void;
  projectId: number; busy?: boolean; onStepsChanged: (steps: WorkflowStep[]) => void;
}) {
  const [editMode, setEditMode] = useState(false);
  const [showAddList, setShowAddList] = useState(false);
  const [availableSteps, setAvailableSteps] = useState<{ step_key: string; label: string }[]>([]);
  const [availableLoading, setAvailableLoading] = useState(false);
  const [availableError, setAvailableError] = useState("");
  const [stepName, setStepName] = useState("");
  const [notice, setNotice] = useState("");
  const [localSteps, setLocalSteps] = useState<WorkflowStep[]>(steps);
  const [saving, setSaving] = useState(false);
  const operation = useRef(false);
  const [error, setError] = useState("");
  const [removeKey, setRemoveKey] = useState<string | null>(null);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [planSaving, setPlanSaving] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<HTMLButtonElement | null>(null);
  const removeConfirm = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (removeKey) removeConfirm.current?.focus(); }, [removeKey]);

  useEffect(() => {
    let cancelled = false;
    api<ProjectMember[]>(`/projects/${projectId}/members`).then(value => { if (!cancelled) setMembers(value); }).catch(() => {});
    return () => { cancelled = true; };
  }, [projectId]);
  useEffect(() => { if (!saving) setLocalSteps(steps); }, [steps, saving]);
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-step-key="${window.CSS.escape(activeStep)}"]`)?.scrollIntoView({ block: "nearest" });
  }, [activeStep, steps.length]);

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
  const current = steps.find(step => step.step_key === activeStep);
  const completed = steps.filter(step => step.status === "completed").length;

  async function savePlan(stepKey: string, patch: { assignee_id?: number | null; due_date?: string | null }) {
    if (planSaving || busy) return;
    setPlanSaving(true); setError("");
    try {
      onStepsChanged(await api<WorkflowStep[]>(`/projects/${projectId}/workflow/${stepKey}/plan`, { method: "PATCH", body: JSON.stringify(patch) }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the plan for this step.");
    } finally { setPlanSaving(false); }
  }

  async function saveOrder(reordered: WorkflowStep[]) {
    if (operation.current || busy) return;
    operation.current = true;
    setLocalSteps(reordered); setSaving(true); setError(""); setNotice("");
    try {
      onStepsChanged(await api<WorkflowStep[]>(`/projects/${projectId}/workflow/reorder`, { method: "PUT", body: JSON.stringify({ step_keys: reordered.map(step => step.step_key) }) }));
      setNotice("Step order saved.");
    } catch (err) {
      setLocalSteps(steps);
      setError(`Could not reorder steps. ${err instanceof Error ? err.message : "Try again."}`);
    } finally { operation.current = false; setSaving(false); }
  }

  async function handleDragEnd({ active, over }: DragEndEvent) {
    if (!over || active.id === over.id) return;
    const from = localSteps.findIndex(step => step.step_key === active.id);
    const to = localSteps.findIndex(step => step.step_key === over.id);
    if (from >= 0 && to >= 0) await saveOrder(arrayMove(localSteps, from, to));
  }

  async function handleAddStep(stepKey: string, label: string) {
    if (operation.current || busy) return;
    operation.current = true;
    setSaving(true); setError(""); setNotice("");
    try {
      const updated = await api<WorkflowStep[]>(`/projects/${projectId}/workflow`, { method: "POST", body: JSON.stringify({ step_key: stepKey, label }) });
      onStepsChanged(updated);
      setAvailableSteps(previous => previous.filter(step => step.step_key !== stepKey));
      setStepName(""); setShowAddList(false); setNotice(`${label} added.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the step. Try again.");
    } finally { operation.current = false; setSaving(false); }
  }

  async function fetchAvailableSteps() {
    setAvailableLoading(true); setAvailableError("");
    try {
      const data = await api<{ available: { step_key: string; label: string }[] }>(`/projects/${projectId}/workflow/available`);
      setAvailableSteps(data.available);
    } catch { setAvailableError("Could not load template steps."); }
    finally { setAvailableLoading(false); }
  }

  async function handleRemoveStep(stepKey: string) {
    if (operation.current || busy) return;
    operation.current = true;
    setSaving(true); setError(""); setNotice("");
    try {
      onStepsChanged(await api<WorkflowStep[]>(`/projects/${projectId}/workflow/${stepKey}`, { method: "DELETE" }));
      setRemoveKey(null); setNotice("Step removed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the step. Try again.");
    } finally { operation.current = false; setSaving(false); }
  }

  function openEditor(trigger: HTMLButtonElement, add = false) {
    returnFocus.current = trigger;
    setLocalSteps(steps); setEditMode(true); setShowAddList(add); setRemoveKey(null); setError(""); setNotice("");
    if (add) void fetchAvailableSteps();
  }

  return <>
    <aside className="workflow-sidebar flex h-full min-h-0 flex-col overflow-hidden border-r border-line bg-paper" aria-label="Project workflow">
      <div className={`relative flex h-12 shrink-0 items-center gap-1.5 border-b border-line px-3 ${onOpenWorkspace ? "pr-14" : ""}`}>
        <span className="text-sm font-semibold">Workflow</span>
        <span className="mr-auto text-xs tabular-nums text-muted" title={`${completed} of ${steps.length} steps done`}><span className="font-semibold text-ink">{completed}</span>/{steps.length}<span className="sr-only"> steps done</span></span>
        <button className="flex min-h-8 shrink-0 items-center gap-1 rounded px-1 text-xs text-muted hover:bg-stonepanel hover:text-ink" disabled={saving || busy} onClick={event => openEditor(event.currentTarget, true)}><Plus size={13}/>Add step</button>
        <button className="flex min-h-8 min-w-8 shrink-0 items-center justify-center rounded text-muted hover:bg-stonepanel hover:text-ink" aria-label="Edit workflow" title="Edit workflow" disabled={saving || busy} onClick={event => openEditor(event.currentTarget)}><Pencil size={14}/></button>
        <div role="progressbar" aria-label="Workflow progress" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={completed} aria-valuetext={`${completed} of ${steps.length} steps done`} className="absolute inset-x-0 bottom-0 h-1 bg-line">
          <div className="h-full bg-accent transition-[width]" style={{ width: `${steps.length ? completed / steps.length * 100 : 0}%` }}/>
        </div>
      </div>
      {error && !editMode && <p role="alert" className="m-2 rounded-md bg-red-50 p-2 text-xs text-red-700">{error}</p>}
      <div ref={listRef} className="workspace-scroll min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-2 py-1">
        {steps.map((step, index) => <div key={step.step_key} data-step-key={step.step_key} className="relative">
          {index > 0 && <span aria-hidden="true" className={`absolute left-[19px] top-0 h-1/2 w-0.5 ${isDone(steps[index - 1].status) ? "bg-accent" : "bg-line"}`}/>}
          {index < steps.length - 1 && <span aria-hidden="true" className={`absolute bottom-0 left-[19px] h-1/2 w-0.5 ${isDone(step.status) ? "bg-accent" : "bg-line"}`}/>}
          <button onClick={() => setActiveStep(step.step_key)} aria-current={activeStep === step.step_key ? "step" : undefined} title={step.label}
            className={`workflow-step ${activeStep === step.step_key ? "border-accent bg-stonepanel font-medium text-ink" : `border-transparent ${isDone(step.status) ? "text-muted" : step.status === "active" || step.status === "in_progress" ? "font-medium text-ink" : "text-ink/80"} hover:bg-stonepanel/70 hover:text-ink`}`}>
            <StepNode status={step.status} number={index + 1}/>
            <span className="sr-only">{String(index + 1).padStart(2, "0")}</span>
            <span className="min-w-0 flex-1 truncate text-left leading-5">{step.label}
              {(step.assignee_name || step.due_date) && step.status !== "completed" && step.status !== "skipped" && <span className="block truncate text-xs font-normal text-muted">{[step.assignee_name?.split(/[\s@]/)[0], step.due_date && formatDue(step.due_date)].filter(Boolean).join(" · ")}</span>}
            </span>
            <span className="sr-only">{statusLabels[step.status]}</span>
          </button>
        </div>)}
      </div>
      {current && <div className="shrink-0 border-t border-line p-2">
        <details className="group text-xs">
          <summary className="flex min-h-8 cursor-pointer list-none items-center justify-between gap-2 rounded px-2 text-muted hover:bg-stonepanel [&::-webkit-details-marker]:hidden"><span>Step details</span><span className="ml-auto text-xs">{statusLabels[current.status]}</span><ChevronDown size={12} className="transition-transform group-open:rotate-180"/></summary>
          <div className="grid gap-3 px-2 pb-3 pt-2" aria-label={`Plan for ${current.label}`}>
            <p className="font-medium text-ink">{current.label}</p>
            {current.status !== "completed" && current.status !== "skipped" && <>
              <label className="text-xs text-muted">Owner<select aria-label="Step owner" className="input mt-1 px-2 py-1 text-xs" disabled={planSaving || busy} value={current.assignee_id ?? ""} onChange={event => void savePlan(current.step_key, { assignee_id: event.target.value ? Number(event.target.value) : null })}><option value="">Unassigned</option>{members.map(member => <option key={member.id} value={member.id}>{member.name || member.email}</option>)}</select></label>
              <label className="text-xs text-muted">Due<input aria-label="Step due date" type="date" className="input mt-1 px-2 py-1 text-xs" disabled={planSaving || busy} value={current.due_date || ""} onChange={event => void savePlan(current.step_key, { due_date: event.target.value || null })}/></label>
            </>}
            {current.status === "blocked" && <p className="leading-5 text-muted">Start this step alongside the current work.</p>}
          </div>
        </details>
        {onOpenWorkspace && <button className="studio-button-secondary mt-1 min-h-11 w-full text-xs" onClick={onOpenWorkspace}>Open step workspace</button>}
        <div className="mt-1 flex items-center gap-1">
          {current.status === "blocked" && <button className="workflow-primary flex-1" disabled={busy || saving} onClick={() => onStatusChange(current.step_key, "active")}>Start this step now</button>}
          {(current.status === "active" || current.status === "in_progress") && <button className="workflow-primary flex-1" disabled={busy || saving} onClick={() => onStatusChange(current.step_key, "completed")}>{busy ? "Completing…" : "Complete step"}</button>}
          {(current.status === "active" || current.status === "in_progress") && <DropdownMenu><DropdownMenuTrigger asChild><button aria-label="Step actions" title="Step actions" className="flex min-h-9 min-w-9 items-center justify-center rounded-md border border-line bg-white text-muted hover:bg-stonepanel" disabled={busy || saving}><ChevronDown size={14}/></button></DropdownMenuTrigger><DropdownMenuContent align="end"><DropdownMenuItem onSelect={() => onStatusChange(current.step_key, "skipped")}>Skip step</DropdownMenuItem></DropdownMenuContent></DropdownMenu>}
        </div>
      </div>}
    </aside>
    <Dialog open={editMode} onOpenChange={open => { if (!operation.current) setEditMode(open); }}>
      <DialogContent className="flex max-h-[calc(100dvh-2rem)] flex-col gap-3 p-4 sm:max-w-2xl sm:p-6" onCloseAutoFocus={event => { event.preventDefault(); returnFocus.current?.focus(); }} onEscapeKeyDown={event => { if (operation.current) event.preventDefault(); }} onPointerDownOutside={event => { if (operation.current) event.preventDefault(); }}>
        <DialogHeader className="pr-8 text-left"><DialogTitle>Edit workflow</DialogTitle><DialogDescription>Drag steps or use the arrows. Changes save automatically.</DialogDescription></DialogHeader>
        {error && <p role="alert" className="rounded-md bg-red-50 p-2 text-sm text-red-700">{error}</p>}
        {removeKey && <div className="rounded-md border border-line bg-paper p-3 text-sm"><p>Remove this step from the workflow?</p><div className="mt-2 flex gap-3"><button ref={removeConfirm} disabled={saving} className="min-h-9 text-red-700" onClick={() => void handleRemoveStep(removeKey)}>Remove step</button><button disabled={saving} className="min-h-9 text-muted" onClick={() => setRemoveKey(null)}>Cancel</button></div></div>}
        <div className="workspace-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain">
          <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
            <SortableContext items={localSteps.map(step => step.step_key)} strategy={verticalListSortingStrategy}>
              {localSteps.map((step, index) => <SortableStep key={step.step_key} step={step} index={index} count={localSteps.length} selected={activeStep === step.step_key} busy={saving || busy} onMove={direction => void saveOrder(arrayMove(localSteps, index, index + direction))} onRemove={() => setRemoveKey(step.step_key)}/>)}
            </SortableContext>
          </DndContext>
        </div>
        {showAddList && <div className="workspace-scroll max-h-[45dvh] shrink-0 space-y-3 overflow-y-auto rounded-md border border-line bg-paper p-3">
          <div className="flex items-center justify-between"><p className="text-sm font-medium">Add a step</p><button aria-label="Close available steps" className="flex min-h-8 min-w-8 items-center justify-center rounded text-muted" disabled={saving} onClick={() => setShowAddList(false)}><X size={14}/></button></div>
          <form className="flex flex-wrap items-end gap-2" onSubmit={event => { event.preventDefault(); const label = stepName.trim(); if (label) void handleAddStep(createWorkflowStepKey(label), label); }}>
            <label className="label min-w-0 flex-1">Step name<input autoFocus required maxLength={255} className="input mt-1" placeholder="e.g. Client workshop" value={stepName} onChange={event => setStepName(event.target.value)} disabled={saving || busy}/></label>
            <button className="studio-button px-3 text-xs" disabled={saving || busy || !stepName.trim()}>{saving ? "Saving…" : "Create step"}</button>
          </form>
          {availableLoading ? <p className="text-xs text-muted">Loading template steps…</p> : availableError ? <p className="text-xs text-muted">{availableError} <button className="underline" onClick={() => void fetchAvailableSteps()}>Retry</button></p> : availableSteps.length > 0 && <details className="text-xs text-muted"><summary className="min-h-8 cursor-pointer py-2">Choose a template step</summary><div className="flex flex-wrap gap-1">{availableSteps.map(step => <button key={step.step_key} className="flex min-h-9 items-center gap-1 rounded-md border border-line bg-white px-2" disabled={saving || busy} onClick={() => void handleAddStep(step.step_key, step.label)}><Plus size={12}/>{step.label}</button>)}</div></details>}
        </div>}
        <div className="flex shrink-0 items-center justify-between gap-2 pt-1">
          {!showAddList ? <button className="studio-button-secondary min-h-10 px-3 text-xs" disabled={saving || busy} onClick={() => { setShowAddList(true); void fetchAvailableSteps(); }}><Plus size={14}/>Add step</button> : <span/>}
          <span role="status" className="min-w-0 flex-1 truncate text-right text-xs text-muted">{saving ? "Saving…" : notice}</span>
          <button className="studio-button min-h-10 px-4 text-xs" disabled={saving} onClick={() => setEditMode(false)}>Done</button>
        </div>
      </DialogContent>
    </Dialog>
  </>;
}
