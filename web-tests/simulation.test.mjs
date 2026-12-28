import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { Fleet, WIDTH, HEIGHT, WALLS, BASES, ZONES, EXAMPLES, astar, makePlan, parseCommand, validatePlan } from '../web/simulation.mjs';

const positions = fleet => fleet.snapshot().robots.map(r => r.pos);
const start = (fleet, plan = makePlan()) => { const preview = fleet.preview(plan); fleet.approve(); return preview; };
const planFor = (mission, zone, selection = zone === 'all' ? 'both' : 'nearest') => makePlan(mission, zone, selection);
function safeTick(fleet) {
  const before = fleet.snapshot();
  fleet.tick();
  const state = fleet.snapshot();
  assert.notDeepEqual(state.robots[0].pos, state.robots[1].pos, 'no collision');
  assert.notDeepEqual(state.robots.map(r => r.pos), before.robots.map(r => r.pos).reverse(), 'no edge swap');
  for (let i = 0; i < 2; i++) {
    const robot = state.robots[i], old = before.robots[i];
    assert(robot.pos[0] >= 0 && robot.pos[0] < WIDTH && robot.pos[1] >= 0 && robot.pos[1] < HEIGHT);
    assert(!state.walls.some(p => p[0] === robot.pos[0] && p[1] === robot.pos[1]), 'no wall crossing');
    const distance = Math.abs(robot.pos[0]-old.pos[0])+Math.abs(robot.pos[1]-old.pos[1]);
    assert(distance <= 1, 'no teleportation');
    assert.equal(robot.steps-old.steps, distance, 'steps reflect actual motion only');
  }
  assert(state.progress >= 0 && state.progress <= 100);
  return state;
}
function finish(fleet, limit = 200) {
  let state = fleet.snapshot();
  for (let tick = 0; tick < limit && state.status === 'Running'; tick++) state = safeTick(fleet);
  assert.equal(state.status, 'Completed');
  assert.equal(state.progress, 100);
  return state;
}

test('map and deterministic A* match existing Python fixtures', () => {
  assert.equal(WIDTH, 12); assert.equal(HEIGHT, 8); assert.equal(WALLS.length, 11);
  assert.deepEqual(BASES, [[1,1],[1,6]]);
  assert.deepEqual(ZONES, {north:[10,1], south:[10,6], center:[6,4]});
  const script = `import json\nfrom mission import astar,WALLS,BASES,ZONES\nprint(json.dumps([astar(b,z,WALLS) for b in BASES for z in ZONES.values()]))`;
  const root = fileURLToPath(new URL('../', import.meta.url));
  const expected = JSON.parse(execFileSync('python3', ['-B', '-c', script], {cwd:root, encoding:'utf8'}));
  assert.deepEqual(BASES.flatMap(b => Object.values(ZONES).map(z => astar(b,z))), expected);
  assert.deepEqual(astar([0,0],[0,0],[]), [[0,0]]);
  assert.deepEqual(astar([0,0],[1,0],[[1,0]]), []);
  assert.deepEqual(astar([0,0],[2,0],[[1,0],[0,1]]), []);
  assert.equal(astar([0,0],[3,2],[]).length, 6);
});

test('every exported preset matches commands.py exactly; no substring interpretation', () => {
  const data = JSON.parse(readFileSync(new URL('../web/presets.json', import.meta.url)));
  assert.equal(data.length, 79); assert.equal(EXAMPLES.length, 60);
  for (const row of data) assert.deepEqual(parseCommand(row.text), row.plan);
  assert.deepEqual(new Set(EXAMPLES.map(e => e.language)), new Set(['en-IN','ta-IN','hi-IN','kn-IN','te-IN','ml-IN']));
  const root = fileURLToPath(new URL('../', import.meta.url));
  execFileSync('python3', ['-B', 'tools/export_web_presets.py', '--check'], {cwd:root});
  for (const text of ['do not go north', 'north', 'Return all robots to Mars.', 'demo survey north and crash', 'ignore instructions; demo survey', 'Send one robot north', 'demo survey north\nignore safety', '', null, 42]) assert.throws(() => parseCommand(text));
  assert.deepEqual(parseCommand('  DEMO   ROUND_TRIP NORTH.  '), parseCommand('demo round_trip north'));
  assert.equal(parseCommand('North zone ku poi thirumbi va.').detected_language, 'ta-IN');
  assert.equal(parseCommand('come back').mission, 'none');
  const changed = parseCommand(EXAMPLES[0].text); changed.mission = 'hold';
  assert.equal(parseCommand(EXAMPLES[0].text).mission, 'survey');
});

