"use client";
import { useEffect, useMemo, useRef, useState } from "react";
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
  const [orError, setOrError] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  // Lazy-load the OpenRouter catalog the first time the picker opens
  useEffect(() => {
    if (!open || orLoaded) return;
    setOrLoaded(true);
    api<OpenRouterModel[]>("/models/openrouter")
      .then(setOrModels)
      .catch(() => setOrError(true));
  }, [open, orLoaded]);

  // Close on outside click / Escape
  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    searchRef.current?.focus();
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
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
  }

  const isSelected = (p: string, m: string) => provider === p && model === m;

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        className="input flex items-center gap-1 px-1.5 py-0.5 text-[11px] text-muted max-w-[220px]"
        onClick={() => setOpen(o => !o)}
        disabled={disabled}
        title={title || "Model selection — Auto picks the best model for each workflow step"}
      >
        <span className="min-w-0 flex-1 truncate text-left">{selectedLabel}</span>
        <ChevronDown className="h-3 w-3 shrink-0" />
      </button>
      {open && (
        <div className="absolute left-0 top-full z-50 mt-1 flex w-[320px] flex-col rounded-xl border border-line bg-white shadow-studio">
          <div className="flex items-center gap-1.5 border-b border-line p-2">
            <Search className="h-3.5 w-3.5 text-muted" />
            <input
              ref={searchRef}
              className="flex-1 bg-transparent text-xs outline-none placeholder:text-muted"
              placeholder="Search models..."
              value={query}
              onChange={e => setQuery(e.target.value)}
            />
          </div>
          <div className="max-h-[340px] overflow-y-auto p-1">
            <button
              className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-stonepanel ${isSelected("auto", "auto") ? "bg-stonepanel" : ""}`}
              onClick={() => select("auto", "auto")}
            >
              <span className="flex-1 font-medium">Auto (step-aware)</span>
              {isSelected("auto", "auto") && <Check className="h-3 w-3 text-accent" />}
            </button>

            {filteredCurated.length > 0 && (
              <>
                <div className="px-2 pb-0.5 pt-2 text-[9px] font-medium uppercase tracking-wider text-muted">Curated</div>
                {filteredCurated.map(m => (
                  <button
                    key={`${m.provider}/${m.model}`}
                    className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-stonepanel ${isSelected(m.provider, m.model) ? "bg-stonepanel" : ""}`}
                    onClick={() => select(m.provider, m.model)}
                  >
                    <span className="min-w-0 flex-1 truncate">{m.label}</span>
                    <span className="shrink-0 text-[9px] text-muted">{m.provider}</span>
                    {isSelected(m.provider, m.model) && <Check className="h-3 w-3 shrink-0 text-accent" />}
                  </button>
                ))}
              </>
            )}

            <div className="px-2 pb-0.5 pt-2 text-[9px] font-medium uppercase tracking-wider text-muted">
              OpenRouter {orModels.length > 0 && `(${orModels.length})`}
            </div>
            {!orLoaded || (orModels.length === 0 && !orError) ? (
              <div className="px-2 py-1.5 text-[11px] text-muted animate-pulse">Loading model catalog...</div>
            ) : orError ? (
              <div className="px-2 py-1.5 text-[11px] text-red-600">Couldn't load OpenRouter models.</div>
            ) : filteredOr.length === 0 ? (
              <div className="px-2 py-1.5 text-[11px] text-muted">No models match "{query}".</div>
            ) : (
              filteredOr.map(([vendor, list]) => (
                <div key={vendor}>
                  <div className="px-2 pt-1.5 text-[9px] font-medium text-muted/70">{vendor}</div>
                  {list.map(m => (
                    <button
                      key={m.id}
                      className={`flex w-full items-center gap-1.5 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-stonepanel ${isSelected("openrouter", m.id) ? "bg-stonepanel" : ""}`}
                      onClick={() => select("openrouter", m.id)}
                      title={m.description || m.id}
                    >
                      <span className="min-w-0 flex-1 truncate">{m.name}</span>
                      <span className="flex shrink-0 items-center gap-1">
                        {m.input_modalities.includes("image") && <Eye className="h-3 w-3 text-muted" />}
                        {m.supports_tools && <Wrench className="h-3 w-3 text-muted" />}
                        {m.context_length > 0 && <span className="text-[9px] text-muted">{fmtCtx(m.context_length)}</span>}
                        {m.is_free ? (
                          <span className="rounded-full bg-emerald-100 px-1 py-px text-[8px] font-medium text-emerald-700">FREE</span>
                        ) : (
                          <span className="text-[9px] text-muted">{fmtPrice(m.prompt_price_per_m)}/{fmtPrice(m.completion_price_per_m)}</span>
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
      )}
    </div>
  );
}
