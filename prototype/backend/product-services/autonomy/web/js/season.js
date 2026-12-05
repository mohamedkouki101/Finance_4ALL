/* Season in the Lab: a fictional 12-month story played month by month. Every number comes from the API (season
   engine); the UI never computes money. Checkpoint predictions are asked after choosing and before the reveal.
   Independent seasons: no hint, no mentor, no replay (the server refuses them anyway). */
import { api, applyChrome, badge, formKey, go, h, money, safeSet, showError, state, t, txt } from "./core.js";
import { askMentor, refreshNudges } from "./mentor.js";

const app = () => document.getElementById("app");
const runsKey = () => `aut.runs.${state.token}`;

function savedRuns() {
  try { return JSON.parse(localStorage.getItem(runsKey()) || "{}"); } catch { return {}; }
}
function rememberRun(seasonId, runId) {
  safeSet(runsKey(), JSON.stringify({ ...savedRuns(), [seasonId]: runId }));
}

/* ------------------------------------------------------------------ list (top of the Lab) */
export async function seasonsSection() {
  const [seasons, journey] = await Promise.all([api("/seasons"), api("/journey")]);
  const known = savedRuns();
  if (journey.season?.run_id) known[journey.season.season_id] = journey.season.run_id;
  const rows = seasons.map((s) => {
    const runId = known[s.id];
    return h("li", { class: "sn-card" },
      h("h3", {}, txt(s.title), " ", badge("fictional", t().seasonFictional), s.independent ? badge("solo", t().independentBadge) : null),
      h("p", { class: "muted" }, txt(s.persona), " · ", txt(s.place)),
      h("div", { class: "actions" },
        runId ? h("button", { onclick: () => go("lab", { season_run: runId }) }, t().resumeSeason) : null,
        h("button", { class: runId ? "" : "primary", onclick: () => go("lab", { start_season: s.id }) },
          runId ? t().newRun : t().startSeason)));
  });
  return h("section", {}, h("h2", {}, t().seasonsTitle), h("p", { class: "muted" }, t().seasonsLead), h("ul", { class: "rows" }, rows));
}

export async function startSeason(seasonId) {
  const run = await api(`/seasons/${seasonId}/runs`, { method: "POST", headers: { "Idempotency-Key": formKey() } });
  rememberRun(seasonId, run.run_id);
  return go("lab", { season_run: run.run_id });
}

/* ------------------------------------------------------------------ the run */
function timeline(view) {
  const cells = [];
  for (let m = 1; m <= 12; m += 1) {
    const st = view.past[m - 1];
    const cls = st ? (st.short_by > 0 ? "short" : "ok") : m === view.current_month ? "now" : "";
    cells.push(h("li", { class: `sn-cell ${cls}`, title: st ? `${txt(st.label)} · ${money(st.balance)}` : "" },
      h("span", { class: "sn-m" }, m), st ? h("span", { class: "sn-v" }, money(st.balance)) : null));
  }
  return h("ol", { class: "sn-timeline", "aria-label": t().seasonsTitle }, cells);
}

function kv(rows) {
  return h("dl", { class: "sn-kv" }, rows.filter(Boolean).flatMap(([k, v]) => [h("dt", {}, k), h("dd", { class: "num" }, v)]));
}

function outcome(result, prediction) {
  const s = result.state;
  return h("section", { class: "sn-outcome", "aria-live": "polite" },
    h("h3", {}, t().outcomeTitle),
    prediction ? h("p", { class: `notice ${prediction.correct ? "good" : ""}` }, prediction.correct ? t().predRight : t().predWrong) : null,
    h("p", { class: `notice ${s.short_by > 0 ? "bad" : "good"}` }, s.short_by > 0 ? t().shortBy(money(s.short_by)) : t().covered),
    kv([[t().balanceOut, money(s.balance)], [t().reserveOut, money(s.reserve)],
        s.set_aside_applied ? [t().setAsideApplied, money(s.set_aside_applied)] : null,
        s.reserve_drawn ? [t().reserveUsed, money(s.reserve_drawn)] : null,
        s.family_debt ? [t().familyDebt, money(s.family_debt)] : null]),
    h("p", {}, h("strong", {}, t().whyMatters, " : "), txt(result.why)),
    result.completed ? null : h("div", { class: "form-actions" },
      h("button", { class: "primary", onclick: () => go("lab", { season_run: result.run.run_id }) }, t().nextMonth)));
}

