# AUTONOMY complete: design (approved 2026-12-05)

## Intent
Ship the full Financial Education + Impact & Autonomy experience (all 10 services of the product vision) inside
the `autonomy` module, **without depending on any teammate**, and make every service testable in the demo app
(`localhost:8005/autonomy-demo`). Users should feel the platform builds their capability: LEARN → PRACTICE →
UNDERSTAND → IMPROVE → BECOME AUTONOMOUS.

## Decisions taken with the product owner
- Build services 2 (daily debrief), 6 (spending insights) and 7 (savings goals) ourselves, although they were
  first assigned to a teammate. Expect overlap at merge; our versions live under `/api/v1/autonomy/*` and are
  self-contained so either side can give way.
- No real wallet data: **synthetic, labelled "simulated" wallet histories** generated in code for demo personas
  (Baya: seasonal farm worker, Kairouan; Amine: small producer; Nour: new user with no history). They are not
  stored as a ledger and no balance is ever stored. One `WalletSource` seam lets real data (Fineract) plug in
  later.
- Everything reachable from the demo UI. Tabs: Journey · Learn · Lab · My money · Goals · Profile & report.
  The mentor panel stays on every tab.

## Goals
1. **Mentor sees results**: item-level answers, mistakes, simulation outcomes, spending summaries, debriefs,
   goals; explains mistakes after a submit; adapts wording to the user's stage per dimension.
2. **Real lab**: live recompute without saving, compare up to 3 options, surprise events, own-words
   explanation with mentor feedback (score stays rule-based).
3. **More learning**: lessons for budgeting, saving, interest, debt, financial security (emergency fund),
   fraud, planning, understanding my spending; each with a check and a linked lab exercise.
4. **New scenarios**: monthly budget, unexpected expense, purchase decision, first seasonal income.
5. **My money**: categorized spending (rule-based, correctable, `uncategorized` allowed), weekly/monthly
   summaries with change vs previous period, actual vs estimate vs missing data kept apart.
6. **Daily debrief**: deterministic observations for a day, one learning link, a non-judgmental suggestion.
7. **Savings goals**: create/edit goals, record self-reported amounts set aside (never moves money),
   milestones, projection, "explore in the lab" with the goal's numbers.
8. **Profile**: five dimensions with stage timeline.
9. **Report**: learned / skills / challenges / decision quality over time / needs work / next, with four
   evidence classes kept apart: learning, simulated performance, self-reported behaviour, platform data
   (simulated in the demo).
10. **Journey**: adaptive steps per focus dimension (lesson → lab → explain → independent challenge), driven
    by evidence and, with consent, by wallet signals.
11. **Proactive but controlled mentor**: deterministic nudges (explain mistakes, debrief ready, milestone,
    ready for challenge), dismissible, with an on/off preference.

## Non-goals / anti-goals
- No real money movement, no real transactions, no credit offers, no shaming, no salary-as-default.
- The LLM never computes numbers, never grades, never writes learning records.
- Spending data goes to the LLM only with both consents (`aut.personalize.spending_summary` and
  `aut.ai_mentor.external_llm`) and only as aggregates.
- No new infrastructure (no queue, cache, broker); no new runtime dependency.

## Constraints (carry over)
CLAUDE.md rules; integer millimes; ids only in logs; user id from auth only; other users' resources → 404;
idempotency keys on retryable writes; FR/AR content, Derja experimental for mentor and UI chrome.

## Approach
Extend the existing module (chosen) rather than a second module or a separate front end: the module already
owns auth, consent, content, engines, evidence and the mentor; new services reuse them, and one demo app keeps
testing simple. The demo JS is split into ES modules per tab to stay maintainable. Alternatives rejected: a
separate "money" module (duplicates auth/consent, more merge surface); a framework front end (build step, new
dependency, no gain for a demo).

## Left to the builder
Exact category rules and synthetic transaction mix (must cover CLAUDE.md §8 cases), content wording,
nudge thresholds, UI layout within the existing visual language (season strip stays the signature element).
