/* FINFORALL AUTONOMY demo. Vanilla JS, no build. Every number shown comes from the API. */
"use strict";

const API = "/api/v1/autonomy";
const LLM_SCOPE = "aut.ai_mentor.external_llm";

const T = {
  fr: {
    brand: "Autonomie financière (démo, données fictives)",
    tabs: { path: "Parcours", missions: "Missions", progress: "Progrès" },
    pathTitle: "Vos prochaines étapes",
    pathLead: "Choisies à partir de vos réponses. Vous pouvez les reporter ou les ignorer.",
    noSteps: "Aucune étape ouverte. Ouvrez Missions pour vous entraîner.",
    start: "Commencer", later: "Plus tard", ignore: "Ignorer",
    why: "Pourquoi ?",
    lessons: "Leçons", scenarios: "Situations d'entraînement", challenges: "Défis en autonomie",
    assessment: "Point de départ", reassessment: "Refaire le point",
    takeAssessment: "Faire le point (10 questions)",
    read: "Lire", practise: "S'entraîner", tryChallenge: "Relever le défi",
    fictional: "Fictif", mine: "Saisi par vous", solo: "Sans aide",
    soloNote: "Défi en autonomie : pas d'indice et mentor désactivé. Vous décidez seul·e.",
    check: "Vérifier mes réponses", submitDecision: "Valider ma décision",
    hint: "Indice", hintsLeft: (n) => `${n} indice(s) restant(s)`, noHints: "Plus d'indice",
    reasons: "Pourquoi cette décision ? (cochez vos raisons)",
    inputs: "Vos chiffres", inputsHelp: "Saisissez vos montants (ils restent dans cette démo).",
    perMonth: "DT par mois",
    shortfall: (m) => `L'argent manque au mois ${m}.`, noShortfall: "L'argent suffit chaque mois.",
    safe: (a) => `Le maximum sûr était ${a} par mois.`,
    passed: "Réussi : décision et raisons tiennent la route.", failed: "Pas encore : regardez le résultat, puis réessayez.",
    helpful: "utile", notHelpful: "peu utile",
    offer: "Offre", monthly: "Mensualité", totalRepaid: "Total remboursé", totalCost: "Coût du crédit",
    cheapest: "la moins chère", yourChoice: "votre choix",
    found: "Repérés", missed: "Manqués", falseAlarms: "Fausses alertes",
    goal: { reached: "Objectif déjà atteint.", on_track: (n) => `Objectif atteint en ${n} mois à ce rythme.`,
            no_contribution: "Sans versement mensuel, l'objectif n'avance pas.", insufficient_data: "Données insuffisantes." },
    correct: "Juste", wrong: "À revoir", score: (c, t) => `${c} / ${t} justes`,
    progressTitle: "Ce que vous savez faire",
    progressLead: "Chaque étape demande des preuves : comprendre, appliquer dans deux situations, réussir seul·e.",
    baseline: "Départ", latest: "Dernier point", assisted: "avec aide", independent: "seul·e",
    back: "Retour",
    mentor: "Mentor", mentorOpen: "Parler au mentor", mentorClose: "Fermer le mentor",
    mentorLabel: "Mentor IA", keysAvailable: (k) => `${k} clé(s) disponible(s)`, mentorOffline: "Mode hors-ligne : réponses automatiques.",
    consent: "Envoyer mes questions et mes résultats d'entraînement à Groq (service externe) pour des réponses personnalisées. Jamais mon portefeuille.",
    modes: { explain: "Expliquer", teach: "Enseigner", challenge: "Défier", reflect: "Réfléchir", hint: "Indice" },
    ask: "Votre question", send: "Envoyer",
    viaSimulator: "chiffres calculés par le simulateur", auto: "réponse automatique", ai: "IA",
    experimental: "derja expérimentale", arFallback: "réponse en arabe",
    suggested: "Proposé :",
    footnote: "Prototype FINFORALL. Situations et montants fictifs ; aucun argent réel n'est déplacé.",
    error: "Action impossible",
  },
  ar: {
    brand: "الاستقلالية المالية (عرض، بيانات خيالية)",
    tabs: { path: "مساري", missions: "المهام", progress: "تقدّمي" },
    pathTitle: "خطواتك القادمة",
    pathLead: "مختارة حسب إجاباتك. يمكنك تأجيلها أو تجاهلها.",
    noSteps: "لا توجد خطوات مفتوحة. افتح المهام للتدرّب.",
    start: "ابدأ", later: "لاحقًا", ignore: "تجاهل",
    why: "لماذا؟",
    lessons: "الدروس", scenarios: "وضعيات تدريبية", challenges: "تحديات مستقلة",
    assessment: "نقطة الانطلاق", reassessment: "إعادة التقييم",
    takeAssessment: "قيّم نفسك (10 أسئلة)",
    read: "اقرأ", practise: "تدرّب", tryChallenge: "خض التحدي",
    fictional: "خيالي", mine: "أدخلته أنت", solo: "دون مساعدة",
    soloNote: "تحدٍّ مستقل: لا تلميحات والمرشد معطّل. القرار لك وحدك.",
    check: "تحقّق من إجاباتي", submitDecision: "أكّد قراري",
    hint: "تلميح", hintsLeft: (n) => `بقي ${n} تلميح`, noHints: "لا مزيد من التلميحات",
    reasons: "لماذا هذا القرار؟ (اختر أسبابك)",
    inputs: "أرقامك", inputsHelp: "أدخل مبالغك (تبقى داخل هذا العرض).",
    perMonth: "د.ت في الشهر",
    shortfall: (m) => `ينقص المال في الشهر ${m}.`, noShortfall: "المال يكفي كل شهر.",
    safe: (a) => `الحد الآمن كان ${a} في الشهر.`,
    passed: "نجحت: القرار والأسباب متماسكة.", failed: "ليس بعد: انظر إلى النتيجة ثم أعد المحاولة.",
    helpful: "مفيد", notHelpful: "غير مفيد",
    offer: "العرض", monthly: "القسط الشهري", totalRepaid: "المجموع المسدَّد", totalCost: "كلفة القرض",
    cheapest: "الأقل كلفة", yourChoice: "اختيارك",
    found: "اكتشفت", missed: "فاتتك", falseAlarms: "إنذارات خاطئة",
    goal: { reached: "الهدف تحقق.", on_track: (n) => `يتحقق الهدف في ${n} شهر بهذا النسق.`,
            no_contribution: "دون مساهمة شهرية لا يتقدّم الهدف.", insufficient_data: "بيانات غير كافية." },
    correct: "صحيح", wrong: "راجِع", score: (c, t) => `${c} من ${t} صحيحة`,
    progressTitle: "ما تستطيع فعله",
    progressLead: "كل مرحلة تحتاج دليلًا: أن تفهم، أن تطبّق في وضعيتين، أن تنجح وحدك.",
    baseline: "البداية", latest: "آخر تقييم", assisted: "بمساعدة", independent: "وحدك",
    back: "رجوع",
    mentor: "المرشد", mentorOpen: "تحدّث مع المرشد", mentorClose: "أغلق المرشد",
    mentorLabel: "مرشد ذكي", keysAvailable: (k) => `${k} مفتاح متاح`, mentorOffline: "وضع دون اتصال: إجابات آلية.",
    consent: "أرسل أسئلتي ونتائج تدريبي إلى Groq (خدمة خارجية) لإجابات مخصّصة. لا شيء من محفظتي.",
    modes: { explain: "اشرح", teach: "علّم", challenge: "تحدَّني", reflect: "تأمّل", hint: "تلميح" },
    ask: "سؤالك", send: "أرسل",
    viaSimulator: "أرقام حسبها المحاكي", auto: "إجابة آلية", ai: "ذكاء اصطناعي",
    experimental: "دارجة تجريبية", arFallback: "إجابة بالعربية",
    suggested: "مقترح:",
    footnote: "نموذج FINFORALL. الوضعيات والمبالغ خيالية؛ لا يتم تحويل أي مال حقيقي.",
    error: "تعذّر الإجراء",
  },
};
// Derja chrome: Arabic base with Tunisian wording where it matters (experimental).
T.tn = Object.assign({}, T.ar, {
  brand: "تتعلّم تتصرّف في فلوسك (تجربة، أرقام موش حقيقية)",
  tabs: { path: "الثنية متاعي", missions: "المهمات", progress: "وين وصلت" },
  pathTitle: "شنوّة تعمل من بعد",
  start: "ابدا", later: "من بعد", ignore: "خلّيها",
  why: "علاش؟",
  practise: "تدرّب", tryChallenge: "جرّب وحدك",
  soloNote: "تحدّي وحدك: ما فماش تلميحات والموجّه مطفي. القرار متاعك.",
  submitDecision: "ثبّت القرار متاعي",
  passed: "نجحت: القرار والأسباب متاعك صحاح.", failed: "موش توّا: شوف النتيجة وعاود جرّب.",
  mentor: "الموجّه", mentorOpen: "احكي مع الموجّه", mentorClose: "سكّر الموجّه",
  ask: "سؤالك", send: "ابعث",
  consent: "نبعث أسئلتي ونتائج التدريب متاعي لـGroq (خدمة برّانية) باش الإجابات تكون على قياسي. حتى شي من المحفظة متاعي.",
  footnote: "نموذج FINFORALL. الوضعيات والفلوس موش حقيقية؛ حتى فلوس حقيقية ما تتحرّك.",
});