function predictionPanel(question, onAnswer) {
  const panel = h("div", { class: "notice sn-predict" }, h("p", {}, h("strong", {}, t().predictTitle)), h("p", {}, txt(question)));
  const buttons = [["yes", t().yes], ["no", t().no], [null, t().skip]].map(([value, label]) =>
    h("button", { type: "button", class: value ? "" : "quiet", onclick: () => { buttons.forEach((b) => { b.disabled = true; }); onAnswer(value); } }, label));
  panel.append(h("div", { class: "form-actions" }, ...buttons));
  return panel;
}

function monthForm(view) {
  const card = view.current_card;
  const m = card.month;
  // The mentor marks a month assisted only while its card is the one shown; after the reveal, shownMonth stays m
  // (already played), so a reflect question does not mark the next, unseen month.
  if (state.openSeason) state.openSeason.shownMonth = m;
  const form = h("form", { class: "sn-month" },
    h("h2", {}, t().monthCard(m, txt(card.label))),
    kv([[t().income, money(card.income)], [t().costs, `${money(card.fixed_costs)} + ${money(card.essentials)}`],
        [t().balanceIn, money(card.balance)], [t().reserveIn, money(card.reserve)],
        card.scheduled_due ? [t().instalments, money(card.scheduled_due)] : null,
        card.family_debt ? [t().familyDebt, money(card.family_debt)] : null]),
    h("p", { class: "lead" }, txt(card.event.text)),
    h("fieldset", {}, h("legend", {}, t().chooseOption), card.event.options.map((o) =>
      h("label", { class: "choice" }, h("input", { type: "radio", name: "option_id", value: o.id, required: true }), h("span", {}, txt(o.text))))),
    h("label", { class: "amount" }, h("span", {}, t().setAsideLabel),
      h("input", { type: "text", name: "set_aside", inputmode: "decimal", value: "0", autocomplete: "off", size: 8 })),
    h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().playMonth),
      card.hints_available ? h("button", { type: "button", onclick: () => hint(view, form) }, t().hintBtn) : null,
      card.mentor_allowed ? h("button", { type: "button", class: "quiet",
        onclick: () => askMentor(t().mentorSeasonMsg, { season_run_id: view.run_id, mode: "hint" }) }, t().askMentorSeason) : null));
  const out = h("div", {});
  const key = formKey();
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(form);
    const body = { option_id: fd.get("option_id"), set_aside: String(fd.get("set_aside") || "0").trim() || "0" };
    const play = async (prediction) => {
      try {
        const r = await api(`/season-runs/${view.run_id}/months/${m}`, { method: "POST", body, headers: { "Idempotency-Key": key } });
        form.querySelectorAll("input, button").forEach((x) => { x.disabled = true; });
        out.replaceChildren(outcome(r, prediction));
        if (r.completed) out.append(debrief(r.run));
        refreshNudges();
      } catch (e) { showError(e, out); }
    };
    if (!card.checkpoint) return play(null);
    form.querySelector("button[type=submit]").disabled = true;
    out.replaceChildren(predictionPanel(card.checkpoint.question, async (answer) => {
      if (!answer) return play(null);
      try {
        const p = await api(`/season-runs/${view.run_id}/predictions`, { method: "POST", body: { month: m, ...body, answer } });
        return play(p);
      } catch (e) { showError(e, out); form.querySelector("button[type=submit]").disabled = false; return null; }
    }));
  });
  return [form, out];
}

async function hint(view, form) {
  try {
    const r = await api(`/season-runs/${view.run_id}/hint`, { method: "POST" });
    form.append(h("p", { class: "notice" }, txt(r.hint)));
  } catch (e) { showError(e, form); }
}

function debrief(view) {
  const d = view.debrief;
  const box = h("section", { class: "card sn-debrief" }, h("h2", {}, t().debriefTitle2),
    h("ul", { class: "rows" },
      h("li", {}, t().lowestMonth(d.lowest_month, money(d.lowest_balance))),
      h("li", {}, t().shortMonths(d.shortfall_months)),
      h("li", {}, t().absorbed(d.events_absorbed)),
      h("li", {}, t().reserveEnd(money(d.reserve_end)))));
  if (d.patterns.length) {
    box.append(h("h3", {}, t().patterns), h("ul", { class: "rows" }, d.patterns.map((p) => h("li", {}, txt(p.text),
      h("div", { class: "actions" }, h("button", { class: "quiet", onclick: () => go("learn", { lesson: p.rule_lesson_id }) }, t().readRule))))));
  }
  const actions = h("div", { class: "form-actions" });
  if (!view.independent) {
    actions.append(
      h("button", { onclick: () => askMentor(t().discussMsg, { season_run_id: view.run_id, mode: "reflect" }) }, t().discussMentor),
      h("button", { class: "primary", onclick: () => go("lab", { season_run: view.run_id, replay: d.weakest_month }) }, t().replayFrom(d.weakest_month)));
  }
  box.append(actions);
  return box;
}

