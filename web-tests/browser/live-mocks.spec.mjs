import { test, expect } from '@playwright/test';

const plan = { mission: 'survey', zone: 'north', robot_count: 1, robot_selection: 'r1', return_to_origin: false,
  summary: 'Proposed R1 visit.', detected_language: 'en-IN' };
async function prepare(page, reply) {
  await page.route('**/api/sarvam', async route => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { enabled: true } });
    return reply(route);
  });
  await page.clock.install();
  await page.goto('/');
  await page.locator('#live-mode').click();
  await page.locator('#operator-token').fill('mock-operator-token-not-a-real-credential');
  await page.locator('#command').fill('Please send R1 to the north zone.');
}

test('mocked live proposal uses private auth and still requires human approval', async ({ page }) => {
  const requests = [];
  await prepare(page, async route => { requests.push(route.request()); await route.fulfill({ json: { plan } }); });
  await page.locator('#compile').click();
  await expect(page.locator('#preview-card')).toBeVisible();
  await page.clock.runFor(1000);
  await expect(page.locator('[data-robot="R1"]')).toHaveAttribute('data-position', '1,1');
  expect(requests).toHaveLength(1);
  expect(requests[0].headers().authorization).toBe('Bearer mock-operator-token-not-a-real-credential');
  expect(requests[0].postDataJSON()).toEqual({ action: 'plan', text: 'Please send R1 to the north zone.' });
  await page.locator('#approve').click(); await page.clock.runFor(800);
  await expect(page.locator('[data-robot="R1"]')).not.toHaveAttribute('data-position', '1,1');
  await expect(page.locator('[data-robot="R2"]')).toHaveAttribute('data-position', '1,6');
  await page.locator('#offline-mode').click();
  await expect(page.locator('#operator-token')).toHaveValue('');
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0]);
});

test('late mocked live planning cannot restore a preview after emergency stop', async ({ page }) => {
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  let requestSeen;
  const seen = new Promise(resolve => { requestSeen = resolve; });
  await prepare(page, async route => {
    requestSeen(); await pending;
    await route.fulfill({ json: { plan } }).catch(() => {});
  });
  await page.locator('#compile').click(); await seen;
  await page.locator('#estop').click(); release();
  await page.clock.runFor(1000);
  await expect(page.locator('#mission-status')).toHaveText('Emergency stopped');
  await expect(page.locator('#preview-card')).toBeHidden();
  await expect(page.locator('[data-robot="R1"]')).toHaveAttribute('data-position', '1,1');
});

test('delayed speech explicitly describes a request-time snapshot, not current telemetry', async ({ page }) => {
  await page.addInitScript(() => {
    window.audioPlays = 0;
    window.Audio = class {
      play() { window.audioPlays += 1; return Promise.resolve(); }
      pause() {}
      removeAttribute() {}
      load() {}
    };
  });
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  let requestSeen;
  const seen = new Promise(resolve => { requestSeen = resolve; });
  let spoken;
  await prepare(page, async route => {
    spoken = route.request().postDataJSON();
    requestSeen(); await pending;
    await route.fulfill({ json: { audio: 'AA==', language: 'en-IN' } });
  });
  await page.locator('#preview').click(); await page.locator('#approve').click();
  await page.getByRole('button', { name: 'Speak status snapshot', exact: true }).click();
  await seen;
  expect(spoken.action).toBe('speak');
  expect(spoken.text).toContain('Snapshot when requested, not a live update.');
  const captured = spoken.text.match(/R1: [^,]+, position \((\d+), (\d+)\)\./);
  expect(captured).not.toBeNull();
  await page.clock.runFor(1000);
  await expect(page.locator('[data-robot="R1"]')).not.toHaveAttribute('data-position', `${captured[1]},${captured[2]}`);
  release();
  await expect.poll(() => page.evaluate(() => window.audioPlays)).toBe(1);
  await expect(page.locator('#feedback')).toContainText('snapshot captured when requested, not live telemetry');
});

test('malformed live plans and rate limits leave robots stationary with useful errors', async ({ page }) => {
  await prepare(page, route => route.fulfill({ json: { plan: { ...plan, speed: 100 } } }));
  await page.locator('#compile').click(); await expect(page.locator('#feedback')).toHaveClass('error');
  await expect(page.locator('#preview-card')).toBeHidden();
  await page.route('**/api/sarvam', route => route.fulfill({ status: 429, json: { error: 'Live request limit reached.' } }));
  await page.locator('#compile').click();
  await expect(page.locator('#feedback')).toHaveText('Live request limit reached.');
  await expect(page.locator('[data-robot="R1"]')).toHaveAttribute('data-position', '1,1');
});
