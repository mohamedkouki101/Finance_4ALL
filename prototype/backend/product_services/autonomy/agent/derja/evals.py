"""Derja renderer eval: number preservation (automatic, must be 100%) + a sheet for human rating.

Run from prototype/backend/product_services (Groq keys from prototype/.env):

    python -m autonomy.agent.derja.evals --renderer groq [--out derja_eval_groq.md]

A Tunisian teammate rates each line 1-5 for naturalness in the output file; the default renderer is
chosen from those ratings (record the result in autonomy/README.md).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ANSWERS = [
    "ينقص المال في الشهر 7 عندما تنفق 260.000 د.ت في الشهر.",
    "الحد الآمن للإنفاق هو 150.000 د.ت في الشهر.",
    "في نهاية السنة يصبح الرصيد -1320.000 د.ت.",
    "مع إنفاق 200.000 د.ت في الشهر يصبح الرصيد سالبًا في الشهر 10.",
    "العرض A هو الأقل كلفة إجمالًا: 161.664 د.ت زيادة على المبلغ.",
    "العرض B يكلّف 180.192 د.ت زيادة على المبلغ.",
    "اكتشفت 3 من 4 علامات تحذير، مع إنذار خاطئ واحد.",
    "لا تعطِ أبدًا الرمز السري لأي شخص، حتى لو قال إنه من البنك.",
    "بهذا النسق، يتحقق الهدف في 11 شهر.",
    "دون مساهمة شهرية لا يمكن بلوغ الهدف.",
    "بيانات غير كافية: ينقص المبلغ المستهدف.",
    "الدخل الموسمي أمر عادي. المهم أن توزّع مال الموسم على كل الأشهر.",
    "قبل أي قرض، قارن الكلفة الإجمالية وليس القسط الشهري فقط.",
    "هذه الأرقام خيالية للتدريب، وليست بياناتك الحقيقية.",
    "جرّب أولًا بنفسك، ثم اطلب تلميحًا إذا احتجت.",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--renderer", choices=["groq", "ollama"], default="groq")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    os.environ["AUTONOMY_DERJA_RENDERER"] = args.renderer
    from ...config import get_settings, load_env_file
    from ..guards import numbers_in
    from . import get_derja_renderer, load_glossary

    load_env_file(Path(__file__).resolve().parents[5] / ".env")
    get_settings.cache_clear()
    renderer = get_derja_renderer()
    if renderer is None:
        print(f"Renderer '{args.renderer}' is not configured (keys / AUTONOMY_DERJA_OLLAMA_MODEL).")
        return 2
    rows, kept = [], 0
    for i, answer in enumerate(ANSWERS, start=1):
        try:
            out = renderer.render(answer, glossary=load_glossary()).strip()
        except Exception as exc:
            out = f"[error: {type(exc).__name__}]"
        ok = numbers_in(out) == numbers_in(answer)
        kept += ok
        rows.append((i, answer, out, ok))
        print(f"{'OK ' if ok else 'BAD'} {i:>2}  {out}")
    out_path = Path(args.out or f"derja_eval_{args.renderer}.md")
    lines = [f"# Derja eval: renderer={args.renderer}", "", f"Numbers preserved: {kept}/{len(ANSWERS)}", "",
             "| # | Arabic source | Derja output | numbers ok | naturalness 1-5 | notes |",
             "|---|---|---|---|---|---|"]
    lines += [f"| {i} | {a} | {o.replace('|', '/')} | {'yes' if ok else 'NO'} |  |  |" for i, a, o, ok in rows]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nNumbers preserved {kept}/{len(ANSWERS)}. Rating sheet: {out_path.resolve()}")
    return 0 if kept == len(ANSWERS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
