## vexp - Context-Aware AI Coding <!-- vexp v3.6.1 -->

### Context strategy: call run_pipeline ONCE at task start
If the task already names the files/symbols to touch, skip run_pipeline. Otherwise one
call returns ranked pivot files with line ranges and blast radius. Do NOT open files one by one:
every extra tool call costs a turn. Call it again ONLY when the task moves to a new area.
`get_skeleton` for files to understand, not edit. `verify_done` before calling a
multi-file task complete, then RUN the tests it names.

### Query shape
Anchor the task on real identifiers or paths; guess 6-10 names of functions, types, fields:
`run_pipeline({ "task": "fix JWT expiry", "likely_names": ["AuthService",
"validateToken", "isExpired", "expiresAt", "refreshToken", "TokenClaims"] })`

vexp runs entirely on this machine: `run_pipeline` transmits nothing to any external service.
`status: "degraded"` or 0 pivots: the index is building - use your own tools.
Literal string sweeps: use your native search - do NOT route text sweeps through vexp.
Repo SOURCE only: logs, dist/, node_modules/, files outside the repo are NOT indexed.
<!-- /vexp -->