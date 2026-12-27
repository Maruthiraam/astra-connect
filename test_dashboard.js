'use strict';
// Dependency-free dashboard regressions. All HTTP, microphone and audio are mocks.
// Run: node --test test_dashboard.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return {promise, resolve, reject};
}
function element() {
  const classes = new Set();
  return {
    value: '', checked: false, disabled: false, textContent: '', dataset: {},
    classList: {toggle(name, value) { if (value) classes.add(name); else classes.delete(name); },
      contains: name => classes.has(name)},
    setAttribute() {}, addEventListener() {}, append() {}, appendChild() {}, replaceChildren() {},
  };
}
function response(body) {
  return {ok: true, json: async () => structuredClone(body), blob: async () => new Blob(['wav'])};
}
async function dashboard({demo = false, status = 'Running'} = {}) {
  const elements = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], element()]));
  const presets = [...html.matchAll(/data-(kind|phrase)="([^"]+)"/g)].map(m => {
    const el = element(); el.dataset[m[1]] = m[2]; return el;
  });
  const calls = [], handlers = new Map(), recorders = [], tracks = [], audio = [], revoked = [], created = [];
  const events = new Map(), timers = new Map();
  let timerId = 0;
  const fleet = {demo, status, width: 12, height: 8, walls: [], bases: [], zones: {},
    robots: [], events: [], replans: 0, ros: {connected: false}};
  const media = {getUserMedia: async () => {
    const track = {stopped: 0, stop() { this.stopped++; }}; tracks.push(track);
    return {getTracks: () => [track]};
  }};
  const playback = {play: async () => {}};
  class Recorder {
    static isTypeSupported() { return true; }
    constructor(stream, options) {
      this.stream = stream; this.mimeType = options.mimeType || 'audio/webm';
      this.state = 'inactive'; recorders.push(this);
    }
    start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; this.onstop?.(); }
    emit(data = new Blob(['audio'])) { this.ondataavailable?.({data}); }
  }
  class Audio {
    constructor(url) { this.url = url; this.paused = false; this.unloaded = false; audio.push(this); }
    play() { return playback.play(); }
    pause() { this.paused = true; }
    removeAttribute() { this.unloaded = true; }
    load() {}
  }
  const context = vm.createContext({
    document: {getElementById: id => elements[id], createElement: element, createElementNS: element,
      querySelectorAll: selector => presets.filter(el => selector.includes('[data-kind]') && el.dataset.kind || selector.includes('[data-phrase]') && el.dataset.phrase)},
    window: {addEventListener: (name, fn) => events.set(name, fn)},
    navigator: {mediaDevices: media}, MediaRecorder: Recorder, Audio, Blob,
    URL: {createObjectURL() { const url = 'blob:mock-' + created.length; created.push(url); return url; },
      revokeObjectURL: url => revoked.push(url)},
    setTimeout: fn => { timers.set(++timerId, fn); return timerId; },
    clearTimeout: id => timers.delete(id), setInterval() {},
    fetch: async (url, options) => {
      const route = url.replace('/api/', '');
      const body = options?.body;
      const data = typeof body === 'string' ? JSON.parse(body) : body;
      calls.push({route, data, headers: options?.headers});
      if (handlers.has(route)) return handlers.get(route)(data);
      if (route === 'state') return response(fleet);
      if (route === 'examples') return response({'en-IN': {pause: 'Pause the mission.'}});
      if (route === 'plan') return response({id: 'plan-1', mission: 'round_trip', zone: 'all', summary: 'Test', source: data.source});
      if (route === 'pause') fleet.status = 'Paused';
      if (route === 'estop') fleet.status = 'Held';
      if (route === 'resume') fleet.status = 'Running';
      if (route === 'reset') fleet.status = 'Ready';
      return response(fleet);
    },
  });
  vm.runInContext(script, context, {filename: 'index.html'});
  await flush();
  assert.match(elements.status.textContent, /^(Live Sarvam mode|Offline presets mode):/);
  return {elements, calls, handlers, recorders, tracks, audio, playback, media, revoked, created,
    fleet, timers, events, read: code => vm.runInContext(code, context),
    click: id => elements[id].onclick(), routeCalls: route => calls.filter(c => c.route === route)};
}