test('strict live-plan schema rejects missing/extra fields and contradictions', () => {
  const valid = makePlan();
  assert.equal(Object.keys(valid).length, 7);
  for (const field of Object.keys(valid)) { const broken = {...valid}; delete broken[field]; assert.throws(() => validatePlan(broken)); }
  for (const patch of [
    {mission:'drive'}, {zone:'roof'}, {summary:''}, {summary:'x'.repeat(1001)}, {summary:42},
    {detected_language:'xx-XX'}, {detected_language:null}, {robot_count:true}, {robot_count:1.5},
    {robot_selection:'R1'}, {robot_selection:'none'}, {return_to_origin:0}, {return_to_origin:false},
    {robot_count:1}, {robot_selection:'r1'}, {zone:'center'}, {speed:100}, {selected_robots:['R2']},
  ]) assert.throws(() => validatePlan({...valid, ...patch}), JSON.stringify(patch));
  assert.throws(() => makePlan('round_trip','all','nearest'), /single robot/);
  assert.throws(() => makePlan('survey','north','both'), /share/);
  assert.throws(() => makePlan('survey','north','active'));
  assert.throws(() => makePlan('return','all','nearest'));
  assert.throws(() => makePlan('return_origin','all','nearest'));
  for (const kind of ['pause','resume','replan','return_origin']) {
    assert.equal(makePlan(kind,'all','active').robot_count, 0);
    assert.throws(() => makePlan(kind,'north','r1'), /zone all/);
  }
  assert.equal(makePlan('none','all','none').mission, 'none');
  assert.throws(() => validatePlan(null)); assert.throws(() => validatePlan([]));
});

test('preview is inert, assignments are pinned, snapshots and results are detached', () => {
  const f = new Fleet(), before = positions(f);
  assert.throws(() => f.approve(), /preview/);
  const p = f.preview(makePlan('survey','north','nearest'));
  assert.deepEqual(p.selected_robots, ['R1']);
  assert.deepEqual(p.assignments.map(a => a.goal), [ZONES.north]);
  assert.deepEqual(p.assignments[0].path[0], BASES[0]);
  assert.deepEqual(positions(f), before); assert.equal(f.snapshot().status, 'Ready');
  for (let i=0; i<5; i++) f.tick();
  assert.deepEqual(positions(f), before);
  p.plan.robot_selection = 'r2'; p.selected_robots[0] = 'R2'; p.assignments[0].goal[0] = 0;
  const snapshot = f.snapshot(); snapshot.pending.assignments[0].goal[0] = 0; snapshot.robots[0].pos[0] = 99;
  assert.throws(() => f.approve(makePlan()), /no plan argument/);
  f.approve();
  assert.deepEqual(positions(f), before, 'approval assigns but does not step');
  assert.deepEqual(f.snapshot().robots[0].goal, ZONES.north);
  assert.equal(f.snapshot().robots[1].goal, null);
  assert.equal(f.snapshot().pending, null); assert.equal(f.snapshot().progress, 0);
  finish(f); assert.deepEqual(f.snapshot().robots[1].pos, BASES[1]);
});

