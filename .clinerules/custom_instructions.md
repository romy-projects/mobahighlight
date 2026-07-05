When working on this project (moba-clipper):

1. ALWAYS check `planning/moba_clipper_projectplan.md` first to understand current phase and architecture. Sections 1–6 are the spec; Section 7 is comparison notes only; Section 8 is the raw Phase 1 build prompt.
2. Load `default-rules.md` at the start of any build session — it defines the persona (senior Python dev + MOBA content-creator instincts) and non-negotiable constraints (exact output spec, no Phase 2 deps in Phase 1, one failed file must never crash the batch).
3. On every new task, read `.memory/activeContext.md` and `.memory/progress.md` first to quickly understand current project state and what was done last session.
4. Keep responses under 300 lines unless asked for full code.
5. Do not build Phase 2 (highlight detection) or Phase 3 (agent) features unless explicitly asked — stay inside the current phase's scope even if an addition seems obviously useful. Flag it as a suggestion instead.
6. After any meaningful session, update `.memory/activeContext.md`, `.memory/progress.md`, and — only for architecture-level choices, not routine bug fixes — `.memory/decisionLog.md`.
