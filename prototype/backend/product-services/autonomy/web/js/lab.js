/* Lab tab: run a scenario's simulator live (nothing saved), compare up to 3 options, trigger surprise events,
   explain the decision in your own words, submit, then ask the mentor about mistakes or the explanation.
   Independent challenges get no preview, no compare and no mentor (the server refuses them anyway). */
import { api, applyChrome, badge, catalog, formKey, go, h, money, showError, state, t, txt } from "./core.js";
import { askMentor, refreshNudges } from "./mentor.js";
import { scenarioRow } from "./learn.js";
import { renderSeason, seasonsSection, startSeason } from "./season.js";

const app = () => document.getElementById("app");
const PREVIEW_DELAY_MS = 250;
const MAX_COMPARE = 3;
const MONEY_METRICS = new Set(["min_balance", "total_cost", "left_over", "total_paid"]);

const dataBadge = (label) => (label === "personal" ? badge("mine", t().mine) : badge("fictional", t().fictional));

/* ---------------------------------------------------------------- outputs (preview and result) */
function seasonStrip(o) {
  const b = o.balances;
  const max = Math.max(0, ...b), min = Math.min(0, ...b);
  const span = max - min || 1;
  const ground = (max / span) * 100;
  const grid = h("div", { class: "season-grid", role: "img", style: `--months:${b.length};--ground:${ground}%`,
    "aria-label": b.map((v, i) => `${i + 1}: ${money(v)}`).join(", ") });
  const labels = h("div", { class: "month-labels", style: `--months:${b.length}`, "aria-hidden": "true" });
  b.forEach((v, i) => {
    const first = o.first_shortfall_month === i + 1;
    const pct = (Math.abs(v) / span) * 100;
    grid.append(h("div", { class: `month${first ? " first" : ""}`, title: `${i + 1}: ${money(v)}` },
      v >= 0 ? h("span", { class: "bar-up", style: `height:${pct}%` }) : h("span", { class: "bar-down", style: `height:${pct}%` })));
    labels.append(h("span", { class: first ? "first" : "" }, i + 1));
  });
  const caption = h("p", { class: `season-caption${o.first_shortfall_month ? "" : " ok"}` },
    h("strong", {}, o.first_shortfall_month ? t().shortfall(o.first_shortfall_month) : t().noShortfall), " ",
    t().safe(money(o.max_safe_monthly_spend)));
  return h("div", { class: "season" }, grid, labels, caption);
}

function kvTable(rows) {
  return h("table", {}, h("tbody", {}, rows.map(([k, v]) => h("tr", {}, h("th", {}, k), h("td", { class: "num" }, v)))));
}

export function renderOutputs(engine, o, sim) {
  if (engine === "income_smoothing") return seasonStrip(o);
  if (engine === "loan_comparison") {
    return h("table", {}, h("thead", {}, h("tr", {}, [t().offer, t().monthly, t().totalRepaid, t().totalCost].map((x) => h("th", {}, x)))),
      h("tbody", {}, o.offers.map((x) => h("tr", { class: x.id === o.cheapest_offer_id ? "best" : "" },
        h("td", {}, x.id, x.id === o.cheapest_offer_id ? ` (${t().cheapest})` : "", x.id === o.chosen_offer_id ? ` · ${t().yourChoice}` : ""),
        h("td", { class: "num" }, money(x.monthly_payment)), h("td", { class: "num" }, money(x.total_repaid)), h("td", { class: "num" }, money(x.total_cost))))));
  }
  if (engine === "scam_spotting") {
    const opts = Object.values(sim.decision_schema)[0].options;
    const label = (id) => txt(opts.find((x) => x.id === id)?.text) || id;
    return kvTable([[t().found, o.found], [t().missed, o.missed], [t().falseAlarms, o.false_alarms]]
      .map(([k, v]) => [`${k} (${v.length})`, v.map(label).join(" ; ") || "–"]));
  }
  if (engine === "goal_projection") {
    const g = t().goal[o.status];
    return h("p", { class: "season-caption" }, typeof g === "function" ? g(o.months_needed) : g);
  }
  if (engine === "budget_plan") {
    const b = t().budget;
    return kvTable([[b.monthly_income, money(o.monthly_income)], [b.fixed_costs, money(o.fixed_costs)], [b.planned, money(o.planned)],
      [b.left_over, money(o.left_over)], [b.savings_share_pct, `${o.savings_share_pct} %`],
      ...(o.over_budget_by ? [[b.over_budget_by, money(o.over_budget_by)]] : [])]);
  }
  if (engine === "purchase_options") {
    const p = t().purchase;
    return h("table", {}, h("thead", {}, h("tr", {}, ["", p.total_paid, p.months_until_owned, p.buffer_left].map((x) => h("th", {}, x)))),
      h("tbody", {}, Object.entries(o.options).map(([id, x]) => h("tr", { class: id === o.cheapest_safe ? "best" : "" },
        h("td", {}, p[id], id === o.cheapest_safe ? ` (${p.cheapestSafe})` : "", id === o.chosen ? ` · ${t().yourChoice}` : ""),
        h("td", { class: "num" }, money(x.total_paid)), h("td", { class: "num" }, x.months_until_owned ?? p.never),
        h("td", { class: "num" }, money(x.buffer_left))))));
  }
  return h("pre", {}, JSON.stringify(o, null, 2));
}

