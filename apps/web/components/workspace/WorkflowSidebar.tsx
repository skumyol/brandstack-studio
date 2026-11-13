"use client";
import { useEffect, useRef, useState } from "react";
import { WorkflowStep, ProjectMember, api, formatDue } from "@/lib/api";
import {
  DndContext,
  closestCenter,
  PointerSensor,
  KeyboardSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  verticalListSortingStrategy,
  useSortable,
  arrayMove,
  sortableKeyboardCoordinates,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { Plus, Trash2, GripVertical, X } from "lucide-react";

const statusLabels: Record<WorkflowStep["status"], string> = {
  active: "Active",
  in_progress: "In progress",
  blocked: "Upcoming",
  completed: "Done",
  not_started: "Ready",
  skipped: "Skipped"
};

const statusClasses: Record<WorkflowStep["status"], string> = {
  active: "bg-accent/15 text-ink",
  in_progress: "bg-amber-100 text-amber-900",
  blocked: "bg-stonepanel text-muted",
  completed: "bg-ink text-paper",
  not_started: "bg-white text-muted",
  skipped: "bg-white text-muted"
};

function initialsName(name: string) {
  const first = name.split(/[\s@]/)[0];
  return first.length > 14 ? `${first.slice(0, 13)}…` : first;
}

function SortableStep({
  step,
  idx,
  isActive,
  isEditing,
  onSelect,
  onRemove,
  busy,
}: {
  step: WorkflowStep;
  idx: number;
  isActive: boolean;
  isEditing: boolean;
  onSelect: () => void;
  onRemove: () => void;
  busy: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: step.step_key, disabled: busy || !isEditing });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      data-step-key={step.step_key}
      className={`group flex items-center gap-1 rounded-lg px-2.5 py-2 text-sm transition ${isActive ? "bg-ink text-paper" : "hover:bg-white/70"} ${isDragging ? "shadow-lg ring-1 ring-accent/30" : ""}`}
    >
      {isEditing && (
        <button
          {...attributes}
          {...listeners}
          className="cursor-grab active:cursor-grabing touch-none text-muted hover:text-ink"
          title="Drag to reorder"
          aria-label={`Reorder ${step.label}`} disabled={busy}
        >
          <GripVertical className="h-3 w-3" />
        </button>
      )}
      <button
        className="flex min-h-10 min-w-0 flex-1 items-center gap-2 text-left disabled:opacity-100" aria-current={isActive ? "step" : undefined} title={step.label}
        onClick={onSelect}
      >
        <span className="text-xs opacity-70">{String(idx + 1).padStart(2, "0")}</span>
        <span className="min-w-0 flex-1 leading-5">
          {step.label}
          {(step.assignee_name || step.due_date) && step.status !== "completed" && step.status !== "skipped" && (
            <span className={`mt-0.5 block truncate text-[11px] ${isActive ? "text-paper/70" : "text-muted"}`}>
              {[step.assignee_name && initialsName(step.assignee_name), step.due_date && formatDue(step.due_date)].filter(Boolean).join(" · ")}
            </span>
          )}
        </span>
        <span className={`rounded-full px-1.5 py-0.5 text-xs ${isActive ? "bg-paper/20 text-paper" : statusClasses[step.status]}`}>
          {statusLabels[step.status]}
        </span>
      </button>
      {isEditing && step.status !== "active" && (
        <button
          className="shrink-0 rounded p-0.5 text-muted hover:text-red-600 transition"
          onClick={(e) => { e.stopPropagation(); onRemove(); }}
          title="Remove step"
          aria-label={`Remove ${step.label}`} disabled={busy}
        >
          <Trash2 className="h-3 w-3" />
        </button>
      )}
    </div>
  );
}

