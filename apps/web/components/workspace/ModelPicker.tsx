"use client";
import { useEffect, useMemo, useState } from "react";
import { api, ModelInfo, OpenRouterModel } from "@/lib/api";
import { Check, ChevronDown, Eye, Wrench } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ModelSelector, ModelSelectorTrigger, ModelSelectorContent, ModelSelectorInput, ModelSelectorList, ModelSelectorEmpty, ModelSelectorGroup, ModelSelectorItem, ModelSelectorName } from "@/components/ai-elements/model-selector";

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
  const [orError, setOrError] = useState(false);
  useEffect(() => {
    if (!open || orLoaded) return;
    let cancelled = false;
    setOrLoading(true); setOrError(false);
    api<OpenRouterModel[]>("/models/openrouter").then(result => { if (!cancelled) { setOrModels(result); setOrLoaded(true); } }).catch(() => { if (!cancelled) { setOrError(true); setOrLoaded(true); } }).finally(() => { if (!cancelled) setOrLoading(false); });
    return () => { cancelled = true; };
  }, [open, orLoaded]);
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


  function select(p: string, m: string) { onChange(p, m); setOpen(false); setQuery(""); }
  const isSelected = (p: string, m: string) => provider === p && model === m;
  return <ModelSelector open={open} onOpenChange={setOpen}>
    <ModelSelectorTrigger asChild><Button variant="outline" className="w-full justify-between font-normal" disabled={disabled} title={title || "Choose an AI model"}><span className="truncate">{provider === "auto" ? "Auto" : selectedLabel}</span><ChevronDown size={15}/></Button></ModelSelectorTrigger>
    <ModelSelectorContent title="Choose an AI model" aria-describedby={undefined} className="max-h-[min(600px,85dvh)] w-[calc(100%-32px)] overflow-hidden sm:max-w-lg">
      <ModelSelectorInput className="pr-12" aria-label="Search models" placeholder="Search models…" value={query} onValueChange={setQuery}/>
      <ModelSelectorList className="max-h-[min(450px,65dvh)]">
        <ModelSelectorGroup heading="Automatic"><ModelSelectorItem value="auto step-aware" onSelect={() => select("auto", "auto")} className="min-h-11"><ModelSelectorName>Auto (step-aware)</ModelSelectorName>{isSelected("auto", "auto") && <Check size={15}/>}</ModelSelectorItem></ModelSelectorGroup>
        {filteredCurated.length > 0 && <ModelSelectorGroup heading="Recommended">{filteredCurated.map(m => <ModelSelectorItem key={`${m.provider}/${m.model}`} value={`${m.provider} ${m.model} ${m.label} ${m.good_for.join(" ")}`} onSelect={() => select(m.provider,m.model)} className="min-h-11"><ModelSelectorName>{m.label}</ModelSelectorName><span className="text-xs text-muted">{m.provider}</span>{isSelected(m.provider,m.model) && <Check size={15}/>}</ModelSelectorItem>)}</ModelSelectorGroup>}
        {orLoading ? <p role="status" className="p-4 text-sm text-muted">Loading model catalog…</p> : orError ? <p role="alert" className="p-4 text-sm text-red-700">Couldn't load OpenRouter models. <button className="min-h-11 px-2 underline" onClick={() => setOrLoaded(false)}>Retry</button></p> : !orModels.length ? <p className="p-4 text-sm text-muted">No models are available in the catalog.</p> : filteredOr.map(([vendor,list]) => <ModelSelectorGroup key={vendor} heading={vendor}>{list.map(m => <ModelSelectorItem key={m.id} value={`${m.id} ${m.name} ${vendor}`} onSelect={() => select("openrouter",m.id)} title={m.description || m.id} className="min-h-11 gap-2"><ModelSelectorName>{m.name}</ModelSelectorName><span className="flex items-center gap-2 text-xs text-muted">{m.input_modalities.includes("image") && <Eye size={13} aria-label="Image support"/>}{m.supports_tools && <Wrench size={13} aria-label="Tool support"/>}<span className="hidden sm:inline">{fmtCtx(m.context_length)}</span><span>{m.is_free ? "Free" : `${fmtPrice(m.prompt_price_per_m)}/${fmtPrice(m.completion_price_per_m)}`}</span>{isSelected("openrouter",m.id) && <Check size={15}/>}</span></ModelSelectorItem>)}</ModelSelectorGroup>)}
        <ModelSelectorEmpty>No matching models. Try another search.</ModelSelectorEmpty>
      </ModelSelectorList>
    </ModelSelectorContent>
  </ModelSelector>;
}
