/* Entry point: registers the six tabs, wires the header (persona, language, tabs) and boots. */
import { api, applyChrome, catalog, go, loadCatalog, onAfterRender, registerView, safeSet, state } from "./core.js";
import { renderGoals } from "./goals.js";
import { renderJourney } from "./journey.js";
import { renderLab } from "./lab.js";
import { renderLearn } from "./learn.js";
import { initMentor, loadMentorStatus, refreshNudges, resetMentor } from "./mentor.js";
import { renderMoney } from "./money.js";
import { renderProfile } from "./profile.js";

registerView("journey", renderJourney);
registerView("learn", renderLearn);
registerView("lab", renderLab);
registerView("money", renderMoney);
registerView("goals", renderGoals);
registerView("profile", renderProfile);
onAfterRender(refreshNudges);
initMentor();

async function setLanguage(lang) {
  state.lang = lang;
  try { await api("/me", { method: "PATCH", body: { language: lang } }); } catch { /* shown on next render */ }
  go(state.tab, state.params);
}

document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => go(b.dataset.tab)));
document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => setLanguage(b.dataset.lang)));
document.getElementById("persona").addEventListener("change", async (ev) => {
  state.token = ev.target.value;
  safeSet("aut.token", state.token);
  resetMentor();
  await boot();
});

async function boot() {
  try { state.lang = (await api("/me")).language; } catch { /* unauthenticated: the view shows the error */ }
  applyChrome();
  catalog.lessons = [];
  try { await loadCatalog(); } catch { /* shown by views */ }
  await loadMentorStatus();
  go("journey");
}
boot();
