"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { TopNav } from "@/components/TopNav";

type Organization = { id: number; name: string; slug: string; created_at: string };
type ProviderKey = { id: number; provider: string; label: string; default_model: string; is_default: boolean };
type ModelInfo = { provider: string; model: string; label: string; good_for: string[] };

export default function SettingsPage() {
  const [keys, setKeys] = useState<ProviderKey[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [provider, setProvider] = useState("openrouter");
  const [label, setLabel] = useState("");
  const [defaultModel, setDefaultModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [showKeyForm, setShowKeyForm] = useState(false);
  const [orgs, setOrgs] = useState<(Organization & { primary_color?: string; secondary_color?: string; portal_welcome_message?: string })[]>([]);
  const [selectedOrg, setSelectedOrg] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#242321");
  const [secondaryColor, setSecondaryColor] = useState("#F6F1EA");
  const [welcomeMessage, setWelcomeMessage] = useState("Welcome to your project review.");
  async function load() { setKeys(await api<ProviderKey[]>("/provider-keys")); const loaded = await api<typeof orgs>("/organizations"); setOrgs(loaded); if (loaded[0]) { setSelectedOrg(String(loaded[0].id)); setPrimaryColor(loaded[0].primary_color || primaryColor); setSecondaryColor(loaded[0].secondary_color || secondaryColor); setWelcomeMessage(loaded[0].portal_welcome_message || welcomeMessage); } }
  useEffect(() => {
    load().catch(console.error);
    api<ModelInfo[]>("/models").then(setModels).catch(console.error);
  }, []);
  const providerModels = models.filter(m => m.provider === provider);
  useEffect(() => { if (providerModels.length > 0 && !providerModels.find(m => m.model === defaultModel)) setDefaultModel(providerModels[0].model); }, [provider, models]);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    await api("/provider-keys", { method: "POST", body: JSON.stringify({ provider, label, default_model: defaultModel, api_key: apiKey, is_default: true }) });
    setApiKey(""); setShowKeyForm(false); await load();
  }
  async function remove(id: number) { await api(`/provider-keys/${id}`, { method: "DELETE" }); await load(); }
  return (
    <main className="min-h-screen">
      <TopNav />
      <div className="mx-auto max-w-3xl p-8">
        <div className="label">Settings</div>
        <h1 className="mt-2 text-2xl font-semibold">AI Configuration</h1>
        <p className="mt-2 text-sm text-muted">Configure model providers for AI-powered features. Keys are encrypted before storage.</p>

        <section className="studio-card mt-6 p-5">
          <div className="label">Client portal branding</div>
          <p className="mt-2 text-sm text-muted">Customize the white-labeled review experience for your clients.</p>
          {orgs.length > 0 ? <div className="mt-4 space-y-3"><select className="input" value={selectedOrg} onChange={e => setSelectedOrg(e.target.value)}>{orgs.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}</select><div className="grid grid-cols-2 gap-3"><label className="text-xs">Primary color<input className="input mt-1 h-10 p-1" type="color" value={primaryColor} onChange={e => setPrimaryColor(e.target.value)} /></label><label className="text-xs">Secondary color<input className="input mt-1 h-10 p-1" type="color" value={secondaryColor} onChange={e => setSecondaryColor(e.target.value)} /></label></div><textarea className="input" rows={2} value={welcomeMessage} onChange={e => setWelcomeMessage(e.target.value)} placeholder="Welcome message" /><button className="studio-button text-sm" onClick={async () => { await api(`/organizations/${selectedOrg}/branding`, { method: "PATCH", body: JSON.stringify({ primary_color: primaryColor, secondary_color: secondaryColor, portal_welcome_message: welcomeMessage }) }); }}>Save branding</button></div> : <p className="mt-3 text-sm text-muted">Create an organization to configure portal branding.</p>}
        </section>

        <div className="mt-6 space-y-3">
          {keys.length === 0 && (
            <div className="studio-card p-4 text-sm text-muted">No provider keys configured. Using mock mode. Add a key below to enable real AI.</div>
          )}
          {keys.map(key => (
            <div key={key.id} className="studio-card flex items-center justify-between p-4">
              <div className="flex items-center gap-3">
                <span className={`rounded-full px-2 py-0.5 text-[11px] ${key.is_default ? "bg-ink text-paper" : "bg-stonepanel text-muted"}`}>{key.is_default ? "Default" : "Saved"}</span>
                <div>
                  <div className="font-medium">{key.label || key.provider}</div>
                  <div className="text-xs text-muted">{key.provider} · {key.default_model}</div>
                </div>
              </div>
              <button className="studio-button-secondary text-xs" onClick={() => remove(key.id)}>Remove</button>
            </div>
          ))}
        </div>

        {showKeyForm ? (
          <form onSubmit={save} className="studio-card mt-4 p-5">
            <div className="label">Add Provider Key</div>
            <div className="mt-4 space-y-3">
              <div><label className="label">Provider</label><select className="input mt-1" value={provider} onChange={e => setProvider(e.target.value)}><option value="openrouter">OpenRouter</option><option value="nvidia">NVIDIA</option><option value="openai">OpenAI / GPT</option><option value="anthropic">Anthropic / Claude</option><option value="deepseek">DeepSeek</option><option value="qwen">Qwen</option></select></div>
              <div><label className="label">Label</label><input className="input mt-1" value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. My OpenAI key" /></div>
              <div><label className="label">Default model</label><select className="input mt-1" value={defaultModel} onChange={e => setDefaultModel(e.target.value)}>{providerModels.map(m => <option key={m.model} value={m.model}>{m.label}</option>)}</select></div>
              <div><label className="label">API key</label><input className="input mt-1" type="password" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder="sk-..." /></div>
              <div className="flex gap-2">
                <button className="studio-button text-sm" type="submit">Save Key</button>
                <button className="studio-button-secondary text-sm" type="button" onClick={() => setShowKeyForm(false)}>Cancel</button>
              </div>
            </div>
          </form>
        ) : (
          <button className="studio-button-secondary mt-4 text-sm" onClick={() => setShowKeyForm(true)}>+ Add Provider Key</button>
        )}
      </div>
    </main>
  );
}