const DIM = {
  fr: { awareness: "Repérer les pièges", decision_making: "Choisir entre options", planning: "Planifier son argent",
        risk_management: "Se protéger des risques", independent_judgment: "Juger par soi-même" },
  ar: { awareness: "اكتشاف الفخاخ", decision_making: "الاختيار بين البدائل", planning: "تخطيط المال",
        risk_management: "الحماية من المخاطر", independent_judgment: "الحكم المستقل" },
};
DIM.tn = DIM.ar;
const STAGE = {
  fr: { none: "Pas encore commencé", discover: "Comprend", apply: "Applique", master: "Maîtrise seul·e" },
  ar: { none: "لم يبدأ بعد", discover: "يفهم", apply: "يطبّق", master: "يتقن وحده" },
};
STAGE.tn = { none: "ما بدينا", discover: "فاهم", apply: "يطبّق", master: "يعرف وحدو" };
const STAGE_RANK = { none: 0, discover: 1, apply: 2, master: 3 };

const state = {
  token: localStorage.getItem("aut.token") || "demo-baya",
  lang: "fr",
  tab: "path",
  mode: "explain",
  conversationId: null,
  openSim: null, // {id, mentorAllowed}
  status: null,
};

const app = document.getElementById("app");
const t = () => T[state.lang];
const ui = (lang = state.lang) => (lang === "fr" ? "fr" : "ar"); // content language (tn reads ar)
const txt = (obj) => (obj ? obj[ui()] || obj.fr : "");

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function money(millimes) {
  if (typeof millimes !== "number") return String(millimes);
  const sign = millimes < 0 ? "-" : "";
  const abs = Math.abs(millimes);
  return `${sign}${Math.floor(abs / 1000)}.${String(abs % 1000).padStart(3, "0")} DT`;
}

