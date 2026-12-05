/* Profile tab: five dimensions with their timeline, the report with evidence classes kept apart, the weekly
   self-report, the nudges switch and data deletion. */
import { DIM, STAGE, api, badge, formKey, h, money, rerender, renderStages, showError, state, t, titleOf, txt } from "./core.js";
import { refreshNudges, resetMentor } from "./mentor.js";

const app = () => document.getElementById("app");
const evBadge = (cls) => badge(`ev-${cls}`, t().evidence[cls]);

function list(items, render) {
  return items.length ? h("ul", { class: "rows" }, items.map(render)) : h("p", { class: "muted" }, t().nothingYet);
}

function reportSections(r) {
  const ev = r.evidence;
  const evidence = h("section", {}, h("h2", {}, t().evidenceTitle), h("ul", { class: "rows" },
    h("li", {}, evBadge("learning"), t().evLearning(ev.learning.lesson_checks_passed, ev.learning.assessments)),
    h("li", {}, evBadge("simulated"), t().evSimulated(ev.simulated.simulations, ev.simulated.passed)),
    h("li", {}, evBadge("self_reported"), t().evSelf(ev.self_reported.weeks)),
    h("li", {}, evBadge("platform"), ev.platform.consent ? t().evPlatform(ev.platform.months_with_data, ev.platform.months_with_positive_net) : t().evPlatformOff)));
  const learned = h("section", {}, h("h2", {}, t().learned, " ", evBadge("learning")),
    list(r.learned, (x) => h("li", {}, titleOf("lesson", x.lesson_id), h("small", { class: "muted" }, x.passed_on))));
  const challenges = h("section", {}, h("h2", {}, t().challengesDone, " ", evBadge("simulated")),
    list(r.challenges, (x) => h("li", {}, titleOf("scenario", x.scenario_id), h("small", { class: "muted" }, x.passed_on))));
  const dq = Object.entries(r.decision_quality);
  const quality = h("section", {}, h("h2", {}, t().decisionQuality, " ", evBadge("simulated")),
    list(dq, ([domain, q]) => h("li", {}, h("strong", {}, t().domains[domain] || domain), t().firstLatest(`${Math.round(q.first_score * 100)} %`, `${Math.round(q.latest_score * 100)} %`, q.attempts))));
  const needs = h("section", {}, h("h2", {}, t().needsWork),
    list(r.needs_work, (d) => h("li", {}, DIM[state.lang][d])));
  const next = h("section", {}, h("h2", {}, t().nextSteps),
    list(r.next, (x) => h("li", {}, titleOf(x.kind, x.target_id), h("small", { class: "muted" }, txt(x.reason)))));
  return [evidence, learned, challenges, quality, needs, next];
}

function checkinForm(reports) {
  const current = reports[0];
  const monday = (() => { const d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d.toISOString().slice(0, 10); })();
  const thisWeek = current && current.week_start === monday ? current.answers : {};
  const form = h("form", { class: "card" }, h("h2", {}, t().checkinTitle, " ", evBadge("self_reported")),
    h("p", { class: "muted small" }, t().checkinLead),
    Object.entries(t().checkin).map(([k, label]) => h("label", { class: "choice" },
      h("input", { type: "checkbox", name: k, checked: Boolean(thisWeek[k]) }), h("span", {}, label))),
    h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().save)));
  const note = h("p", { class: "muted small", "aria-live": "polite" });
  const key = formKey();
  form.append(note);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(form);
    const body = Object.fromEntries(Object.keys(t().checkin).map((k) => [k, fd.has(k)]));
    try { await api("/self-reports", { method: "POST", body, headers: { "Idempotency-Key": key } }); note.textContent = t().saved; } catch (e) { showError(e, form); }
  });
  const history = list(reports, (r) => h("li", {}, t().weekOf(r.week_start), " ",
    h("small", { class: "muted" }, Object.entries(r.answers).filter(([, v]) => v).map(([k]) => t().checkin[k]).join(" · ") || "–")));
  return [form, history];
}

