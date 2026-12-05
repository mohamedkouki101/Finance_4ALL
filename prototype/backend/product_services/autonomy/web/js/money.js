/* My money tab: consent card, weekly/monthly summary (actual / pending / estimate kept apart), categories you
   can correct, and the daily debrief. Wallet data is simulated for the demo and only read with consent. */
import { SCOPES, api, badge, dt, go, h, rerender, showError, t, ui } from "./core.js";
import { refreshNudges } from "./mentor.js";

const app = () => document.getElementById("app");
const view = { period: "month", offset: 0 };

function yesterday() {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return d.toISOString().slice(0, 10);
}

async function setConsent(on) {
  if (on) await api("/consents", { method: "POST", body: { scope: SCOPES.spending } });
  else await api(`/consents/${SCOPES.spending}`, { method: "DELETE" });
  refreshNudges();
  rerender();
}

function consentCard() {
  return h("section", { class: "card" }, h("h2", {}, t().consentTitle), h("p", {}, t().consentText),
    h("button", { class: "primary", onclick: () => setConsent(true).catch((e) => showError(e)) }, t().allow));
}

function periodControls() {
  const btn = (period) => h("button", { type: "button", "aria-pressed": String(view.period === period),
    onclick: () => { view.period = period; view.offset = 0; rerender(); } }, period === "week" ? t().week : t().month);
  const prev = h("button", { type: "button", onclick: () => { view.offset += 1; rerender(); } }, t().prev);
  const next = h("button", { type: "button", onclick: () => { view.offset = Math.max(0, view.offset - 1); rerender(); } }, t().next);
  next.disabled = view.offset === 0;
  return h("div", { class: "form-actions segmented" }, btn("week"), btn("month"), prev, next);
}

function summarySection(s) {
  const sec = h("section", {}, h("h2", {}, h("bdi", { dir: "ltr" }, `${s.period.start} → ${s.period.end}`)), badge("fictional", t().simulatedData));
  if (!s.actual) { sec.append(h("p", { class: "notice" }, t().insufficient)); return sec; }
  if (s.coverage.insufficient_data) sec.append(h("p", { class: "notice" }, t().insufficient));
  sec.append(h("div", { class: "figures" },
    h("div", { class: "figure" }, badge("actual", t().actual), h("span", {}, t().inflow), h("strong", {}, dt(s.actual.inflow))),
    h("div", { class: "figure" }, badge("actual", t().actual), h("span", {}, t().outflow), h("strong", {}, dt(s.actual.outflow))),
    h("div", { class: "figure" }, badge("actual", t().actual), h("span", {}, t().net), h("strong", {}, dt(s.actual.net))),
    s.pending.count ? h("div", { class: "figure" }, badge("pending", t().pending), h("span", {}, `${s.pending.count}×`), h("strong", {}, dt(s.pending.outflow))) : null,
    s.estimate.month_end_outflow ? h("div", { class: "figure" }, badge("estimate", t().estimate), h("span", {}, t().monthEnd(dt(s.estimate.month_end_outflow)))) : null));
  if (s.failed_count) sec.append(h("p", { class: "muted small" }, `${s.failed_count} ${t().failedLabel}`));
  const pct = s.change_vs_previous?.outflow_pct;
  sec.append(h("p", { class: "muted" }, pct === null || pct === undefined ? t().changeNone : t().change(pct)));
  sec.append(h("h3", {}, t().byCategory), h("table", {}, h("tbody", {}, s.actual.by_category.map((c) =>
    h("tr", {}, h("th", {}, t().categories[c.category] || c.category), h("td", { class: "num" }, dt(c.outflow)))))));
  return sec;
}

function txnRow(x, categories) {
  const select = h("select", { "aria-label": t().byCategory }, categories.map((c) =>
    h("option", { value: c, selected: c === x.category }, t().categories[c] || c)));
  const all = h("input", { type: "checkbox" });
  const note = h("small", { class: "muted", "aria-live": "polite" });
  select.addEventListener("change", async () => {
    try {
      await api(`/money/transactions/${encodeURIComponent(x.id)}/category`, { method: "POST",
        body: { category: select.value, apply_to_counterparty: all.checked } });
      note.textContent = t().corrected;
      setTimeout(rerender, 600);
    } catch (e) { note.textContent = e.message; }
  });
  return h("tr", { class: x.status === "completed" ? "" : "muted" },
    h("td", {}, x.booked_on), h("td", {}, h("bdi", {}, x.counterparty), x.status !== "completed" ? ` (${t().statuses[x.status]})` : ""),
    h("td", { class: "num" }, dt(x.amount)),
    h("td", {}, select, " ", h("small", { class: "muted" }, t().sources[x.category_source] || ""),
      h("label", { class: "small" }, all, " ", t().applyAll), note));
}

async function debriefSection(day) {
  const sec = h("section", {}, h("h2", {}, t().debriefTitle));
  const input = h("input", { type: "date", value: day, max: new Date().toISOString().slice(0, 10), "aria-label": t().debriefDate });
  const out = h("div", { "aria-live": "polite" });
  async function load() {
    try {
      const d = await api(`/money/debrief?date=${input.value}`);
      const link = d.learning_link;
      out.replaceChildren(...[h("ul", { class: "rows" }, (d.texts[ui()] || d.texts.fr).map((line) => h("li", {}, line))),
        link ? h("p", {}, h("button", { type: "button", onclick: () => go(link.kind === "lesson" ? "learn" : "lab",
          link.kind === "lesson" ? { lesson: link.target_id } : { scenario: link.target_id }) }, t().learnMore)) : null].filter(Boolean));
    } catch (e) { out.replaceChildren(h("p", { class: "error" }, e.message)); }
  }
  input.addEventListener("change", load);
  sec.append(h("label", { class: "field-inline" }, t().debriefDate, " ", input), out);
  await load();
  return sec;
}

export async function renderMoney(params = {}) {
  app().append(h("h1", {}, t().moneyTitle), h("p", { class: "lead" }, t().moneyLead));
  const consents = await api("/consents");
  const granted = consents.some((c) => c.scope === SCOPES.spending && c.granted);
  if (!granted) { app().append(consentCard()); return; }
  const [summary, txns] = await Promise.all([
    api(`/money/summary?period=${view.period}&offset=${view.offset}`),
    api(`/money/transactions?period=${view.period}&offset=${view.offset}&size=50`)]);
  app().append(periodControls(), summarySection(summary));
  if (txns.items.length) {
    app().append(h("section", {}, h("h2", {}, t().transactions), h("div", { class: "scroll-x" },
      h("table", { class: "txns" }, h("tbody", {}, txns.items.map((x) => txnRow(x, txns.categories)))))));
  }
  app().append(await debriefSection(params.date || yesterday()),
    h("p", {}, h("button", { class: "quiet", onclick: () => setConsent(false).catch((e) => showError(e)) }, t().withdraw)));
}