export function WorkflowSidebar({
  steps,
  activeStep,
  setActiveStep,
  onOpenWorkspace,
  onStatusChange,
  projectId,
  busy = false,
  onStepsChanged,
}: {
  steps: WorkflowStep[];
  activeStep: string;
  setActiveStep: (key: string) => void;
  onOpenWorkspace?: () => void;
  onStatusChange: (key: string, status: "active" | "completed" | "skipped") => void;
  projectId: number;
  busy?: boolean;
  onStepsChanged: () => void;
}) {
  const [editMode, setEditMode] = useState(false);
  const [showAddList, setShowAddList] = useState(false);
  const [availableSteps, setAvailableSteps] = useState<{step_key: string; label: string}[]>([]);
  const [localSteps, setLocalSteps] = useState<WorkflowStep[]>(steps);
  const [saving, setSaving] = useState(false);
  const operation = useRef(false);
  const [error, setError] = useState("");
  const [removeKey, setRemoveKey] = useState<string | null>(null);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [planSaving, setPlanSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api<ProjectMember[]>(`/projects/${projectId}/members`).then(m => { if (!cancelled) setMembers(m); }).catch(() => {});
    return () => { cancelled = true; };
  }, [projectId]);

  async function savePlan(stepKey: string, patch: { assignee_id?: number | null; due_date?: string | null }) {
    setPlanSaving(true);
    setError("");
    try {
      await api(`/projects/${projectId}/workflow/${stepKey}/plan`, { method: "PATCH", body: JSON.stringify(patch) });
      await onStepsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the plan for this step.");
    } finally {
      setPlanSaving(false);
    }
  }

  useEffect(() => { if (editMode && !saving) setLocalSteps(steps); }, [steps, editMode, saving]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  const current = steps.find(step => step.step_key === activeStep);
  const currentIdx = steps.findIndex(step => step.step_key === activeStep);
  const nextStep = currentIdx >= 0 && currentIdx < steps.length - 1 ? steps[currentIdx + 1] : null;

  const displaySteps = editMode ? localSteps : steps;
  const listRef = useRef<HTMLDivElement>(null);

  // Keep the selected step visible (e.g. after a deep link from My work).
  useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-step-key="${window.CSS.escape(activeStep)}"]`);
    el?.scrollIntoView({ block: "nearest" });
  }, [activeStep, steps.length]);

  async function handleDragEnd(event: DragEndEvent) {
    if (operation.current || busy) return;
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = localSteps.findIndex(s => s.step_key === active.id);
    const newIndex = localSteps.findIndex(s => s.step_key === over.id);
    if (oldIndex < 0 || newIndex < 0) return;
    const reordered = arrayMove(localSteps, oldIndex, newIndex);
    setLocalSteps(reordered);
    try {
      operation.current = true;
      setError("");
      setSaving(true);
      await api(`/projects/${projectId}/workflow/reorder`, {
        method: "PUT",
        body: JSON.stringify({ step_keys: reordered.map(s => s.step_key) }),
      });
      await onStepsChanged();
    } catch (err) {
      setError("Could not reorder steps. Please try again.");
      setLocalSteps(steps);
    } finally {
      operation.current = false;
      setSaving(false);
    }
  }

  async function handleAddStep(stepKey: string, label: string) {
    if (operation.current || busy) return;
    try {
      operation.current = true;
      setError("");
      setSaving(true);
      await api(`/projects/${projectId}/workflow`, {
        method: "POST",
        body: JSON.stringify({ step_key: stepKey, label }),
      });
      setAvailableSteps(prev => prev.filter(s => s.step_key !== stepKey));
      await onStepsChanged();
    } catch (err) {
      console.error("Add step failed:", err);
      setError("Could not add the step. Please try again.");
    } finally {
      operation.current = false;
      setSaving(false);
    }
  }

  async function fetchAvailableSteps() {
    try {
      const data = await api<{available: {step_key: string; label: string}[]}>(`/projects/${projectId}/workflow/available`);
      setAvailableSteps(data.available);
    } catch (err) {
      console.error("Failed to fetch available steps:", err);
      setError("Could not load available steps. Close and reopen editing to retry.");
    }
  }

  async function handleRemoveStep(stepKey: string) {
    if (operation.current || busy) return;
    try {
      operation.current = true;
      setError("");
      setSaving(true);
      await api(`/projects/${projectId}/workflow/${stepKey}`, { method: "DELETE" });
      await onStepsChanged();
    } catch (err) {
      console.error("Remove step failed:", err);
      setError("Could not remove the step. The active step must stay in the workflow.");
    } finally {
      operation.current = false;
      setSaving(false);
    }
  }

  function toggleEditMode() {
    if (operation.current || busy) return;
    setError("");
    setRemoveKey(null);
    if (editMode) {
      setLocalSteps(steps);
    } else {
      setLocalSteps(steps);
      fetchAvailableSteps();
    }
    setEditMode(!editMode);
    setShowAddList(false);
  }

  return (
    <aside className="workspace-scroll flex h-full min-h-0 flex-col overflow-hidden border-r border-line bg-paper p-4" aria-label="Project workflow">
      <div className="mb-2 flex items-center justify-between">
        <span className="label">The process</span>
        <button
          className={`rounded-md px-2 py-0.5 text-xs font-medium transition ${editMode ? "bg-accent text-white" : "text-muted hover:text-ink hover:bg-white/60"}`}
          onClick={toggleEditMode} disabled={saving || busy}
          title={editMode ? "Done editing" : "Edit workflow steps"}
        >
          {editMode ? "Done" : "Edit"}
        </button>
      </div>
      <div className="mb-5"><p className="text-sm font-medium">Your brand, step by step.</p><p className="mt-1 text-xs text-muted">{steps.filter(s => s.status === "completed").length} of {steps.length} steps completed</p></div>
      {error && <p role="alert" className="mb-3 rounded-md bg-red-50 p-2 text-xs text-red-700">{error}</p>}
      {removeKey && <div className="mb-3 rounded-md border border-line bg-white p-3"><p className="text-xs">Remove this step from the workflow?</p><div className="mt-3 flex gap-3"><button disabled={saving} className="text-xs text-red-700" onClick={async () => { await handleRemoveStep(removeKey); setRemoveKey(null); }}>Remove step</button><button className="text-xs text-muted" onClick={() => setRemoveKey(null)}>Cancel</button></div></div>}
      <div ref={listRef} className="workspace-scroll min-h-0 flex-1 overflow-y-auto">
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragEnd={handleDragEnd}
      >
        <SortableContext
          items={displaySteps.map(s => s.step_key)}
          strategy={verticalListSortingStrategy}
        >
          <div className="space-y-1">
            {displaySteps.map((step, idx) => (
              <SortableStep
                key={step.step_key}
                step={step}
                idx={idx}
                isActive={activeStep === step.step_key}
                isEditing={editMode}
                busy={saving || busy}
                onSelect={() => setActiveStep(step.step_key)}
                onRemove={() => setRemoveKey(step.step_key)}
              />
            ))}
          </div>
        </SortableContext>
      </DndContext>
      </div>
      {editMode && !showAddList && (
        <button
          className="mt-1 flex items-center gap-1 rounded-lg border border-dashed border-line px-2.5 py-1.5 text-xs text-muted hover:text-ink hover:bg-white/50 transition"
          onClick={() => setShowAddList(true)}
        >
          <Plus className="h-3 w-3" /> Add step
        </button>
      )}
      {editMode && showAddList && (
        <div className="mt-1 space-y-1 rounded-lg border border-line bg-white/70 p-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-muted uppercase tracking-wider">Available steps</span>
            <button aria-label="Close available steps" className="text-muted hover:text-ink" onClick={() => setShowAddList(false)}>
              <X className="h-3 w-3" />
            </button>
          </div>
          {availableSteps.length === 0 ? (
            <div className="py-2 text-center text-xs text-muted">All template steps are already added.</div>
          ) : (
            <div className="max-h-48 space-y-0.5 overflow-y-auto">
              {availableSteps.map(s => (
                <button
                  key={s.step_key}
                  className="flex w-full items-center gap-1.5 rounded-md px-2 py-1 text-xs text-ink hover:bg-accent/10 transition"
                  onClick={() => handleAddStep(s.step_key, s.label)}
                  disabled={saving}
                >
                  <Plus className="h-3 w-3 shrink-0 text-muted" />
                  <span className="truncate">{s.label}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
      {saving && !showAddList && (
        <div className="mt-1 text-xs text-muted animate-pulse">Saving…</div>
      )}
      {current && !editMode && (
        <div className="shrink-0 space-y-3 border-t border-line pt-4">
          <p className="truncate text-xs font-medium" title={current.label}>{current.label} <span className="font-normal text-muted">· {statusLabels[current.status]}</span></p>
          {onOpenWorkspace && <button className="studio-button-secondary min-h-11 w-full text-xs xl:hidden" onClick={onOpenWorkspace}>Open step workspace</button>}
          {current.status !== "completed" && current.status !== "skipped" && (
            <div className="grid grid-cols-2 gap-2" aria-label={`Plan for ${current.label}`}>
              <label className="min-w-0 text-[11px] text-muted">Owner
                <select aria-label="Step owner" className="input mt-1 w-full px-2 py-1 text-xs" disabled={planSaving || busy}
                  value={current.assignee_id ?? ""}
                  onChange={e => savePlan(current.step_key, { assignee_id: e.target.value ? Number(e.target.value) : null })}>
                  <option value="">Unassigned</option>
                  {members.map(m => <option key={m.id} value={m.id}>{m.name || m.email}</option>)}
                </select>
              </label>
              <label className="min-w-0 text-[11px] text-muted">Due
                <input aria-label="Step due date" type="date" className="input mt-1 w-full px-2 py-1 text-xs" disabled={planSaving || busy}
                  value={current.due_date || ""}
                  onChange={e => savePlan(current.step_key, { due_date: e.target.value || null })} />
              </label>
            </div>
          )}
          {current.status === "blocked" && (
            <>
              <div className="rounded-lg bg-white/50 p-2 text-xs leading-relaxed text-muted">
                This step is upcoming. You can start it now and work on it alongside the current step. Earlier steps stay open.
              </div>
              <button className="studio-button-secondary w-full py-1.5 text-xs" disabled={busy || saving} onClick={() => onStatusChange(current.step_key, "active")}>Start this step now</button>
            </>
          )}
          {(current.status === "active" || current.status === "in_progress") && (
            <>
              <div className="rounded-lg bg-white/50 p-2 text-xs leading-relaxed text-muted">
                {current.status === "in_progress"
                  ? "Started early, in parallel with the main step. Mark it complete when the work is agreed."
                  : "Marking complete moves the project on to the next open step. Chat history and saved outputs are kept."}
                {current.status === "active" && nextStep && <span className="mt-1 block text-ink">Next: <span className="font-medium">{nextStep.label}</span></span>}
              </div>
              <button className="studio-button w-full text-xs py-1.5" disabled={busy || saving} onClick={() => onStatusChange(current.step_key, "completed")}>{busy ? "Completing…" : current.status === "active" ? "Mark complete & continue →" : "Mark complete"}</button>
              <button className="w-full text-xs text-muted hover:text-ink" disabled={busy || saving} onClick={() => onStatusChange(current.step_key, "skipped")}>Skip step</button>
            </>
          )}
        </div>
      )}
    </aside>
  );
}
