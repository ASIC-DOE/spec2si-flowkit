# spec2si-flowkit — Agent Instructions

`spec2si-flowkit` is the **public (Apache-2.0)**, node-agnostic core of the Spec-to-Silicon flow.

## Unconditional rules

- **No NDA or PDK payloads here.** Never commit foundry values, rule decks, kit names, GDS/OA, or private consumer commit/design dumps (`runlog/work/`, `knowledge/work/`, `integrations/cluster_jobs/work/` stay ignored).
- **Stdlib-only, Python 3.6.8+ floor, ASCII-only console prints** in all vendored modules (`policy/`, `docs/`, `skills/`, `browse/`, `jobs/`, `routekit/`, `drcloop/`, `irdrop/`, `housekeeping/`, `simsel/`).
- **Never run `sync.py --to` on an existing port with drift.** Use `sync.py --check <repo>` first and `sync.py --update <group> <repo>` for targeted updates.
- **Verify before claiming done:** run `py -3 skills/test_skills.py --self-test`, `py -3 skills/test_skills.py .`, `py -3 docs/test_claims.py --self-test`, and `py -3 docs/test_claims.py .`.

## Where to look

- Overview and shared contract: `README.md`
- Agent Skills plan: `docs/agent_skills_plan.md`
- Vendoring procedure: `docs/howto/shared/vendoring.md`
- Role-scoped skills: `.agents/skills/` (compile via `py -3 skills/compile.py --repo . --role <role>`)
