import test from 'node:test';
import assert from 'node:assert/strict';
import { Readable } from 'node:stream';
import handler, { createHandler, LIMITS, validatePlan } from '../api/sarvam.mjs';
import { validatePlan as validateBrowserPlan } from '../web/simulation.mjs';

// Every handler exercised below receives an explicit mock fetch. No network or paid API calls.
const ENV = { LIVE_SARVAM_ENABLED: 'true', SARVAM_API_KEY: 'offline-provider-secret',
  ASTRA_OPERATOR_TOKEN: 'offline-operator-token-at-least-32-characters',
  ALLOWED_ORIGIN: 'https://astra.example', UPSTASH_REDIS_REST_URL: 'https://offline.upstash.io',
  UPSTASH_REDIS_REST_TOKEN: 'offline-redis-secret' };
const PLAN = { mission: 'survey', zone: 'north', robot_count: 1, robot_selection: 'nearest',
  return_to_origin: false, summary: 'Proposed simulated visit.', detected_language: 'en-IN' };
const completion = (plan = PLAN) => ({ choices: [{ finish_reason: 'stop', message: { content: JSON.stringify(plan) } }] });
const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json' } });
function wavBytes() {
  const bytes = Buffer.alloc(48);
  bytes.write('RIFF'); bytes.writeUInt32LE(40, 4); bytes.write('WAVEfmt ', 8);
  bytes.writeUInt32LE(16, 16); bytes.writeUInt16LE(1, 20); bytes.writeUInt16LE(1, 22);
  bytes.writeUInt32LE(22050, 24); bytes.writeUInt32LE(44100, 28);
  bytes.writeUInt16LE(2, 32); bytes.writeUInt16LE(16, 34);
  bytes.write('data', 36); bytes.writeUInt32LE(4, 40);
  return bytes;
}
const AUDIO = wavBytes().toString('base64');
const PLAN_INPUT = { action: 'plan', text: 'Go north' };
const STT_INPUT = { action: 'transcribe', audio: AUDIO, mime: 'audio/wav' };
const TTS_INPUT = { action: 'speak', text: 'வணக்கம்', language: 'ta-IN' };
async function request(fn, { method = 'POST', headers = {}, body = PLAN_INPUT, stream } = {}) {
  const req = stream ? Readable.from(stream) : {};
  req.method = method;
  req.headers = { 'content-type': 'application/json', origin: ENV.ALLOWED_ORIGIN,
    authorization: `Bearer ${ENV.ASTRA_OPERATOR_TOKEN}`, ...headers };
  if (!stream) req.body = body;
  const res = { headers: {}, setHeader(name, value) { this.headers[name.toLowerCase()] = value; },
    end(value) { this.body = JSON.parse(value); } };
  await fn(req, res);
  assert.equal(res.headers['cache-control'], 'no-store');
  assert.equal(res.headers['x-content-type-options'], 'nosniff');
  assert.equal(res.headers['access-control-allow-origin'], undefined);
  for (const secret of [ENV.SARVAM_API_KEY, ENV.ASTRA_OPERATOR_TOKEN, ENV.UPSTASH_REDIS_REST_TOKEN])
    assert.ok(!JSON.stringify(res.body).includes(secret));
  return res;
}
function fixture({ env = ENV, provider = () => json(completion()), limiter = () => json({ result: [1, 0] }) } = {}) {
  const calls = [];
  const fetch = async (url, options) => {
    assert.equal(options.redirect, 'error');
    assert.ok(options.signal instanceof AbortSignal);
    calls.push({ url, options });
    if (url === ENV.UPSTASH_REDIS_REST_URL) return limiter(options);
    assert.ok(url.startsWith('https://api.sarvam.ai/'));
    return provider(url, options);
  };
  return { fn: createHandler({ env, fetch }), calls };
}

