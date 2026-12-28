import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';

const origin = process.env.ASTRA_TEST_URL;
if (!origin || new URL(origin).protocol !== 'https:') throw Error('Set ASTRA_TEST_URL to the HTTPS production origin.');
const checks = [];
async function get(path, expected = 200) {
  const response = await fetch(new URL(path, origin), { redirect: 'error', signal: AbortSignal.timeout(20000) });
  assert.equal(response.status, expected, `${path} status`);
  checks.push({ path, status: response.status });
  return response;
}
const home = await get('/');
assert.match(await home.text(), /ASTRA Connect — Language into action/);
assert.match(home.headers.get('content-security-policy') || '', /script-src 'self'/);
assert.equal(home.headers.get('x-frame-options'), 'DENY');
assert.equal(home.headers.get('x-content-type-options'), 'nosniff');
const status = await get('/api/sarvam');
assert.deepEqual(await status.json(), { enabled: false });
assert.match(status.headers.get('cache-control'), /no-store/);
// Only test a paid-action route after proving live mode is disabled, with no credential.
const denied = await fetch(new URL('/api/sarvam', origin), {
  method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin },
  body: JSON.stringify({ action: 'plan', text: 'Public verification: no execution.' }),
  signal: AbortSignal.timeout(20000), redirect: 'error',
});
assert.equal(denied.status, 503);
assert.deepEqual(await denied.json(), { error: 'Live Sarvam is disabled.' });
checks.push({ path: '/api/sarvam', method: 'POST', status: 503, paidAccess: 'disabled' });
for (const file of ['index.html', 'styles.css', 'app.mjs', 'simulation.mjs', 'icon.svg', 'presets.json', 'live-sarvam.txt', 'gazebo.png']) {
  const response = await get(`/${file}`);
  const remote = Buffer.from(await response.arrayBuffer());
  const local = await readFile(new URL(`../dist/${file}`, import.meta.url));
  const sha = bytes => createHash('sha256').update(bytes).digest('hex');
  assert.equal(sha(remote), sha(local), `${file} matches tested local build`);
  checks.at(-1).matchesLocalBuild = true;
}
for (const path of ['/mission.py', '/connect.py', '/.env', '/api/ros/commands']) await get(path, 404);
console.log(JSON.stringify({ verifiedAt: new Date().toISOString(), origin, checks, paidCalls: 0 }, null, 2));