function metricText(metric, value) {
  if (value === null || value === undefined) return "–";
  if (MONEY_METRICS.has(metric)) return money(value);
  if (metric === "score_pct") return `${value} %`;
  return String(value);
}

/* ---------------------------------------------------------------- simulation view */
function collectDecisions(form, sim) {
  const fd = new FormData(form);
  const decisions = {};
  let complete = true;
  for (const [name, f] of Object.entries(sim.decision_schema)) {
    const value = f.type === "multi" ? fd.getAll(name) : fd.get(name);
    if (f.type !== "multi" && (value === null || String(value).trim() === "")) complete = false;
    decisions[name] = value;
  }
  return { decisions, complete, events: fd.getAll("__event") };
}

function decisionSummary(sim, decisions) {
  return Object.entries(sim.decision_schema).map(([name, f]) => {
    const v = decisions[name];
    if (f.type === "amount") return `${v} DT`;
    const ids = Array.isArray(v) ? v : [v];
    return ids.map((id) => txt(f.options.find((o) => o.id === id)?.text) || id).join(", ");
  }).join(" · ");
}

function renderSimulation(sim, params) {
  state.openSim = { id: sim.simulation_id, mentorAllowed: sim.mentor_allowed };
  applyChrome();
  const lab = !sim.is_transfer;
  const head = [h("button", { class: "quiet", onclick: () => go("lab") }, t().back), h("h1", {}, txt(sim.title)),
    h("p", {}, dataBadge(sim.data_label), sim.is_transfer ? badge("solo", t().solo) : null),
    h("p", { class: "lead" }, txt(sim.context))];
  if (!lab) head.push(h("p", { class: "notice solo" }, t().soloNote));

  if (sim.inputs_required?.length) {
    const form = h("form", {}, h("fieldset", {}, h("legend", {}, t().inputs), h("p", { class: "muted small" }, t().inputsHelp),
      sim.inputs_required.map((n) => h("label", { class: "amount" }, h("span", {}, n),
        h("input", { type: "text", name: n, inputmode: "decimal", required: true, placeholder: "0.000" }), h("span", {}, "DT")))),
      h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().start)));
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      go("lab", { ...params, inputs: Object.fromEntries(new FormData(form)) });
    });
    app().replaceChildren(...head, form);
    return;
  }

  const form = h("form", {});
  for (const [name, f] of Object.entries(sim.decision_schema)) {
    const fs = h("fieldset", {}, h("legend", {}, txt(f.label)));
    if (f.type === "amount") fs.append(h("label", { class: "amount" }, h("input", { type: "text", name, inputmode: "decimal", required: true, placeholder: "0.000" }), h("span", {}, t().perMonth)));
    else for (const o of f.options) fs.append(h("label", { class: "choice" },
      h("input", { type: f.type === "multi" ? "checkbox" : "radio", name, value: o.id, required: f.type === "choice" }), h("span", {}, txt(o.text))));
    form.append(fs);
  }
  if (sim.events?.length) {
    form.append(h("fieldset", {}, h("legend", {}, t().events), sim.events.map((e) => h("label", { class: "choice" },
      h("input", { type: "checkbox", name: "__event", value: e.id }),
      h("span", {}, txt(e.text), " ", h("small", { class: "muted" }, t().eventLine(e.month, money(e.amount))))))));
  }

  // Live preview and comparison (practice only).
  const previewBox = h("section", { class: "preview", "aria-live": "polite" });
  const compareBox = h("section", { class: "compare" });
  const options = [];
  const personalId = sim.personal ? { simulation_id: sim.simulation_id } : {};
  let timer = null, seq = 0;
  async function runPreview() {
    const { decisions, complete, events } = collectDecisions(form, sim);
    if (!complete) { previewBox.replaceChildren(h("h2", {}, t().preview), h("p", { class: "muted" }, t().previewEmpty)); return; }
    if (!prediction.revealed) { previewBox.replaceChildren(h("h2", {}, t().preview), h("p", { class: "muted" }, t().previewAfterPredict)); return; }
    const mine = ++seq;
    try {
      const r = await api("/lab/preview", { method: "POST", body: { scenario_id: sim.scenario_id, decisions, event_ids: events, ...personalId } });
      if (mine !== seq) return; // a newer preview is on its way
      previewBox.replaceChildren(h("h2", {}, t().preview),
        h("p", { class: `notice ${r.engine_ok ? "good" : "bad"}` }, r.engine_ok ? t().previewOk : t().previewKo),
        renderOutputs(r.engine, r.outputs, sim));
    } catch (e) {
      if (mine === seq) previewBox.replaceChildren(h("h2", {}, t().preview), h("p", { class: "muted" }, e.message));
    }
  }
  async function renderCompare() {
    const rows = [h("h2", {}, t().compareTitle)];
    const { complete } = collectDecisions(form, sim);
    const addBtn = h("button", { type: "button", onclick: () => {
      const { decisions, complete: ok } = collectDecisions(form, sim);
      if (ok && options.length < MAX_COMPARE) { options.push(decisions); renderCompare(); }
    } }, t().compareAdd);
    addBtn.disabled = !complete || options.length >= MAX_COMPARE;
    const clearBtn = h("button", { type: "button", class: "quiet", onclick: () => { options.length = 0; renderCompare(); } }, t().compareClear);
    rows.push(h("div", { class: "form-actions" }, addBtn, options.length ? clearBtn : null));
    if (options.length < 2) {
      rows.push(h("p", { class: "muted small" }, t().compareHint),
        options.length ? h("p", {}, `${t().option(1)} : ${decisionSummary(sim, options[0])}`) : null);
    } else {
      try {
        const { events } = collectDecisions(form, sim);
        const r = await api("/lab/compare", { method: "POST", body: { scenario_id: sim.scenario_id, options, event_ids: events, ...personalId } });
        const hl = r.highlights[0];
        rows.push(h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", {}, ""), h("th", {}, t().metrics[hl.metric] || hl.metric))),
          h("tbody", {}, r.results.map((res, i) => h("tr", { class: i === hl.best_index ? "best" : "" },
            h("th", {}, t().option(i + 1), i === hl.best_index ? ` (${t().best})` : ""),
            h("td", {}, decisionSummary(sim, options[i])), h("td", { class: "num" }, metricText(hl.metric, hl.values[i])))))));
      } catch (e) { rows.push(h("p", { class: "error" }, e.message)); }
    }
    compareBox.replaceChildren(...rows.filter(Boolean));
  }
  if (lab) {
    form.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => { runPreview(); renderCompare(); }, PREVIEW_DELAY_MS);
    });
  }

  // "Predict, then run": asked after the decision, before the preview/result; locked once the preview shows.
  const prediction = { revealed: !sim.prediction, answer: null, box: null };
  if (sim.prediction) {
    const lock = () => {
      prediction.revealed = true;
      prediction.box.querySelectorAll("input, button").forEach((x) => { x.disabled = true; });
      if (lab) runPreview();
    };
    const field = sim.prediction.kind === "engine_passed"
      ? h("div", { class: "form-actions" }, [["yes", t().yes], ["no", t().no]].map(([v, label]) =>
        h("label", { class: "choice" }, h("input", { type: "radio", name: "__prediction", value: v,
          onchange: () => { prediction.answer = v; } }), h("span", {}, label))))
      : h("label", { class: "amount" }, h("span", {}, t().predMonth),
        h("input", { type: "number", name: "__prediction", min: 0, max: 12, step: 1, inputmode: "numeric",
          oninput: (ev) => { prediction.answer = ev.target.value === "" ? null : Number(ev.target.value); } }));
    prediction.box = h("fieldset", { class: "notice sn-predict" }, h("legend", {}, t().predictTitle),
      h("p", {}, txt(sim.prediction.question)), field,
      h("div", { class: "form-actions" },
        h("button", { type: "button", onclick: () => { if (prediction.answer !== null) lock(); } }, t().predLock),
        h("button", { type: "button", class: "quiet", onclick: () => { prediction.answer = null; lock(); } }, t().skip)));
    form.append(prediction.box);
  }

  form.append(h("fieldset", {}, h("legend", {}, t().reasons),
    sim.reasons.map((r) => h("label", { class: "choice" }, h("input", { type: "checkbox", name: "__reason", value: r.id }), h("span", {}, txt(r.text))))));
  const explanation = h("textarea", { name: "__explanation", rows: 3, maxlength: 600, id: "lab-explanation" });
  form.append(h("fieldset", {}, h("legend", {}, h("label", { for: "lab-explanation" }, t().explanation)), explanation));

  const hintBox = h("div", { "aria-live": "polite" });
  const actions = h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().submitDecision));
  if (lab && sim.hints_available) {
    let left = sim.hints_available - sim.hints_used;
    const hintBtn = h("button", { type: "button" }, `${t().hint} (${t().hintsLeft(left)})`);
    hintBtn.disabled = left <= 0;
    hintBtn.addEventListener("click", async () => {
      try {
        const r = await api(`/simulations/${sim.simulation_id}/hint`, { method: "POST" });
        left = sim.hints_available - r.hints_used;
        hintBox.append(h("p", { class: "notice" }, txt(r.hint)));
        hintBtn.textContent = left > 0 ? `${t().hint} (${t().hintsLeft(left)})` : t().noHints;
        hintBtn.disabled = left <= 0;
      } catch (e) { showError(e, hintBox); }
    });
    actions.append(hintBtn);
  }
  form.append(hintBox, actions);

  const out = h("div", { "aria-live": "polite" });
  const key = formKey();
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const { decisions, events } = collectDecisions(form, sim);
    const fd = new FormData(form);
    const text = String(fd.get("__explanation") || "").trim();
    try {
      const r = await api(`/simulations/${sim.simulation_id}/submit`, { method: "POST",
        body: { decisions, reason_ids: fd.getAll("__reason"), event_ids: events, ...(text ? { explanation: text } : {}),
          ...(prediction.answer !== null ? { prediction_answer: prediction.answer } : {}) },
        headers: { "Idempotency-Key": key } });
      out.replaceChildren(renderResult(r, sim));
      form.querySelectorAll("button, input, textarea").forEach((b) => (b.disabled = true));
      out.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
      refreshNudges();
    } catch (e) { showError(e, out); }
  });

  app().replaceChildren(...head, form, ...(lab ? [previewBox, compareBox] : []), out);
  if (lab) { runPreview(); renderCompare(); }
  if (params.explain) explanation.focus(); else app().focus();
}

