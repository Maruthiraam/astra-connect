import { Fleet, WIDTH, HEIGHT, WALLS, BASES, ZONES, makePlan, parseCommand } from './simulation.mjs';

const $ = id => document.getElementById(id);
const fleet = new Fleet();
const SVG = 'http://www.w3.org/2000/svg';
const colors = ['#57e4d2', '#b49aff'];
const examples = [
  'Send both robots to their assigned destinations and return.',
  'Send the closest robot to the center.',
  'North zone ku poi thirumbi va.',
  'उत्तर और दक्षिण क्षेत्रों का निरीक्षण करो।',
];
let live = false;
let liveAvailable = false;
let epoch = 0;
let controller = null;
let recording = null;
let audio = null;
let audioURL = null;
let lastEvents = '';
let detectedLanguage = 'en-IN';
const voiceLanguages = new Set(['en-IN', 'hi-IN', 'bn-IN', 'ta-IN', 'te-IN', 'kn-IN', 'ml-IN', 'mr-IN', 'gu-IN', 'pa-IN', 'od-IN']);
const same = (a, b) => a && b && a[0] === b[0] && a[1] === b[1];
const position = p => p ? `(${p[0]}, ${p[1]})` : '—';

function message(text, error = false) {
  $('feedback').textContent = text;
  $('feedback').classList.toggle('error', error);
}
function stopAudio() {
  const previous = audio; const previousURL = audioURL;
  audio = null; audioURL = null;
  if (previous) {
    for (const cleanup of [() => previous.pause(), () => previous.removeAttribute('src'), () => previous.load()]) {
      try { cleanup(); } catch { /* Media cleanup must never block a safety control. */ }
    }
  }
  if (previousURL) { try { URL.revokeObjectURL(previousURL); } catch { /* Already released. */ } }
}
function cancelWork() {
  epoch += 1;
  controller?.abort(); controller = null;
  if (recording) {
    clearTimeout(recording.timer);
    recording.cancelled = true;
    try { if (recording.recorder.state !== 'inactive') recording.recorder.stop(); } catch { /* Safety takes priority. */ }
    recording.stream.getTracks().forEach(track => { try { track.stop(); } catch { /* Stop other tracks too. */ } });
    recording = null;
    $('record').textContent = 'Record voice (max 15s)';
  }
  stopAudio();
}
function action(fn, notice) {
  cancelWork();
  try { fn(); if (notice) message(notice); }
  catch (error) { message(error.message, true); }
  render();
}
function svg(tag, attrs = {}, parent) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  parent?.append(node);
  return node;
}
function text(parent, value, attrs) {
  const node = svg('text', attrs, parent); node.textContent = value; return node;
}
function drawMap(state) {
  const focusedCell = document.activeElement?.dataset?.cell;
  const map = svg('svg', { viewBox: `0 0 ${WIDTH * 50} ${HEIGHT * 50}`, 'aria-label': 'Robot arena. Labeled zones select destinations; enable Edit obstacles to toggle free cells.' });
  const blocks = state.blocks || state.obstacles || WALLS;
  const blocked = p => Array.from(blocks).some(b => Array.isArray(b) ? same(b, p) : b === p.join(','));
  for (let y = 0; y < HEIGHT; y += 1) {
    for (let x = 0; x < WIDTH; x += 1) {
      const zone = Object.keys(ZONES).find(key => same(ZONES[key], [x, y]));
      const base = BASES.some(p => same(p, [x, y]));
      const cell = svg('rect', { x: x * 50 + 1, y: y * 50 + 1, width: 48, height: 48, rx: 4,
        fill: blocked([x, y]) ? '#32485d' : zone ? '#153c3e' : base ? '#172e3c' : '#0e1a27', stroke: '#1c2d3e', 'stroke-width': .5 }, map);
      if ($('edit-obstacles').checked || zone) {
        cell.setAttribute('role', 'button'); cell.setAttribute('tabindex', '0');
        cell.setAttribute('aria-label', $('edit-obstacles').checked ? `Toggle obstacle at ${x}, ${y}` : `Select ${zone} zone`);
        cell.dataset.cell = `${x},${y}`;
        if (zone) cell.dataset.zone = zone;
      }
      if (blocked([x, y])) {
        svg('path', { d: `M${x * 50 + 16} ${y * 50 + 16}l18 18m0-18l-18 18`, stroke: '#587087', 'stroke-width': 1.2, 'pointer-events': 'none' }, map);
      } else if (zone) {
        text(map, zone.toUpperCase(), { x: x * 50 + 25, y: y * 50 + 28, fill: '#87beb7', 'font-size': 7, 'text-anchor': 'middle', 'pointer-events': 'none' });
      } else if (base) {
        text(map, 'BASE', { x: x * 50 + 25, y: y * 50 + 44, fill: '#5e8b9c', 'font-size': 6, 'text-anchor': 'middle', 'pointer-events': 'none' });
      }
    }
  }
  const routes = state.pending?.assignments || state.robots;
  routes.forEach(route => {
    if (!route.path?.length) return;
    const idx = route.id === 'R2' ? 1 : 0;
    svg('polyline', { points: route.path.map(p => `${p[0] * 50 + 25},${p[1] * 50 + 25}`).join(' '), fill: 'none', stroke: colors[idx], 'stroke-width': 2.5, 'stroke-dasharray': state.pending ? '4 5' : '6 3', opacity: .65, 'pointer-events': 'none' }, map);
  });
  state.robots.forEach((robot, idx) => {
    const x = robot.pos[0] * 50 + 25; const y = robot.pos[1] * 50 + 25;
    const group = svg('g', { 'data-robot': robot.id, 'data-position': robot.pos.join(','), 'aria-label': `${robot.id} ${robot.status} at ${position(robot.pos)}`, 'pointer-events': 'none' }, map);
    svg('circle', { cx: x, cy: y, r: 19, fill: colors[idx], opacity: .08 }, group);
    svg('rect', { x: x - 12, y: y - 12, width: 24, height: 24, rx: 7, fill: '#112b35', stroke: colors[idx], 'stroke-width': 1.7 }, group);
    text(group, robot.id, { x, y: y + 3, fill: colors[idx], 'font-size': 9, 'font-weight': '700', 'text-anchor': 'middle' });
    svg('circle', { cx: x + 10, cy: y - 10, r: 2.4, fill: colors[idx] }, group);
  });
  $('arena').replaceChildren(map);
  if (focusedCell) $('arena').querySelector(`[data-cell="${focusedCell}"]`)?.focus({ preventScroll: true });
}
function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}
function render() {
  const state = fleet.snapshot();
  drawMap(state);
  $('mission-status').textContent = state.estopped ? 'Emergency stopped' : state.status;
  $('mission-status').classList.toggle('stopped', state.estopped || state.status === 'Blocked');
  const progress = Math.max(0, Math.min(100, Math.round(state.progress || 0)));
  $('progress').value = progress; $('progress-label').textContent = `${progress}%`;
  $('replans').textContent = String(state.replans).padStart(2, '0');
  $('robot-cards').replaceChildren(...state.robots.map((robot, idx) => {
    const card = element('div', undefined, 'robot-card'); card.dataset.robotCard = robot.id;
    const heading = element('div', undefined, 'robot-heading');
    heading.append(element('span', '▣', `robot-icon ${idx ? 'violet' : 'cyan'}`));
    const name = element('strong', robot.id); name.append(element('small', robot.role.toUpperCase())); heading.append(name);
    heading.append(element('span', robot.status, 'robot-state')); card.append(heading);
    const data = element('div', undefined, 'robot-data');
    for (const [label, value] of [['POSITION', position(robot.pos)], ['TARGET', position(robot.goal)], ['PHASE', robot.phase], ['GRID STEPS', robot.steps]]) {
      const field = element('div'); field.append(element('span', label), element('strong', String(value))); data.append(field);
    }
    card.append(data); return card;
  }));
  const eventsKey = JSON.stringify(state.events);
  if (eventsKey !== lastEvents) {
    lastEvents = eventsKey;
    $('events').replaceChildren(...state.events.slice(-20).reverse().map(event => {
      const entry = element('li'); entry.append(element('span', `EVENT ${String(event.id).padStart(3, '0')}`), document.createTextNode(event.message)); return entry;
    }));
  }
  $('preview-card').hidden = !state.pending;
  if (state.pending) {
    $('preview-summary').textContent = state.pending.summary || state.pending.plan.summary;
    $('assignments').replaceChildren(...state.pending.assignments.map(assignment => element('li', `${assignment.id} → ${position(assignment.goal)} · ${Math.max(0, assignment.path.length - 1)} planned steps`)));
  }
  $('approve').disabled = !state.pending || state.estopped;
  $('pause').disabled = state.status !== 'Running';
  $('resume').disabled = state.estopped || !['Paused', 'Blocked'].includes(state.status);
  $('hold').disabled = !['Running', 'Paused', 'Blocked'].includes(state.status);
  $('replan').disabled = state.estopped || !['Running', 'Paused', 'Blocked'].includes(state.status);
  $('obstacle').disabled = state.estopped || !['Running', 'Paused', 'Blocked'].includes(state.status);
}