test('delayed compile cannot restore a proposal after emergency stop', async () => {
  const ui = await dashboard(), delayed = deferred();
  ui.handlers.set('plan', () => delayed.promise);
  const compile = ui.click('plan'); await flush();
  assert.equal(ui.elements.estop.disabled, false);
  await ui.click('estop');
  assert.equal(ui.routeCalls('estop').length, 1);
  const stoppedMessage = ui.elements.status.textContent;
  delayed.resolve(response({id: 'stale', mission: 'survey'})); await compile;
  assert.equal(ui.read('pending'), null);
  assert.equal(ui.elements.review.classList.contains('hidden'), true);
  assert.equal(ui.elements.status.textContent, stoppedMessage);
  assert.equal(ui.elements.missionStatus.textContent, 'Held');
});

test('pause bypasses busy compilation and resume remains usable', async () => {
  const ui = await dashboard(), delayed = deferred();
  ui.handlers.set('plan', () => delayed.promise);
  const compile = ui.click('plan'); await flush();
  assert.equal(ui.elements.pause.disabled, false);
  await ui.click('pause');
  assert.equal(ui.elements.missionStatus.textContent, 'Paused');
  assert.equal(ui.elements.resume.disabled, false);
  await ui.click('resume');
  assert.equal(ui.elements.missionStatus.textContent, 'Running');
  delayed.resolve(response({id: 'stale', mission: 'survey'})); await compile;
  assert.equal(ui.read('pending'), null);
});

test('delayed approval and stale refresh cannot overwrite safety state', async () => {
  const ui = await dashboard(), approval = deferred(), oldState = deferred();
  await ui.click('plan');
  ui.handlers.set('approve', () => approval.promise);
  const approving = ui.click('approve');
  ui.handlers.set('state', () => oldState.promise);
  const refreshing = ui.read('refresh()'); await flush();
  ui.handlers.delete('state');
  await ui.click('estop');
  const stoppedMessage = ui.elements.status.textContent;
  approval.resolve(response({}));
  oldState.resolve(response({...ui.fleet, status: 'Running'}));
  await approving; await refreshing;
  assert.equal(ui.elements.missionStatus.textContent, 'Held');
  assert.equal(ui.elements.status.textContent, stoppedMessage);
  assert.equal(ui.read('pending'), null);
});

test('offline selection reaches backend and blocks both speech services', async () => {
  const ui = await dashboard();
  ui.elements.offline.checked = true; ui.elements.offline.onchange();
  await ui.click('plan');
  assert.equal(ui.routeCalls('plan')[0].data.source, 'offline_presets');
  assert.equal(ui.elements.planSource.textContent, 'Source: offline presets (not AI)');
  await ui.click('mic'); await ui.click('speak');
  assert.equal(ui.tracks.length, 0);
  assert.equal(ui.routeCalls('transcribe').length, 0);
  assert.equal(ui.routeCalls('speak').length, 0);
  ui.elements.offline.checked = false; ui.elements.offline.onchange();
  await ui.click('plan');
  assert.equal(ui.routeCalls('plan')[1].data.source, 'sarvam');
});

test('server demo cannot be toggled into paid mode', async () => {
  const ui = await dashboard({demo: true});
  assert.equal(ui.elements.offline.disabled, true);
  ui.elements.offline.checked = false; ui.elements.offline.onchange();
  await ui.click('plan'); await ui.click('mic'); await ui.click('speak');
  assert.equal(ui.routeCalls('plan')[0].data.source, 'offline_presets');
  assert.equal(ui.tracks.length, 0);
  assert.equal(ui.routeCalls('speak').length, 0);
});

test('late microphone permission is cleaned up after emergency stop', async () => {
  const ui = await dashboard(), permission = deferred();
  const track = {stopped: false, stop() { this.stopped = true; }};
  ui.media.getUserMedia = () => permission.promise;
  const recording = ui.click('mic'); await flush();
  await ui.click('estop');
  permission.resolve({getTracks: () => [track]}); await recording;
  assert.equal(track.stopped, true);
  assert.equal(ui.recorders.length, 0);
  assert.equal(ui.routeCalls('transcribe').length, 0);
  assert.equal(ui.read('recording'), null);
});

