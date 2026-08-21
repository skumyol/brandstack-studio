"use client";
import { useState } from "react";
import { WorkflowStep, api } from "@/lib/api";
import {
  DndContext,
  closestCenter,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  verticalListSortingStrategy,
  useSortable,
  arrayMove,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { Plus, Trash2, GripVertical, X } from "lucide-react";

const statusLabels: Record<WorkflowStep["status"], string> = {
  active: "Active",
  blocked: "Locked",
  completed: "Done",
  not_started: "Ready",
  skipped: "Skipped"
};

const statusClasses: Record<WorkflowStep["status"], string> = {
  active: "bg-accent/15 text-ink",
  blocked: "bg-stonepanel text-muted",
  completed: "bg-ink text-paper",
  not_started: "bg-white text-muted",
  skipped: "bg-white text-muted"
};

function SortableStep({
  step,
  idx,
  isActive,
  isEditing,
  onSelect,
  onRemove,
}: {
  step: WorkflowStep;
  idx: number;
  isActive: boolean;
  isEditing: boolean;
  onSelect: () => void;
  onRemove: () => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: step.step_key });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={`group flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs transition ${isActive ? "bg-ink text-paper" : "hover:bg-white/70"} ${isDragging ? "shadow-lg ring-1 ring-accent/30" : ""}`}
    >
      {isEditing && (
        <button
          {...attributes}
          {...listeners}
          className="cursor-grab active:cursor-grabing touch-none text-muted hover:text-ink"
          title="Drag to reorder"
        >
          <GripVertical className="h-3 w-3" />
        </button>
      )}
      <button
        className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
        onClick={onSelect}
        disabled={step.status === "blocked" && !isEditing}
      >
        <span className="text-[10px] opacity-70">{String(idx + 1).padStart(2, "0")}</span>
        <span className="min-w-0 flex-1 truncate">{step.label}</span>
        <span className={`rounded-full px-1.5 py-0.5 text-[9px] ${isActive ? "bg-paper/20 text-paper" : statusClasses[step.status]}`}>
          {statusLabels[step.status]}
        </span>
      </button>
      {isEditing && step.status !== "active" && (
        <button
          className="shrink-0 rounded p-0.5 text-muted opacity-0 hover:text-red-600 group-hover:opacity-100 transition"
          onClick={(e) => { e.stopPropagation(); onRemove(); }}
          title="Remove step"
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
  onStatusChange,
  projectId,
  onStepsChanged,
}: {
  steps: WorkflowStep[];
  activeStep: string;
  setActiveStep: (key: string) => void;
  onStatusChange: (key: string, status: "active" | "completed" | "skipped") => void;
  projectId: number;
  onStepsChanged: () => void;
}) {
  const [editMode, setEditMode] = useState(false);
  const [showAddList, setShowAddList] = useState(false);
  const [availableSteps, setAvailableSteps] = useState<{step_key: string; label: string}[]>([]);
  const [localSteps, setLocalSteps] = useState<WorkflowStep[]>(steps);
  const [saving, setSaving] = useState(false);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } })
  );

  const current = steps.find(step => step.step_key === activeStep);
  const currentIdx = steps.findIndex(step => step.step_key === activeStep);
  const nextStep = currentIdx >= 0 && currentIdx < steps.length - 1 ? steps[currentIdx + 1] : null;

  const displaySteps = editMode ? localSteps : steps;

  async function handleDragEnd(event: DragEndEvent) {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = localSteps.findIndex(s => s.step_key === active.id);
    const newIndex = localSteps.findIndex(s => s.step_key === over.id);
    const reordered = arrayMove(localSteps, oldIndex, newIndex);
    setLocalSteps(reordered);
    try {
      setSaving(true);
      await api(`/projects/${projectId}/workflow/reorder`, {
        method: "PUT",
        body: JSON.stringify({ step_keys: reordered.map(s => s.step_key) }),
      });
      onStepsChanged();
    } catch (err) {
      console.error("Reorder failed:", err);
      setLocalSteps(steps);
    } finally {
      setSaving(false);
    }
  }

  async function handleAddStep(stepKey: string, label: string) {
    try {
      setSaving(true);
      await api(`/projects/${projectId}/workflow`, {
        method: "POST",
        body: JSON.stringify({ step_key: stepKey, label }),
      });
      setAvailableSteps(prev => prev.filter(s => s.step_key !== stepKey));
      onStepsChanged();
    } catch (err) {
      console.error("Add step failed:", err);
      alert("Failed to add step. Step key may already exist.");
    } finally {
      setSaving(false);
    }
  }

  async function fetchAvailableSteps() {
    try {
      const data = await api<{available: {step_key: string; label: string}[]}>(`/projects/${projectId}/workflow/available`);
      setAvailableSteps(data.available);
    } catch (err) {
      console.error("Failed to fetch available steps:", err);
      setAvailableSteps([]);
    }
  }

  async function handleRemoveStep(stepKey: string) {
    try {
      setSaving(true);
      await api(`/projects/${projectId}/workflow/${stepKey}`, { method: "DELETE" });
      onStepsChanged();
    } catch (err) {
      console.error("Remove step failed:", err);
      alert("Failed to remove step. Cannot remove the active step.");
    } finally {
      setSaving(false);
    }
  }

  function toggleEditMode() {
    if (editMode) {
      setLocalSteps(steps);
    } else {
      fetchAvailableSteps();
    }
    setEditMode(!editMode);
    setShowAddList(false);
  }

  return (
    <aside className="flex min-h-0 flex-col border-r border-line bg-stonepanel/40 p-3">
      <div className="mb-2 flex items-center justify-between">
        <span className="label">Workflow</span>
        <button
          className={`rounded-md px-2 py-0.5 text-[10px] font-medium transition ${editMode ? "bg-accent text-white" : "text-muted hover:text-ink hover:bg-white/60"}`}
          onClick={toggleEditMode}
          title={editMode ? "Done editing" : "Edit workflow steps"}
        >
          {editMode ? "Done" : "Edit"}
        </button>
      </div>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragEnd={handleDragEnd}
      >
        <SortableContext
          items={displaySteps.map(s => s.step_key)}
          strategy={verticalListSortingStrategy}
        >
          <div className="space-y-0.5">
            {displaySteps.map((step, idx) => (
              <SortableStep
                key={step.step_key}
                step={step}
                idx={idx}
                isActive={activeStep === step.step_key}
                isEditing={editMode}
                onSelect={() => step.status !== "blocked" && setActiveStep(step.step_key)}
                onRemove={() => handleRemoveStep(step.step_key)}
              />
            ))}
          </div>
        </SortableContext>
      </DndContext>
      {editMode && !showAddList && (
        <button
          className="mt-1 flex items-center gap-1 rounded-lg border border-dashed border-line px-2.5 py-1.5 text-[11px] text-muted hover:text-ink hover:bg-white/50 transition"
          onClick={() => setShowAddList(true)}
        >
          <Plus className="h-3 w-3" /> Add Step
        </button>
      )}
      {editMode && showAddList && (
        <div className="mt-1 space-y-1 rounded-lg border border-line bg-white/70 p-2">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-medium text-muted uppercase tracking-wider">Available Steps</span>
            <button className="text-muted hover:text-ink" onClick={() => setShowAddList(false)}>
              <X className="h-3 w-3" />
            </button>
          </div>
          {availableSteps.length === 0 ? (
            <div className="py-2 text-center text-[10px] text-muted">All template steps are already added.</div>
          ) : (
            <div className="max-h-48 space-y-0.5 overflow-y-auto">
              {availableSteps.map(s => (
                <button
                  key={s.step_key}
                  className="flex w-full items-center gap-1.5 rounded-md px-2 py-1 text-[11px] text-ink hover:bg-accent/10 transition"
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
        <div className="mt-1 text-[10px] text-muted animate-pulse">Saving...</div>
      )}
      {current && current.status === "active" && !editMode && (
        <div className="mt-auto space-y-1.5 border-t border-line pt-2.5">
          <div className="rounded-lg bg-white/50 p-2 text-[10px] leading-relaxed text-muted">
            Marking complete locks this step and unlocks the next one. Your chat history and saved outputs are preserved.
            {nextStep && <span className="mt-1 block text-ink">Next: <span className="font-medium">{nextStep.label}</span></span>}
          </div>
          <button className="studio-button w-full text-[11px] py-1.5" onClick={() => onStatusChange(current.step_key, "completed")}>Mark Complete & Continue →</button>
          <button className="w-full text-[11px] text-muted hover:text-ink" onClick={() => onStatusChange(current.step_key, "skipped")}>Skip Step</button>
        </div>
      )}
    </aside>
  );
}