async function api(path, { method = "GET", body, headers = {} } = {}) {
  const res = await fetch(API + path, {
    method,
    headers: { Authorization: `Bearer ${state.token}`, ...(body ? { "Content-Type": "application/json" } : {}), ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data?.detail?.message || res.statusText);
    err.code = data?.detail?.code;
    err.status = res.status;
    throw err;
  }
  return data;
}

function showError(err, where = app) {
  where.prepend(h("p", { class: "error", role: "alert" }, `${t().error} : ${err.message}`));
}

/* ------------------------------------------------------------------ chrome */
function applyChrome() {
  const html = document.documentElement;
  html.lang = state.lang === "tn" ? "ar-TN" : state.lang;
  html.dir = state.lang === "fr" ? "ltr" : "rtl";
  document.getElementById("brand-sub").textContent = t().brand;
  for (const b of document.querySelectorAll(".lang button")) b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang));
  for (const b of document.querySelectorAll(".tabs button")) {
    b.textContent = t().tabs[b.dataset.tab];
    b.setAttribute("aria-selected", String(b.dataset.tab === state.tab));
  }
  document.getElementById("persona").value = state.token;
  document.getElementById("footnote").textContent = t().footnote;
  renderMentorChrome();
}

async function setLanguage(lang) {
  state.lang = lang;
  try { await api("/me", { method: "PATCH", body: { language: lang } }); } catch (e) { /* shown on next render */ }
  applyChrome();
  route();
}

