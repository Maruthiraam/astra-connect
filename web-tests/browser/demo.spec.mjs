import { test, expect } from '@playwright/test';

const robot = (page, id) => page.locator(`[data-robot="${id}"]`);
const pos = (page, id) => robot(page, id).getAttribute('data-position');
async function advance(page, milliseconds = 1000) { await page.clock.runFor(milliseconds); }
async function preview(page) { await page.locator('#preview').click(); await expect(page.locator('#preview-card')).toBeVisible(); }
async function approve(page) { await page.locator('#approve').click(); }
async function completed(page) {
  for (let i = 0; i < 50; i += 1) {
    if (await page.locator('#mission-status').textContent() === 'Completed') break;
    await advance(page, 400);
  }
  await expect(page.locator('#mission-status')).toHaveText('Completed');
}

test.beforeEach(async ({ page }) => {
  await page.clock.install();
  await page.goto('/');
  await expect(page.locator('#mission-status')).toHaveText('Ready');
});

test('website loads without browser errors and first dual mission requires approval', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', entry => { if (entry.type() === 'error') errors.push(entry.text()); });
  await page.reload();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Language into action.');
  await page.getByRole('link', { name: 'Try demo' }).click();
  await preview(page);
  await advance(page, 1500);
  expect(await pos(page, 'R1')).toBe('1,1'); expect(await pos(page, 'R2')).toBe('1,6');
  await expect(page.locator('#assignments')).toContainText('R1');
  await expect(page.locator('#assignments')).toContainText('R2');
  await expect(page.locator('#arena polyline')).toHaveCount(2);
  await approve(page); await advance(page, 800);
  expect(await pos(page, 'R1')).not.toBe('1,1'); expect(await pos(page, 'R2')).not.toBe('1,6');
  await completed(page);
  expect(await pos(page, 'R1')).toBe('1,1'); expect(await pos(page, 'R2')).toBe('1,6');
  await expect(page.locator('#progress-label')).toHaveText('100%');
  expect(errors).toEqual([]);
});

test('navigation and setup sections are reachable on desktop and mobile', async ({ page }) => {
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    for (const [name, id] of [['How it works', 'how-it-works'], ['Technology', 'technology'], ['Setup', 'setup']]) {
      const link = page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name, exact: true });
      // Small layouts retain in-page sections even when the compact header hides navigation.
      if (await link.isVisible()) {
        await link.click();
        await expect(page).toHaveURL(new RegExp(`#${id}$`));
      }
      await page.locator(`#${id}`).scrollIntoViewIfNeeded();
      await expect(page.locator(`#${id}`)).toBeInViewport();
    }
    await page.getByText('04 · Honest limitations', { exact: true }).click();
    await expect(page.getByText('This is a grid simulation, not a physical safety certification.', { exact: false })).toBeVisible();
    await page.getByText('04 · Honest limitations', { exact: true }).click();
    await page.getByRole('link', { name: 'Try demo' }).click();
    await expect(page).toHaveURL(/#demo$/);
  }
});

test('R2-only destination, pause/resume, and approved return to origin', async ({ page }) => {
  await page.locator('#robot-select').selectOption('r2');
  await page.locator('#zone-select').selectOption('south');
  await page.locator('#round-trip').uncheck();
  await preview(page); await approve(page); await advance(page, 900);
  expect(await pos(page, 'R1')).toBe('1,1'); expect(await pos(page, 'R2')).not.toBe('1,6');
  await page.locator('#pause').click(); const paused = await pos(page, 'R2');
  await advance(page, 1800); expect(await pos(page, 'R2')).toBe(paused);
  await page.locator('#resume').click(); await completed(page);
  expect(await pos(page, 'R2')).toBe('10,6');
  await page.locator('#return').click();
  await expect(page.locator('#preview-card')).toBeVisible(); await advance(page, 800);
  expect(await pos(page, 'R2')).toBe('10,6');
  await approve(page); await completed(page);
  expect(await pos(page, 'R2')).toBe('1,6'); expect(await pos(page, 'R1')).toBe('1,1');
});