/* ------------------------------------------------------------------ replay: two timelines, nothing saved */
function replayView(view, fromMonth) {
  const start = h("select", { name: "from" }, view.past.map((p) => h("option", { value: p.month, selected: p.month === fromMonth }, `${p.month} · ${txt(p.label)}`)));
  const rows = h("div", {});
  const out = h("div", { "aria-live": "polite" });
  const seasonMonths = view.past;
  const renderRows = () => {
    const n = Number(start.value);
    rows.replaceChildren(...seasonMonths.filter((p) => p.month >= n).map((p) => h("fieldset", { class: "sn-replay-row" },
      h("legend", {}, `${p.month} · ${txt(p.label)}`),
      h("select", { name: `o${p.month}` }, p.options.map((o) => h("option", { value: o.id, selected: o.id === p.option_id }, txt(o.text)))),
      h("label", { class: "amount" }, h("span", {}, t().setAsideLabel),
        h("input", { type: "text", name: `s${p.month}`, inputmode: "decimal", value: p.set_aside_dt, size: 8 })))));
  };
  start.addEventListener("change", renderRows);
  renderRows();
  const form = h("form", {}, h("label", {}, t().replayStart, " ", start), rows,
    h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().replayRun)));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const n = Number(start.value);
    const fd = new FormData(form);
    const decisions = seasonMonths.filter((p) => p.month >= n).map((p) => ({ option_id: fd.get(`o${p.month}`), set_aside: String(fd.get(`s${p.month}`) || "0") }));
    try {
      const r = await api("/lab/season-replay", { method: "POST", body: { run_id: view.run_id, from_month: n, decisions } });
      out.replaceChildren(twoTimelines(r));
    } catch (e) { showError(e, out); }
  });
  return [h("h2", {}, t().replayTitle), form, out];
}

function twoTimelines(r) {
  const [a, b] = r.highlight.values;
  const better = b > a ? 1 : a > b ? 0 : null;
  const row = (st) => (st ? [money(st.balance), money(st.reserve), st.short_by > 0 ? t().missing(money(st.short_by)) : "✓"] : ["–", "–", ""]);
  const months = Math.max(r.original.months.length, r.replay.months.length);
  const body = [];
  for (let i = 0; i < months; i += 1) {
    const o = row(r.original.months[i]), n = row(r.replay.months[i]);
    body.push(h("tr", { class: i + 1 >= r.from_month ? "" : "muted" }, h("th", {}, i + 1),
      h("td", { class: "num" }, o[0]), h("td", { class: "num" }, o[1]), h("td", { class: "small" }, o[2]),
      h("td", { class: "num" }, n[0]), h("td", { class: "num" }, n[1]), h("td", { class: "small" }, n[2])));
  }
  return h("div", { class: "sn-two" },
    h("table", { class: "sn-table" }, h("thead", {},
      h("tr", {}, h("th", {}, ""), h("th", { colspan: 3 }, t().original), h("th", { colspan: 3 }, t().replay)),
      h("tr", { class: "small" }, h("th", {}, ""), ...[0, 1].flatMap(() => [h("th", {}, t().balanceOut), h("th", {}, t().reserveOut), h("th", {}, "")]))),
      h("tbody", {}, body),
      h("tfoot", {}, h("tr", {}, h("th", {}, t().lowestBalance),
        h("td", { colspan: 3, class: better === 0 ? "num best" : "num" }, money(a)),
        h("td", { colspan: 3, class: better === 1 ? "num best" : "num" }, money(b))))));
}

export async function renderSeason(runId, params = {}) {
  let view;
  try { view = await api(`/season-runs/${runId}`); } catch (e) {
    if (e.status === 404) { safeSet(runsKey(), "{}"); return go("lab"); }
    throw e;
  }
  rememberRun(view.season_id, view.run_id);
  state.openSeason = { id: view.run_id, mentorAllowed: !view.independent };
  applyChrome();
  app().append(...[h("button", { class: "quiet", onclick: () => go("lab") }, t().back),
    h("h1", {}, txt(view.title), " ", badge("fictional", t().seasonFictional), view.independent ? badge("solo", t().independentBadge) : null),
    h("p", { class: "muted" }, txt(view.persona)),
    view.independent ? h("p", { class: "notice solo" }, t().soloNote) : null,
    timeline(view)].filter(Boolean));
  if (params.replay && !view.independent) return app().append(...replayView(view, Number(params.replay)));
  if (view.status === "completed") return app().append(debrief(view));
  if (view.season_updated) return app().append(h("p", { class: "notice" }, t().error));
  app().append(...monthForm(view));
  return null;
}
