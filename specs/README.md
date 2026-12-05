# specs/ — Spec-Driven Development (SDD)

We are 5 people. To avoid broken merges, **no code is written before a spec exists**.

## The constitution (read before any work)

| Folder | File | Answers |
|---|---|---|
| `mission/` | [mission.md](mission/mission.md) | **Why** and **for whom** — barriers, dimensions, what we never do |
| `techstack/` | [tech-stack.md](techstack/tech-stack.md) | **How** — layers, boundaries, API rules, git workflow |
| `roadmap/` | [roadmap.md](roadmap/roadmap.md) | **What, in which order** — items, dependencies, owners, status |

`CLAUDE.md` at the repo root holds the full detailed rules; these three files are the team summary. If they disagree, raise it and fix one of them in a PR.

## Workflow for every feature

1. **Claim** a roadmap item: write your name in *Owner*, set status `in-progress`, push to `main` via a tiny PR.
2. **Spec** it: create `specs/features/<item>-<name>.md` with — barrier/dimension · owning layer · data and source · API contract · security/consent/failure handling · tests.
3. **Review** the spec with at least one teammate (especially whoever owns a layer you touch).
4. **Build** on branch `feature/<name>`, following the spec. If the spec must change, change it in the same PR.
5. **PR** → tests pass, docs and `.env.example` updated, one approval → merge. Set status `done` in the roadmap.

Changing `mission/` or `techstack/` needs team agreement.
