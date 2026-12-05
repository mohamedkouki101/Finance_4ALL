/* Learn tab: lessons with a knowledge check and "practise in the lab", assessments, scenario catalogue. */
import { DIM, api, badge, catalog, formKey, go, h, showError, state, t, txt } from "./core.js";
import { askMentor, refreshNudges } from "./mentor.js";

const app = () => document.getElementById("app");
const backButton = () => h("button", { class: "quiet", onclick: () => go("learn") }, t().back);

function itemFieldset(item, index) {
  const fs = h("fieldset", {}, h("legend", {}, `${index + 1}. ${txt(item.prompt)}`));
  if (item.type === "single_choice") {
    for (const o of item.options) {
      fs.append(h("label", { class: "choice" }, h("input", { type: "radio", name: item.id, value: o.id, required: true }), h("span", {}, txt(o.text))));
    }
  } else {
    fs.append(h("input", { type: "text", name: item.id, inputmode: "decimal", required: true, autocomplete: "off" }));
  }
  return fs;
}

function itemFeedback(result, items) {
  return h("ul", { class: "rows" }, result.items.map((r) => {
    const item = items.find((i) => i.id === r.id);
    return h("li", {}, h("strong", { class: r.correct ? "" : "error" }, r.correct ? t().correct : t().wrong),
      h("span", {}, txt(item?.prompt)), h("span", { class: "muted" }, txt(r.explanation)));
  }));
}

function afterSubmitActions(result, extra = []) {
  const actions = h("div", { class: "form-actions" }, ...extra);
  if (result.correct < result.total) {
    actions.prepend(h("button", { type: "button", onclick: () => askMentor(t().explainMsg, { attempt_id: result.attempt_id, mode: "explain" }) }, t().explainMistakes));
  }
  return actions;
}

async function openLesson(id) {
  const lesson = await api(`/lessons/${id}`);
  const form = h("form", {}, lesson.check_items.map(itemFieldset),
    h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().check)));
  const out = h("div", { "aria-live": "polite" });
  const key = formKey();
  const practise = () => (lesson.try_scenario_id
    ? h("button", { type: "button", onclick: () => go("lab", { scenario: lesson.try_scenario_id }) }, t().practiseLab) : null);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const r = await api(`/lessons/${id}/check`, { method: "POST", body: { answers: Object.fromEntries(new FormData(form)) }, headers: { "Idempotency-Key": key } });
      out.replaceChildren(h("p", { class: "notice good" }, t().score(r.correct, r.total)), itemFeedback(r, lesson.check_items),
        afterSubmitActions(r, [practise()]));
      form.querySelector("button[type=submit]").disabled = true;
      refreshNudges();
    } catch (e) { showError(e, out); }
  });
  const tryIt = h("button", { type: "button", class: "primary", onclick: () => go("lab", { scenario: lesson.try_scenario_id }) }, t().ruleTry);
  app().replaceChildren(backButton(), h("h1", {}, txt(lesson.title)),
    h("article", { class: "rule-card" },
      h("p", { class: "rule-story" }, h("span", { class: "rule-tag" }, t().storyLabel), txt(lesson.story)),
      h("p", { class: "rule-line" }, h("span", { class: "rule-tag" }, t().ruleLabel), txt(lesson.rule)),
      h("div", { class: "form-actions" }, tryIt)),
    ...lesson.body.map((p) => h("p", {}, txt(p))), h("section", {}, form, out));
  app().focus();
}

async function startAssessment(formId) {
  const a = await api("/assessments", { method: "POST", body: { form: formId } });
  const form = h("form", {}, a.items.map(itemFieldset), h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().check)));
  const out = h("div", { "aria-live": "polite" });
  const key = formKey();
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const r = await api(`/assessments/${a.attempt_id}/submit`, { method: "POST", body: { answers: Object.fromEntries(new FormData(form)) }, headers: { "Idempotency-Key": key } });
      const table = h("table", {}, h("tbody", {}, Object.entries(r.by_dimension).map(([d, v]) =>
        h("tr", {}, h("th", {}, DIM[state.lang][d]), h("td", { class: "num" }, `${v.correct}/${v.total}`), h("td", { class: "num" }, `${v.pct}%`)))));
      out.replaceChildren(h("p", { class: "notice good" }, t().score(r.correct, r.total)), table, itemFeedback(r, a.items), afterSubmitActions(r));
      form.querySelector("button[type=submit]").disabled = true;
      refreshNudges();
    } catch (e) { showError(e, out); }
  });
  app().replaceChildren(backButton(), h("h1", {}, formId === "baseline_a" ? t().assessment : t().reassessment), form, out);
  app().focus();
}

const dataBadge = (label) => (label === "personal" ? badge("mine", t().mine) : badge("fictional", t().fictional));

export function scenarioRow(s) {
  return h("li", {}, h("h3", {}, txt(s.title)),
    h("p", {}, dataBadge(s.data_label), s.is_transfer ? badge("solo", t().solo) : null,
      h("span", { class: "muted small" }, s.dimensions.map((d) => DIM[state.lang][d]).join(", "))),
    h("div", { class: "actions" }, h("button", { onclick: () => go("lab", { scenario: s.id }) }, s.is_transfer ? t().tryChallenge : t().practiseLab)));
}

export async function renderLearn(params = {}) {
  if (params.lesson) return openLesson(params.lesson);
  if (params.assessment) return startAssessment(params.assessment);
  const next = await api("/assessments/next");
  app().append(h("h1", {}, t().learnTitle),
    h("p", {}, h("button", { class: "primary", onclick: () => go("learn", { assessment: next.form }) },
      next.kind === "baseline" ? t().takeAssessment : t().reassessment)));
  const lessons = h("ul", { class: "rows" }, catalog.lessons.map((l) => h("li", {},
    h("h3", {}, txt(l.title)), h("p", { class: "rule-line small" }, txt(l.rule)),
    h("div", { class: "actions" }, h("button", { onclick: () => go("learn", { lesson: l.id }) }, t().read),
      l.try_scenario_id ? h("button", { class: "quiet", onclick: () => go("lab", { scenario: l.try_scenario_id }) }, t().practiseLab) : null))));
  app().append(h("section", {}, h("h2", {}, t().lessons), lessons),
    h("section", {}, h("h2", {}, t().challenges), h("ul", { class: "rows" }, catalog.scenarios.filter((s) => s.is_transfer).map(scenarioRow))));
}