function setTab(tab) {
  state.tab = tab;
  state.openSim = null;
  applyChrome();
  route();
}

/* ------------------------------------------------------------------ Parcours */
async function renderPath() {
  app.replaceChildren(h("h1", {}, t().pathTitle), h("p", { class: "lead" }, t().pathLead));
  try {
    const [me, recos] = await Promise.all([api("/me"), api("/recommendations")]);
    app.append(renderStages(me.stages, true));
    if (!recos.length) { app.append(h("p", {}, t().noSteps)); return; }
    const list = h("ul", { class: "rows" });
    for (const r of recos) {
      list.append(h("li", {},
        h("h3", {}, recoTitle(r)),
        h("p", { class: "muted" }, `${t().why} ${txt(r.reason)}`),
        h("div", { class: "actions" },
          h("button", { class: "primary", onclick: () => startReco(r) }, t().start),
          h("button", { onclick: () => actReco(r, "snooze") }, t().later),
          h("button", { class: "quiet", onclick: () => actReco(r, "dismiss") }, t().ignore)),
      ));
    }
    app.append(h("section", {}, list));
  } catch (e) { showError(e); }
}

const catalog = { lessons: [], scenarios: [] };
async function loadCatalog() {
  if (!catalog.lessons.length) {
    [catalog.lessons, catalog.scenarios] = await Promise.all([api("/lessons"), api("/scenarios")]);
  }
}

function recoTitle(r) {
  if (r.kind === "take_baseline") return t().assessment;
  if (r.kind === "take_reassessment") return t().reassessment;
  const pool = r.kind === "lesson" ? catalog.lessons : catalog.scenarios;
  const item = pool.find((x) => x.id === r.target_id);
  return item ? txt(item.title) : r.target_id;
}

function startReco(r) {
  if (r.kind === "lesson") return openLesson(r.target_id);
  if (r.kind === "scenario") return startScenario(r.target_id);
  return startAssessment(r.target_id);
}

async function actReco(r, action) {
  try {
    await api(`/recommendations/${r.id}`, { method: "POST", body: action === "snooze" ? { action, snooze_days: 3 } : { action } });
    renderPath();
  } catch (e) { showError(e); }
}

function renderStages(stages, compact = false, progress = null) {
  const list = h("ul", { class: "stages", "aria-label": t().progressTitle });
  for (const [dim, stage] of Object.entries(stages)) {
    const rank = STAGE_RANK[stage];
    const track = h("span", { class: "track", "aria-hidden": "true" },
      [1, 2, 3].map((i) => h("span", { class: i <= rank ? "on" : "" })));
    const row = h("li", { class: "stage" },
      h("span", { class: "name" }, DIM[state.lang][dim]),
      h("span", {}, track),
      h("small", {}, STAGE[state.lang][stage]));
    if (!compact && progress) {
      const b = progress.baseline?.[dim], l = progress.latest?.[dim], c = progress.evidence_counts[dim];
      row.append(h("small", {},
        `${t().baseline} ${b ?? "–"}% · ${t().latest} ${l ?? "–"}% · ${c.independent} ${t().independent}, ${c.assisted} ${t().assisted}`));
    }
    list.append(row);
  }
  return h("section", {}, list);
}