test('default export is a Vercel Node handler; status reports configuration without credentials or network', async () => {
  assert.equal(typeof handler, 'function');
  const { fn, calls } = fixture();
  for (const headers of [{}, { origin: undefined, authorization: undefined }]) {
    const res = await request(fn, { method: 'GET', headers });
    assert.equal(res.statusCode, 200); assert.deepEqual(res.body, { enabled: true });
  }
  assert.equal(calls.length, 0);
});

test('fail-closed opt-in and complete valid configuration are mandatory', async () => {
  const invalid = [ {}, { ...ENV, LIVE_SARVAM_ENABLED: 'TRUE' }, { ...ENV, LIVE_SARVAM_ENABLED: 'false' } ];
  for (const key of Object.keys(ENV)) invalid.push({ ...ENV, [key]: undefined }, { ...ENV, [key]: '' });
  for (const [key, value] of [ ['ASTRA_OPERATOR_TOKEN', 'short'], ['SARVAM_API_KEY', 'key\r\nInjected'],
    ['UPSTASH_REDIS_REST_TOKEN', 'secret with spaces'], ['ALLOWED_ORIGIN', '*'],
    ['ALLOWED_ORIGIN', 'https://astra.example/'], ['ALLOWED_ORIGIN', 'http://astra.example'],
    ['ALLOWED_ORIGIN', 'https://user@astra.example'], ['UPSTASH_REDIS_REST_URL', 'https://attacker.example'],
    ['UPSTASH_REDIS_REST_URL', 'https://offline.upstash.io/redirect'],
    ['UPSTASH_REDIS_REST_URL', 'https://user:secret@offline.upstash.io'],
    ['SARVAM_RATE_LIMIT_PER_MINUTE', '0'], ['SARVAM_RATE_LIMIT_PER_MINUTE', '61'],
    ['SARVAM_RATE_LIMIT_PER_MINUTE', '1.2'], ['SARVAM_DAILY_REQUEST_LIMIT', '10001'],
    ['SARVAM_DAILY_REQUEST_LIMIT', '-1'], ['SARVAM_DAILY_REQUEST_LIMIT', 'NaN'] ]) invalid.push({ ...ENV, [key]: value });
  for (const env of invalid) {
    const { fn, calls } = fixture({ env });
    const status = await request(fn, { method: 'GET', headers: { origin: undefined } });
    assert.deepEqual(status.body, { enabled: false });
    const res = await request(fn); assert.equal(res.statusCode, 503);
    assert.equal(calls.length, 0);
  }
});

test('methods, exact origin and Bearer operator authentication reject before all outbound calls', async () => {
  const { fn, calls } = fixture();
  for (const method of ['PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD']) {
    const res = await request(fn, { method });
    assert.equal(res.statusCode, 405); assert.equal(res.headers.allow, 'GET, POST');
  }
  for (const origin of [undefined, 'null', 'https://evil.example', `${ENV.ALLOWED_ORIGIN}/`,
    `${ENV.ALLOWED_ORIGIN}.evil.example`, [ENV.ALLOWED_ORIGIN]]) {
    assert.equal((await request(fn, { headers: { origin } })).statusCode, 403);
  }
  assert.equal((await request(fn, { method: 'GET', headers: { origin: 'https://evil.example' } })).statusCode, 403);
  for (const authorization of [undefined, '', 'Bearer wrong', `Basic ${ENV.ASTRA_OPERATOR_TOKEN}`,
    `Bearer ${ENV.ASTRA_OPERATOR_TOKEN} `, [`Bearer ${ENV.ASTRA_OPERATOR_TOKEN}`]])
    assert.equal((await request(fn, { headers: { authorization } })).statusCode, 401);
  assert.equal(calls.length, 0);
});