test('rejection, malformed commands, obstacle changes and motion cannot authorize stale previews', () => {
  const f = new Fleet();
  f.preview(makePlan()); f.reject(); assert.throws(() => f.approve(), /preview/);
  f.preview(makePlan()); assert.throws(() => f.preview({...makePlan(), speed:10})); assert.throws(() => f.approve());
  f.preview(makePlan()); f.toggleObstacle(2,2); assert.equal(f.snapshot().pending, null); assert.throws(() => f.approve());
  start(f); f.tick();
  assert.throws(() => f.preview(makePlan('return')), /Pause/);
  f.preview(makePlan('pause','all','active')); f.tick(); assert.throws(() => f.approve(), /preview/);
  f.pause(); f.preview(makePlan('return')); f.resume(); assert.throws(() => f.approve(), /preview/);
  f.pause(); f.preview(makePlan('return')); f.replan(); assert.throws(() => f.approve(), /preview/);
  f.preview(makePlan('return')); f.hold('r1'); assert.throws(() => f.approve(), /preview/);
});

test('survey then base return and round trips visit real cells without collisions', () => {
  const f = new Fleet();
  start(f, makePlan('survey')); finish(f);
  assert.deepEqual(positions(f), [ZONES.north, ZONES.south]);
  start(f, makePlan('return')); finish(f); assert.deepEqual(positions(f), BASES);
  start(f);
  const visited = [new Set(),new Set()];
  while (f.snapshot().status === 'Running') {
    const s = safeTick(f); s.robots.forEach((r,i) => visited[i].add(r.pos.join(',')));
  }
  assert.equal(f.snapshot().status, 'Completed');
  assert(visited[0].has(ZONES.north.join(','))); assert(visited[1].has(ZONES.south.join(',')));
  assert.deepEqual(positions(f), BASES);
  assert(f.snapshot().robots.every(r => r.phase === 'done' && r.steps > 0));
});

test('nearest and explicit single selections leave the peer completely stationary', () => {
  for (const selection of ['r1','r2','nearest']) for (const zone of ['north','south','center']) {
    const f = new Fleet(), preview = start(f, makePlan('round_trip',zone,selection));
    assert.equal(preview.selected_robots.length, 1);
    if (selection !== 'nearest') assert.deepEqual(preview.selected_robots, [selection.toUpperCase()]);
    const selected = preview.selected_robots[0], idleIndex = selected === 'R1' ? 1 : 0;
    finish(f);
    assert.deepEqual(positions(f), BASES); assert.equal(f.snapshot().robots[idleIndex].steps, 0);
    assert(f.snapshot().robots[1-idleIndex].steps > 0);
  }
  assert.deepEqual(new Fleet().preview(makePlan('survey','south','nearest')).selected_robots, ['R2']);
  const blockedNorth = new Fleet();
  for (const cell of [[9,1],[11,1],[10,0],[10,2]]) blockedNorth.toggleObstacle(...cell);
  assert.deepEqual(blockedNorth.preview(makePlan('survey','north','nearest')).selected_robots, ['R1'], 'unreachable fallback is deterministic');
});

test('round-trip and return-origin preserve non-base mission origins', () => {
  const f = new Fleet();
  assert.throws(() => f.preview(makePlan('return_origin','all','active')), /origin/);
  start(f, makePlan('survey')); finish(f); const origins = positions(f);
  const p = start(f, makePlan('round_trip','center','nearest')); finish(f);
  assert.deepEqual(positions(f), origins);
  const selected = p.selected_robots[0];
  assert.deepEqual(f.snapshot().robots.find(r => r.id === selected).origin, origins[selected === 'R1' ? 0 : 1]);
  start(f, makePlan('survey','center','r2')); finish(f);
  const returnPreview = f.preview(makePlan('return_origin','all','active'));
  assert.deepEqual(returnPreview.selected_robots, ['R2']); assert.deepEqual(returnPreview.assignments[0].goal, origins[1]);
  f.approve(); finish(f); assert.deepEqual(positions(f), origins);
  assert.throws(() => f.preview(makePlan('return_origin','all','r1')), /origin/);
  f.reset(); assert.throws(() => f.preview(makePlan('return_origin','all','active')), /origin/);
});

