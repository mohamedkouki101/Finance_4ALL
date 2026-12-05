/* Journey tab: focus steps (learn -> practise -> explain -> challenge), other recommendations, nudges. */
import { DIM, STAGE, api, badge, go, h, renderStages, rerender, showError, state, t, titleOf, txt } from "./core.js";
import { nudgesMirror, openTarget } from "./mentor.js";

function openStep(step) {
  if (step.kind === "lesson") return go("learn", { lesson: step.target_id });
  return go("lab", { scenario: step.target_id, explain: step.kind === "explain" });
}

function stepRow(step) {
  const kindTitle = step.kind === "lesson" ? titleOf("lesson", step.target_id) : titleOf("scenario", step.target_id);
  const actionable = step.status === "current" || step.status === "available";
  return h("li", { class: `step ${step.status}` },
    h("span", { class: "step-kind" }, t().stepKinds[step.kind]),
    h("span", {}, kindTitle, " ", badge(`status-${step.status}`, t().stepStatus[step.status])),
    step.status === "locked" ? h("small", { class: "muted" }, t().lockedWhy) : null,
    actionable ? h("span", { class: "actions" },
      h("button", { class: step.status === "current" ? "primary" : "", onclick: () => openStep(step) }, t().go)) : null);
}

async function act(rec, action) {
  try {
    await api(`/recommendations/${rec.id}`, { method: "POST", body: action === "snooze" ? { action, snooze_days: 3 } : { action } });
    rerender();
  } catch (e) { showError(e); }
}

const SEASON_TITLES = {};
function titleOfSeason(id) { return SEASON_TITLES[id] ? txt(SEASON_TITLES[id]) : id; }

export async function renderJourney() {
  if (!Object.keys(SEASON_TITLES).length) {
    try { for (const s of await api("/seasons")) SEASON_TITLES[s.id] = s.title; } catch { /* titles fall back to ids */ }
  }
  const app = document.getElementById("app");
  app.append(h("h1", {}, t().journeyTitle), h("p", { class: "lead" }, t().journeyLead));
  const [me, journey, recos] = await Promise.all([api("/me"), api("/journey"), api("/recommendations")]);
  app.append(renderStages(me.stages));
  if (journey.season) {
    const s = journey.season;
    const label = s.status === "in_progress" ? t().resumeSeason : s.status === "completed" ? t().newRun : t().startSeason;
    app.append(h("section", { class: "card" }, h("h2", {}, t().yourSeason),
      h("p", {}, titleOfSeason(s.season_id)),
      h("button", { class: "primary", onclick: () => go("lab", s.status === "in_progress" ? { season_run: s.run_id } : { start_season: s.season_id }) }, label)));
  }

  const focus = h("section", {}, h("h2", {}, t().focusTitle));
  if (!journey.focus.length) focus.append(h("p", { class: "notice good" }, t().allMastered));
  for (const f of journey.focus) {
    focus.append(h("article", { class: "focus" },
      h("h3", {}, DIM[state.lang][f.dimension], " ", h("small", { class: "muted" }, STAGE[state.lang][f.stage])),
      h("ol", { class: "steps" }, f.steps.map(stepRow))));
  }
  app.append(focus, nudgesMirror());

  const list = h("ul", { class: "rows" }, recos.map((r) => h("li", {},
    h("h3", {}, titleOf(r.kind, r.target_id)),
    h("p", { class: "muted" }, `${t().why} ${txt(r.reason)}`),
    h("div", { class: "actions" },
      h("button", { class: "primary", onclick: () => openTarget(r.kind === "scenario" ? "scenario" : r.kind === "lesson" ? "lesson" : "assessment", r.target_id) }, t().start),
      h("button", { onclick: () => act(r, "snooze") }, t().later),
      h("button", { class: "quiet", onclick: () => act(r, "dismiss") }, t().ignore)))));
  app.append(h("section", {}, h("h2", {}, t().otherSteps), recos.length ? list : h("p", {}, t().noSteps)));
}