test('request MIME, encodings, declared and streamed byte limits are enforced', async () => {
  const { fn, calls } = fixture();
  for (const type of [undefined, 'text/plain', 'application/json-patch+json', 'application/json; charset=latin1'])
    assert.equal((await request(fn, { headers: { 'content-type': type } })).statusCode, 415);
  assert.equal((await request(fn, { headers: { 'content-encoding': 'gzip' } })).statusCode, 415);
  for (const length of [String(LIMITS.body + 1), '-1', 'not-a-number'])
    assert.equal((await request(fn, { headers: { 'content-length': length } })).statusCode, 413);
  assert.equal((await request(fn, { body: ' '.repeat(LIMITS.body + 1) })).statusCode, 413);
  assert.equal((await request(fn, { stream: [Buffer.alloc(LIMITS.body), Buffer.alloc(1)] })).statusCode, 413);
  assert.equal(calls.length, 0);
});

test('malformed, duplicate and unknown request fields never reserve credits', async () => {
  const { fn, calls } = fixture();
  for (const body of [null, [], {}, 'not JSON', '{"action":"plan","action":"speak","text":"x"}',
    '{"action":"plan","text":"x","te\\u0078t":"y"}', Buffer.from([0xff]),
    { ...PLAN_INPUT, extra: 1 }, { ...PLAN_INPUT, mission: 'survey' }, { action: 'execute', text: 'go' },
    ...[null, [], '', ' ', '\0', '\ud800', 'x'.repeat(4001)].map((text) => ({ ...PLAN_INPUT, text })),
    { ...TTS_INPUT, text: 'x'.repeat(2501) }, { ...TTS_INPUT, language: 'unknown' },
    { ...TTS_INPUT, language: 'as-IN' }, { ...STT_INPUT, mime: 'audio/wav\r\nInjected: value' },
    { ...STT_INPUT, mime: 'text/plain' }, { ...STT_INPUT, language: 'ta-IN' },
    ...['', '!!!=', 'Zg=', 'Zh==', `data:audio/wav;base64,${AUDIO}`, Buffer.alloc(LIMITS.audio + 1).toString('base64')]
      .map((audio) => ({ ...STT_INPUT, audio })) ])
    assert.equal((await request(fn, { body })).statusCode, 400, JSON.stringify(body)?.slice(0, 100));
  assert.equal(calls.length, 0);
});

test('plan sends strict schema, auto language, capped tokens and returns the validated proposal', async () => {
  const { fn, calls } = fixture();
  const res = await request(fn, { stream: [Buffer.from(JSON.stringify(PLAN_INPUT))] });
  assert.equal(res.statusCode, 200); assert.deepEqual(res.body, { plan: PLAN });
  assert.equal(calls.length, 2);
  const [redis, sarvam] = calls;
  assert.equal(redis.options.headers.Authorization, `Bearer ${ENV.UPSTASH_REDIS_REST_TOKEN}`);
  const command = JSON.parse(redis.options.body);
  assert.equal(command[0], 'EVAL'); assert.match(command[1], /redis.call\('TIME'\)/);
  assert.match(command[1], /86400/); assert.match(command[1], /HSET/); assert.match(command[1], /EXPIRE/);
  assert.deepEqual(command.slice(2), ['2', '{astra:sarvam:v1}:minute', '{astra:sarvam:v1}:day', '6', '100']);
  assert.equal(sarvam.url, 'https://api.sarvam.ai/v2/chat/completions');
  assert.equal(sarvam.options.headers['api-subscription-key'], ENV.SARVAM_API_KEY);
  const payload = JSON.parse(sarvam.options.body);
  assert.equal(payload.model, 'sarvam-105b'); assert.equal(payload.max_tokens, 1800);
  assert.deepEqual(JSON.parse(payload.messages[1].content), { request: 'Go north', language: 'auto' });
  const schema = payload.response_format.json_schema;
  assert.equal(schema.strict, true); assert.equal(schema.schema.additionalProperties, false);
  assert.deepEqual(schema.schema.required, Object.keys(PLAN));
  assert.match(payload.messages[0].content, /NEVER expand a single-robot command/);
});