test('pause stops active recording and releases its timer and stream', async () => {
  const ui = await dashboard();
  const recording = ui.click('mic'); await flush();
  assert.equal(ui.elements.mic.disabled, false);
  assert.equal(ui.elements.pause.disabled, false);
  ui.recorders[0].emit();
  await ui.click('pause'); await recording;
  assert.equal(ui.recorders[0].state, 'inactive');
  assert.equal(ui.tracks[0].stopped, 1);
  assert.equal(ui.timers.size, 0);
  assert.equal(ui.elements.mic.textContent, 'Record voice');
  assert.equal(ui.routeCalls('transcribe').length, 0);
});

test('transcription completion cannot overwrite text after switching offline', async () => {
  const ui = await dashboard(), transcript = deferred();
  ui.handlers.set('transcribe', () => transcript.promise);
  const recording = ui.click('mic'); await flush();
  ui.recorders[0].emit(); ui.click('mic'); await flush();
  assert.equal(ui.tracks[0].stopped, 1);
  assert.equal(ui.routeCalls('transcribe').length, 1);
  ui.elements.offline.checked = true; ui.elements.offline.onchange();
  ui.elements.request.value = 'New offline request';
  transcript.resolve(response({text: 'Stale paid transcript'})); await recording;
  assert.equal(ui.elements.request.value, 'New offline request');
  assert.equal(ui.read('busy'), false);
});

test('microphone errors and oversized recordings clean up without transcription', async () => {
  for (const failure of ['error', 'oversize', 'empty']) {
    const ui = await dashboard();
    const recording = ui.click('mic'); await flush();
    if (failure === 'error') ui.recorders[0].onerror();
    else if (failure === 'oversize') ui.recorders[0].emit({size: 8 * 1024 * 1024 + 1});
    else ui.click('mic');
    await recording;
    assert.equal(ui.tracks[0].stopped, 1, failure);
    assert.equal(ui.timers.size, 0, failure);
    assert.equal(ui.routeCalls('transcribe').length, 0, failure);
    assert.equal(ui.read('busy'), false, failure);
  }
});

test('failed playback releases the audio element and object URL', async () => {
  const ui = await dashboard();
  ui.playback.play = async () => { throw Error('Autoplay blocked'); };
  await ui.click('speak');
  assert.equal(ui.audio[0].paused, true);
  assert.equal(ui.audio[0].unloaded, true);
  assert.deepEqual(ui.revoked, ui.created);
  assert.match(ui.elements.status.textContent, /Autoplay blocked/);
  assert.equal(ui.read('speech'), null);
  assert.equal(ui.read('busy'), false);
});

test('emergency stop cancels active speech playback', async () => {
  const ui = await dashboard();
  const speaking = ui.click('speak'); await flush();
  assert.equal(ui.read('busy'), true);
  await ui.click('estop'); await speaking;
  assert.equal(ui.audio[0].paused, true);
  assert.deepEqual(ui.revoked, ui.created);
  assert.equal(ui.read('speech'), null);
  assert.equal(ui.elements.missionStatus.textContent, 'Held');
});

test('late speech response cannot play after reset', async () => {
  const ui = await dashboard(), result = deferred();
  ui.handlers.set('speak', () => result.promise);
  const speaking = ui.click('speak'); await flush();
  assert.equal(ui.elements.reset.disabled, false);
  await ui.click('reset');
  result.resolve(response({})); await speaking;
  assert.equal(ui.created.length, 0);
  assert.equal(ui.audio.length, 0);
  assert.equal(ui.elements.missionStatus.textContent, 'Ready');
});

test('old work cannot release the busy guard of a newer operation', async () => {
  const ui = await dashboard(), first = deferred(), second = deferred();
  ui.handlers.set('plan', () => first.promise);
  const oldCompile = ui.click('plan'); await flush();
  await ui.click('pause');
  ui.handlers.set('plan', () => second.promise);
  const newCompile = ui.click('plan'); await flush();
  first.resolve(response({id: 'old', mission: 'survey'})); await oldCompile;
  assert.equal(ui.read('busy'), true);
  assert.equal(ui.elements.plan.disabled, true);
  second.resolve(response({id: 'new', mission: 'survey'})); await newCompile;
  assert.equal(ui.read('pending.id'), 'new');
  assert.equal(ui.read('busy'), false);
});

