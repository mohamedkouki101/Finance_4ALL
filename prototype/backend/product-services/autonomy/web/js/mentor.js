/* Mentor panel: chat, LLM consent, modes, and the nudges (suggestions) with dismiss and an on/off switch. */
import { SCOPES, api, go, h, onChrome, state, t, titleOf, txt } from "./core.js";

const MONEY_TOOLS = ["get_my_spending_summary", "get_my_debrief", "get_my_goals"];
const mentor = { mode: "explain", conversationId: null, status: null, nudgesEnabled: true };

const $ = (id) => document.getElementById(id);
const body = () => $("mentor-body");
const log = () => $("mentor-log");

function renderChrome() {
  $("mentor-title").textContent = t().mentor;
  $("mentor-toggle").textContent = body().hidden ? t().mentorOpen : t().mentorClose;
  $("mentor-consent-text").textContent = t().consent;
  $("mentor-input-label").textContent = t().ask;
  $("mentor-input").placeholder = t().ask;
  $("mentor-send").textContent = t().send;
  const s = mentor.status;
  const statusEl = $("mentor-status");
  if (!s) statusEl.textContent = "";
  else if (s.llm_configured && s.consent) {
    // <bdi> keeps the Latin model name from scrambling the Arabic sentence around it.
    statusEl.replaceChildren(t().mentorLabel, " ", h("bdi", {}, `Groq · ${s.model}`), " · ", t().keysAvailable(s.keys_available),
      s.keys_resting ? ` · ${t().keysResting(s.keys_resting, s.next_key_in_s ?? "?")}` : "");
  } else statusEl.textContent = t().mentorOffline;
  $("mentor-modes").replaceChildren(...Object.entries(t().modes).map(([m, label]) =>
    h("button", { type: "button", "aria-pressed": String(mentor.mode === m), onclick: () => { mentor.mode = m; renderChrome(); } }, label)));
  const blocked = Boolean((state.openSim && !state.openSim.mentorAllowed) || (state.openSeason && !state.openSeason.mentorAllowed));
  $("mentor-send").disabled = blocked;
  $("mentor-input").disabled = blocked;
  if (blocked) statusEl.textContent = t().soloNote;
  renderNudgesInto($("mentor-nudges"), mentor.lastNudges || []);
}

export async function loadMentorStatus() {
  try {
    mentor.status = await api("/mentor/status");
    $("mentor-consent").checked = mentor.status.consent;
  } catch { mentor.status = null; }
  renderChrome();
}

export function resetMentor() {
  mentor.conversationId = null;
  log().replaceChildren();
}

function openPanel() {
  if (body().hidden) {
    body().hidden = false;
    $("mentor-toggle").setAttribute("aria-expanded", "true");
    renderChrome();
  }
}

/** Send a message; ctx may carry {attempt_id, simulation_id, season_run_id, lesson_id, mode}. */
export async function askMentor(message, ctx = {}) {
  openPanel();
  log().append(h("li", { class: "me" }, message));
  const pending = h("li", { class: "mentor-msg muted" }, "…");
  log().append(pending);
  const simId = ctx.simulation_id || (state.openSim?.mentorAllowed ? state.openSim.id : null);
  const seasonId = ctx.season_run_id || (state.openSeason?.mentorAllowed ? state.openSeason.id : null);
  const req = { message, mode: ctx.mode || mentor.mode,
    ...(mentor.conversationId ? { conversation_id: mentor.conversationId } : {}),
    ...(simId ? { simulation_id: simId } : {}),
    ...(seasonId ? { season_run_id: seasonId } : {}),
    ...(seasonId && (ctx.season_month || state.openSeason?.shownMonth)
      ? { season_month: ctx.season_month || state.openSeason.shownMonth } : {}),
    ...(ctx.attempt_id ? { attempt_id: ctx.attempt_id } : {}),
    ...(ctx.lesson_id ? { lesson_id: ctx.lesson_id } : {}) };
  try {
    const r = await api("/mentor/chat", { method: "POST", body: req });
    mentor.conversationId = r.conversation_id;
    const meta = [r.used_llm ? t().ai
      : r.fallback_reason === "llm_busy" ? t().aiBusy(r.retry_after_s)
      : r.fallback_reason === "llm_error" ? t().aiError : t().auto];
    if (r.tools_called.some((x) => x === "what_if" || x === "get_simulation_result" || x === "get_season_run")) meta.push(t().viaSimulator);
    if (r.tools_called.some((x) => MONEY_TOOLS.includes(x))) meta.push(t().viaWallet);
    if (r.data_labels.includes("fictional")) meta.push(t().fictional);
    const li = h("li", { class: "mentor-msg" }, r.text,
      h("span", { class: "meta" }, r.experimental ? h("span", { class: "badge exp" }, t().experimental) : null,
        r.derja_status === "fallback_ar" ? h("span", { class: "badge" }, t().arFallback) : null, meta.join(" · ")));
    if (r.suggested_actions?.length) {
      li.append(h("span", { class: "meta" }, t().suggested, " ", ...r.suggested_actions.map((a) =>
        h("button", { type: "button", class: "quiet", onclick: () => openTarget(a.kind, a.target_id) },
          a.kind === "assessment" ? t().takeAssessment : titleOf(a.kind, a.target_id)))));
    }
    pending.replaceWith(li);
    if (!r.used_llm && mentor.status?.consent) loadMentorStatus(); // refresh the key counts after a busy answer
  } catch (e) {
    pending.replaceWith(h("li", { class: "mentor-msg error" }, e.code === "independent_challenge" ? t().soloNote : `${t().error} : ${e.message}`));
  }
  log().lastElementChild?.scrollIntoView({ block: "nearest" });
}

