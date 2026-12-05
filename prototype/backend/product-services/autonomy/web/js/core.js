/* FINFORALL AUTONOMY demo: shared state, strings, helpers and the view registry. Vanilla ES modules, no build.
   Every number shown comes from the API; the UI never computes money. */

export const API = "/api/v1/autonomy";
export const SCOPES = {
  llm: "aut.ai_mentor.external_llm",
  spending: "aut.personalize.spending_summary",
  goals: "aut.personalize.savings_goals",
};

export const T = {
  fr: {
    brand: "Autonomie financière (démo, données fictives)",
    tabs: { journey: "Parcours", learn: "Apprendre", lab: "Labo", money: "Mon argent", goals: "Objectifs", profile: "Profil" },
    error: "Action impossible",
    back: "Retour", start: "Commencer", later: "Plus tard", ignore: "Ignorer", why: "Pourquoi ?", go: "Y aller",
    save: "Enregistrer", saved: "Enregistré", allow: "Autoriser", withdraw: "Retirer l'autorisation",
    insufficient: "Données insuffisantes pour l'instant : rien n'est inventé.",
    simulatedData: "données simulées", fictional: "Fictif", mine: "Saisi par vous", solo: "Sans aide",
    // Journey
    journeyTitle: "Votre parcours",
    journeyLead: "Apprendre, s'entraîner, expliquer, puis réussir seul·e. Les étapes viennent de vos résultats.",
    focusTitle: "Compétences à travailler maintenant",
    allMastered: "Toutes les compétences sont maîtrisées. Bravo ! Le labo reste ouvert pour s'entraîner.",
    stepKinds: { lesson: "Leçon", practice: "S'entraîner", explain: "Expliquer votre décision", challenge: "Défi sans aide" },
    stepStatus: { done: "fait", current: "maintenant", available: "possible", locked: "verrouillé" },
    lockedWhy: "Se débloque à l'étape « Applique ».",
    otherSteps: "Autres étapes proposées",
    noSteps: "Aucune autre étape ouverte.",
    assessment: "Point de départ", reassessment: "Refaire le point", takeAssessment: "Faire le point (10 questions)",
    // Learn
    learnTitle: "Apprendre",
    lessons: "Leçons", scenarios: "Situations d'entraînement", challenges: "Défis en autonomie",
    read: "Lire", practiseLab: "S'entraîner dans le labo", tryChallenge: "Relever le défi",
    check: "Vérifier mes réponses", correct: "Juste", wrong: "À revoir", score: (c, n) => `${c} / ${n} justes`,
    explainMistakes: "Expliquer mes erreurs", explainMsg: "Peux-tu m'expliquer mes erreurs ?",
    commentExplanation: "Commenter mon explication", commentMsg: "Que penses-tu de mon explication ?",
    // Lab
    labTitle: "Labo",
    labLead: "Changez les chiffres et voyez le résultat tout de suite. Rien n'est enregistré tant que vous ne validez pas.",
    soloNote: "Défi en autonomie : pas d'indice, pas d'aperçu, mentor désactivé. Vous décidez seul·e.",
    inputs: "Vos chiffres", inputsHelp: "Saisissez vos montants (ils restent dans cette démo).", perMonth: "DT par mois",
    preview: "Aperçu en direct (rien n'est enregistré)", previewEmpty: "Remplissez les montants pour voir l'aperçu.",
    events: "Imprévus", eventLine: (m, a) => `mois ${m} : ${a}`,
    compareAdd: "Ajouter à la comparaison", compareClear: "Vider la comparaison", compareTitle: "Comparer vos options",
    compareHint: "Ajoutez 2 ou 3 options pour les comparer.", option: (n) => `Option ${n}`, best: "meilleure",
    metrics: { min_balance: "Solde le plus bas", total_cost: "Coût du crédit", score_pct: "Score",
               months_needed: "Mois nécessaires", left_over: "Reste en fin de mois", total_paid: "Total payé" },
    explanation: "Expliquez votre décision avec vos mots (facultatif, 600 caractères)",
    reasons: "Pourquoi cette décision ? (cochez vos raisons)",
    submitDecision: "Valider ma décision", hint: "Indice", hintsLeft: (n) => `${n} indice(s) restant(s)`, noHints: "Plus d'indice",
    passed: "Réussi : décision et raisons tiennent la route.", failed: "Pas encore : regardez le résultat, puis réessayez.",
    previewOk: "Cette option tient la route.", previewKo: "Cette option pose problème.",
    helpful: "utile", notHelpful: "peu utile",
    shortfall: (m) => `L'argent manque au mois ${m}.`, noShortfall: "L'argent suffit chaque mois.",
    safe: (a) => `Le maximum sûr était ${a} par mois.`,
    offer: "Offre", monthly: "Mensualité", totalRepaid: "Total remboursé", totalCost: "Coût du crédit",
    cheapest: "la moins chère", yourChoice: "votre choix",
    found: "Repérés", missed: "Manqués", falseAlarms: "Fausses alertes",
    goal: { reached: "Objectif déjà atteint.", on_track: (n) => `Objectif atteint en ${n} mois à ce rythme.`,
            no_contribution: "Sans versement mensuel, l'objectif n'avance pas.", insufficient_data: "Données insuffisantes." },
    budget: { monthly_income: "Revenu par mois", fixed_costs: "Charges fixes", planned: "Total prévu", left_over: "Reste",
              savings_share_pct: "Part épargnée", over_budget_by: "Dépassement" },
    purchase: { cash: "Payer comptant", installments: "Payer en plusieurs fois", save_first: "Épargner d'abord",
                total_paid: "Total payé", months_until_owned: "Mois avant de l'avoir", buffer_left: "Réserve restante",
                cheapestSafe: "la moins chère en gardant une réserve", never: "jamais" },
    // Money
    moneyTitle: "Mon argent",
    moneyLead: "Vos dépenses par catégorie, semaine ou mois. Données simulées pour cette démo.",
    consentTitle: "Utiliser l'historique de votre portefeuille ?",
    consentText: "Pour afficher vos totaux et le résumé du jour, FINFORALL lit l'historique (simulé) de votre portefeuille. Seuls des totaux sont calculés ; vous pouvez retirer cette autorisation à tout moment.",
    week: "Semaine", month: "Mois", prev: "Précédent", next: "Suivant",
    actual: "réel", pending: "en attente", estimate: "estimation", failedLabel: "échoués (non comptés)",
    inflow: "Entrées", outflow: "Sorties", net: "Solde de la période",
    byCategory: "Par catégorie", change: (p) => `${p > 0 ? "+" : ""}${p} % par rapport à la période d'avant`,
    changeNone: "Pas de comparaison possible avec la période d'avant.",
    monthEnd: (a) => `Fin de mois au rythme actuel : ${a}`,
    transactions: "Opérations", applyAll: "pour tout ce bénéficiaire", corrected: "Catégorie mise à jour",
    sources: { rule: "règle", user: "vous" },
    statuses: { completed: "", pending: "en attente", failed: "échoué" },
    categories: { food: "Alimentation", transport: "Transport", phone_internet: "Téléphone et internet",
                  housing_utilities: "Logement et charges", health: "Santé", education: "Éducation",
                  family_support: "Aide à la famille", work_inputs: "Travail et intrants", savings: "Épargne",
                  cash_withdrawal: "Retrait d'espèces", fees: "Frais", income: "Revenus", transfers_in: "Transferts reçus", transfers_out: "Transferts envoyés",
                  other: "Autre", uncategorized: "Non classé" },
    debriefTitle: "Résumé du jour", debriefDate: "Jour", learnMore: "Pour aller plus loin",
    // Goals
    goalsTitle: "Objectifs d'épargne",
    goalsLead: "Vous notez ce que vous mettez de côté. Rien ne bouge sur votre compte.",
    newGoal: "Nouvel objectif", goalLabel: "Nom de l'objectif", goalTarget: "Montant visé (DT)", goalDate: "Date visée (facultatif)",
    create: "Créer", noGoals: "Pas encore d'objectif.",
    savedOf: (s, t) => `${s} mis de côté sur ${t}`, remaining: (r) => `Reste ${r}`,
    entryAmount: "Montant (DT)", setAside: "J'ai mis de côté", tookBack: "J'ai repris",
    plan: "Si je mets de côté chaque mois (DT)", compute: "Calculer",
    monthsNeeded: (n) => `${n} mois à ce rythme`, onTime: "dans les temps", late: "après la date visée",
    suggestion: (a) => `Suggestion : ${a} par mois (estimation à partir de votre portefeuille simulé)`,
    suggestionWhy: { no_consent: "Autorisez « Mon argent » pour une suggestion basée sur vos données.",
                     insufficient_data: "Pas assez de mois de données pour une suggestion.",
                     no_surplus: "Vos derniers mois ne laissent pas de surplus : pas de suggestion." },
    exploreLab: "Explorer dans le labo", archive: "Archiver",
    statusNames: { active: "en cours", achieved: "atteint", archived: "archivé" },
    selfReported: "déclaré par vous", goalsConsent: "Utiliser mes objectifs dans le labo (situation personnelle)",
    // Profile
    profileTitle: "Profil et rapport",
    timeline: "Évolution", learned: "Leçons réussies", challengesDone: "Défis réussis seul·e",
    decisionQuality: "Qualité des décisions",
    domains: { budgeting: "Budget", saving: "Épargne", credit: "Crédit", safety: "Sécurité", risk: "Imprévus" }, firstLatest: (f, l, n) => `début ${f} → dernier ${l} (${n} essai(s))`,
    needsWork: "À travailler", nextSteps: "Prochaines étapes", nothingYet: "Rien pour l'instant.",
    evidenceTitle: "D'où viennent ces informations", evidence: { learning: "apprentissage", simulated: "simulation",
      self_reported: "déclaré par vous", platform: "portefeuille (simulé)" },
    evLearning: (n, a) => `${n} leçon(s) réussie(s), ${a} point(s) d'étape`,
    evSimulated: (n, p) => `${n} simulation(s)${p === null ? "" : `, ${p} réussie(s)`}`,
    evSelf: (w) => `${w} semaine(s) de bilan`,
    evPlatform: (m, p) => `${m} mois de données, ${p ?? "–"} avec un solde positif`,
    evPlatformOff: "Non utilisé (autorisation « Mon argent » non donnée).",
    checkinTitle: "Bilan de la semaine", checkinLead: "Vos réponses restent les vôtres ; elles ne sont pas vérifiées.",
    checkin: { tracked_spending: "J'ai noté mes dépenses en espèces pendant 3 jours",
               kept_budget: "J'ai nommé mes 3 charges fixes",
               set_aside: "J'ai mis de côté un petit montant après une rentrée d'argent",
               checked_offer: "J'ai demandé le prix total avant d'accepter" },
    weekOf: (d) => `semaine du ${d}`,
    settings: "Réglages", nudgesToggle: "Recevoir des suggestions du mentor",
    deleteData: "Supprimer mes données d'apprentissage", deleteConfirm: "Tout supprimer ? Cette action est définitive.",
    deleted: "Vos données ont été supprimées.",
    // Stages
    progressTitle: "Ce que vous savez faire",
    baseline: "Départ", latest: "Dernier point", assisted: "avec aide", independent: "seul·e",
    // Mentor
    mentor: "Mentor", mentorOpen: "Parler au mentor", mentorClose: "Fermer le mentor",
    mentorLabel: "Mentor IA", keysAvailable: (k) => `${k} clé(s) disponible(s)`, mentorOffline: "Mode hors-ligne : réponses automatiques.",
    consent: "Envoyer mes questions et mes résultats d'entraînement à Groq (service externe) pour des réponses personnalisées. Mon portefeuille seulement en totaux, et seulement si « Mon argent » est aussi autorisé.",
    modes: { explain: "Expliquer", teach: "Enseigner", challenge: "Défier", reflect: "Réfléchir", hint: "Indice" },
    ask: "Votre question", send: "Envoyer",
    viaSimulator: "chiffres calculés par le simulateur", viaWallet: "totaux de votre portefeuille simulé",
    auto: "réponse automatique", ai: "IA",
    aiBusy: (s) => (s ? `réponse automatique · IA occupée, réessayez dans ${s} s` : "réponse automatique · IA occupée"),
    aiError: "réponse automatique · IA indisponible", keysResting: (n, s) => `${n} au repos (de retour dans ${s} s)`, experimental: "derja expérimentale", arFallback: "réponse en arabe",
    suggested: "Proposé :", nudgesTitle: "Suggestions", dismiss: "Masquer", open: "Ouvrir", nudgesOff: "Suggestions désactivées.",
    footnote: "Prototype FINFORALL. Situations, portefeuilles et montants simulés ; aucun argent réel n'est déplacé.",
  },
  ar: {
    brand: "الاستقلالية المالية (عرض، بيانات خيالية)",
    tabs: { journey: "مساري", learn: "تعلّم", lab: "المختبر", money: "أموالي", goals: "أهدافي", profile: "ملفي" },
    error: "تعذّر الإجراء",
    back: "رجوع", start: "ابدأ", later: "لاحقًا", ignore: "تجاهل", why: "لماذا؟", go: "اذهب",
    save: "احفظ", saved: "تم الحفظ", allow: "اسمح", withdraw: "اسحب الإذن",
    insufficient: "البيانات غير كافية حاليًا: لا شيء مختلق.",
    simulatedData: "بيانات محاكاة", fictional: "خيالي", mine: "أدخلته أنت", solo: "دون مساعدة",
    journeyTitle: "مسارك",
    journeyLead: "تعلّم، تدرّب، اشرح، ثم انجح وحدك. الخطوات مبنية على نتائجك.",
    focusTitle: "مهارات للعمل عليها الآن",
    allMastered: "أتقنت كل المهارات. أحسنت! المختبر يبقى مفتوحًا للتدرّب.",
    stepKinds: { lesson: "درس", practice: "تدرّب", explain: "اشرح قرارك", challenge: "تحدٍّ دون مساعدة" },
    stepStatus: { done: "تمّ", current: "الآن", available: "متاح", locked: "مقفل" },
    lockedWhy: "يُفتح عند مرحلة «يطبّق».",
    otherSteps: "خطوات مقترحة أخرى",
    noSteps: "لا توجد خطوات أخرى مفتوحة.",
    assessment: "نقطة الانطلاق", reassessment: "إعادة التقييم", takeAssessment: "قيّم نفسك (10 أسئلة)",
    learnTitle: "تعلّم",
    lessons: "الدروس", scenarios: "وضعيات تدريبية", challenges: "تحديات مستقلة",
    read: "اقرأ", practiseLab: "تدرّب في المختبر", tryChallenge: "خض التحدي",
    check: "تحقّق من إجاباتي", correct: "صحيح", wrong: "راجِع", score: (c, n) => `${c} من ${n} صحيحة`,
    explainMistakes: "اشرح أخطائي", explainMsg: "هل يمكنك أن تشرح لي أخطائي؟",
    commentExplanation: "علّق على شرحي", commentMsg: "ما رأيك في شرحي؟",
    labTitle: "المختبر",
    labLead: "غيّر الأرقام وشاهد النتيجة فورًا. لا شيء يُحفظ قبل أن تؤكّد.",
    soloNote: "تحدٍّ مستقل: لا تلميحات ولا معاينة والمرشد معطّل. القرار لك وحدك.",
    inputs: "أرقامك", inputsHelp: "أدخل مبالغك (تبقى داخل هذا العرض).", perMonth: "د.ت في الشهر",
    preview: "معاينة مباشرة (لا شيء يُحفظ)", previewEmpty: "أدخل المبالغ لرؤية المعاينة.",
    events: "أحداث مفاجئة", eventLine: (m, a) => `الشهر ${m}: ${a}`,
    compareAdd: "أضف إلى المقارنة", compareClear: "أفرغ المقارنة", compareTitle: "قارن بين خياراتك",
    compareHint: "أضف خيارين أو ثلاثة للمقارنة.", option: (n) => `الخيار ${n}`, best: "الأفضل",
    metrics: { min_balance: "أدنى رصيد", total_cost: "كلفة القرض", score_pct: "النتيجة",
               months_needed: "الأشهر اللازمة", left_over: "الباقي آخر الشهر", total_paid: "المجموع المدفوع" },
    explanation: "اشرح قرارك بكلماتك (اختياري، 600 حرف)",
    reasons: "لماذا هذا القرار؟ (اختر أسبابك)",
    submitDecision: "أكّد قراري", hint: "تلميح", hintsLeft: (n) => `بقي ${n} تلميح`, noHints: "لا مزيد من التلميحات",
    passed: "نجحت: القرار والأسباب متماسكة.", failed: "ليس بعد: انظر إلى النتيجة ثم أعد المحاولة.",
    previewOk: "هذا الخيار متماسك.", previewKo: "هذا الخيار فيه مشكلة.",
    helpful: "مفيد", notHelpful: "غير مفيد",
    shortfall: (m) => `ينقص المال في الشهر ${m}.`, noShortfall: "المال يكفي كل شهر.",
    safe: (a) => `الحد الآمن كان ${a} في الشهر.`,
    offer: "العرض", monthly: "القسط الشهري", totalRepaid: "المجموع المسدَّد", totalCost: "كلفة القرض",
    cheapest: "الأقل كلفة", yourChoice: "اختيارك",
    found: "اكتشفت", missed: "فاتتك", falseAlarms: "إنذارات خاطئة",
    goal: { reached: "الهدف تحقق.", on_track: (n) => `يتحقق الهدف في ${n} شهر بهذا النسق.`,
            no_contribution: "دون مساهمة شهرية لا يتقدّم الهدف.", insufficient_data: "بيانات غير كافية." },
    budget: { monthly_income: "الدخل الشهري", fixed_costs: "المصاريف الثابتة", planned: "مجموع المخطط", left_over: "الباقي",
              savings_share_pct: "نسبة الادخار", over_budget_by: "التجاوز" },
    purchase: { cash: "الدفع نقدًا", installments: "الدفع بالتقسيط", save_first: "الادخار أولًا",
                total_paid: "المجموع المدفوع", months_until_owned: "الأشهر قبل امتلاكه", buffer_left: "الاحتياطي المتبقي",
                cheapestSafe: "الأقل كلفة مع الحفاظ على احتياطي", never: "أبدًا" },
    moneyTitle: "أموالي",
    moneyLead: "مصاريفك حسب الفئة، أسبوعيًا أو شهريًا. بيانات محاكاة لهذا العرض.",
    consentTitle: "هل نستعمل سجلّ محفظتك؟",
    consentText: "لعرض مجاميعك وملخص اليوم، يقرأ FINFORALL سجلّ محفظتك (المحاكى). تُحسب المجاميع فقط، ويمكنك سحب الإذن في أي وقت.",
    week: "أسبوع", month: "شهر", prev: "السابق", next: "التالي",
    actual: "فعلي", pending: "قيد الانتظار", estimate: "تقدير", failedLabel: "فاشلة (غير محسوبة)",
    inflow: "المداخيل", outflow: "المصاريف", net: "صافي الفترة",
    byCategory: "حسب الفئة", change: (p) => `${p > 0 ? "+" : ""}${p}% مقارنة بالفترة السابقة`,
    changeNone: "لا مقارنة ممكنة مع الفترة السابقة.",
    monthEnd: (a) => `آخر الشهر بالنسق الحالي: ${a}`,
    transactions: "العمليات", applyAll: "لكل عمليات هذا الطرف", corrected: "تم تحديث الفئة",
    sources: { rule: "قاعدة", user: "أنت" },
    statuses: { completed: "", pending: "قيد الانتظار", failed: "فاشلة" },
    categories: { food: "الغذاء", transport: "النقل", phone_internet: "الهاتف والإنترنت", housing_utilities: "السكن والفواتير",
                  health: "الصحة", education: "التعليم", family_support: "مساعدة العائلة", work_inputs: "العمل والمستلزمات",
                  savings: "الادخار", cash_withdrawal: "سحب نقدي", fees: "رسوم", income: "مداخيل", transfers_in: "تحويلات واردة", transfers_out: "تحويلات صادرة",
                  other: "أخرى", uncategorized: "غير مصنّف" },
    debriefTitle: "ملخص اليوم", debriefDate: "اليوم", learnMore: "للتعمّق",
    goalsTitle: "أهداف الادخار",
    goalsLead: "تسجّل ما تضعه جانبًا. لا شيء يتحرك في حسابك.",
    newGoal: "هدف جديد", goalLabel: "اسم الهدف", goalTarget: "المبلغ المستهدف (د.ت)", goalDate: "التاريخ المستهدف (اختياري)",
    create: "أنشئ", noGoals: "لا يوجد هدف بعد.",
    savedOf: (s, t) => `${s} مدّخرة من ${t}`, remaining: (r) => `الباقي ${r}`,
    entryAmount: "المبلغ (د.ت)", setAside: "وضعت جانبًا", tookBack: "استرجعت",
    plan: "إذا ادّخرت كل شهر (د.ت)", compute: "احسب",
    monthsNeeded: (n) => `${n} شهر بهذا النسق`, onTime: "في الموعد", late: "بعد التاريخ المستهدف",
    suggestion: (a) => `اقتراح: ${a} في الشهر (تقدير من محفظتك المحاكاة)`,
    suggestionWhy: { no_consent: "اسمح بـ«أموالي» للحصول على اقتراح مبني على بياناتك.",
                     insufficient_data: "لا توجد أشهر كافية من البيانات لتقديم اقتراح.",
                     no_surplus: "أشهرك الأخيرة لا تترك فائضًا: لا اقتراح." },
    exploreLab: "استكشف في المختبر", archive: "أرشف",
    statusNames: { active: "جارٍ", achieved: "تحقق", archived: "مؤرشف" },
    selfReported: "مصرّح به منك", goalsConsent: "استعمل أهدافي في المختبر (وضعية شخصية)",
    profileTitle: "الملف والتقرير",
    timeline: "التطور", learned: "دروس ناجحة", challengesDone: "تحديات نجحت فيها وحدك",
    decisionQuality: "جودة القرارات",
    domains: { budgeting: "الميزانية", saving: "الادخار", credit: "القروض", safety: "الأمان", risk: "الطوارئ" }, firstLatest: (f, l, n) => `البداية ${f} ← الأخير ${l} (${n} محاولة)`,
    needsWork: "للعمل عليه", nextSteps: "الخطوات القادمة", nothingYet: "لا شيء حاليًا.",
    evidenceTitle: "من أين تأتي هذه المعلومات", evidence: { learning: "تعلّم", simulated: "محاكاة",
      self_reported: "مصرّح به منك", platform: "المحفظة (محاكاة)" },
    evLearning: (n, a) => `${n} درس ناجح، ${a} تقييم`,
    evSimulated: (n, p) => `${n} محاكاة${p === null ? "" : `، ${p} ناجحة`}`,
    evSelf: (w) => `${w} أسبوع من المراجعة`,
    evPlatform: (m, p) => `${m} شهر من البيانات، ${p ?? "–"} بصافٍ إيجابي`,
    evPlatformOff: "غير مستعمل (لم يُمنح إذن «أموالي»).",
    checkinTitle: "مراجعة الأسبوع", checkinLead: "إجاباتك تخصّك؛ لا يتم التحقق منها.",
    checkin: { tracked_spending: "دوّنت مصاريفي النقدية لمدة 3 أيام",
               kept_budget: "سمّيت مصاريفي الثابتة الثلاث",
               set_aside: "وضعت مبلغًا صغيرًا جانبًا بعد دخول مال",
               checked_offer: "سألت عن الثمن الجملي قبل القبول" },
    weekOf: (d) => `أسبوع ${d}`,
    settings: "الإعدادات", nudgesToggle: "تلقي اقتراحات من المرشد",
    deleteData: "احذف بيانات تعلّمي", deleteConfirm: "حذف كل شيء؟ هذا الإجراء نهائي.",
    deleted: "تم حذف بياناتك.",
    progressTitle: "ما تستطيع فعله",
    baseline: "البداية", latest: "آخر تقييم", assisted: "بمساعدة", independent: "وحدك",
    mentor: "المرشد", mentorOpen: "تحدّث مع المرشد", mentorClose: "أغلق المرشد",
    mentorLabel: "مرشد ذكي", keysAvailable: (k) => `${k} مفتاح متاح`, mentorOffline: "وضع دون اتصال: إجابات آلية.",
    consent: "أرسل أسئلتي ونتائج تدريبي إلى Groq (خدمة خارجية) لإجابات مخصّصة. محفظتي في شكل مجاميع فقط، وفقط إذا سمحت أيضًا بـ«أموالي».",
    modes: { explain: "اشرح", teach: "علّم", challenge: "تحدَّني", reflect: "تأمّل", hint: "تلميح" },
    ask: "سؤالك", send: "أرسل",
    viaSimulator: "أرقام حسبها المحاكي", viaWallet: "مجاميع محفظتك المحاكاة",
    auto: "إجابة آلية", ai: "ذكاء اصطناعي",
    aiBusy: (s) => (s ? `إجابة آلية · المرشد مشغول، أعد المحاولة بعد ${s} ث` : "إجابة آلية · المرشد مشغول"),
    aiError: "إجابة آلية · المرشد غير متاح", keysResting: (n, s) => `${n} في استراحة (تعود بعد ${s} ث)`, experimental: "دارجة تجريبية", arFallback: "إجابة بالعربية",
    suggested: "مقترح:", nudgesTitle: "اقتراحات", dismiss: "إخفاء", open: "افتح", nudgesOff: "الاقتراحات معطّلة.",
    footnote: "نموذج FINFORALL. الوضعيات والمحافظ والمبالغ محاكاة؛ لا يتم تحويل أي مال حقيقي.",
  },
};
// Derja chrome: Arabic base with Tunisian wording where it matters (experimental).
/* Season in the Lab, golden rules, growth story (added with season-v1). */
Object.assign(T.fr, {
  seasonsTitle: "Saisons", seasonsLead: "Une année entière, mois par mois : chaque décision suit le mois suivant. Histoires fictives.",
  startSeason: "Commencer la saison", resumeSeason: "Reprendre", newRun: "Rejouer la saison", independentBadge: "Défi en autonomie",
  monthCard: (m, label) => `Mois ${m} · ${label}`, income: "Revenu du mois", costs: "Charges fixes + essentiel",
  instalments: "Échéances dues", balanceIn: "Argent disponible", reserveIn: "Réserve", familyDebt: "Dû à la famille",
  chooseOption: "Votre choix", setAsideLabel: "Mettre dans la réserve ce mois-ci (DT)", playMonth: "Jouer ce mois",
  predictTitle: "Avant de voir le résultat : qu'en pensez-vous ?", yes: "Oui", no: "Non", skip: "Passer",
  predRight: "Bien vu : votre prédiction était juste.", predWrong: "Ce n'est pas ce qui s'est passé : regardez pourquoi ci-dessous.",
  outcomeTitle: "Ce qui s'est passé", balanceOut: "Argent restant", reserveOut: "Réserve", setAsideApplied: "Mis en réserve",
  reserveUsed: "Pris dans la réserve", shortBy: (a) => `Il manquait ${a} : la famille a avancé cette somme.`,
  covered: "L'essentiel a été payé.", missing: (a) => `manque ${a}`, whyMatters: "Pourquoi c'est important", nextMonth: "Mois suivant",
  hintBtn: "Un indice", askMentorSeason: "Demander au mentor", mentorSeasonMsg: "Peux-tu m'aider à réfléchir à ce mois ?",
  debriefTitle2: "Bilan de la saison", lowestMonth: (m, a) => `Mois le plus bas : ${m} (${a})`,
  shortMonths: (l) => (l.length ? `Mois où il manquait de l'argent : ${l.join(", ")}` : "Aucun mois où l'argent a manqué."),
  absorbed: (n) => `${n} mois sur 12 avec l'essentiel payé`, reserveEnd: (a) => `Réserve à la fin : ${a}`,
  patterns: "Ce qui est revenu plusieurs fois", readRule: "Lire la règle d'or", discussMentor: "Discuter avec le mentor",
  discussMsg: "Parlons de ma saison : qu'est-ce qui s'est passé ?",
  replayFrom: (m) => `Rejouer depuis le mois ${m}`, replayTitle: "Rejouer autrement (rien n'est enregistré)",
  replayStart: "À partir du mois", replayRun: "Comparer les deux chemins", original: "Votre saison", replay: "Autre chemin",
  lowestBalance: "Solde le plus bas", seasonFictional: "Saison fictive",
  growthTitle: "Mon parcours", thenNow: "Avant → maintenant", firstRun: "première fois", latestRun: "dernière fois",
  gm: { lowest_balance: "Solde le plus bas", shortfall_months: "Mois où l'argent a manqué", events_absorbed: "Mois avec l'essentiel payé",
        months_unassisted: "Mois décidés sans aide", prediction_accuracy: "Prédictions justes" },
  patternsGone: "Ce qui ne revient plus", goneFor: (n) => `plus vu depuis ${n} saison(s)`,
  noGrowth: "Jouez la même saison deux fois pour voir votre évolution.",
  selfCheckTitle: "Votre confiance (ce que vous en pensez)", selfCheckScale: ["Pas du tout", "Un peu", "Moyennement", "Plutôt", "Tout à fait"],
  selfCheckDone: "Merci. Cela ne change pas votre progression.", selfCheckNext: "Prochaine question de confiance dans quelques jours.",
  previewAfterPredict: "Répondez à la question de prédiction (ou passez-la) pour voir l'aperçu.",
  predLock: "Valider ma prédiction", predMonth: "Mois (0 = jamais)",
  ruleTry: "Essayer dans le labo", ruleLabel: "La règle d'or", storyLabel: "L'histoire",
  yourSeason: "Votre saison",
});
Object.assign(T.ar, {
  seasonsTitle: "المواسم", seasonsLead: "سنة كاملة، شهرًا بعد شهر: كل قرار يتبع الشهر الذي بعده. قصص خيالية.",
  startSeason: "ابدأ الموسم", resumeSeason: "واصل", newRun: "أعد لعب الموسم", independentBadge: "تحدٍّ مستقل",
  monthCard: (m, label) => `الشهر ${m} · ${label}`, income: "دخل الشهر", costs: "المصاريف الثابتة + الأساسيات",
  instalments: "أقساط مستحقة", balanceIn: "المال المتوفّر", reserveIn: "الاحتياطي", familyDebt: "دَين للعائلة",
  chooseOption: "اختيارك", setAsideLabel: "ضع في الاحتياطي هذا الشهر (دينار)", playMonth: "العب هذا الشهر",
  predictTitle: "قبل رؤية النتيجة: ما رأيك؟", yes: "نعم", no: "لا", skip: "تخطَّ",
  predRight: "أحسنت: توقّعك كان صحيحًا.", predWrong: "ليس هذا ما حدث: انظر السبب أسفله.",
  outcomeTitle: "ما الذي حدث", balanceOut: "المال المتبقّي", reserveOut: "الاحتياطي", setAsideApplied: "وُضع في الاحتياطي",
  reserveUsed: "أُخذ من الاحتياطي", shortBy: (a) => `نقص ${a}: العائلة أقرضت هذا المبلغ.`,
  covered: "تم دفع الأساسيات.", missing: (a) => `نقص ${a}`, whyMatters: "لماذا هذا مهم", nextMonth: "الشهر التالي",
  hintBtn: "تلميح", askMentorSeason: "اسأل المرشد", mentorSeasonMsg: "هل تساعدني على التفكير في هذا الشهر؟",
  debriefTitle2: "حصيلة الموسم", lowestMonth: (m, a) => `أصعب شهر: ${m} (${a})`,
  shortMonths: (l) => (l.length ? `أشهر نقص فيها المال: ${l.join("، ")}` : "لم ينقص المال في أي شهر."),
  absorbed: (n) => `${n} أشهر من 12 دُفعت فيها الأساسيات`, reserveEnd: (a) => `الاحتياطي في النهاية: ${a}`,
  patterns: "ما تكرّر عدة مرات", readRule: "اقرأ القاعدة الذهبية", discussMentor: "ناقش مع المرشد",
  discussMsg: "لنتحدث عن موسمي: ماذا حدث؟",
  replayFrom: (m) => `أعد اللعب من الشهر ${m}`, replayTitle: "أعد اللعب بطريقة أخرى (لا شيء يُحفظ)",
  replayStart: "ابتداءً من الشهر", replayRun: "قارن الطريقين", original: "موسمك", replay: "طريق آخر",
  lowestBalance: "أدنى رصيد", seasonFictional: "موسم خيالي",
  growthTitle: "مساري", thenNow: "قبل ← الآن", firstRun: "المرة الأولى", latestRun: "المرة الأخيرة",
  gm: { lowest_balance: "أدنى رصيد", shortfall_months: "أشهر نقص فيها المال", events_absorbed: "أشهر دُفعت فيها الأساسيات",
        months_unassisted: "أشهر قُرّرت دون مساعدة", prediction_accuracy: "توقّعات صحيحة" },
  patternsGone: "ما لم يعد يتكرّر", goneFor: (n) => `لم يُلاحظ منذ ${n} موسم/مواسم`,
  noGrowth: "العب نفس الموسم مرتين لترى تطورك.",
  selfCheckTitle: "ثقتك (رأيك الشخصي)", selfCheckScale: ["إطلاقًا", "قليلًا", "متوسط", "إلى حدّ ما", "تمامًا"],
  selfCheckDone: "شكرًا. هذا لا يغيّر تقدّمك.", selfCheckNext: "سؤال الثقة القادم بعد بضعة أيام.",
  previewAfterPredict: "أجب عن سؤال التوقّع (أو تخطَّه) لترى المعاينة.",
  predLock: "ثبّت توقّعي", predMonth: "الشهر (0 = أبدًا)",
  ruleTry: "جرّب في المختبر", ruleLabel: "القاعدة الذهبية", storyLabel: "القصة",
  yourSeason: "موسمك",
});
T.tn = Object.assign({}, T.ar, {
  brand: "تتعلّم تتصرّف في فلوسك (تجربة، أرقام موش حقيقية)",
  tabs: { journey: "الثنية متاعي", learn: "اتعلّم", lab: "المخبر", money: "فلوسي", goals: "أهدافي", profile: "وين وصلت" },
  start: "ابدا", later: "من بعد", ignore: "خلّيها", why: "علاش؟", go: "إمشي",
  journeyTitle: "الثنية متاعك", focusTitle: "شنوّة نخدمو عليه توّا",
  practiseLab: "تدرّب في المخبر", tryChallenge: "جرّب وحدك",
  soloNote: "تحدّي وحدك: ما فماش تلميحات ولا معاينة والموجّه مطفي. القرار متاعك.",
  submitDecision: "ثبّت القرار متاعي",
  passed: "نجحت: القرار والأسباب متاعك صحاح.", failed: "موش توّا: شوف النتيجة وعاود جرّب.",
  explainMistakes: "فسّرلي غلطاتي", explainMsg: "تنجم تفسّرلي غلطاتي؟",
  moneyTitle: "فلوسي", setAside: "حطّيت على جنب", tookBack: "رجّعت",
  mentor: "الموجّه", mentorOpen: "احكي مع الموجّه", mentorClose: "سكّر الموجّه",
  ask: "سؤالك", send: "ابعث",
  consent: "نبعث أسئلتي ونتائج التدريب متاعي لـGroq (خدمة برّانية) باش الإجابات تكون على قياسي. المحفظة كان مجاميع، وكان إذا سمحت زادة بـ«فلوسي».",
  footnote: "نموذج FINFORALL. الوضعيات والمحافظ والفلوس موش حقيقية؛ حتى فلوس حقيقية ما تتحرّك.",
});

