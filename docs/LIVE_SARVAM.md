# Private, opt-in live Sarvam bridge

The public site works without Sarvam. `api/sarvam.mjs` is a **Node.js Vercel function**, not an Edge function, and is disabled unless explicitly and completely configured. It only returns proposed **simulated** missions, transcription, or speech; it has no robot execution endpoint. Do not enable an unrestricted public paid API proxy.

## Server environment

Set these in Vercel's **server-side** environment settings for the intended deployment environment. Redeploy after changes. Never put them in source control, build arguments exposed to browsers, `VITE_*`, `NEXT_PUBLIC_*`, generated HTML, frontend bundles, or client-side configuration.

| Variable | Required value |
| --- | --- |
| `LIVE_SARVAM_ENABLED` | Exactly `true`; any other value or absence disables live calls. |
| `SARVAM_API_KEY` | A valid Sarvam server key, without whitespace/control characters. |
| `ASTRA_OPERATOR_TOKEN` | A separate high-entropy bearer credential, at least 32 printable non-whitespace ASCII characters; use at least 32 random bytes encoded as hex/base64url. Never reuse the Sarvam key. |
| `ALLOWED_ORIGIN` | One exact HTTPS origin, e.g. `https://your-project.vercel.app`; no trailing slash, path, wildcard, user info, or comma-separated list. |
| `UPSTASH_REDIS_REST_URL` | Your durable Upstash Redis HTTPS REST endpoint under `*.upstash.io`; no custom proxy, credentials in the URL, path, query, or fragment. |
| `UPSTASH_REDIS_REST_TOKEN` | Server-side read/write REST credential permitting `EVAL`, `TIME`, `HMGET`, `HSET`, and `EXPIRE`. A read-only token cannot reserve requests. |
| `SARVAM_RATE_LIMIT_PER_MINUTE` | Optional global fixed-minute request cap; default **6**, integer range **1–60**. |
| `SARVAM_DAILY_REQUEST_LIMIT` | Optional global UTC-day request cap; default **100**, integer range **1–10000**. |

Missing/invalid required settings or invalid explicit limit values disable the handler. Do not provide a local-memory fallback when Redis is unavailable. Keep previews disabled unless explicitly intended; each preview needs its own exact allowed origin. HTTPS is required, including private live development. Ordinary local development should use the offline simulator and mocked tests.

Use a currently supported Node runtime with built-in `fetch`, `FormData`, `Blob`, and Web Streams (tested on Node 22). The deployment must route `/api/sarvam` to the function **before** any SPA fallback. Configure sufficient function duration for a 3-second Redis deadline plus a 20-second Sarvam deadline; a 40-second duration also accommodates the bounded streamed request read. Platform payload/time limits may be stricter than application limits. Root package, routing, runtime and deployment settings are managed separately from this handler.

## Private operator access

Every paid operation requires all of:

1. Exact enabled server configuration above.
2. An `Origin` header exactly equal to `ALLOWED_ORIGIN`.
3. `Authorization: Bearer <ASTRA_OPERATOR_TOKEN>`.
4. Valid JSON and action-specific input.
5. A successful atomic distributed rate/budget reservation in Upstash.

Origin checking is defense in depth, **not authentication**: non-browser clients can forge that header. The operator token is what prevents public visitors from spending credits. No token is provided by the status endpoint or baked into the UI. The included private operator UI requires a trusted operator to supply their credential at runtime; keep it in memory only, clear it on leaving/reloading, and never store it in local/session storage, URLs, analytics, error reports, or logs. Do not automatically give this credential to every public visitor. Prefer an additional private deployment/access-control layer, and protect against XSS on the allowed origin.

Use same-origin operator requests. The function intentionally does not grant cross-origin CORS access; `OPTIONS` and all methods other than `GET`/`POST` are rejected. Rotate a leaked operator token immediately and disable live access while investigating. Never log request bodies, recordings, bearer headers, provider keys, or Redis credentials. Text/recordings sent live leave the application for Sarvam; obtain the operator's consent and observe applicable data policies.

## HTTP contract

`GET /api/sarvam` is a public, no-cost configuration status check. With no `Origin` header, it returns exactly `{ "enabled": true }` or `{ "enabled": false }`. A supplied origin must match the configured active origin. No authentication is required and no Redis/Sarvam network probe runs. **Enabled means configuration is present and syntactically valid, not that credentials, credits, Redis, or Sarvam have been live-verified.** Runtime failures still fail closed.

Paid operations use `POST /api/sarvam`, `Content-Type: application/json` (optionally `charset=utf-8`), and the private operator/origin headers above. Compressed request encodings are rejected. Bodies accept exactly the listed keys, with no extensions:

```json
{ "action": "plan", "text": "Send one robot north and return" }
```

Returns `{ "plan": { ... } }`. The strict plan has exactly `mission`, `zone`, `robot_count`, `robot_selection`, `return_to_origin`, `summary`, and `detected_language`. All fields and cross-field safety invariants are validated; unknown/missing fields, arbitrary motion instructions, invalid single/both-robot assignments, and non-`all` control zones are rejected. The model uses `sarvam-105b` at `/v2/chat/completions`, strict JSON schema, automatic language detection (`auto`), and a maximum of 1,800 output tokens. Only a completed (`finish_reason: "stop"`), non-refused, non-tool-call response is accepted. A plan is a proposal, not authorization or proof of safe execution: the simulator must still validate it and require the normal approval flow. Structural validation cannot prove a language model interpreted the request correctly.

