// FinForAll — Protection demo screen. Talks only to the FinForAll API (same origin).
// Demo tokens must match FINFORALL_DEMO_TOKENS (see docs/api-contracts.md). SIMULATED data only.
"use strict";

const TOKENS = { baya: "demo-baya", producer: "demo-producer", shopkeeper: "demo-shop", parent: "demo-parent", newuser: "demo-new" };
const ICONS = { accident_travel: "🚌", agricultural: "🌾", livestock: "🐑", small_business: "🏪", education: "🎒", device: "📱", health: "❤️", home: "🏠" };
const FIELDS = ["covers", "excludes", "designed_for", "how_it_works", "how_to_ask"];

const T = {
  fr: {
    title: "Protection", settings: "Réglages",
    banner: "Simulé — information seulement. Aucune offre réelle.",
    foryou: "Pour toi", foryou_switch: "Idées personnelles",
    hint_off: "Active pour voir des idées selon tes dépenses.",
    hint_on: "Idées basées sur tes 3 derniers mois. Rien n'est envoyé à un assureur.",
    catalog: "Toutes les protections",
    covers: "Ce qui est couvert", excludes: "Ce qui n'est pas couvert", designed_for: "Pour qui",
    how_it_works: "Comment ça marche", how_to_ask: "À qui demander",
    compare_add: "Ajouter à la comparaison", compare_remove: "Retirer de la comparaison",
    compare_btn: (n) => `Comparer (${n})`, compare_title: "Comparer", compare_mark: "à comparer",
    close: "Fermer", why: "Pourquoi ?",
    why_text: (s) => `Basé sur ${s.count} paiements en ${s.period_days} jours. Seul le type de dépense est utilisé.`,
    ignored: (n) => `${n} opérations non classées n'ont pas été utilisées.`,
    useful: "Utile", not_for_me: "Pas pour moi", see_card: "Voir la fiche",
    thanks: "Merci, c'est noté.",
    hidden_toast: "Carte masquée pour 90 jours. Tu peux la remettre dans Réglages.",
    insufficient: "Pas encore assez d'opérations pour te conseiller. Voici les protections qui existent.",
    empty: "Aucune idée pour toi en ce moment. Toutes les protections sont ci-dessous.",
    unavailable: "Les idées personnelles ne sont pas disponibles pour le moment. Les protections restent visibles.",
    consent_title: "Avant d'activer",
    consent_look: "On regarde seulement :",
    consent_look_items: ["le type de tes dépenses (transport, école, cultures…)", "sur les 3 derniers mois"],
    consent_never: "On ne regarde jamais :",
    consent_never_items: ["ta santé", "ton solde", "à qui tu paies"],
    consent_stop: "Tu peux arrêter à tout moment. Tes idées et tes réponses sont alors effacées.",
    decline: "Non merci", accept: "J'accepte",
    turned_on: "Idées personnelles activées.",
    turned_off: "Idées personnelles désactivées. Tes réponses sont effacées.",
    hidden_cards: "Cartes masquées", none_hidden: "Aucune carte masquée.", restore: "Remettre",
    restored: "Carte remise.", personal: "Idées personnelles",
    personal_on: "Activées. Tu peux les désactiver avec l'interrupteur « Pour toi ».",
    personal_off: "Désactivées.",
    error: "Action impossible. Vérifie que le serveur tourne, puis réessaie.",
    login_error: "Connexion démo refusée. Lance le serveur avec FINFORALL_DEMO_TOKENS (voir docs/api-contracts.md).",
  },
  ar: {
    title: "الحماية", settings: "الإعدادات",
    banner: "محاكاة — معلومات فقط. لا يوجد عرض حقيقي.",
    foryou: "لك", foryou_switch: "أفكار شخصية",
    hint_off: "فعّل لترى أفكاراً حسب مصاريفك.",
    hint_on: "أفكار مبنية على آخر 3 أشهر. لا يُرسل شيء إلى أي شركة تأمين.",
    catalog: "كل أنواع الحماية",
    covers: "ما يغطيه", excludes: "ما لا يغطيه", designed_for: "لمن",
    how_it_works: "كيف يعمل", how_to_ask: "من تسأل",
    compare_add: "أضف إلى المقارنة", compare_remove: "احذف من المقارنة",
    compare_btn: (n) => `قارن (${n})`, compare_title: "مقارنة", compare_mark: "للمقارنة",
    close: "إغلاق", why: "لماذا؟",
    why_text: (s) => `مبني على ${s.count} دفعات خلال ${s.period_days} يوماً. نستعمل نوع المصروف فقط.`,
    ignored: (n) => `لم تُستعمل ${n} عمليات غير مصنفة.`,
    useful: "مفيد", not_for_me: "لا يناسبني", see_card: "عرض البطاقة",
    thanks: "شكراً، تم التسجيل.",
    hidden_toast: "تم إخفاء البطاقة لمدة 90 يوماً. يمكنك إرجاعها من الإعدادات.",
    insufficient: "لا توجد عمليات كافية بعد لنصحك. هذه أنواع الحماية الموجودة.",
    empty: "لا توجد أفكار لك حالياً. كل أنواع الحماية موجودة أسفله.",
    unavailable: "الأفكار الشخصية غير متوفرة حالياً. أنواع الحماية ما زالت ظاهرة.",
    consent_title: "قبل التفعيل",
    consent_look: "ننظر فقط إلى:",
    consent_look_items: ["نوع مصاريفك (النقل، الدراسة، الزراعة…)", "خلال آخر 3 أشهر"],
    consent_never: "لا ننظر أبداً إلى:",
    consent_never_items: ["صحتك", "رصيدك", "لمن تدفع"],
    consent_stop: "يمكنك التوقف في أي وقت، وعندها تُمحى أفكارك وإجاباتك.",
    decline: "لا شكراً", accept: "أوافق",
    turned_on: "تم تفعيل الأفكار الشخصية.",
    turned_off: "تم إيقاف الأفكار الشخصية ومحو إجاباتك.",
    hidden_cards: "البطاقات المخفية", none_hidden: "لا توجد بطاقات مخفية.", restore: "إرجاع",
    restored: "تم إرجاع البطاقة.", personal: "الأفكار الشخصية",
    personal_on: "مفعّلة. يمكنك إيقافها من زر «لك».",
    personal_off: "غير مفعّلة.",
    error: "تعذّر تنفيذ العملية. تأكد أن الخادم يعمل ثم أعد المحاولة.",
    login_error: "تم رفض الدخول التجريبي. شغّل الخادم مع FINFORALL_DEMO_TOKENS.",
  },
};

