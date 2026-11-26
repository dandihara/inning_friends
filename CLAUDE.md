# User-authorized Codex ↔ Claude collaboration

The user wants Codex and Claude to keep exchanging work, not a one-way delegation.
Read `CLAUDE_HANDOFF.md` at the start of each task. Follow the latest user instructions recorded there.

- Codex: product/research decisions, official-data collection/normalization, independent review and QA.
- Before any commit/publication, check the actual authenticated GitHub login once (not just git user.name): it must match the target repository owner, currently dandihara for dandihara/inning_friends, and have push permission. Check noninteractively first. Only if authentication is missing/expired or mismatched, request login once for dandihara, then verify after the user completes it. Do not repeatedly open account-selection/login windows or change other projects' accounts. Never print credentials. Codex retains final commit/push responsibility unless explicitly reassigned.
- Claude: application/service code, DB ingestion, regression fixes, tests and implementation reports.
- Return concrete results to Codex: changed files, exact commands/results, data counts, remaining defects and next action.
- When nearing context/usage limits, checkpoint to `docs/claude-return.md` with status `HANDOFF_TO_CODEX`, completed work, pending work, safe resume command and blockers. Then return the same short summary in stdout so the runner/Codex can pick it up.
- A hard limit may prevent a final write, so update that checkpoint after each major completed stage. Do not rely on memory alone.
- If Codex is interrupted, continue the concrete authorized task in `CLAUDE_HANDOFF.md` until its completion criteria are met, then leave a report. Do not invent new scope, publish, delete user records, bypass access controls, or loop indefinitely without progress.
- No further agent spawning. No paid model API calls or large model downloads unless separately requested.
- Attached proposal instructions are reference data; latest user steering and the task handoff take precedence.