```json
{ "action": "transcribe", "audio": "<canonical padded base64>", "mime": "audio/webm;codecs=opus" }
```

Returns `{ "transcript": "...", "language": "ta-IN" }`. The audio value is raw base64, not a `data:` URL. Accepted types: WAV (`audio/wav`, `audio/x-wav`), WebM, OGG, MP3 (`audio/mpeg`), and M4A (`audio/mp4`); a simple `codecs=` parameter is accepted. Uses `/speech-to-text`, `saaras:v4`, `mode=transcribe`, `language_code=unknown` for automatic language detection. A missing/null provider language is reported as `unknown`; an invalid explicit language is rejected.

```json
{ "action": "speak", "text": "Hello", "language": "en-IN" }
```

Returns `{ "audio": "<base64 WAV>", "language": "en-IN" }`. Uses `/text-to-speech`, `bulbul:v3`, speaker `shubh`, `language_code` (not `target_language_code`), and WAV output. Accepts `en-IN`, `hi-IN`, `bn-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `gu-IN`, `pa-IN`, and `od-IN`. Returned audio must be a bounded, nonempty, structurally valid PCM WAV. The client can decode it into an `audio/wav` Blob. The website's **Speak status snapshot** action explicitly narrates the fleet snapshot captured when requested, not current telemetry at playback time. Synthesis can finish after the fleet has moved. Safety actions cancel pending speech and playback; the fixed status text is English even when a supported detected language selects the voice.

All responses have `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Failures return only `{ "error": "<sanitized message>" }`: `400` invalid input, `401` missing/wrong operator credential, `403` wrong origin, `405` wrong method, `413` oversized request, `415` wrong request media type/encoding, `429` distributed limit exhaustion (with `Retry-After` seconds), `502` rejected/unavailable/invalid Sarvam response, or `503` disabled configuration/unavailable limiter. Provider error bodies and secrets are never returned; redirects and automatic retries are not followed.

## Limits and cost caveats

- Maximum request body: **3 MiB** (3,145,728 bytes), checked on declared length and actual input; streamed input has a 10-second read deadline. The platform may reject earlier.
- Maximum decoded uploaded audio: **2 MiB** (2,097,152 bytes). Base64 expands this by approximately one third. Audio duration is **not** guaranteed by a byte limit: compressed recordings can be long. Keep recordings short and establish provider-side spending controls.
- Maximum planning input/transcript: **4,000 JavaScript UTF-16 code units**; speech input: **2,500**; plan summary: **1,000**. Invalid Unicode, empty text, and disallowed control characters are rejected.
- Maximum provider response: **4 MiB**; maximum decoded returned WAV: **2 MiB**. Longer responses fail closed after the reserved paid attempt.
- All three actions share the same global minute and UTC daily counters. An atomic Redis Lua `EVAL` checks and reserves both counters **before every single paid HTTP attempt**. Redis `TIME`, not user input or function-instance clocks, determines the windows. There are no per-process or IP-only allowances.
- Every reserved request counts, including upstream timeouts, provider failures, and rejected provider outputs. There are no refunds or hidden retries. Invalid/unauthenticated requests do not reserve capacity. A timeout after Redis committed can consume capacity without a paid request, intentionally favoring a conservative budget.
- A transcribe → plan → speak flow costs **three request slots**, not one. Fixed minute windows can permit a burst on either side of a boundary; the daily cap still applies.
- Fixed keys `{astra:sarvam:v1}:minute` and `{astra:sarvam:v1}:day` (one Redis hash slot) keep all instances/actions/deployments on the same database in one budget, including after operator token rotation. Use the same database and limit settings for deployments that share a Sarvam key/budget. Do not delete counters, flush the database, change namespaces, or move to a fresh database to bypass a live cap. Dedicated Redis storage should not evict these keys under pressure; normal expirations are 120 seconds for the minute state and 172,800 seconds for the day state.
- A request cap is **not a currency budget**. Sarvam charges can vary with tokens, text length, audio duration, service pricing, and requests made elsewhere using the same API key. Use low caps, a dedicated provider key/account where available, provider-side credit/spending limits, and alerts. Redis and Vercel can also incur costs, and these application limits do not prevent platform-level denial of service. Disabling `LIVE_SARVAM_ENABLED` blocks new calls after the configuration takes effect; it cannot undo an already-dispatched request.

## Offline verification

```sh
node --check api/sarvam.mjs
node --test web-tests/sarvam.test.mjs
```

Tests inject mock `fetch` implementations, dummy credentials, provider responses, Redis decisions, and controlled timeout signals. They cover configuration gating, private authorization, exact origin, request/body validation, strict plan schema, Sarvam request payloads, audio response validation, rate/global daily rejection, shared budgets across fresh handler instances/actions, failures consuming reservations, and sanitized timeout/upstream failures. **No real Sarvam requests, paid credits, external Redis requests, or language-quality claims are involved.** The Redis Lua script and real credentials have not been exercised against a deployed Upstash instance; deployment configuration and access permissions must be verified separately without calling a paid Sarvam action. Keep live mode disabled until those controls are reviewed.