export function openTarget(kind, id) {
  if (kind === "lesson") return go("learn", { lesson: id });
  if (kind === "scenario") return go("lab", { scenario: id });
  return go("learn", { assessment: id || "baseline_a" });
}

/* ---- Nudges ---- */
function runNudge(n) {
  const a = n.action;
  if (a.type === "mentor") return askMentor(t().explainMsg, { attempt_id: a.attempt_id, simulation_id: a.simulation_id, mode: a.mode });
  if (a.tab === "goals") return go("goals", { goal: a.goal_id });
  if (a.tab === "money") return go("money", { date: a.date });
  if (a.tab === "lab") return go("lab", { scenario: a.scenario_id });
  return go(a.tab || "journey");
}

function renderNudgesInto(container, items) {
  if (!container) return;
  const toggle = h("label", { class: "consent" },
    h("input", { type: "checkbox", checked: mentor.nudgesEnabled, onchange: async (ev) => {
      try { await api("/me", { method: "PATCH", body: { nudges_enabled: ev.target.checked } }); } catch { ev.target.checked = !ev.target.checked; }
      await refreshNudges();
    } }), h("span", {}, t().nudgesToggle));
  const list = h("ul", { class: "nudges" }, items.map((n) => h("li", {},
    h("span", {}, txt(n.text)),
    h("span", { class: "actions" },
      h("button", { type: "button", onclick: () => runNudge(n) }, n.action.type === "mentor" ? t().explainMistakes : t().open),
      h("button", { type: "button", class: "quiet", onclick: async () => {
        try { await api(`/nudges/${encodeURIComponent(n.key)}/dismiss`, { method: "POST" }); } catch { /* stays visible */ }
        refreshNudges();
      } }, t().dismiss)))));
  const content = mentor.nudgesEnabled ? (items.length ? list : null) : h("p", { class: "muted small" }, t().nudgesOff);
  container.replaceChildren(...[h("h3", {}, t().nudgesTitle), toggle, content].filter(Boolean));
}

export async function refreshNudges() {
  try {
    const [me, items] = await Promise.all([api("/me"), api("/nudges")]);
    mentor.nudgesEnabled = me.nudges_enabled;
    mentor.lastNudges = items;
  } catch { mentor.lastNudges = []; }
  renderNudgesInto($("mentor-nudges"), mentor.lastNudges);
  document.querySelectorAll("[data-nudges-mirror]").forEach((el) => renderNudgesInto(el, mentor.lastNudges));
}

/** A copy of the nudges list for a tab (the journey shows them too). */
export function nudgesMirror() {
  const el = h("section", { "data-nudges-mirror": "" });
  renderNudgesInto(el, mentor.lastNudges || []);
  return el;
}

export function initMentor() {
  onChrome(renderChrome);
  $("mentor-consent").addEventListener("change", async (ev) => {
    try {
      if (ev.target.checked) await api("/consents", { method: "POST", body: { scope: SCOPES.llm } });
      else await api(`/consents/${SCOPES.llm}`, { method: "DELETE" });
    } catch { ev.target.checked = !ev.target.checked; }
    loadMentorStatus();
  });
  $("mentor-toggle").addEventListener("click", () => {
    body().hidden = !body().hidden;
    $("mentor-toggle").setAttribute("aria-expanded", String(!body().hidden));
    renderChrome();
  });
  $("mentor-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const input = $("mentor-input");
    const message = input.value.trim();
    if (!message) return;
    input.value = "";
    askMentor(message);
  });
}