test('transcribe and speak preserve frontend contract and the existing Sarvam endpoints/models', async () => {
  const { fn, calls } = fixture({ provider: (url) => url.endsWith('/speech-to-text')
    ? json({ transcript: ' வடக்குப் பகுதிக்குச் செல் ', language_code: 'ta-IN' }) : json({ audios: [AUDIO] }) });
  const res = await request(fn, { body: { ...STT_INPUT, mime: 'audio/webm;codecs=opus' } });
  assert.equal(res.statusCode, 200);
  assert.deepEqual(res.body, { transcript: 'வடக்குப் பகுதிக்குச் செல்', language: 'ta-IN' });
  const form = calls[1].options.body;
  assert.ok(form instanceof FormData); assert.equal(form.get('model'), 'saaras:v4');
  assert.equal(form.get('mode'), 'transcribe'); assert.equal(form.get('language_code'), 'unknown');
  assert.equal(form.get('file').name, 'voice.webm'); assert.equal(form.get('file').type, 'audio/webm');
  assert.deepEqual(Buffer.from(await form.get('file').arrayBuffer()), wavBytes());
  assert.equal(calls[1].options.headers['Content-Type'], undefined);
  const speech = await request(fn, { body: TTS_INPUT });
  assert.equal(speech.statusCode, 200); assert.deepEqual(speech.body, { audio: AUDIO, language: 'ta-IN' });
  assert.equal(calls[3].url, 'https://api.sarvam.ai/text-to-speech');
  assert.deepEqual(JSON.parse(calls[3].options.body), { text: TTS_INPUT.text, language_code: 'ta-IN',
    model: 'bulbul:v3', speaker: 'shubh', output_audio_codec: 'wav' });
});

test('minute/global daily exhaustion and unavailable/malformed durable limiter never reach Sarvam', async () => {
  for (const retry of [60, 86400]) {
    const { fn, calls } = fixture({ limiter: () => json({ result: [0, retry] }) });
    const res = await request(fn);
    assert.equal(res.statusCode, 429); assert.equal(res.headers['retry-after'], String(retry));
    assert.equal(calls.length, 1);
  }
  for (const limiter of [() => { throw new Error('private-secret'); }, () => json({}, 503),
    () => new Response('private-secret'), ...[{}, { error: 'private-secret' }, { result: true },
      { result: [1, 1] }, { result: [0, 0] }, { result: [0, 86401] }, { result: ['1', 0] }, { result: [1, 0, 7] }]
      .map((value) => () => json(value))]) {
    const { fn, calls } = fixture({ limiter });
    const res = await request(fn); assert.equal(res.statusCode, 503);
    assert.equal(calls.length, 1); assert.ok(!JSON.stringify(res.body).includes('private-secret'));
  }
});

test('all actions share the same global budget across fresh handler instances; failures are not refunded', async () => {
  // Model the atomic Redis response, not a production in-memory limiter. Fresh handlers share only mock Redis.
  let reservations = 0;
  let providerAttempts = 0;
  const keys = [];
  const limiter = (options) => {
    const command = JSON.parse(options.body);
    keys.push(command.slice(3, 5));
    assert.equal(command[6], '3');
    if (reservations >= 3) return json({ result: [0, 70000] });
    reservations += 1;
    return json({ result: [1, 0] });
  };
  const provider = () => { providerAttempts += 1; throw new Error('failed paid attempt'); };
  const env = { ...ENV, SARVAM_DAILY_REQUEST_LIMIT: '3' };
  const responses = await Promise.all([PLAN_INPUT, STT_INPUT, TTS_INPUT, PLAN_INPUT, STT_INPUT].map((body) =>
    request(fixture({ env, limiter, provider }).fn, { body })));
  assert.equal(responses.filter((r) => r.statusCode === 502).length, 3);
  assert.equal(responses.filter((r) => r.statusCode === 429).length, 2);
  assert.equal(providerAttempts, 3); assert.equal(reservations, 3);
  for (const key of keys) assert.deepEqual(key, ['{astra:sarvam:v1}:minute', '{astra:sarvam:v1}:day']);
});