const state = { lang: "fr", user: "baya", products: [], consent: false, compare: new Set() };
const $ = (sel) => document.querySelector(sel);
const t = (key, ...args) => { const v = T[state.lang][key]; return typeof v === "function" ? v(...args) : v; };

// Build DOM safely (never innerHTML with API text).
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) el.append(c);
  return el;
}

async function api(path, { method = "GET", body } = {}) {
  const headers = { Authorization: `Bearer ${TOKENS[state.user]}` };
  if (body) {
    headers["Content-Type"] = "application/json";
    headers["Idempotency-Key"] = crypto.randomUUID();
  }
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data?.error?.message || res.statusText), { status: res.status, code: data?.error?.code });
  return data;
}

let toastTimer;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3500);
}

// ---------------------------------------------------------------- language
function applyLang() {
  const phone = $("#phone");
  phone.lang = state.lang;
  phone.dir = state.lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
  document.querySelectorAll("[data-t-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.tLabel)));
  document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang)));
  $("#foryou-hint").textContent = t(state.consent ? "hint_on" : "hint_off");
}

// ---------------------------------------------------------------- catalog
async function loadCatalog() {
  const data = await fetch(`/api/v1/insurance/products?lang=${state.lang}&limit=50`).then((r) => r.json());
  state.products = data.items;
  renderTiles();
}

function product(id) { return state.products.find((p) => p.id === id); }

function renderTiles() {
  $("#tiles").replaceChildren(...state.products.map((p) => h("li", {},
    h("button", { type: "button", class: "tile", onclick: () => openDetail(p.id) },
      h("span", { class: "tile-icon", "aria-hidden": "true" }, ICONS[p.id] || "🛡️"),
      h("span", { class: "tile-title" }, p.title),
      state.compare.has(p.id) ? h("span", { class: "tile-mark" }, t("compare_mark")) : null,
    ),
  )));
  const bar = $("#compare-bar");
  bar.hidden = state.compare.size < 2;
  $("#open-compare").textContent = t("compare_btn", state.compare.size);
}

