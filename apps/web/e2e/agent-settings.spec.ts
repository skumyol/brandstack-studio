import { test, expect, Page } from '@playwright/test';
import { mock } from './helpers/intelligence-mock';

const definitions = [
  ['conversation_agent', 'Lead Strategist', 'chat', 'apply'],
  ['memory_curator', 'Memory Curator', 'chat', 'shadow'],
  ['source_analyst', 'Source Analyst (OCR / vision)', 'vision', 'apply'],
  ['research_analyst', 'Research Analyst', 'chat', 'apply'],
  ['strategy_critic', 'Strategy Critic', 'chat', 'apply'],
  ['embedding', 'Embeddings', 'embedding', 'apply'],
];
async function setup(page: Page) {
  await mock(page);
  const roles = definitions.map(([role, label, kind, mode]) => ({ role, label, kind, mode, enabled: true,
    provider: role === 'conversation_agent' ? 'auto' : 'openrouter', model: role === 'conversation_agent' ? 'auto' : 'deepseek/deepseek-v4.1-flash', options: { retained_option: 1 },
    default_provider: role === 'conversation_agent' ? 'auto' : 'openrouter', default_model: role === 'conversation_agent' ? 'auto' : 'deepseek/deepseek-v4.1-flash', default_mode: mode,
    default_prompt: 'Ground recommendations in project truth. Preserve uncertainty and cite the supporting evidence.' }));
  const writes: any[] = [];
  let failSave = false;
  await page.route('**/api/agent-settings**', async route => {
    const req = route.request();
    const role = roles.find(r => r.role === new URL(req.url()).pathname.split('/').pop());
    if (req.method() === 'PUT') {
      writes.push(req.postDataJSON());
      if (failSave) return route.fulfill({ status: 503, json: { detail: 'Please retry saving.' } });
      Object.assign(role!, req.postDataJSON());
      return route.fulfill({ json: role });
    }
    if (req.method() === 'DELETE') {
      if (failSave) return route.fulfill({ status: 503, json: { detail: 'Please retry restoring.' } });
      Object.assign(role!, { provider: role!.default_provider, model: role!.default_model, mode: role!.default_mode, enabled: true, options: {} });
      return route.fulfill({ json: { ok: true } });
    }
    return route.fulfill({ json: { roles } });
  });
  return { writes, setFailure: (fail: boolean) => { failSave = fail; } };
}

for (const width of [375, 768, 1440]) {
  test(`compact role editing preserves drafts and fits ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 950 });
    await setup(page);
    await page.goto('/settings#agent-settings-title');
    const team = page.getByRole('region', { name: 'AI team', exact: true });
    const lead = team.getByRole('article', { name: 'Lead Strategist', exact: true });
    const curator = team.getByRole('article', { name: 'Memory Curator', exact: true });
    await expect(team.getByRole('article')).toHaveCount(6);
    await expect(team.getByRole('textbox')).toHaveCount(0);
    const rows = await team.locator('article').first().boundingBox();
    expect(rows!.height).toBeLessThan(90);
    await lead.getByRole('button', { name: /Lead Strategist/ }).focus();
    await page.keyboard.press('Enter');
    await lead.getByLabel('Additional instructions', { exact: true }).fill('Give a recommendation and a clear trade-off.');
    await curator.getByRole('button', { name: /Memory Curator/ }).click();
    await expect(lead.getByLabel('Additional instructions', { exact: true })).toBeHidden();
    await curator.getByLabel('Additional instructions', { exact: true }).fill('Keep dates precise.');
    await lead.getByRole('button', { name: /Lead Strategist/ }).click();
    await expect(lead.getByLabel('Additional instructions', { exact: true })).toHaveValue('Give a recommendation and a clear trade-off.');
    await lead.getByText('Default role instructions', { exact: true }).click();
    await expect(lead.locator('pre')).toContainText('Ground recommendations');
    await expect(lead.getByRole('button', { name: 'Save changes' })).toBeEnabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await team.screenshot({ path: `.playwright-mcp/ai-team-${width}.png` });
    await lead.getByRole('button', { name: 'Save changes' }).click();
    await expect(lead.getByRole('status')).toContainText('Saved.');
    await expect(lead.getByRole('button', { name: 'Save changes' })).toBeDisabled();
    // Saving one role must not erase another role's unsaved instructions.
    await curator.getByRole('button', { name: /Memory Curator/ }).click();
    await expect(curator.getByLabel('Additional instructions', { exact: true })).toHaveValue('Keep dates precise.');
    await curator.getByRole('button', { name: 'Discard', exact: true }).click();
    await expect(curator.getByLabel('Additional instructions', { exact: true })).toHaveValue('');
    await page.reload();
    await lead.getByRole('button', { name: /Lead Strategist/ }).click();
    await expect(lead.getByLabel('Additional instructions', { exact: true })).toHaveValue('Give a recommendation and a clear trade-off.');
  });
}

test('failed saves and restores retain drafts; reset restores the real default mode', async ({ page }) => {
  const state = await setup(page);
  await page.goto('/settings#agent-settings-title');
  const curator = page.getByRole('article', { name: 'Memory Curator', exact: true });
  await curator.getByRole('button', { name: /Memory Curator/ }).click();
  await curator.getByLabel('Run mode', { exact: true }).selectOption('apply');
  await curator.getByLabel('Additional instructions', { exact: true }).fill('Keep exact quotes.');
  state.setFailure(true);
  await curator.getByRole('button', { name: 'Save changes' }).click();
  await expect(curator.getByRole('alert')).toContainText('Please retry saving.');
  await expect(curator.getByLabel('Additional instructions', { exact: true })).toHaveValue('Keep exact quotes.');
  await expect(curator.getByLabel('Run mode', { exact: true })).toHaveValue('apply');
  state.setFailure(false);
  await curator.getByRole('button', { name: 'Save changes' }).click();
  await expect(curator.getByRole('status')).toContainText('Saved.');
  expect(state.writes.at(-1).options).toEqual({ retained_option: 1, prompt_instructions: 'Keep exact quotes.' });
  state.setFailure(true);
  await curator.getByRole('button', { name: 'Restore defaults' }).click();
  await expect(curator.getByRole('alert')).toContainText('Please retry restoring.');
  await expect(curator.getByLabel('Additional instructions', { exact: true })).toHaveValue('Keep exact quotes.');
  state.setFailure(false);
  await curator.getByRole('button', { name: 'Restore defaults' }).click();
  await expect(curator.getByRole('status')).toContainText('Defaults restored.');
  await expect(curator.getByLabel('Run mode', { exact: true })).toHaveValue('shadow');
  await expect(curator.getByLabel('Additional instructions', { exact: true })).toHaveValue('');
  await expect(curator.getByRole('button', { name: 'Restore defaults' })).toBeDisabled();
});

test('embeddings expose model settings without a language prompt', async ({ page }) => {
  await setup(page);
  await page.goto('/settings#agent-settings-title');
  const embedding = page.getByRole('article', { name: 'Embeddings', exact: true });
  await embedding.getByRole('button', { name: /Embeddings/ }).click();
  await expect(embedding.getByLabel('Embedding model', { exact: true })).toBeVisible();
  await expect(embedding.getByLabel('Additional instructions', { exact: true })).toHaveCount(0);
});