test('strict mission cross-field rules reject all malformed or unsafe provider extensions', async () => {
  const invalid = [null, [], {}, { ...PLAN, mission: 'drive' }, { ...PLAN, zone: 'roof' },
    { ...PLAN, motor_speed: 10 }, { ...PLAN, selected_robots: ['R1'] }, { ...PLAN, robot_count: true },
    { ...PLAN, robot_selection: 'both' }, { ...PLAN, robot_count: 2 }, { ...PLAN, zone: 'all' },
    { ...PLAN, robot_count: 2, robot_selection: 'both' }, { ...PLAN, return_to_origin: true },
    { ...PLAN, mission: 'round_trip' }, { ...PLAN, mission: 'return', zone: 'all' },
    { ...PLAN, mission: 'return_origin', zone: 'all', return_to_origin: true },
    { ...PLAN, mission: 'pause', zone: 'all' }, { ...PLAN, mission: 'none', zone: 'all' },
    { ...PLAN, robot_count: 0, robot_selection: 'active' }, { ...PLAN, detected_language: 'xx-IN' },
    ...[null, '', ' ', '\0', '\ud800', 'x'.repeat(1001)].map((summary) => ({ ...PLAN, summary }))];
  for (const key of Object.keys(PLAN)) {
    const plan = { ...PLAN }; delete plan[key]; invalid.push(plan);
  }
  for (const kind of ['return', 'return_origin', 'pause', 'hold', 'resume', 'replan', 'none'])
    invalid.push({ ...PLAN, mission: kind });
  for (const plan of invalid) {
    assert.throws(() => validatePlan(plan));
    const { fn } = fixture({ provider: () => json(completion(plan)) });
    assert.equal((await request(fn)).statusCode, 502);
  }
  for (const plan of [PLAN, { ...PLAN, robot_selection: 'r2' },
    { ...PLAN, mission: 'round_trip', return_to_origin: true },
    { ...PLAN, zone: 'all', robot_count: 2, robot_selection: 'both' },
    ...['pause', 'resume', 'replan', 'return_origin'].map((mission) => ({ ...PLAN, mission,
      zone: 'all', robot_count: 0, robot_selection: 'active', return_to_origin: mission === 'return_origin' })),
    ...['return', 'hold'].map((mission) => ({ ...PLAN, mission, zone: 'all', robot_count: 2, robot_selection: 'both' })),
    { ...PLAN, mission: 'none', zone: 'all', robot_count: 0, robot_selection: 'none' }])
    assert.deepEqual(validatePlan(plan), plan);
});

test('server and browser agree on every mission/zone/selection/count/return combination', () => {
  const accepts = (validate, plan) => {
    try { validate(plan); return true; } catch { return false; }
  };
  for (const mission of ['survey', 'round_trip', 'return', 'return_origin', 'pause', 'hold', 'resume', 'replan', 'none']) {
    for (const zone of ['all', 'north', 'south', 'center']) {
      for (const robot_selection of ['nearest', 'r1', 'r2', 'both', 'active', 'none']) {
        for (const robot_count of [0, 1, 2]) {
          for (const return_to_origin of [false, true]) {
            const plan = { ...PLAN, mission, zone, robot_selection, robot_count, return_to_origin };
            assert.equal(accepts(validatePlan, plan), accepts(validateBrowserPlan, plan), JSON.stringify(plan));
          }
        }
      }
    }
  }
});