/* ------------------------------------------------------------------ Missions */
async function renderMissions() {
  app.replaceChildren(h("h1", {}, t().tabs.missions));
  try {
    const next = await api("/assessments/next");
    app.append(h("p", {}, h("button", { class: "primary", onclick: () => startAssessment(next.form) },
      next.kind === "baseline" ? t().takeAssessment : t().reassessment)));
    const lessons = h("ul", { class: "rows" }, catalog.lessons.map((l) => h("li", {},
      h("h3", {}, txt(l.title)), h("p", { class: "muted" }, txt(l.summary)),
      h("div", { class: "actions" }, h("button", { onclick: () => openLesson(l.id) }, t().read)))));
    const practice = catalog.scenarios.filter((s) => !s.is_transfer);
    const solo = catalog.scenarios.filter((s) => s.is_transfer);
    const scenarioRow = (s) => h("li", {},
      h("h3", {}, txt(s.title)),
      h("p", {}, dataBadge(s.data_label), s.is_transfer ? h("span", { class: "badge solo" }, t().solo) : null,
        h("span", { class: "muted small" }, s.dimensions.map((d) => DIM[state.lang][d]).join(", "))),
      h("div", { class: "actions" }, h("button", { onclick: () => startScenario(s.id) }, s.is_transfer ? t().tryChallenge : t().practise)));
    app.append(
      h("section", {}, h("h2", {}, t().lessons), lessons),
      h("section", {}, h("h2", {}, t().scenarios), h("ul", { class: "rows" }, practice.map(scenarioRow))),
      h("section", {}, h("h2", {}, t().challenges), h("ul", { class: "rows" }, solo.map(scenarioRow))),
    );
  } catch (e) { showError(e); }
}

const dataBadge = (label) => label === "personal"
  ? h("span", { class: "badge mine" }, t().mine)
  : h("span", { class: "badge fictional" }, t().fictional);

function backButton() {
  return h("button", { class: "quiet", onclick: () => { state.openSim = null; route(); } }, t().back);
}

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
  const list = h("ul", { class: "rows" });
  result.items.forEach((r) => {
    const item = items.find((i) => i.id === r.id);
    list.append(h("li", {},
      h("strong", { class: r.correct ? "" : "error" }, r.correct ? t().correct : t().wrong),
      h("span", {}, txt(item?.prompt)),
      h("span", { class: "muted" }, txt(r.explanation))));
  });
  return list;
}

async function openLesson(id) {
  state.tab = "missions"; applyChrome();
  try {
    const lesson = await api(`/lessons/${id}`);
    const form = h("form", {}, lesson.check_items.map(itemFieldset), h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().check)));
    const out = h("div", { "aria-live": "polite" });
    const key = crypto.randomUUID(); // one per form: a double-click replays instead of counting twice
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const answers = Object.fromEntries(new FormData(form));
      try {
        const r = await api(`/lessons/${id}/check`, { method: "POST", body: { answers }, headers: { "Idempotency-Key": key } });
        out.replaceChildren(h("p", { class: "notice good" }, t().score(r.correct, r.total)), itemFeedback(r, lesson.check_items));
        form.querySelector("button[type=submit]").disabled = true;
      } catch (e) { showError(e, out); }
    });
    app.replaceChildren(backButton(), h("h1", {}, txt(lesson.title)), h("p", { class: "lead" }, txt(lesson.summary)),
      ...lesson.body.map((p) => h("p", {}, txt(p))), h("section", {}, form, out));
    app.focus();
  } catch (e) { showError(e); }
}

