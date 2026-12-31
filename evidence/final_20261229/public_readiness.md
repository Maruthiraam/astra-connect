# Public resources checked during December 29 recovery

Checked in a separate, unsigned-in managed browser during the final recovery task:

- https://github.com/Maruthiraam/astra-connect opened successfully and displayed **Public**. Existing public-site source was visible on the default branch. The local final implementation is on `release/final-20261229`; its eventual push must be verified separately.
- https://astra-connect.vercel.app opened successfully with “Language into action. Humans in control.” and explicit “PUBLIC WEBSITE / Browser-only mission runtime” versus “OPTIONAL LOCAL ROBOTICS STACK / Simulation with physics & telemetry” sections. No deployment or production configuration was changed.
- https://tally.so/r/GeLR4p opened as **Final Submission**. It states one submission per team, only the team leader submits, due **Dec 30, 12:00 AM IST**. The operator's earlier 23:59 deadline remains the target.
- Read-only inspection of the form's publicly delivered field definitions confirmed required fields for project name, track, one-line description, problem/users, operation, Sarvam products/models, languages, demo video, public repository, live link, try-it steps, **1–2 social-media post links**, anything else for judges, and public/access-free link confirmation. Identity and conditional team fields are also required. The TTS feedback question links to https://tally.so/r/jex4QY when answered No.

No identity fields were filled, no form was submitted, and no video/social URL was invented. These checks establish page availability and field requirements, not completed submission or video accessibility.

Credential scan: `credential_scan.json` found zero exact-current-key matches across 117 versionable worktree files and 145 reachable Git blobs at scan time. `.env` is ignored, untracked and mode `0600`. The two pattern findings in historical `web-tests/sarvam.test.mjs` correspond to explicit mocked-provider fixture configuration (the current deployed checkout documents that every handler receives a mock fetch). No production credential was identified. This is a selected-pattern/exact-key check, not an exhaustive security guarantee; final staging must remain restricted to intended non-secret files.