// ---------------------------------------------------------------- suggestions
async function loadSuggestions() {
  const box = $("#suggestions");
  if (!state.consent) { box.replaceChildren(); return; }
  try {
    const data = await api(`/api/v1/insurance/suggestions?lang=${state.lang}`);
    if (data.consent_required) { setConsent(false); box.replaceChildren(); return; }
    if (data.insufficient_data) { box.replaceChildren(h("p", { class: "note" }, t("insufficient"))); return; }
    if (!data.suggestions.length) { box.replaceChildren(h("p", { class: "note" }, t("empty"))); return; }
    box.replaceChildren(...data.suggestions.map((s) => ideaCard(s, data.ignored_uncategorized)));
  } catch (err) {
    box.replaceChildren(h("p", { class: "note error" }, err.status === 401 ? t("login_error") : t("unavailable")));
  }
}

function ideaCard(s, ignored) {
  const card = h("article", { class: "idea" },
    h("div", { class: "idea-head" },
      h("span", { class: "idea-icon", "aria-hidden": "true" }, ICONS[s.product_type] || "🛡️"),
      h("h3", {}, s.title),
    ),
    h("p", { class: "idea-reason" }, s.reason),
    h("details", {},
      h("summary", {}, t("why")),
      h("p", {}, t("why_text", s)),
      ignored ? h("p", {}, t("ignored", ignored)) : null,
    ),
    h("div", { class: "idea-actions" },
      h("button", { type: "button", class: "btn", onclick: (e) => sendFeedback(s.product_type, "useful", card, e.currentTarget) }, `👍 ${t("useful")}`),
      h("button", { type: "button", class: "btn", onclick: () => sendFeedback(s.product_type, "not_for_me", card) }, `✋ ${t("not_for_me")}`),
      h("button", { type: "button", class: "btn quiet", onclick: () => openDetail(s.product_type) }, t("see_card")),
    ),
  );
  return card;
}

async function sendFeedback(productType, value, card, button) {
  try {
    await api("/api/v1/insurance/feedback", { method: "POST", body: { product_type: productType, value } });
    if (value === "not_for_me") {
      card.classList.add("leaving");
      card.addEventListener("animationend", loadSuggestions, { once: true });
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) loadSuggestions();
      toast(t("hidden_toast"));
    } else {
      button.setAttribute("aria-pressed", "true");
      toast(t("thanks"));
    }
  } catch {
    toast(t("error"));
  }
}

// ---------------------------------------------------------------- consent
function setConsent(on) {
  state.consent = on;
  $("#consent-switch").checked = on;
  $("#foryou-hint").textContent = t(on ? "hint_on" : "hint_off");
}

async function loadConsent() {
  try {
    const data = await api("/api/v1/consents");
    setConsent(data.items.some((c) => c.purpose === "insurance_personalization" && c.granted));
    await loadSuggestions();
  } catch (err) {
    setConsent(false);
    $("#suggestions").replaceChildren(h("p", { class: "note error" }, err.status === 401 ? t("login_error") : t("error")));
  }
}

async function saveConsent(granted) {
  await api("/api/v1/consents", { method: "POST", body: { purpose: "insurance_personalization", granted } });
  setConsent(granted);
  toast(t(granted ? "turned_on" : "turned_off"));
  await loadSuggestions();
}

$("#consent-switch").addEventListener("change", async (e) => {
  if (e.target.checked) {
    e.target.checked = false; // stays off until the person accepts
    openConsent();
  } else {
    try { await saveConsent(false); } catch { setConsent(true); toast(t("error")); }
  }
});

function openConsent() {
  openSheet(
    h("h2", { id: "sheet-title" }, t("consent_title")),
    h("div", { class: "consent-block" }, h("p", {}, t("consent_look")),
      h("ul", { class: "consent-list" }, t("consent_look_items").map((i) => h("li", {}, i)))),
    h("div", { class: "consent-block" }, h("p", {}, t("consent_never")),
      h("ul", { class: "consent-list" }, t("consent_never_items").map((i) => h("li", {}, i)))),
    h("p", {}, t("consent_stop")),
    h("div", { class: "sheet-actions" },
      h("button", { type: "button", class: "btn", onclick: closeSheet }, t("decline")),
      h("button", { type: "button", class: "btn primary", onclick: async () => {
        closeSheet();
        try { await saveConsent(true); } catch (err) { toast(err.status === 401 ? t("login_error") : t("error")); }
      } }, t("accept")),
    ),
  );
}