function preview(plan) {
  fleet.preview(plan);
  detectedLanguage = plan.detected_language || 'en-IN';
  message('Mission preview ready. Check the robot assignments, then approve to move.');
}
$('preview').onclick = () => action(() => preview(makePlan($('round-trip').checked ? 'round_trip' : 'survey', $('zone-select').value, $('robot-select').value)));
$('approve').onclick = () => action(() => fleet.approve(), 'Approved. Watch the robots follow their planned routes.');
$('reject').onclick = () => action(() => fleet.reject(), 'Proposal discarded. Nothing was executed.');
for (const [id, method, notice] of [
  ['pause', 'pause', 'Motion paused. Goals and origins are preserved.'],
  ['resume', 'resume', 'Mission resumed from the current positions.'],
  ['hold', 'hold', 'Assignments cancelled. Robots hold their current positions.'],
  ['estop', 'estop', 'EMERGENCY STOP. Motion is latched off. Reset is required.'],
  ['reset', 'reset', 'Simulation reset. Preview a new mission to begin.'],
  ['obstacle', 'blockAhead', 'Obstacle injected. Routes will recompute before movement. Paused robots stay paused.'],
  ['replan', 'replan', 'Routes recalculated. A paused mission stays paused.'],
]) $(id).onclick = () => action(() => fleet[method](), notice);
$('return').onclick = () => action(() => preview(makePlan('return_origin', 'all', 'active')));
$('robot-select').onchange = () => {
  if ($('robot-select').value === 'both') $('zone-select').value = 'all';
  else if ($('zone-select').value === 'all') $('zone-select').value = 'north';
  action(() => fleet.reject(), 'Assignment changed. Preview the new mission.');
};
$('zone-select').onchange = () => {
  if ($('zone-select').value === 'all') $('robot-select').value = 'both';
  else if ($('robot-select').value === 'both') $('robot-select').value = 'nearest';
  action(() => fleet.reject(), 'Destination selected. Preview the new mission.');
};
$('round-trip').onchange = () => action(() => fleet.reject(), 'Mission type changed. Preview again before approval.');
$('command').oninput = () => action(() => fleet.reject());
$('edit-obstacles').onchange = () => {
  $('map-help').textContent = $('edit-obstacles').checked ? 'Select a free grid cell to add or remove an obstacle. Occupied cells and fixed walls are protected.' : 'Select a labeled zone on the map to choose a destination.';
  render();
};
function mapAction(event) {
  const cell = event.target.closest('[data-cell]'); if (!cell) return;
  if ($('edit-obstacles').checked) {
    const [x, y] = cell.dataset.cell.split(',').map(Number);
    action(() => fleet.toggleObstacle(x, y), 'Arena updated. Any pending proposal was invalidated.');
  } else if (cell.dataset.zone) {
    $('zone-select').value = cell.dataset.zone; $('zone-select').onchange();
    message(`${cell.dataset.zone} destination selected. Click Preview mission.`);
  }
}
$('arena').onclick = mapAction;
$('arena').onkeydown = event => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); mapAction(event); } };
document.querySelectorAll('[data-example]').forEach(button => {
  button.onclick = () => {
    setMode(false);
    $('command').value = examples[Number(button.dataset.example)];
    action(() => { fleet.reject(); preview(parseCommand($('command').value)); });
  };
});

