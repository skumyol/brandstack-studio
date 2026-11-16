import { Page } from '@playwright/test';

export const project = { id: 401, name: 'Harbour Hotel', project_type: 'hotel', market: 'Lisbon', client_name: 'QA', stage: 'strategy', status: 'active' };
export type Rec = Record<string, unknown>;
export const rec = (o: Rec): Rec => ({ source_type: 'user_message', source_ref: '{}', verified: false, supersedes_id: null, conflicts_with_id: null, reason: '', created_by: 'user', revision: 1, ...o });

export type Opts = {
  records?: Rec[]; jobs?: Rec[]; artifacts?: Rec[]; research?: Rec[]; revision?: number;
  eventsAfterFirstPoll?: Rec[]; flags?: Record<string, boolean>;
};

export async function mock(page: Page, o: Opts = {}) {
  const calls: { path: string; method: string; body?: any }[] = [];
  let polls = 0;
  let sourceChecks = 0;
  const artifact = (id: number) => (o.artifacts || []).find(a => a.id === id);
  await page.route('**/api/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname.replace(/^\/api/, '');
    const method = req.method();
    const body = ['POST', 'PUT', 'PATCH'].includes(method) && !path.includes('/upload') ? (() => { try { return req.postDataJSON(); } catch { return undefined; } })() : undefined;
    calls.push({ path, method, body });
    let out: unknown = [];
    if (path === '/auth/me') out = { id: 1, email: 'qa@x.dev' };
    else if (path === '/features') out = { chat_first_workspace: false, artifacts: true, research: true, ...(o.flags || {}) };
    else if (path === '/projects/401') out = project;
    else if (path === '/projects/401/outputs') out = [];
    else if (path === '/projects/401/workflow') out = [{ id: 1, step_key: 'intake', label: 'Project Intake', status: 'active', order_index: 0 }];
    else if (path === '/projects/401/brief') out = { content_markdown: '', content_json: '{}' };
    else if (path === '/projects/401/brief-fields') out = { fields: [], project_type: 'hotel' };
    else if (path === '/projects/401/knowledge') {
      const status = new URL(req.url()).searchParams.get('status');
      out = { revision: o.revision ?? 3, records: status === 'rejected' ? [rec({ id: 90, subject: 'positioning.direction', category: 'decision', content: 'Old stuffy luxury', status: 'rejected', authority: 'user_stated', reason: 'Too stuffy' })] : (o.records || []) };
    }
    else if (path === '/projects/401/knowledge/patch') out = { revision: 4, records: [] };
    else if (path === '/projects/401/jobs') out = o.jobs || [];
    else if (/\/jobs\/\d+\/(approve|reject)$/.test(path)) out = { approved: true, rejected: true };
    else if (path === '/projects/401/research' && method === 'GET') out = o.research || [];
    else if (path === '/projects/401/research' && method === 'POST') out = { job_id: 5, status: 'queued' };
    else if (path === '/projects/401/artifacts' && method === 'GET') out = (o.artifacts || []).map(a => { const { sections, critiques, ...rest } = a as Rec; return rest; });
    else if (/^\/projects\/401\/artifacts\/\d+$/.test(path)) out = artifact(Number(path.split('/').pop()));
    else if (/\/artifacts\/\d+\/sections\/[\w-]+$/.test(path) && method === 'PATCH') { const a = artifact(Number(path.split('/')[4])) as Rec; out = { ...a, version: (a.version as number) + 1 }; }
    else if (path === '/projects/401/agent-events') { polls++; out = polls === 1 ? { events: [], last_id: 7 } : { events: o.eventsAfterFirstPoll || [], last_id: 8 }; }
    else if (path === '/projects/401/source-materials/upload') out = { id: 77, project_id: 401, title: 'brief.pdf', source_type: 'pdf', content: '', url: '', file_path: '', mime_type: 'application/pdf', file_size: 10 };
    else if (path === '/projects/401/sources/77/status') { sourceChecks++; out = sourceChecks < 2 ? { source_id: 77, state: 'processing', pages: [{ page: 1, status: 'done', method: 'native', error: '' }], failed_pages: [], pending_pages: [], pages_done: 1, pages_total: 2 } : { source_id: 77, state: 'ready', pages: [{ page: 1, status: 'done', method: 'native', error: '' }, { page: 2, status: 'done', method: 'vision', error: '' }], failed_pages: [], pending_pages: [], pages_done: 2, pages_total: 2 }; }
    else if (path === '/agent-settings' && method === 'GET') out = { roles: [
      { role: 'conversation_agent', label: 'Lead Strategist', kind: 'chat', provider: 'auto', model: 'auto', enabled: true, mode: 'apply', options: {}, default_provider: 'auto', default_model: 'auto', default_mode: 'apply', default_prompt: 'Ground recommendations in project truth.' },
      { role: 'memory_curator', label: 'Memory Curator', kind: 'chat', provider: 'openrouter', model: 'deepseek/deepseek-v4.1-flash', enabled: true, mode: 'shadow', options: {}, default_provider: 'openrouter', default_model: 'deepseek/deepseek-v4.1-flash', default_mode: 'shadow', default_prompt: 'Retain durable project knowledge and quote the user exactly.' },
      { role: 'embedding', label: 'Embeddings', kind: 'embedding', provider: 'openrouter', model: 'qwen/qwen3-embedding-8b', enabled: true, mode: 'apply', options: {}, default_provider: 'openrouter', default_model: 'qwen/qwen3-embedding-8b', default_mode: 'apply', default_prompt: '' }] };
    else if (/^\/agent-settings\//.test(path)) out = { role: path.split('/').pop(), ...(body || {}) };
    else if (path === '/projects/401/chat/threads') out = [{ id: 9, project_id: 401, workflow_step: 'intake', title: 'Chat', is_archived: false, message_count: 0, created_at: '', updated_at: '' }];
    else if (/^\/projects\/401\/chat\/threads/.test(path)) out = { id: 9 };
    else if (path.endsWith('/events')) return route.fulfill({ status: 200, contentType: 'text/event-stream', body: ': connected\n\n' });
    else if (path === '/projects/401/next-step') out = { step_key: 'intake', label: 'Intake', suggestion: '', suggestions: [], context: {} };
    else if (path === '/hermes/status') out = { enabled: false, mode: 'off', streaming_mode: 'off' };
    else if (path === '/models') out = [];
    else if (path === '/provider-keys') out = [];
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(out) });
  });
  return calls;
}