test('no manual language dropdown and required placeholder is present', async () => {
  assert.doesNotMatch(html, /<select[^>]*id="lang"/);
  assert.match(html, /id="detectedLang"/);
  assert.match(html, /placeholder="Speak or type your mission in any supported language\.\.\."/);
});

test('successful microphone transcription uses auto-detect and updates indicator', async () => {
  const ui = await dashboard();
  ui.handlers.set('transcribe', () => response({text: 'பணியை இடைநிறுத்து.', detected_language: 'ta-IN', language_label: 'Tamil', language_probability: 0.97}));
  const recording = ui.click('mic'); await flush();
  ui.recorders[0].emit(); ui.click('mic'); await recording;
  assert.equal(ui.elements.request.value, 'பணியை இடைநிறுத்து.');
  assert.equal(ui.routeCalls('transcribe')[0].headers['X-Language'], 'unknown');
  assert.equal(ui.elements.detectedLang.textContent, 'Detected language: Tamil (ta-IN) · 97%');
  assert.equal(ui.tracks[0].stopped, 1);
  assert.equal(ui.read('busy'), false);
  assert.equal(ui.timers.size, 0);
});

test('plan omits manual lang and updates detected language indicator', async () => {
  const ui = await dashboard();
  ui.handlers.set('plan', () => response({id: 'plan-hi', mission: 'survey', zone: 'center', robot_count: 1, robot_selection: 'r2', selected_robots: ['R2'], return_to_origin: false, summary: 'Hindi', source: 'sarvam', detected_language: 'hi-IN', language_label: 'Hindi'}));
  await ui.click('plan');
  assert.equal('lang' in ui.routeCalls('plan')[0].data, false);
  assert.equal(ui.elements.detectedLang.textContent, 'Detected language: Hindi (hi-IN)');
  assert.equal(ui.elements.selectedRobots.textContent, 'R2 only (r2)');
  assert.equal(ui.elements.returnToOrigin.textContent, 'No');
  assert.match(ui.elements.planSource.textContent, /Detected: Hindi \(hi-IN\)/);
});

test('denied microphone permission recovers the controls', async () => {
  const ui = await dashboard();
  ui.media.getUserMedia = async () => { throw Error('Microphone permission denied'); };
  await ui.click('mic');
  assert.match(ui.elements.status.textContent, /permission denied/);
  assert.equal(ui.read('recording'), null);
  assert.equal(ui.read('busy'), false);
  assert.equal(ui.elements.plan.disabled, false);
});

test('normal audio completion cleans up and leaves truthful feedback', async () => {
  const ui = await dashboard();
  const speaking = ui.click('speak'); await flush();
  ui.audio[0].onended(); await speaking;
  assert.equal(ui.elements.status.textContent, 'Fleet status playback completed.');
  assert.equal(ui.read('busy'), false);
  assert.deepEqual(ui.revoked, ui.created);
});

test('audio cleanup failure cannot prevent emergency-stop dispatch', async () => {
  const ui = await dashboard();
  const speaking = ui.click('speak'); await flush();
  ui.audio[0].pause = () => { throw Error('Media device disappeared'); };
  await ui.click('estop'); await speaking;
  assert.equal(ui.routeCalls('estop').length, 1);
  assert.deepEqual(ui.revoked, ui.created);
  assert.equal(ui.audio[0].unloaded, true);
  assert.equal(ui.elements.missionStatus.textContent, 'Held');
});

test('failed safety request reports failure rather than claiming robots stopped', async () => {
  const ui = await dashboard();
  ui.handlers.set('estop', async () => { throw Error('Server disconnected'); });
  await ui.click('estop');
  assert.match(ui.elements.status.textContent, /^Safety request failed:/);
  assert.equal(ui.elements.estop.disabled, false);
  assert.equal(ui.read('safetyCount'), 0);
});

test('leaving the page cleans up active microphone recording', async () => {
  const ui = await dashboard();
  const recording = ui.click('mic'); await flush();
  ui.events.get('pagehide')(); await recording;
  assert.equal(ui.tracks[0].stopped, 1);
  assert.equal(ui.timers.size, 0);
});
