"use client";
import { useEffect, useLayoutEffect, useId, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, ModelInfo, OpenRouterModel } from "@/lib/api";
import { Check, ChevronDown, Eye, Search, Wrench } from "lucide-react";

function fmtCtx(n: number): string {
  if (!n) return "";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n % 1_000_000 === 0 ? 0 : 1)}M ctx`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}K ctx`;
  return `${n} ctx`;
}

function fmtPrice(perM: number): string {
  if (!perM) return "free";
  if (perM < 0.1) return `$${perM.toFixed(3)}`;
  if (perM < 10) return `$${perM.toFixed(2)}`;
  return `$${Math.round(perM)}`;
}

interface Props {
  provider: string;
  model: string;
  models: ModelInfo[];
  disabled?: boolean;
  title?: string;
  onChange: (provider: string, model: string) => void;
}

export function ModelPicker({ provider, model, models, disabled, title, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [orModels, setOrModels] = useState<OpenRouterModel[]>([]);
  const [orLoaded, setOrLoaded] = useState(false);
  const [orLoading, setOrLoading] = useState(false);
  const popupId = useId();
  const popupRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [position, setPosition] = useState({ top: 0, left: 0, width: 320, maxHeight: 340 });
  const [orError, setOrError] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  // Lazy-load the OpenRouter catalog the first time the picker opens
  useEffect(() => {
    if (!open || orLoaded) return;
    setOrLoaded(true);
    setOrLoading(true);
    setOrError(false);
    api<OpenRouterModel[]>("/models/openrouter")
      .then(setOrModels)
      .catch(() => setOrError(true)).finally(() => setOrLoading(false));
  }, [open, orLoaded]);

  // Close on outside click / Escape
  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node) && !popupRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") { setOpen(false); triggerRef.current?.focus(); }
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    searchRef.current?.focus();
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  useLayoutEffect(() => {
    if (!open) return;
    function place() {
      const rect = triggerRef.current?.getBoundingClientRect();
      if (!rect) return;
      const width = Math.min(420, window.innerWidth - 32);
      const below = window.innerHeight - rect.bottom - 16;
      const above = rect.top - 16;
      const height = Math.min(400, Math.max(below, above));
      setPosition({top: below >= Math.min(300, above) ? rect.bottom + 6 : Math.max(8, rect.top - height - 6),left:Math.max(16,Math.min(rect.left,window.innerWidth - width - 16)),width,maxHeight:Math.max(120,height - 60)});
    }
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [open]);

  const needle = query.trim().toLowerCase();

  const filteredCurated = useMemo(() => {
    if (!needle) return models;
    return models.filter(m =>
      m.label.toLowerCase().includes(needle) ||
      m.model.toLowerCase().includes(needle) ||
      m.provider.toLowerCase().includes(needle) ||
      m.good_for.some(g => g.toLowerCase().includes(needle))
    );
  }, [models, needle]);

  const filteredOr = useMemo(() => {
    const list = needle
      ? orModels.filter(m =>
          m.id.toLowerCase().includes(needle) ||
          m.name.toLowerCase().includes(needle) ||
          m.vendor.toLowerCase().includes(needle))
      : orModels;
    const groups = new Map<string, OpenRouterModel[]>();
    for (const m of list) {
      const g = groups.get(m.vendor) || [];
      g.push(m);
      groups.set(m.vendor, g);
    }
    return [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [orModels, needle]);

  const selectedLabel = useMemo(() => {
    if (provider === "auto") return "Auto (step-aware)";
    const curated = models.find(m => m.provider === provider && m.model === model);
    if (curated) return curated.label;
    const or = orModels.find(m => provider === "openrouter" && m.id === model);
    return or?.name || model;
  }, [provider, model, models, orModels]);

  function select(p: string, m: string) {
    onChange(p, m);
    setOpen(false);
    setQuery("");
    triggerRef.current?.focus();
  }

  const isSelected = (p: string, m: string) => provider === p && model === m;

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={triggerRef}
        aria-expanded={open}
        aria-controls={popupId}
        aria-haspopup="dialog"
        type="button"
        className="input flex items-center gap-1 px-1.5 py-0.5 text-xs text-muted max-w-[220px]"
        onClick={() => setOpen(o => !o)}
        disabled={disabled}
        title={title || "Model selection — Auto picks the best model for each workflow step"}
      >
        <span className="min-w-0 flex-1 truncate text-left">{selectedLabel}</span>
        <ChevronDown className="h-3 w-3 shrink-0" />
      </button>
      {open && createPortal(
        <div ref={popupRef} id={popupId} role="dialog" aria-label="Choose an AI model" style={{position:"fixed",top:position.top,left:position.left,width:position.width}} className="z-[100] flex flex-col rounded-lg border border-line bg-white shadow-xl" onBlur={e => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node) && !rootRef.current?.contains(e.relatedTarget as Node)) setOpen(false); }}>
          <div className="flex items-center gap-1.5 border-b border-line p-2">
            <Search className="h-3.5 w-3.5 text-muted" />
            <input
              ref={searchRef}
              className="flex-1 bg-transparent text-xs outline-none placeholder:text-muted"
              aria-label="Search models"
              placeholder="Search models…"
              value={query}
              onChange={e => setQuery(e.target.value)}
            />
          </div>
          <div style={{maxHeight:position.maxHeight}} className="workspace-scroll overflow-y-auto p-1">
            <button
              className={`flex w-full items-center gap-2 min-h-11 rounded-md px-3 py-2 text-left text-sm hover:bg-stonepanel ${isSelected("auto", "auto") ? "bg-stonepanel" : ""}`}
              onClick={() => select("auto", "auto")}
            >
              <span className="flex-1 font-medium">Auto (step-aware)</span>
              {isSelected("auto", "auto") && <Check className="h-3 w-3 text-accent" />}
            </button>

            {filteredCurated.length > 0 && (
              <>
                <div className="px-2 pb-0.5 pt-2 text-xs font-medium uppercase tracking-wider text-muted">Curated</div>
                {filteredCurated.map(m => (
                  <button
                    key={`${m.provider}/${m.model}`}
                    className={`flex w-full items-center gap-2 min-h-11 rounded-md px-3 py-2 text-left text-sm hover:bg-stonepanel ${isSelected(m.provider, m.model) ? "bg-stonepanel" : ""}`}
                    onClick={() => select(m.provider, m.model)}
                  >
                    <span className="min-w-0 flex-1 truncate">{m.label}</span>
                    <span className="shrink-0 text-xs text-muted">{m.provider}</span>
                    {isSelected(m.provider, m.model) && <Check className="h-3 w-3 shrink-0 text-accent" />}
                  </button>
                ))}
              </>
            )}

            <div className="px-2 pb-0.5 pt-2 text-xs font-medium uppercase tracking-wider text-muted">
              OpenRouter {orModels.length > 0 && `(${orModels.length})`}
            </div>
            {!orLoaded || orLoading ? (
              <div className="px-2 py-1.5 text-xs text-muted animate-pulse">Loading model catalog…</div>
            ) : orError ? (
              <div className="px-2 py-1.5 text-xs text-red-600">Couldn't load OpenRouter models. <button className="ml-2 underline" onClick={() => setOrLoaded(false)}>Retry</button></div>
            ) : filteredOr.length === 0 ? (
              <div className="px-2 py-1.5 text-xs text-muted">{query ? `No models match “${query}”.` : "No models are available in the catalog."}</div>
            ) : (
              filteredOr.map(([vendor, list]) => (
                <div key={vendor}>
                  <div className="px-2 pt-1.5 text-xs font-medium text-muted/70">{vendor}</div>
                  {list.map(m => (
                    <button
                      key={m.id}
                      className={`flex w-full items-center gap-1.5 min-h-11 rounded-md px-3 py-2 text-left text-sm hover:bg-stonepanel ${isSelected("openrouter", m.id) ? "bg-stonepanel" : ""}`}
                      onClick={() => select("openrouter", m.id)}
                      title={m.description || m.id}
                    >
                      <span className="min-w-0 flex-1 truncate">{m.name}</span>
                      <span className="flex shrink-0 items-center gap-1">
                        {m.input_modalities.includes("image") && <Eye className="h-3 w-3 text-muted" />}
                        {m.supports_tools && <Wrench className="h-3 w-3 text-muted" />}
                        {m.context_length > 0 && <span className="text-xs text-muted">{fmtCtx(m.context_length)}</span>}
                        {m.is_free ? (
                          <span className="rounded-full bg-emerald-100 px-1 py-px text-xs font-medium text-emerald-700">FREE</span>
                        ) : (
                          <span className="text-xs text-muted">{fmtPrice(m.prompt_price_per_m)}/{fmtPrice(m.completion_price_per_m)}</span>
                        )}
                        {isSelected("openrouter", m.id) && <Check className="h-3 w-3 text-accent" />}
                      </span>
                    </button>
                  ))}
                </div>
              ))
            )}
          </div>
        </div>
      , document.body)}
    </div>
  );
}