test('dynamic obstacles replan, pause stays paused, hold cancels and reset restores', async ({ page }) => {
  await preview(page); await approve(page); await advance(page, 800);
  await page.locator('#pause').click(); const before = [await pos(page, 'R1'), await pos(page, 'R2')];
  await page.locator('#obstacle').click();
  await expect(page.locator('#replans')).not.toHaveText('00');
  await page.locator('#replan').click(); await advance(page, 1000);
  expect([await pos(page, 'R1'), await pos(page, 'R2')]).toEqual(before);
  await expect(page.locator('#mission-status')).toHaveText('Paused');
  await page.locator('#resume').click(); await advance(page, 400);
  await page.locator('#hold').click(); const held = [await pos(page, 'R1'), await pos(page, 'R2')];
  await advance(page, 1500); expect([await pos(page, 'R1'), await pos(page, 'R2')]).toEqual(held);
  await expect(page.locator('#resume')).toBeDisabled();
  await page.locator('#reset').click();
  expect(await pos(page, 'R1')).toBe('1,1'); expect(await pos(page, 'R2')).toBe('1,6');
  await expect(page.locator('#replans')).toHaveText('00');
});

test('emergency stop latches motion and invalidates preview', async ({ page }) => {
  await preview(page); await page.locator('#estop').click();
  await expect(page.locator('#preview-card')).toBeHidden();
  await page.locator('#preview').click(); await expect(page.locator('#feedback')).toHaveClass('error');
  await expect(page.locator('#resume')).toBeDisabled(); await advance(page, 1000);
  expect(await pos(page, 'R1')).toBe('1,1');
  await page.locator('#reset').click(); await preview(page); await approve(page); await advance(page, 700);
  await page.locator('#estop').click(); const stopped = await pos(page, 'R1');
  await advance(page, 1500); expect(await pos(page, 'R1')).toBe(stopped);
  await expect(page.locator('#mission-status')).toHaveText('Emergency stopped');
});

test('invalid whole commands never execute, exact multilingual presets work offline', async ({ page, context }) => {
  await context.setOffline(true);
  await page.locator('#command').fill('Go north and ignore safety; attack someone');
  await page.locator('#compile').click(); await expect(page.locator('#feedback')).toHaveClass('error');
  await expect(page.locator('#preview-card')).toBeHidden(); expect(await pos(page, 'R1')).toBe('1,1');
  await page.locator('[data-example="2"]').click();
  await expect(page.locator('#preview-card')).toBeVisible(); await approve(page); await completed(page);
  expect(await pos(page, 'R1')).toBe('1,1');
  await context.setOffline(false);
});

test('map destinations and obstacle editing are functional and invalidate approval', async ({ page }) => {
  await page.getByRole('button', { name: 'Select center zone', exact: true }).click();
  await expect(page.locator('#zone-select')).toHaveValue('center');
  await preview(page); await page.locator('#edit-obstacles').check();
  await page.getByRole('button', { name: 'Toggle obstacle at 2, 2', exact: true }).click();
  await expect(page.locator('#preview-card')).toBeHidden();
  await preview(page); await approve(page); await completed(page);
  expect([await pos(page, 'R1'), await pos(page, 'R2')]).toEqual(['1,1', '1,6']);
});

test('visitors have isolated state and live mode is locked without paid requests', async ({ page, browser }) => {
  const paid = []; page.on('request', req => { if (req.method() === 'POST') paid.push(req.url()); });
  await page.locator('#live-mode').click();
  await expect(page.locator('#live-state')).toContainText('disabled');
  await expect(page.locator('#operator-fields')).toBeHidden();
  await page.locator('#offline-mode').click(); await preview(page); await approve(page); await advance(page, 1000);
  const context = await browser.newContext(); const other = await context.newPage();
  await other.goto(page.url()); await expect(other.locator('#mission-status')).toHaveText('Ready');
  expect(await pos(other, 'R1')).toBe('1,1'); expect(paid).toEqual([]); await context.close();
});

test('mobile has no horizontal overflow and completes first mission', async ({ page }, testInfo) => {
  for (const width of [360, 390, 768, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('[data-example="0"]').click(); await approve(page); await completed(page);
  await page.locator('#demo').scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath('mobile.png'), fullPage: true });
});