export const DIM = {
  fr: { knowledge: "Connaissances", decision_making: "Prise de décision", planning: "Planification",
        risk_awareness: "Conscience des risques", confidence_independence: "Confiance et autonomie" },
  ar: { knowledge: "المعارف", decision_making: "اتخاذ القرار", planning: "التخطيط",
        risk_awareness: "الوعي بالمخاطر", confidence_independence: "الثقة والاستقلالية" },
};
DIM.tn = DIM.ar;
export const STAGE = {
  fr: { none: "Pas encore commencé", discover: "Comprend", apply: "Applique", master: "Maîtrise seul·e" },
  ar: { none: "لم يبدأ بعد", discover: "يفهم", apply: "يطبّق", master: "يتقن وحده" },
};
STAGE.tn = { none: "ما بدينا", discover: "فاهم", apply: "يطبّق", master: "يعرف وحدو" };
export const STAGE_RANK = { none: 0, discover: 1, apply: 2, master: 3 };

export const state = {
  token: safeGet("aut.token") || "demo-baya",
  lang: "fr",
  tab: "journey",
  params: {},
  openSim: null, // {id, mentorAllowed}
  openSeason: null, // {id, mentorAllowed}
};

function safeGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
export function safeSet(key, value) { try { localStorage.setItem(key, value); } catch { /* private mode */ } }