async function startAssessment(formId) {
  state.tab = "missions"; applyChrome();
  try {
    const a = await api("/assessments", { method: "POST", body: { form: formId } });
    const form = h("form", {}, a.items.map(itemFieldset), h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().check)));
    const out = h("div", { "aria-live": "polite" });
    const key = crypto.randomUUID();
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const r = await api(`/assessments/${a.attempt_id}/submit`, { method: "POST", body: { answers: Object.fromEntries(new FormData(form)) }, headers: { "Idempotency-Key": key } });
        const table = h("table", {}, h("tbody", {}, Object.entries(r.by_dimension).map(([d, v]) =>
          h("tr", {}, h("th", {}, DIM[state.lang][d]), h("td", { class: "num" }, `${v.correct}/${v.total}`), h("td", { class: "num" }, `${v.pct}%`)))));
        out.replaceChildren(h("p", { class: "notice good" }, t().score(r.correct, r.total)), table, itemFeedback(r, a.items));
        form.querySelector("button[type=submit]").disabled = true;
      } catch (e) { showError(e, out); }
    });
    app.replaceChildren(backButton(), h("h1", {}, formId === "baseline_a" ? t().assessment : t().reassessment), form, out);
    app.focus();
  } catch (e) { showError(e); }
}

async function startScenario(scenarioId, inputs = null) {
  state.tab = "missions"; applyChrome();
  try {
    const sim = await api("/simulations", { method: "POST", body: inputs ? { scenario_id: scenarioId, inputs } : { scenario_id: scenarioId } });
    renderSimulation(sim);
  } catch (e) { showError(e); }
}

function renderSimulation(sim) {
  state.openSim = { id: sim.simulation_id, mentorAllowed: sim.mentor_allowed };
  renderMentorChrome();
  const head = [backButton(), h("h1", {}, txt(sim.title)),
    h("p", {}, dataBadge(sim.data_label), sim.is_transfer ? h("span", { class: "badge solo" }, t().solo) : null),
    h("p", { class: "lead" }, txt(sim.context))];
  if (sim.is_transfer) head.push(h("p", { class: "notice solo" }, t().soloNote));

  if (sim.inputs_required?.length) {
    const form = h("form", {}, h("fieldset", {}, h("legend", {}, t().inputs), h("p", { class: "muted small" }, t().inputsHelp),
      sim.inputs_required.map((n) => h("label", { class: "amount" }, h("span", {}, n), h("input", { type: "text", name: n, inputmode: "decimal", required: true, placeholder: "0.000" }), h("span", {}, "DT")))),
      h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().start)));
    form.addEventListener("submit", (ev) => { ev.preventDefault(); startScenario(sim.scenario_id, Object.fromEntries(new FormData(form))); });
    app.replaceChildren(...head, form);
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
  form.append(h("fieldset", {}, h("legend", {}, t().reasons),
    sim.reasons.map((r) => h("label", { class: "choice" }, h("input", { type: "checkbox", name: "__reason", value: r.id }), h("span", {}, txt(r.text))))));

  const hintBox = h("div", { "aria-live": "polite" });
  const actions = h("div", { class: "form-actions" }, h("button", { class: "primary", type: "submit" }, t().submitDecision));
  if (!sim.is_transfer && sim.hints_available) {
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
  const key = crypto.randomUUID();
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(form);
    const decisions = {};
    for (const [name, f] of Object.entries(sim.decision_schema)) decisions[name] = f.type === "multi" ? fd.getAll(name) : fd.get(name);
    try {
      const r = await api(`/simulations/${sim.simulation_id}/submit`, { method: "POST", body: { decisions, reason_ids: fd.getAll("__reason") }, headers: { "Idempotency-Key": key } });
      out.replaceChildren(renderResult(r, sim));
      form.querySelectorAll("button").forEach((b) => (b.disabled = true));
      out.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    } catch (e) { showError(e, out); }
  });
  app.replaceChildren(...head, form, out);
  app.focus();
}