test('malformed provider JSON/envelopes, unsafe finish reasons and duplicate plan keys are sanitized', async () => {
  const responses = [null, [], {}, { error: 'private-secret' }, { choices: [] },
    { choices: [completion().choices[0], completion().choices[0]] },
    { choices: [null] }, { choices: [{ finish_reason: 'stop', message: null }] }];
  for (const reason of [undefined, null, 'length', 'content_filter', 'tool_calls']) {
    const value = completion(); value.choices[0].finish_reason = reason; responses.push(value);
  }
  for (const fields of [{ refusal: 'private-secret' }, { tool_calls: [] }, { function_call: {} },
    { content: '```json\n{}\n```' }, { content: 'null' }, { content: '{"mission":"survey","mission":"hold"}' },
    { content: '{"mission":"survey","mi\\u0073sion":"hold"}' }]) {
    const value = completion(); Object.assign(value.choices[0].message, fields); responses.push(value);
  }
  for (const response of responses) {
    const { fn, calls } = fixture({ provider: () => json(response) });
    const res = await request(fn); assert.equal(res.statusCode, 502); assert.equal(calls.length, 2);
    assert.ok(!JSON.stringify(res.body).includes('private-secret'));
  }
  for (const provider of [() => { throw new Error('private-secret'); }, () => json({}, 429),
    () => new Response('private-secret', { status: 302, headers: { location: 'https://evil.example' } }),
    () => new Response('not JSON private-secret', { headers: { 'content-type': 'application/json' } }),
    () => new Response(Buffer.from([0xff]), { headers: { 'content-type': 'application/json' } }),
    () => new Response('{"choices":[],"choices":[]}', { headers: { 'content-type': 'application/json' } }),
    () => new Response(' '.repeat(LIMITS.response + 1), { headers: { 'content-type': 'application/json' } }),
    () => new Response('{}', { headers: { 'content-type': 'application/json', 'content-length': String(LIMITS.response + 1) } }),
  ]) {
    for (const body of [PLAN_INPUT, STT_INPUT, TTS_INPUT]) {
      const { fn, calls } = fixture({ provider });
      const res = await request(fn, { body }); assert.equal(res.statusCode, 502);
      assert.ok(!JSON.stringify(res.body).includes('private-secret')); assert.equal(calls.length, 2);
    }
  }
});

test('transcription and WAV outputs are validated before returning them to the browser', async () => {
  for (const value of [{}, { transcript: '' }, { transcript: [] }, { transcript: '\0' },
    { transcript: 'x'.repeat(4001) }, { transcript: 'hello', language_code: 'xx-IN' }]) {
    const { fn } = fixture({ provider: () => json(value) });
    assert.equal((await request(fn, { body: STT_INPUT })).statusCode, 502);
  }
  const { fn } = fixture({ provider: () => json({ transcript: 'hello' }) });
  assert.deepEqual((await request(fn, { body: STT_INPUT })).body, { transcript: 'hello', language: 'unknown' });
  const invalidBytes = [Buffer.from('not wav'), wavBytes().subarray(0, 20), wavBytes().subarray(0, 47),
    Buffer.concat([wavBytes(), Buffer.from('junk')])];
  for (const [offset, value] of [[4, 0], [16, 4096], [24, 0], [28, 2], [40, 0], [40, 2]]) {
    const bytes = wavBytes(); bytes.writeUInt32LE(value, offset); invalidBytes.push(bytes);
  }
  for (const value of [{}, { audios: [] }, { audios: [AUDIO, AUDIO] }, { audios: [null] },
    { audios: ['!!!='] }, ...invalidBytes.map((bytes) => ({ audios: [bytes.toString('base64')] }))]) {
    const { fn } = fixture({ provider: () => json(value) });
    assert.equal((await request(fn, { body: TTS_INPUT })).statusCode, 502);
  }
});

test('provider deadline aborts with a sanitized response and no retry', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let started;
  const ready = new Promise((resolve) => { started = resolve; });
  const { fn, calls } = fixture({ provider: (_url, options) => new Promise((_resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new Error('private-secret')), { once: true });
    started();
  }) });
  const pending = request(fn);
  await ready;
  t.mock.timers.tick(20001);
  const res = await pending;
  assert.equal(res.statusCode, 502); assert.equal(calls.length, 2);
  assert.ok(!JSON.stringify(res.body).includes('private-secret'));
});

test('durable limiter deadline aborts before a paid request', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let started;
  const ready = new Promise((resolve) => { started = resolve; });
  const { fn, calls } = fixture({ limiter: (options) => new Promise((_resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new Error('private-secret')), { once: true });
    started();
  }) });
  const pending = request(fn);
  await ready;
  t.mock.timers.tick(3001);
  assert.equal((await pending).statusCode, 503); assert.equal(calls.length, 1);
});