function setMode(enabled) {
  cancelWork(); fleet.reject();
  live = enabled && liveAvailable;
  $('offline-mode').classList.toggle('active', !live);
  $('offline-mode').setAttribute('aria-pressed', String(!live));
  $('live-mode').classList.toggle('active', live);
  $('live-mode').setAttribute('aria-pressed', String(live));
  $('live-panel').hidden = !enabled;
  $('operator-fields').hidden = !live;
  $('mode-help').textContent = live ? 'Private live mode: paid API requests require the owner’s access token. Review every mission before approval.' : 'Choose a preset or configure a mission. Offline mode is deterministic, not AI.';
  $('source-label').textContent = live ? 'PRIVATE LIVE MODE · SERVER-GATED' : 'OFFLINE PRESETS · ZERO API CALLS';
  if (!live) $('operator-token').value = '';
  message(live ? 'Private live mode selected. Enter your operator token locally, not in chat.' : enabled ? 'Live Sarvam AI is not enabled. The free offline demo remains fully functional.' : 'Offline mode selected. No paid APIs are used.');
  render();
}
$('offline-mode').onclick = () => setMode(false);
$('live-mode').onclick = async () => {
  cancelWork(); const requestEpoch = epoch;
  try {
    const response = await fetch('/api/sarvam', { cache: 'no-store' });
    if (!response.ok) throw Error('Live mode is unavailable. Use the free offline demo.');
    const status = await response.json();
    if (requestEpoch !== epoch) return;
    liveAvailable = status.enabled === true;
    $('live-label').textContent = liveAvailable ? 'PRIVATE' : 'LOCKED';
    $('live-state').textContent = liveAvailable ? 'Live Sarvam AI is configured for authorized operators only.' : 'Live Sarvam AI is disabled on this public demo.';
    setMode(true);
  } catch (error) {
    if (requestEpoch !== epoch) return;
    liveAvailable = false; setMode(true); message(error.message, true);
  }
};
async function paidRequest(payload) {
  if (!live || !liveAvailable) throw Error('Live mode is disabled. Use an offline preset.');
  const token = $('operator-token').value.trim();
  if (!token) throw Error('This private mode requires the owner’s operator access token. The offline demo is free.');
  controller = new AbortController();
  const response = await fetch('/api/sarvam', { method: 'POST', signal: controller.signal,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify(payload) });
  const body = await response.json();
  if (!response.ok) throw Error(typeof body.error === 'string' ? body.error : 'Live request failed safely. No mission was executed.');
  return body;
}
$('compile').onclick = async () => {
  cancelWork(); fleet.reject(); const requestEpoch = epoch;
  try {
    if (!live) preview(parseCommand($('command').value));
    else {
      message('Interpreting the request securely. No robot can move before approval.');
      const result = await paidRequest({ action: 'plan', text: $('command').value });
      if (requestEpoch !== epoch) return;
      preview(result.plan);
    }
  } catch (error) { if (requestEpoch === epoch) message(error.message, true); }
  if (requestEpoch === epoch) render();
};
$('record').onclick = async () => {
  if (recording) { recording.recorder.stop(); return; }
  cancelWork(); fleet.reject(); const requestEpoch = epoch;
  let stream;
  try {
    if (!live || !$('operator-token').value.trim()) throw Error('Authorized live mode is required for microphone transcription.');
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') throw Error('Microphone recording is unavailable in this browser. Type a command instead.');
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (requestEpoch !== epoch) { stream.getTracks().forEach(track => track.stop()); return; }
    const recorder = new MediaRecorder(stream);
    const session = { recorder, stream, chunks: [], bytes: 0, cancelled: false, timer: null };
    recording = session;
    recorder.ondataavailable = event => {
      session.bytes += event.data.size;
      if (session.bytes > 2 * 1024 * 1024) { cancelWork(); message('Recording too large. Please use a shorter command.', true); }
      else session.chunks.push(event.data);
    };
    recorder.onstop = async () => {
      clearTimeout(session.timer); stream.getTracks().forEach(track => track.stop());
      if (recording === session) recording = null;
      $('record').textContent = 'Record voice (max 15s)';
      if (session.cancelled || requestEpoch !== epoch) return;
      try {
        const blob = new Blob(session.chunks, { type: recorder.mimeType });
        const bytes = new Uint8Array(await blob.arrayBuffer());
        let binary = ''; for (const byte of bytes) binary += String.fromCharCode(byte);
        if (requestEpoch !== epoch) return;
        message('Transcribing with automatic language detection…');
        const result = await paidRequest({ action: 'transcribe', audio: btoa(binary), mime: recorder.mimeType.split(';')[0] });
        if (requestEpoch !== epoch) return;
        $('command').value = result.transcript;
        detectedLanguage = result.language;
        message(`Detected language: ${result.language}. Check the transcript, then Preview command.`);
      } catch (error) { if (requestEpoch === epoch) message(error.message, true); }
    };
    recorder.onerror = () => { cancelWork(); message('Recording failed. Type a command instead.', true); };
    recorder.start(250); session.timer = setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 15000);
    $('record').textContent = 'Stop recording'; message('Recording up to 15 seconds. Click Stop recording when finished.');
  } catch (error) {
    stream?.getTracks().forEach(track => track.stop());
    if (requestEpoch === epoch) message(error.message || 'Microphone access failed. Type a command instead.', true);
  }
};
$('speak').onclick = async () => {
  cancelWork(); const requestEpoch = epoch;
  const state = fleet.snapshot();
  const language = voiceLanguages.has(detectedLanguage) ? detectedLanguage : 'en-IN';
  try {
    const result = await paidRequest({ action: 'speak', text: `Snapshot when requested, not a live update. Simulation status: ${state.status}. ${state.robots.map(robot => `${robot.id}: ${robot.status}, position ${position(robot.pos)}.`).join(' ')}`, language });
    if (requestEpoch !== epoch) return;
    const bytes = Uint8Array.from(atob(result.audio), char => char.charCodeAt(0));
    audioURL = URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' }));
    audio = new Audio(audioURL); audio.onended = stopAudio;
    await audio.play();
    if (requestEpoch === epoch) message(`Speaking the snapshot captured when requested, not live telemetry. Voice feedback language: ${result.language}.${language !== detectedLanguage ? ' Unsupported detected language; using English fallback.' : ''}`);
  } catch (error) { if (requestEpoch === epoch) { stopAudio(); message(error.message, true); } }
};
document.addEventListener('visibilitychange', () => {
  if (document.hidden && fleet.snapshot().status === 'Running') action(() => fleet.pause(), 'Paused because this tab is hidden. Resume when ready.');
});
window.addEventListener('pagehide', cancelWork);
setInterval(() => {
  if (fleet.snapshot().status !== 'Running') return;
  try { fleet.tick(); render(); }
  catch (error) { fleet.estop(); render(); message(`Simulation stopped safely: ${error.message}`, true); }
}, 380);
render();
