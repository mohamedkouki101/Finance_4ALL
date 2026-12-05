/* Goals tab: create goals, record what you set aside (self-reported, never a money movement), milestones,
   projection for a monthly plan, a labelled estimate suggestion, and "explore in the lab". */
import { SCOPES, api, badge, dt, formKey, go, h, rerender, showError, t } from "./core.js";
import { refreshNudges } from "./mentor.js";

const app = () => document.getElementById("app");

function createForm() {
  const key = formKey();
  const form = h("form", { class: "card" }, h("h2", {}, t().newGoal),
    h("label", { class: "field" }, h("span", {}, t().goalLabel), h("input", { type: "text", name: "label", required: true, maxlength: 60 })),
    h("label", { class: "field" }, h("span", {}, t().goalTarget), h("input", { type: "text", name: "target", required: true, inputmode: "decimal", placeholder: "0.000" })),
    h("label", { class: "field" }, h("span", {}, t().goalDate), h("input", { type: "date", name: "target_date" })),
    h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().create)));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = Object.fromEntries(new FormData(form));
    const body = { label: fd.label.trim(), target: fd.target.trim(), ...(fd.target_date ? { target_date: fd.target_date } : {}) };
    try {
      await api("/goals", { method: "POST", body, headers: { "Idempotency-Key": key } });
      rerender();
    } catch (e) { showError(e, form); }
  });
  return form;
}

function progressBar(g) {
  return h("div", { class: "goal-bar", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(g.progress_pct) },
    h("span", { class: "fill", style: `width:${g.progress_pct}%` }),
    g.milestones.map((m) => h("span", { class: `tick${m.reached_on ? " on" : ""}`, style: `inset-inline-start:${m.pct}%`, title: m.reached_on || "" })));
}

function entryForm(g) {
  const key = formKey();
  const amount = h("input", { type: "text", name: "amount", inputmode: "decimal", required: true, placeholder: "0.000", "aria-label": t().entryAmount });
  const send = async (sign) => {
    const raw = amount.value.trim();
    if (!raw) return amount.reportValidity();
    try {
      await api(`/goals/${g.id}/entries`, { method: "POST", body: { amount: sign < 0 ? `-${raw}` : raw }, headers: { "Idempotency-Key": key } });
      refreshNudges();
      rerender();
    } catch (e) { showError(e, form); }
  };
  const form = h("div", { class: "form-actions" }, h("label", { class: "amount" }, amount, h("span", {}, "DT")),
    h("button", { type: "button", class: "primary", onclick: () => send(1) }, t().setAside),
    h("button", { type: "button", onclick: () => send(-1) }, t().tookBack));
  return form;
}

function projectionForm(g) {
  const out = h("p", { "aria-live": "polite" });
  const plan = h("input", { type: "text", inputmode: "decimal", placeholder: "0.000", "aria-label": t().plan });
  const run = async () => {
    try {
      const v = await api(`/goals/${g.id}?monthly_plan=${encodeURIComponent(plan.value.trim() || "0")}`);
      const p = v.projection;
      const status = t().goal[p.status];
      out.replaceChildren(typeof status === "function" ? status(p.months_needed) : status,
        p.on_time === null ? "" : ` · ${p.on_time ? t().onTime : t().late}`);
    } catch (e) { out.textContent = e.message; }
  };
  return h("div", {}, h("label", { class: "field" }, h("span", {}, t().plan), h("span", { class: "amount" }, plan,
    h("button", { type: "button", onclick: run }, t().compute))), out);
}

function goalCard(g, focused) {
  const s = g.suggestion;
  return h("article", { class: `card goal${focused ? " focused" : ""}`, id: `goal-${g.id}` },
    h("h3", {}, g.label, " ", badge(`status-${g.status}`, t().statusNames[g.status])),
    h("p", {}, t().savedOf(dt(g.saved), dt(g.target)), " ", badge("self", t().selfReported), " · ", t().remaining(dt(g.remaining)),
      g.target_date ? h("small", { class: "muted" }, ` · ${g.target_date}`) : null),
    progressBar(g),
    g.status !== "archived" ? entryForm(g) : null,
    projectionForm(g),
    h("p", { class: "small" }, badge("estimate", t().estimate), " ",
      s.monthly_amount ? t().suggestion(dt(s.monthly_amount)) : t().suggestionWhy[s.reason_code] || ""),
    h("div", { class: "form-actions" },
      h("button", { type: "button", onclick: () => go("lab", { scenario: "reach_my_goal", goal: g.id }) }, t().exploreLab),
      g.status !== "archived" ? h("button", { type: "button", class: "quiet", onclick: async () => {
        try { await api(`/goals/${g.id}`, { method: "PATCH", body: { status: "archived" } }); rerender(); } catch (e) { showError(e); }
      } }, t().archive) : null));
}

export async function renderGoals(params = {}) {
  app().append(h("h1", {}, t().goalsTitle), h("p", { class: "lead" }, t().goalsLead));
  const [goals, consents] = await Promise.all([api("/goals"), api("/consents")]);
  const labConsent = consents.some((c) => c.scope === SCOPES.goals && c.granted);
  app().append(h("label", { class: "consent" }, h("input", { type: "checkbox", checked: labConsent, onchange: async (ev) => {
    try {
      if (ev.target.checked) await api("/consents", { method: "POST", body: { scope: SCOPES.goals } });
      else await api(`/consents/${SCOPES.goals}`, { method: "DELETE" });
    } catch (e) { ev.target.checked = !ev.target.checked; showError(e); }
  } }), h("span", {}, t().goalsConsent)));
  app().append(h("section", {}, goals.length ? goals.map((g) => goalCard(g, g.id === params.goal)) : h("p", {}, t().noGoals)), createForm());
  if (params.goal) document.getElementById(`goal-${params.goal}`)?.scrollIntoView({ block: "start" });
}