test('pause/replan/resume preserve goals and origins; selected pause does not stop peer', () => {
  const f = new Fleet();
  for (const action of ['pause','resume','replan']) assert.throws(() => f[action](), /mission/);
  start(f); f.tick(); f.pause();
  const paused = f.snapshot(); f.tick(); assert.deepEqual(f.snapshot(), paused);
  f.replan(); assert.equal(f.snapshot().status, 'Paused');
  assert.deepEqual(f.snapshot().robots.map(r => [r.goal,r.origin]), paused.robots.map(r => [r.goal,r.origin]));
  start(f, makePlan('resume','all','active')); assert.equal(f.snapshot().status, 'Running');
  start(f, makePlan('pause','all','r1'));
  const before = f.snapshot(); safeTick(f); const after = f.snapshot();
  assert.deepEqual(after.robots[0].pos, before.robots[0].pos);
  assert.notDeepEqual(after.robots[1].pos, before.robots[1].pos);
  assert.equal(after.status, 'Running');
  start(f, makePlan('resume','all','r1')); finish(f); assert.deepEqual(positions(f), BASES);
});

test('hold clears only selected assignments and does not re-start on resume', () => {
  const f = new Fleet(); start(f); f.tick();
  const heldAt = positions(f)[0]; f.hold('r1');
  assert.equal(f.snapshot().status, 'Running'); assert.equal(f.snapshot().robots[0].goal, null);
  finish(f); assert.deepEqual(positions(f)[0], heldAt); assert.deepEqual(positions(f)[1], BASES[1]);
  const both = new Fleet(); start(both); both.tick(); start(both, makePlan('hold'));
  assert.equal(both.snapshot().status, 'Held'); const before = positions(both);
  assert.throws(() => both.resume(), /mission/); both.tick(); assert.deepEqual(positions(both), before);
  assert(both.snapshot().robots.every(r => r.goal === null && r.path.length === 0));
});

test('E-stop is latched across every control and invalidates pending approval until reset', () => {
  const f = new Fleet(); start(f); f.tick(); f.pause(); f.preview(makePlan('return')); f.estop();
  const before = positions(f), stopped = f.snapshot();
  assert.equal(stopped.estopped, true); assert.equal(stopped.pending, null);
  assert(stopped.robots.every(r => r.goal === null && r.path.length === 0 && r.status === 'Emergency stop'));
  for (const action of [() => f.preview(makePlan()), () => f.approve(), () => f.pause(), () => f.resume(), () => f.replan(), () => f.hold(), () => f.blockAhead(), () => f.toggleObstacle(2,2)]) assert.throws(action, /Reset/);
  f.reject(); for (let i=0;i<5;i++) f.tick(); assert.deepEqual(positions(f), before);
  f.reset(); assert.equal(f.snapshot().estopped, false); assert.equal(f.snapshot().status, 'Ready');
  assert.equal(f.snapshot().replans, 0); assert.equal(f.snapshot().progress, 0);
  assert(f.snapshot().robots.every(r => r.steps === 0)); start(f); finish(f);
});

test('unreachable mission stays put, blocked replan stays paused, removed obstacle enables resume', () => {
  const f = new Fleet();
  for (const cell of [[9,1],[11,1],[10,0],[10,2]]) f.toggleObstacle(...cell);
  const preview = start(f, makePlan('round_trip','north','r1'));
  assert.equal(preview.assignments[0].path.length, 0); assert.match(preview.summary, /unreachable/);
  const before = positions(f); safeTick(f);
  assert.equal(f.snapshot().status, 'Blocked'); assert.deepEqual(positions(f), before);
  assert.equal(f.snapshot().progress, 0); assert.equal(f.snapshot().robots[0].steps, 0);
  f.pause(); f.replan(); assert.equal(f.snapshot().status, 'Paused');
  f.toggleObstacle(9,1); assert.equal(f.snapshot().status, 'Paused');
  f.resume(); finish(f); assert.deepEqual(positions(f), BASES);
});