// ---------------------------------------------------------------- detail & compare
function openDetail(id) {
  const p = product(id);
  if (!p) return;
  const inCompare = state.compare.has(id);
  openSheet(
    h("h2", { id: "sheet-title" }, h("span", { "aria-hidden": "true" }, ICONS[id] || "🛡️"), p.title),
    h("p", { class: "banner", role: "note" }, `⚠ ${t("banner")}`),
    h("dl", { class: "fields" }, FIELDS.flatMap((f) => [h("dt", {}, t(f)), h("dd", {}, p[f])])),
    h("div", { class: "sheet-actions" },
      h("button", { type: "button", class: "btn", "aria-pressed": String(inCompare), onclick: () => {
        if (inCompare) state.compare.delete(id);
        else if (state.compare.size < 3) state.compare.add(id);
        renderTiles();
        closeSheet();
      } }, t(inCompare ? "compare_remove" : "compare_add")),
      h("button", { type: "button", class: "btn primary", onclick: closeSheet }, t("close")),
    ),
  );
}

async function openCompare() {
  const ids = [...state.compare].join(",");
  let data;
  try { data = await fetch(`/api/v1/insurance/compare?ids=${ids}&lang=${state.lang}`).then((r) => r.json()); }
  catch { toast(t("error")); return; }
  openSheet(
    h("h2", { id: "sheet-title" }, t("compare_title")),
    h("p", { class: "banner", role: "note" }, `⚠ ${t("banner")}`),
    h("table", { class: "compare-table" },
      h("thead", {}, h("tr", {}, h("td", {}), data.items.map((p) => h("th", { scope: "col" }, `${ICONS[p.id] || ""} ${p.title}`)))),
      h("tbody", {}, FIELDS.map((f) => h("tr", {}, h("th", { scope: "row" }, t(f)), data.items.map((p) => h("td", {}, p[f]))))),
    ),
    h("div", { class: "sheet-actions" }, h("button", { type: "button", class: "btn primary", onclick: closeSheet }, t("close"))),
  );
}
$("#open-compare").addEventListener("click", openCompare);

// ---------------------------------------------------------------- settings
async function openSettings() {
  let hidden = [];
  if (state.consent) {
    try { hidden = (await api("/api/v1/insurance/feedback")).items.filter((f) => f.value === "not_for_me"); } catch { /* shown as none */ }
  }
  const list = hidden.length
    ? h("ul", { class: "hidden-list" }, hidden.map((f) => h("li", {},
        h("span", {}, `${ICONS[f.product_type] || ""} ${product(f.product_type)?.title || f.product_type}`),
        h("button", { type: "button", class: "btn", onclick: async () => {
          try {
            await api("/api/v1/insurance/feedback", { method: "POST", body: { product_type: f.product_type, value: "reset" } });
            toast(t("restored"));
            closeSheet();
            await loadSuggestions();
          } catch { toast(t("error")); }
        } }, t("restore")))))
    : h("p", {}, t("none_hidden"));
  openSheet(
    h("h2", { id: "sheet-title" }, t("settings")),
    h("div", { class: "consent-block" }, h("p", {}, t("personal")), h("span", {}, t(state.consent ? "personal_on" : "personal_off"))),
    h("div", { class: "consent-block" }, h("p", {}, t("hidden_cards")), list),
    h("div", { class: "sheet-actions" }, h("button", { type: "button", class: "btn primary", onclick: closeSheet }, t("close"))),
  );
}
$("#open-settings").addEventListener("click", openSettings);

// ---------------------------------------------------------------- sheet helpers
function openSheet(...content) {
  const sheet = $("#sheet");
  sheet.lang = state.lang;
  sheet.dir = state.lang === "ar" ? "rtl" : "ltr";
  $("#sheet-body").replaceChildren(...content);
  if (!sheet.open) sheet.showModal();
}
function closeSheet() { $("#sheet").close(); }
$("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") closeSheet(); });

// ---------------------------------------------------------------- start
document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", async () => {
  state.lang = b.dataset.lang;
  applyLang();
  await loadCatalog();
  await loadSuggestions();
}));

$("#persona").addEventListener("change", async (e) => {
  state.user = e.target.value;
  await loadConsent();
});

(async function start() {
  applyLang();
  await loadCatalog();
  await loadConsent();
})();
