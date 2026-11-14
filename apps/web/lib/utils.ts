export { cn } from "cn";

/** "brand_strategist" -> "Brand Strategist". Returns `fallback` for empty ids. */
export function humanize(id: string | null | undefined, fallback = "") {
  if (!id) return fallback;
  return id.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

export function agentLabel(id: string | null | undefined, fallback = "Assistant") {
  return humanize(id, fallback);
}
