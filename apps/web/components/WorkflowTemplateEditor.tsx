"use client";

import { ArrowDown, ArrowUp, GripVertical, Plus, Trash2 } from "lucide-react";
import { DndContext, closestCenter, KeyboardSensor, PointerSensor, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { createWorkflowStepKey } from "@/lib/workflow";

export type TemplateStep = { step_key: string; label: string };

function StepRow({ step, index, count, onRename, onMove, onRemove }: {
  step: TemplateStep; index: number; count: number;
  onRename: (label: string) => void; onMove: (direction: -1 | 1) => void; onRemove: () => void;
}) {
  const { setNodeRef, attributes, listeners, transform, transition, isDragging } = useSortable({ id: step.step_key });
  const name = step.label || `step ${index + 1}`;
  return <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }} className={`rounded-md border border-line bg-paper p-3 ${isDragging ? "relative z-10 opacity-70 shadow-lg" : ""}`}>
    <div className="flex min-w-0 items-center gap-2">
      <button type="button" {...attributes} {...listeners} aria-label={`Reorder ${name}`} title="Drag to reorder" className="flex min-h-11 min-w-8 touch-none cursor-grab items-center justify-center rounded text-muted active:cursor-grabbing"><GripVertical size={16}/></button>
      <label className="label min-w-0 flex-1">Step {index + 1} name<input className="input mt-1" required maxLength={255} autoFocus={!step.label} placeholder="e.g. Stakeholder workshop" value={step.label} onChange={event => onRename(event.target.value)}/></label>
    </div>
    <div className="ml-10 mt-2 flex flex-wrap items-center gap-1">
      <button type="button" aria-label={`Move ${name} up`} title="Move up" className="studio-button-secondary min-h-10 px-3" disabled={index === 0} onClick={() => onMove(-1)}><ArrowUp size={14}/></button>
      <button type="button" aria-label={`Move ${name} down`} title="Move down" className="studio-button-secondary min-h-10 px-3" disabled={index === count - 1} onClick={() => onMove(1)}><ArrowDown size={14}/></button>
      <button type="button" aria-label={`Remove ${name}`} className="ml-auto flex min-h-10 items-center gap-2 rounded-md px-3 text-xs text-muted hover:bg-red-50 hover:text-red-700" onClick={onRemove}><Trash2 size={14}/>Remove</button>
    </div>
  </li>;
}

export function WorkflowTemplateEditor({ steps, onChange }: { steps: TemplateStep[]; onChange: (steps: TemplateStep[]) => void }) {
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
  function reorder({ active, over }: DragEndEvent) {
    if (!over || active.id === over.id) return;
    const from = steps.findIndex(step => step.step_key === active.id);
    const to = steps.findIndex(step => step.step_key === over.id);
    if (from >= 0 && to >= 0) onChange(arrayMove(steps, from, to));
  }
  return <div role="group" aria-label="Workflow steps" className="space-y-3">
    <div><p className="text-sm font-medium">Workflow steps</p><p className="mt-1 text-xs leading-5 text-muted">Add your steps in the order you work. Drag or use the arrows to reorder.</p></div>
    {steps.length === 0 && <p className="rounded-md border border-dashed border-line p-4 text-sm text-muted">This template will use the default workflow. Add steps to create your own.</p>}
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={reorder}>
      <SortableContext items={steps.map(step => step.step_key)} strategy={verticalListSortingStrategy}>
        <ol className="space-y-2">{steps.map((step, index) => <StepRow key={step.step_key} step={step} index={index} count={steps.length}
          onRename={label => onChange(steps.map(item => item.step_key === step.step_key ? { ...item, label } : item))}
          onMove={direction => onChange(arrayMove(steps, index, index + direction))}
          onRemove={() => onChange(steps.filter(item => item.step_key !== step.step_key))}/>)}</ol>
      </SortableContext>
    </DndContext>
    <button type="button" className="studio-button-secondary gap-2 text-xs" onClick={() => onChange([...steps, { step_key: createWorkflowStepKey("step"), label: "" }])}><Plus size={14}/>Add workflow step</button>
  </div>;
}