export const t = () => T[state.lang];
export const ui = (lang = state.lang) => (lang === "fr" ? "fr" : "ar"); // content language (tn reads ar)
export const txt = (obj) => (obj ? obj[ui()] || obj.fr : "");

export function h(tag, attrs = {}, ...children) {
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

/** Engine outputs are integer millimes. */
export function money(millimes) {
  if (typeof millimes !== "number") return millimes === null || millimes === undefined ? "–" : String(millimes);
  const sign = millimes < 0 ? "-" : "";
  const abs = Math.abs(millimes);
  return `${sign}${Math.floor(abs / 1000)}.${String(abs % 1000).padStart(3, "0")} DT`;
}
/** API amounts are already "12.500" strings: only add the currency. */
export const dt = (s) => (s === null || s === undefined ? "–" : `${s} DT`);

/** One idempotency key per form instance: a double-click resends the same key and the server replays. */
export const formKey = () => crypto.randomUUID();

export async function api(path, { method = "GET", body, headers = {} } = {}) {
  const res = await fetch(API + path, {
    method,
    headers: { Authorization: `Bearer ${state.token}`, ...(body ? { "Content-Type": "application/json" } : {}), ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const err = new Error(typeof detail === "object" && !Array.isArray(detail) ? detail.message : res.statusText);
    err.code = detail?.code;
    err.status = res.status;
    throw err;
  }
  return data;
}

export function showError(err, where) {
  (where || document.getElementById("app")).prepend(h("p", { class: "error", role: "alert" }, `${t().error} : ${err.message}`));
}

export const badge = (cls, label) => h("span", { class: `badge ${cls}` }, label);

export function renderStages(stages, progress = null) {
  const list = h("ul", { class: "stages", "aria-label": t().progressTitle });
  for (const [dim, stage] of Object.entries(stages)) {
    const rank = STAGE_RANK[stage];
    const track = h("span", { class: "track", "aria-hidden": "true" }, [1, 2, 3].map((i) => h("span", { class: i <= rank ? "on" : "" })));
    const row = h("li", { class: "stage" }, h("span", { class: "name" }, DIM[state.lang][dim]), h("span", {}, track),
      h("small", {}, STAGE[state.lang][stage]));
    if (progress) {
      const b = progress.baseline?.[dim], l = progress.latest?.[dim], c = progress.evidence_counts?.[dim];
      if (c) row.append(h("small", {}, `${t().baseline} ${b ?? "–"}% · ${t().latest} ${l ?? "–"}% · ${c.independent} ${t().independent}, ${c.assisted} ${t().assisted}`));
    }
    list.append(row);
  }
  return h("section", {}, list);
}

/* Catalog of lessons and scenarios (titles for steps, recommendations, nudges). */
export const catalog = { lessons: [], scenarios: [] };
export async function loadCatalog() {
  if (!catalog.lessons.length) [catalog.lessons, catalog.scenarios] = await Promise.all([api("/lessons"), api("/scenarios")]);
}
export function titleOf(kind, id) {
  if (kind === "take_baseline") return t().assessment;
  if (kind === "take_reassessment") return t().reassessment;
  const pool = kind === "lesson" ? catalog.lessons : catalog.scenarios;
  const item = pool.find((x) => x.id === id);
  return item ? txt(item.title) : id;
}

/* View registry: tabs register a render function; go() switches tab and renders it. */
const views = {};
const chromeHooks = [];
const afterRender = [];
export const registerView = (name, fn) => { views[name] = fn; };
export const onChrome = (fn) => chromeHooks.push(fn);
export const onAfterRender = (fn) => afterRender.push(fn);

export function applyChrome() {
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
  chromeHooks.forEach((fn) => fn());
}

export async function go(tab, params = {}) {
  state.tab = tab;
  state.params = params;
  state.openSim = null;
  state.openSeason = null;
  applyChrome();
  const app = document.getElementById("app");
  app.replaceChildren();
  try { await views[tab](params); } catch (e) { showError(e); }
  afterRender.forEach((fn) => fn());
}
export const rerender = () => go(state.tab, state.params);