function renderResult(r, sim) {
  const o = r.outputs;
  const parts = [h("h2", {}, r.passed ? t().passed : t().failed)];
  if (r.engine === "income_smoothing") parts.push(seasonStrip(o));
  if (r.engine === "loan_comparison") {
    parts.push(h("table", {}, h("thead", {}, h("tr", {}, [t().offer, t().monthly, t().totalRepaid, t().totalCost].map((x) => h("th", {}, x)))),
      h("tbody", {}, o.offers.map((x) => h("tr", { class: x.id === o.cheapest_offer_id ? "best" : "" },
        h("td", {}, x.id, x.id === o.cheapest_offer_id ? ` (${t().cheapest})` : "", x.id === o.chosen_offer_id ? ` · ${t().yourChoice}` : ""),
        h("td", { class: "num" }, money(x.monthly_payment)), h("td", { class: "num" }, money(x.total_repaid)), h("td", { class: "num" }, money(x.total_cost)))))));
  }
  if (r.engine === "scam_spotting") {
    const opts = Object.values(sim.decision_schema)[0].options;
    const label = (id) => txt(opts.find((x) => x.id === id)?.text) || id;
    parts.push(h("table", {}, h("tbody", {},
      [[t().found, o.found], [t().missed, o.missed], [t().falseAlarms, o.false_alarms]].map(([k, v]) =>
        h("tr", {}, h("th", {}, `${k} (${v.length})`), h("td", {}, v.map(label).join(" ; ") || "–"))))));
  }
  if (r.engine === "goal_projection") {
    const g = t().goal[o.status];
    parts.push(h("p", { class: "season-caption" }, typeof g === "function" ? g(o.months_needed) : g));
  }
  if (r.reason_feedback?.length) {
    const reasons = Object.fromEntries(sim.reasons.map((x) => [x.id, x.text]));
    parts.push(h("ul", { class: "rows" }, r.reason_feedback.map((f) =>
      h("li", {}, h("span", {}, txt(reasons[f.id])), h("span", { class: f.helpful ? "muted" : "error" }, f.helpful ? t().helpful : t().notHelpful)))));
  }
  return h("section", { class: `notice ${r.passed ? "good" : "bad"}` }, parts);
}

/* The season strip: balance month by month, shortfall below the ground line. */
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

/* ------------------------------------------------------------------ Progrès */
async function renderProgress() {
  app.replaceChildren(h("h1", {}, t().progressTitle), h("p", { class: "lead" }, t().progressLead));
  try {
    const p = await api("/progress");
    app.append(renderStages(p.stages, false, p), h("p", { class: "notice small" }, txt(p.assessment_disclaimer)));
  } catch (e) { showError(e); }
}

/* ------------------------------------------------------------------ Mentor */
const mentorBody = document.getElementById("mentor-body");
const mentorToggle = document.getElementById("mentor-toggle");
const log = document.getElementById("mentor-log");

function renderMentorChrome() {
  document.getElementById("mentor-title").textContent = t().mentor;
  mentorToggle.textContent = mentorBody.hidden ? t().mentorOpen : t().mentorClose;
  document.getElementById("mentor-consent-text").textContent = t().consent;
  document.getElementById("mentor-input-label").textContent = t().ask;
  document.getElementById("mentor-input").placeholder = t().ask;
  document.getElementById("mentor-send").textContent = t().send;
  const s = state.status;
  const statusEl = document.getElementById("mentor-status");
  if (!s) statusEl.textContent = "";
  else if (s.llm_configured && s.consent) {
    // <bdi> keeps the Latin model name from scrambling the Arabic sentence around it.
    statusEl.replaceChildren(t().mentorLabel, " ", h("bdi", {}, `Groq · ${s.model}`), " · ", t().keysAvailable(s.keys_available));
  } else statusEl.textContent = t().mentorOffline;
  const modes = document.getElementById("mentor-modes");
  modes.replaceChildren(...Object.entries(t().modes).map(([m, label]) =>
    h("button", { type: "button", "aria-pressed": String(state.mode === m), onclick: () => { state.mode = m; renderMentorChrome(); } }, label)));
  const blocked = state.openSim && !state.openSim.mentorAllowed;
  document.getElementById("mentor-send").disabled = Boolean(blocked);
  document.getElementById("mentor-input").disabled = Boolean(blocked);
  if (blocked) document.getElementById("mentor-status").textContent = t().soloNote;
}

