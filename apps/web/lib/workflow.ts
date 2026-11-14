// Keep identity stable when steps share a name or their labels change.
export function createWorkflowStepKey(label: string): string {
  const slug = label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 80) || "step";
  return `custom_${slug}_${crypto.randomUUID().slice(0, 8)}`;
}