function settings(me) {
  const toggle = h("label", { class: "consent" }, h("input", { type: "checkbox", checked: me.nudges_enabled, onchange: async (ev) => {
    try { await api("/me", { method: "PATCH", body: { nudges_enabled: ev.target.checked } }); refreshNudges(); } catch (e) { ev.target.checked = !ev.target.checked; showError(e); }
  } }), h("span", {}, t().nudgesToggle));
  const del = h("button", { type: "button", class: "danger", onclick: async () => {
    if (!window.confirm(t().deleteConfirm)) return;
    try { await api("/me/data", { method: "DELETE" }); resetMentor(); refreshNudges(); rerender(); window.alert(t().deleted); } catch (e) { showError(e); }
  } }, t().deleteData);
  return h("section", {}, h("h2", {}, t().settings), toggle, h("p", {}, del));
}

function growthSection(g, checks) {
  const sec = h("section", {}, h("h2", {}, t().growthTitle, " ", evBadge("simulated")));
  if (!g.seasons.length) sec.append(h("p", { class: "muted" }, t().noGrowth));
  for (const s of g.seasons) {
    const fmt = (k, v) => (v === null || v === undefined ? "–" : k === "lowest_balance" ? money(v)
      : k === "prediction_accuracy" ? `${Math.round(v * 100)} %` : String(v));
    sec.append(h("table", {}, h("caption", {}, `${txt(s.title)} · ${t().thenNow}`),
      h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", {}, t().firstRun), h("th", {}, t().latestRun))),
      h("tbody", {}, Object.keys(t().gm).map((k) => h("tr", {}, h("th", {}, t().gm[k]),
        h("td", { class: "num" }, fmt(k, s.first[k])), h("td", { class: "num" }, fmt(k, s.latest[k])))))));
  }
  if (g.patterns_gone.length) {
    sec.append(h("h3", {}, t().patternsGone), list(g.patterns_gone, (p) => h("li", {}, txt(p.text), h("small", { class: "muted" }, t().goneFor(p.absent_for_runs)))));
  }
  const conf = h("section", { class: "card" }, h("h2", {}, t().selfCheckTitle, " ", evBadge("self_reported")),
    h("p", { class: "muted small" }, txt(checks.note)));
  if (checks.due) {
    const form = h("form", {}, Object.entries(checks.statements).map(([k, st]) => h("fieldset", {}, h("legend", {}, txt(st)),
      h("div", { class: "scale" }, t().selfCheckScale.map((label, i) => h("label", { class: "choice" },
        h("input", { type: "radio", name: k, value: i + 1, required: true }), h("span", {}, label)))))),
      h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().save)));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const answers = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, Number(v)]));
      try { await api("/self-checks", { method: "POST", body: { answers } }); form.replaceWith(h("p", { class: "notice good" }, t().selfCheckDone)); } catch (e) { showError(e, form); }
    });
    conf.append(form);
  } else if (checks.entries.length) conf.append(h("p", { class: "muted small" }, t().selfCheckNext));
  conf.append(list(checks.entries.slice().reverse(), (e) => h("li", {}, h("small", { class: "muted" }, e.date), " ",
    Object.entries(e.answers).map(([k, v]) => `${txt(checks.statements[k])} ${v}/5`).join(" · "))));
  return [sec, conf];
}

export async function renderProfile() {
  app().append(h("h1", {}, t().profileTitle));
  const [me, progress, report, reports, checks] = await Promise.all([api("/me"), api("/progress"), api("/report"), api("/self-reports"), api("/self-checks")]);
  app().append(renderStages(progress.stages, progress));
  app().append(h("section", {}, h("h2", {}, t().timeline),
    list(progress.history.slice().reverse(), (x) => h("li", {}, h("strong", {}, DIM[state.lang][x.dimension]),
      `${STAGE[state.lang][x.from_stage]} → ${STAGE[state.lang][x.to_stage]}`, h("small", { class: "muted" }, x.changed_at.slice(0, 10))))));
  if (report.insufficient_data) app().append(h("p", { class: "notice" }, t().insufficient));
  app().append(...growthSection(report.growth_story, checks), ...reportSections(report), ...checkinForm(reports), h("p", { class: "notice small" }, txt(report.disclaimer)), settings(me));
}