async function loadMentorStatus() {
  try {
    state.status = await api("/mentor/status");
    document.getElementById("mentor-consent").checked = state.status.consent;
  } catch (e) { state.status = null; }
  renderMentorChrome();
}

document.getElementById("mentor-consent").addEventListener("change", async (ev) => {
  try {
    if (ev.target.checked) await api("/consents", { method: "POST", body: { scope: LLM_SCOPE } });
    else await api(`/consents/${LLM_SCOPE}`, { method: "DELETE" });
  } catch (e) { ev.target.checked = !ev.target.checked; }
  loadMentorStatus();
});

mentorToggle.addEventListener("click", () => {
  mentorBody.hidden = !mentorBody.hidden;
  mentorToggle.setAttribute("aria-expanded", String(!mentorBody.hidden));
  renderMentorChrome();
});

document.getElementById("mentor-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const input = document.getElementById("mentor-input");
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  log.append(h("li", { class: "me" }, message));
  const pending = h("li", { class: "mentor-msg muted" }, "…");
  log.append(pending);
  const body = { message, mode: state.mode, ...(state.conversationId ? { conversation_id: state.conversationId } : {}),
    ...(state.openSim?.mentorAllowed ? { simulation_id: state.openSim.id } : {}) };
  try {
    const r = await api("/mentor/chat", { method: "POST", body });
    state.conversationId = r.conversation_id;
    const meta = [r.used_llm ? t().ai : t().auto];
    if (r.tools_called.some((x) => x === "what_if" || x === "get_simulation_result")) meta.push(t().viaSimulator);
    if (r.data_labels.includes("fictional")) meta.push(t().fictional);
    const li = h("li", { class: "mentor-msg" }, r.text,
      h("span", { class: "meta" }, r.experimental ? h("span", { class: "badge exp" }, t().experimental) : null,
        r.derja_status === "fallback_ar" ? h("span", { class: "badge" }, t().arFallback) : null, meta.join(" · ")));
    if (r.suggested_actions.length) {
      li.append(h("span", { class: "meta" }, t().suggested, " ",
        ...r.suggested_actions.map((a) => h("button", { type: "button", class: "quiet", onclick: () => startReco({ kind: a.kind === "assessment" ? "take_baseline" : a.kind, target_id: a.target_id }) },
          a.kind === "assessment" ? t().takeAssessment : recoTitle({ kind: a.kind, target_id: a.target_id })))));
    }
    pending.replaceWith(li);
  } catch (e) {
    pending.replaceWith(h("li", { class: "mentor-msg error" }, e.code === "independent_challenge" ? t().soloNote : `${t().error} : ${e.message}`));
  }
  log.lastElementChild?.scrollIntoView({ block: "nearest" });
});

/* ------------------------------------------------------------------ boot */
function route() {
  if (state.tab === "path") return renderPath();
  if (state.tab === "missions") return renderMissions();
  return renderProgress();
}

document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => setLanguage(b.dataset.lang)));
document.getElementById("persona").addEventListener("change", async (ev) => {
  state.token = ev.target.value;
  localStorage.setItem("aut.token", state.token);
  state.conversationId = null;
  log.replaceChildren();
  await boot();
});

async function boot() {
  try {
    const me = await api("/me");
    state.lang = me.language;
  } catch (e) { /* unauthenticated: the page shows the error on render */ }
  applyChrome();
  try { await loadCatalog(); } catch (e) { /* shown by views */ }
  await loadMentorStatus();
  route();
}
boot();