function renderResult(r, sim) {
  const parts = [h("h2", {}, r.passed ? t().passed : t().failed),
    r.prediction ? h("p", {}, h("strong", {}, r.prediction.correct ? t().predRight : t().predWrong)) : null,
    renderOutputs(r.engine, r.outputs, sim)].filter(Boolean);
  if (r.reason_feedback?.length) {
    const reasons = Object.fromEntries(sim.reasons.map((x) => [x.id, x.text]));
    parts.push(h("ul", { class: "rows" }, r.reason_feedback.map((f) =>
      h("li", {}, h("span", {}, txt(reasons[f.id])), h("span", { class: f.helpful ? "muted" : "error" }, f.helpful ? t().helpful : t().notHelpful)))));
  }
  if (sim.mentor_allowed) {
    const ctx = { attempt_id: r.attempt_id, simulation_id: r.simulation_id };
    const mistakes = !r.passed || r.reason_feedback?.some((f) => !f.helpful);
    parts.push(h("div", { class: "form-actions" },
      mistakes ? h("button", { type: "button", onclick: () => askMentor(t().explainMsg, { ...ctx, mode: "explain" }) }, t().explainMistakes) : null,
      r.explanation ? h("button", { type: "button", onclick: () => askMentor(t().commentMsg, { ...ctx, mode: "reflect" }) }, t().commentExplanation) : null));
  }
  return h("section", { class: `notice ${r.passed ? "good" : "bad"}` }, parts);
}

export async function renderLab(params = {}) {
  if (params.start_season) return startSeason(params.start_season);
  if (params.season_run) return renderSeason(params.season_run, params);
  if (params.scenario) {
    const body = { scenario_id: params.scenario, ...(params.inputs ? { inputs: params.inputs } : {}), ...(params.goal ? { goal_id: params.goal } : {}) };
    const sim = await api("/simulations", { method: "POST", body });
    return renderSimulation(sim, params);
  }
  app().append(h("h1", {}, t().labTitle), h("p", { class: "lead" }, t().labLead), await seasonsSection(),
    h("section", {}, h("h2", {}, t().scenarios), h("ul", { class: "rows" }, catalog.scenarios.filter((s) => !s.is_transfer).map(scenarioRow))),
    h("section", {}, h("h2", {}, t().challenges), h("ul", { class: "rows" }, catalog.scenarios.filter((s) => s.is_transfer).map(scenarioRow))));
}