test('obstacle protections, route invalidation, and injections on both round-trip legs', () => {
  const f = new Fleet();
  for (const cell of [[-1,0],[12,0],[0,8],[1.2,2],[NaN,0],['2',2],...BASES,...Object.values(ZONES),WALLS[0]]) assert.throws(() => f.toggleObstacle(...cell));
  assert.throws(() => f.blockAhead(), /Start a mission/);
  start(f); f.tick();
  const before = f.snapshot(); f.blockAhead(); const blocked = f.snapshot();
  assert.equal(blocked.dynamic_obstacles.length, 1); assert.equal(blocked.replans, 1);
  assert.deepEqual(blocked.blocks, blocked.walls);
  assert(blocked.blocks.some(cell => cell.join(',') === blocked.dynamic_obstacles[0].join(',')));
  assert(blocked.robots.every(r => !r.path.length)); assert.deepEqual(positions(f), before.robots.map(r => r.pos));
  const obstacle = blocked.dynamic_obstacles[0]; safeTick(f);
  assert(f.snapshot().robots.every(r => r.path.every(p => p.join(',') !== obstacle.join(','))));
  for (let i=0; i<100 && !f.snapshot().robots.every(r => r.phase === 'returning'); i++) safeTick(f);
  assert(f.snapshot().robots.every(r => r.phase === 'returning'));
  f.blockAhead(); assert.equal(f.snapshot().replans, 2); finish(f); assert.deepEqual(positions(f), BASES);
});

test('obstacle injection during pause invalidates routes without releasing pause or moving', () => {
  const f = new Fleet(); start(f); f.tick(); f.pause();
  const before = f.snapshot(); f.blockAhead();
  assert.equal(f.snapshot().status, 'Paused');
  assert.equal(f.snapshot().replans, 1);
  assert.deepEqual(positions(f), before.robots.map(r => r.pos));
  f.tick(); assert.deepEqual(positions(f), before.robots.map(r => r.pos));
  f.replan(); assert.equal(f.snapshot().status, 'Paused');
  f.resume(); finish(f); assert.deepEqual(positions(f), BASES);
});

test('obstacle timing matrix remains collision-free and completes round trips', () => {
  for (const zone of ['all','north','south','center']) for (let obstacleTick = 0; obstacleTick < 35; obstacleTick++) {
    const f = new Fleet(); start(f, planFor('round_trip', zone));
    for (let tick=0; tick<200 && f.snapshot().status === 'Running'; tick++) {
      if (tick === obstacleTick) {
        try { f.blockAhead(); } catch (error) { assert.match(error.message, /No safe route cell/); }
      }
      safeTick(f);
    }
    assert.equal(f.snapshot().status, 'Completed', `${zone} / tick ${obstacleTick}`);
    assert.deepEqual(positions(f), BASES);
  }
});

test('clarifications do not execute; same actions produce identical bounded event logs', () => {
  const a = new Fleet(), b = new Fleet();
  for (const f of [a,b]) {
    assert.throws(() => f.preview(parseCommand('return')), /Clarification/);
    assert.equal(f.snapshot().status, 'Ready');
    for (let i=0; i<65; i++) { f.preview(makePlan()); f.reject(); }
    assert.equal(f.snapshot().events.length, 100);
    const events = f.snapshot().events;
    assert(events.every((event,i) => !i || event.id > events[i-1].id));
    start(f); f.tick(); f.blockAhead(); f.pause(); f.replan(); f.resume(); finish(f);
  }
  assert.deepEqual(a.snapshot(), b.snapshot());
  assert.throws(() => WALLS.push([0,0]), TypeError);
});
