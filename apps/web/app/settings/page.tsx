"use client";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useRouter } from "next/navigation";
import { TopNav } from "@/components/TopNav";
import { StudioBrandingPreview } from "@/components/StudioBrandingPreview";
import { OrganizationTeam } from "@/components/OrganizationTeam";
import { StudioDefaults } from "@/components/StudioDefaults";
import { AISettings } from "@/components/AISettings";

type Branding = { primary_color: string; secondary_color: string; portal_welcome_message: string };
type Organization = { id: number; name: string; slug: string; created_at: string; can_manage?: boolean; logo_url?: string } & Partial<Branding>;
function brandingFor(org?: Organization): Branding {
  return { primary_color: org?.primary_color || "#242321", secondary_color: org?.secondary_color || "#F6F1EA", portal_welcome_message: org?.portal_welcome_message ?? "Welcome to your project review." };
}
function sameBranding(a: Branding, b: Branding) {
  return a.primary_color === b.primary_color && a.secondary_color === b.secondary_color && a.portal_welcome_message === b.portal_welcome_message;
}
type ProviderKey = { id: number; provider: string; label: string; default_model: string; is_default: boolean };
type ModelInfo = { provider: string; model: string; label: string; good_for: string[] };

export default function SettingsPage() {
  const router = useRouter();
  const [reloadCount, setReloadCount] = useState(0);
  const [keysLoading, setKeysLoading] = useState(true);
  const [orgsLoading, setOrgsLoading] = useState(true);
  const [modelsLoading, setModelsLoading] = useState(true);
  const [keysError, setKeysError] = useState("");
  const [orgsError, setOrgsError] = useState("");
  const [modelsError, setModelsError] = useState("");
  const [keyError, setKeyError] = useState("");
  const [keyNotice, setKeyNotice] = useState("");
  const [keyAction, setKeyAction] = useState("");
  const keyPending = useRef(false);
  const [isDefaultKey, setIsDefaultKey] = useState(true);
  const [keys, setKeys] = useState<ProviderKey[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [provider, setProvider] = useState("openrouter");
  const [label, setLabel] = useState("");
  const [defaultModel, setDefaultModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [showKeyForm, setShowKeyForm] = useState(false);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [newOrgName, setNewOrgName] = useState("");
  const [newOrgSlug, setNewOrgSlug] = useState("");
  const [showOrgForm, setShowOrgForm] = useState(false);
  const [creatingOrg, setCreatingOrg] = useState(false);
  const orgPending = useRef(false);
  const [createOrgError, setCreateOrgError] = useState("");
  const [selectedOrg, setSelectedOrg] = useState("");
  const [brandingDrafts, setBrandingDrafts] = useState<Record<string, Branding>>({});
  const [brandingSaving, setBrandingSaving] = useState("");
  const brandingPending = useRef(false);
  const [logoSaving, setLogoSaving] = useState(0);
  const logoPending = useRef(false);
  const [brandingNotice, setBrandingNotice] = useState<{orgId: string; message: string; failed: boolean} | null>(null);
  const selectedOrganization = orgs.find(org => String(org.id) === selectedOrg);
  const brandingReadOnly = selectedOrganization?.can_manage === false;
  const branding = brandingDrafts[selectedOrg] || brandingFor(selectedOrganization);
  function updateBrandingDraft(change: Partial<Branding>) {
    setBrandingDrafts(previous => ({ ...previous, [selectedOrg]: { ...(previous[selectedOrg] || brandingFor(selectedOrganization)), ...change } }));
    setBrandingNotice(null);
  }
  async function saveBranding() {
    if (!selectedOrganization || brandingReadOnly || orgsLoading || brandingPending.current || logoPending.current) return;
    brandingPending.current = true;
    const orgId = selectedOrg;
    const submitted = { ...branding };
    setBrandingSaving(orgId);
    setBrandingNotice(null);
    try {
      const result = await api<Organization>(`/organizations/${orgId}/branding`, { method: "PATCH", body: JSON.stringify(submitted) });
      setOrgs(previous => previous.map(org => String(org.id) === orgId ? { ...org, ...submitted, ...result } : org));
      setBrandingDrafts(previous => {
        if (!previous[orgId] || !sameBranding(previous[orgId], submitted)) return previous;
        const next = { ...previous };
        delete next[orgId];
        return next;
      });
      setBrandingNotice({ orgId, message: "Branding saved.", failed: false });
    } catch (err) {
      setBrandingNotice({ orgId, message: err instanceof Error ? err.message : "Could not save branding. Try again.", failed: true });
    } finally {
      brandingPending.current = false;
      setBrandingSaving("");
    }
  }
  useEffect(() => {
    let cancelled = false;
    function loadError(err: unknown, setError: (value: string) => void) {
      if (cancelled) return;
      setError(err instanceof Error ? err.message : "Could not load settings. Try again.");
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
    }
    setKeysLoading(true); setOrgsLoading(true); setModelsLoading(true);
    setKeysError(""); setOrgsError(""); setModelsError("");
    api<ProviderKey[]>("/provider-keys").then(loaded => {
      if (!cancelled) setKeys(loaded);
    }).catch(err => loadError(err, setKeysError)).finally(() => { if (!cancelled) setKeysLoading(false); });
    api<Organization[]>("/organizations").then(loaded => {
      if (cancelled) return;
      setOrgs(loaded);
      setSelectedOrg(previous => loaded.some(org => String(org.id) === previous) ? previous : String(loaded[0]?.id || ""));
    }).catch(err => loadError(err, setOrgsError)).finally(() => { if (!cancelled) setOrgsLoading(false); });
    api<ModelInfo[]>("/models").then(loaded => {
      if (!cancelled) setModels(loaded);
    }).catch(err => loadError(err, setModelsError)).finally(() => { if (!cancelled) setModelsLoading(false); });
    return () => { cancelled = true; };
  }, [reloadCount, router]);
  const providerModels = models.filter(m => m.provider === provider);
  useEffect(() => {
    if (!providerModels.some(m => m.model === defaultModel)) setDefaultModel(providerModels[0]?.model || "");
  }, [provider, models]);
  function openKeyForm() {
    setIsDefaultKey(keys.length === 0 || !!keys.find(key => key.provider === provider)?.is_default);
    setKeyError(""); setKeyNotice(""); setShowKeyForm(true);
  }
  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (keyPending.current || keysLoading || modelsLoading || modelsError) return;
    setKeyError(""); setKeyNotice("");
    if (!apiKey.trim()) { setKeyError("Enter an API key."); return; }
    if (!defaultModel) { setKeyError("Choose a default model."); return; }
    keyPending.current = true;
    setKeyAction("save");
    try {
      const result = await api<ProviderKey>("/provider-keys", { method: "POST", body: JSON.stringify({ provider, label: label.trim(), default_model: defaultModel, api_key: apiKey.trim(), is_default: isDefaultKey }) });
      setKeys(previous => [...previous.filter(key => key.provider !== result.provider).map(key => result.is_default ? { ...key, is_default: false } : key), result]);
      setApiKey(""); setShowKeyForm(false); setKeyNotice("Provider key saved.");
    } catch (err) {
      setKeyError(err instanceof Error ? err.message : "Could not save the provider key. Try again.");
    } finally {
      keyPending.current = false;
      setKeyAction("");
    }
  }
  async function remove(id: number) {
    if (keyPending.current || keysLoading) return;
    keyPending.current = true;
    setKeyAction(`remove:${id}`);
    setKeyError(""); setKeyNotice("");
    try {
      await api(`/provider-keys/${id}`, { method: "DELETE" });
      setKeys(previous => previous.filter(key => key.id !== id));
      setKeyNotice("Provider key removed.");
    } catch (err) {
      setKeyError(err instanceof Error ? err.message : "Could not remove the provider key. Try again.");
    } finally {
      keyPending.current = false;
      setKeyAction("");
    }
  }
  async function createOrganization(e: React.FormEvent) {
    e.preventDefault();
    if (orgPending.current || !newOrgName.trim()) return;
    orgPending.current = true; setCreatingOrg(true); setCreateOrgError("");
    try {
      const org = await api<Organization>("/organizations", { method: "POST", body: JSON.stringify({name:newOrgName.trim(), slug:newOrgSlug.trim()}) });
      setOrgs(previous => [...previous, org]); setSelectedOrg(String(org.id)); setShowOrgForm(false); setNewOrgName(""); setNewOrgSlug("");
    } catch (err) { setCreateOrgError(err instanceof Error ? err.message : "Could not create organization. Try again."); }
    finally { orgPending.current = false; setCreatingOrg(false); }
  }
  function retryLoad() { if (!keyPending.current && !brandingPending.current) setReloadCount(value => value + 1); }
  return (
    <main className="min-h-screen">
      <TopNav />
      <div className="page-container max-w-[960px]">
        <div className="label mb-4">Your studio</div>
        <h1 className="display-title text-5xl sm:text-6xl">Set up your studio.</h1>
        <p className="mt-4 text-sm leading-6 text-muted">Client portal branding, AI provider keys, prompts, team access, and project defaults.</p><nav aria-label="Settings sections" className="sticky top-0 z-10 mt-6 flex flex-wrap gap-1 border-b border-line bg-paper py-3">{[["branding-title","Studio"],["provider-keys-title","AI connections"],["prompt-overrides-title","Prompts"],["team-section","Team"],["templates-title","Templates"],["styles-title","Deck styles"]].map(([id,label]) => <a key={id} href={`#${id}`} className="inline-flex min-h-11 items-center rounded-md px-3 text-sm text-muted hover:bg-stonepanel hover:text-ink">{label}</a>)}</nav>

        <section aria-labelledby="branding-title" className="studio-card mt-10 p-6 sm:p-8">
          <h2 id="branding-title" className="text-xl font-medium">Client portal branding</h2>
          <p className="mt-2 text-sm text-muted">Set the logo, colors, and welcome message clients see on review links.</p>
          {orgsLoading && <p role="status" className="mt-3 text-sm text-muted">Loading organizations…</p>}
          {orgsError && <p role="alert" className="mt-3 text-sm text-red-700">{orgsError} <button disabled={!!keyAction || !!brandingSaving} className="underline" onClick={retryLoad}>Retry loading organizations</button></p>}
          {orgs.length > 0 ? <div className="mt-4 space-y-3">
            <label className="label" htmlFor="branding-organization">Organization</label>
            <select id="branding-organization" className="input" value={selectedOrg} onChange={e => setSelectedOrg(e.target.value)}>{orgs.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}</select>
            {brandingReadOnly && <p className="text-sm text-muted">Your role can view studio branding. Owners and admins can change it.</p>}
            <fieldset disabled={brandingReadOnly || orgsLoading || brandingSaving === selectedOrg} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <label className="text-xs">Primary color<input className="input mt-1 h-10 p-1" type="color" value={branding.primary_color} onChange={e => updateBrandingDraft({primary_color:e.target.value})} /></label>
                <label className="text-xs">Secondary color<input className="input mt-1 h-10 p-1" type="color" value={branding.secondary_color} onChange={e => updateBrandingDraft({secondary_color:e.target.value})} /></label>
              </div>
              <label className="label" htmlFor="branding-welcome">Welcome message</label>
              <textarea id="branding-welcome" className="input" rows={2} value={branding.portal_welcome_message} onChange={e => updateBrandingDraft({portal_welcome_message:e.target.value})} placeholder="Welcome message" />
            </fieldset>
            {selectedOrganization && <StudioBrandingPreview key={selectedOrganization.id} orgId={selectedOrganization.id} name={selectedOrganization.name} logoUrl={selectedOrganization.logo_url || ""} primary={branding.primary_color} secondary={branding.secondary_color} welcome={branding.portal_welcome_message} disabled={brandingReadOnly || orgsLoading || !!brandingSaving || !!logoSaving} onLogoSaved={(id,url) => setOrgs(previous => previous.map(org => org.id===id ? {...org,logo_url:url} : org))} onBusyChange={(id,busy) => { logoPending.current=busy;setLogoSaving(busy?id:0); }} />}
            <button disabled={brandingReadOnly || orgsLoading || !!orgsError || !!brandingSaving || !!logoSaving} className="studio-button text-sm" onClick={() => void saveBranding()}>{brandingSaving ? "Saving branding…" : "Save branding"}</button>
            {brandingNotice?.orgId === selectedOrg && <p role={brandingNotice.failed ? "alert" : "status"} className={`text-sm ${brandingNotice.failed ? "text-red-700" : "text-emerald-700"}`}>{brandingNotice.message}</p>}
          </div> : !orgsLoading && !orgsError ? <p className="mt-3 text-sm text-muted">Create an organization to configure portal branding.</p> : null}

          {!orgsLoading && !orgsError && <div className="mt-5 border-t border-line pt-5">
            {showOrgForm ? <form onSubmit={createOrganization} aria-busy={creatingOrg}>
              <h3 className="mb-3 text-sm font-medium">Create an organization</h3>
              <fieldset disabled={creatingOrg} className="grid gap-4 sm:grid-cols-2">
                <div><label htmlFor="org-name" className="label">Studio name</label><input id="org-name" className="input mt-2" required maxLength={100} autoFocus placeholder="e.g. Fieldwork Studio" value={newOrgName} onChange={e => setNewOrgName(e.target.value)} /></div>
                <div><label htmlFor="org-slug" className="label">Studio handle (optional)</label><input id="org-slug" className="input mt-2" pattern="[a-z0-9]+(-[a-z0-9]+)*" title="Lowercase letters, numbers and single hyphens" placeholder="e.g. fieldwork-studio" value={newOrgSlug} onChange={e => setNewOrgSlug(e.target.value)} /><p className="mt-2 text-xs text-muted">Use a unique handle if the studio name is taken.</p></div>
              </fieldset>
              {createOrgError && <p role="alert" className="mt-3 text-sm text-red-700">{createOrgError}</p>}
              <div className="mt-4 flex gap-3"><button className="studio-button" disabled={creatingOrg}>{creatingOrg ? "Creating…" : "Create organization"}</button><button type="button" disabled={creatingOrg} className="studio-button-secondary" onClick={() => setShowOrgForm(false)}>Cancel</button></div>
            </form> : <button className="text-sm font-medium text-accent underline underline-offset-4" onClick={() => setShowOrgForm(true)}>Create an organization</button>}
          </div>}
        </section>

        {selectedOrganization && <div id="team-section" className="scroll-mt-24"><OrganizationTeam key={selectedOrganization.id} orgId={selectedOrganization.id} name={selectedOrganization.name} /></div>}
        {selectedOrganization && <StudioDefaults key={`defaults:${selectedOrganization.id}`} orgId={selectedOrganization.id} orgName={selectedOrganization.name} canManage={selectedOrganization.can_manage !== false} />}

        <section aria-labelledby="provider-keys-title" className="mt-10 space-y-4">
          <h2 id="provider-keys-title" className="text-xl font-medium">Provider keys</h2>
          <p className="text-sm leading-6 text-muted">Add API keys for the AI providers you use. BrandStack encrypts each key before saving it.</p>
          {keysLoading && <p role="status" className="text-sm text-muted">Loading provider keys…</p>}
          {keysError && <p role="alert" className="text-sm text-red-700">{keysError} <button disabled={!!keyAction || !!brandingSaving} className="underline" onClick={retryLoad}>Retry loading provider keys</button></p>}
          {modelsError && <p role="alert" className="text-sm text-red-700">Could not load model choices. {modelsError} <button disabled={!!keyAction || !!brandingSaving} className="underline" onClick={retryLoad}>Retry loading models</button></p>}
          {keyError && <p role="alert" className="text-sm text-red-700">{keyError}</p>}
          {keyNotice && <p role="status" className="text-sm text-emerald-700">{keyNotice}</p>}
          {!keysLoading && !keysError && keys.length === 0 && <div className="studio-card p-4 text-sm text-muted">No personal provider keys saved. Add a key to use your preferred AI provider.</div>}
          {keys.map(key => (
            <article aria-label={key.label || key.provider} key={key.id} className="studio-card flex items-center justify-between gap-3 p-4">
              <div className="flex min-w-0 items-center gap-3">
                <span className={`rounded-full px-2 py-0.5 text-xs ${key.is_default ? "bg-ink text-paper" : "bg-stonepanel text-muted"}`}>{key.is_default ? "Default" : "Saved"}</span>
                <div className="min-w-0">
                  <div className="break-words font-medium">{key.label || key.provider}</div>
                  <div className="break-words text-xs text-muted">{key.provider} · {key.default_model}</div>
                </div>
              </div>
              <button disabled={keysLoading || !!keyAction} aria-label={`Remove ${key.label || key.provider}`} className="studio-button-secondary shrink-0 text-xs" onClick={() => void remove(key.id)}>{keyAction === `remove:${key.id}` ? "Removing…" : "Remove"}</button>
            </article>
          ))}
          {showKeyForm ? (
            <form onSubmit={save} className="studio-card mt-4 p-5" aria-busy={keyAction === "save"}>
              <h3 className="label">Add provider key</h3>
              <fieldset disabled={!!keyAction} className="mt-4 space-y-3">
                <div><label htmlFor="key-provider" className="label">Provider</label><select id="key-provider" className="input mt-1" value={provider} onChange={e => { setProvider(e.target.value); setApiKey(""); setIsDefaultKey(keys.length === 0 || !!keys.find(key => key.provider === e.target.value)?.is_default); }}><option value="openrouter">OpenRouter</option><option value="nvidia">NVIDIA</option><option value="openai">OpenAI / GPT</option><option value="anthropic">Anthropic / Claude</option><option value="deepseek">DeepSeek</option><option value="qwen">Qwen</option></select></div>
                <div><label htmlFor="key-label" className="label">Label</label><input id="key-label" className="input mt-1" value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. My OpenAI key" /></div>
                <div><label htmlFor="key-model" className="label">Default model</label><select id="key-model" required disabled={modelsLoading || !!modelsError} className="input mt-1" value={defaultModel} onChange={e => setDefaultModel(e.target.value)}>{!providerModels.length && <option value="">{modelsLoading ? "Loading models…" : "No model choices available"}</option>}{providerModels.map(m => <option key={m.model} value={m.model}>{m.label}</option>)}</select></div>
                <div><label htmlFor="key-secret" className="label">API key</label><input id="key-secret" required autoComplete="off" className="input mt-1" type="password" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder="sk-..." /></div>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={isDefaultKey} onChange={e => setIsDefaultKey(e.target.checked)} />Use as default provider</label>
                <div className="flex gap-2">
                  <button disabled={keysLoading || modelsLoading || !!modelsError || !defaultModel || !!keyAction} className="studio-button text-sm" type="submit">{keyAction === "save" ? "Saving key…" : "Save key"}</button>
                  <button className="studio-button-secondary text-sm" type="button" onClick={() => { setApiKey(""); setShowKeyForm(false); setKeyError(""); }}>Cancel</button>
                </div>
              </fieldset>
            </form>
          ) : <button disabled={keysLoading || !!keysError} className="studio-button-secondary mt-4 text-sm" onClick={openKeyForm}>+ Add provider key</button>}
        </section>

        <AISettings />

      </div>
    </main>
  );
}
