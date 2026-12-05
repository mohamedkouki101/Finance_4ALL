"""Spot the red flags. score_pct = round(100 * (found - false_alarms) / len(red_flags)), clamped 0..100."""
from __future__ import annotations


def run(params: dict, decisions: dict) -> dict:
    red_flags: list[str] = list(params["red_flags"])
    decoys: list[str] = list(params.get("decoys", []))
    selected = decisions.get("selected") or []
    if not isinstance(selected, list):
        raise ValueError("selected must be a list")
    unknown = [s for s in selected if s not in red_flags and s not in decoys]
    if unknown:
        raise ValueError("selected contains unknown options")
    chosen = set(selected)
    found = [f for f in red_flags if f in chosen]
    missed = [f for f in red_flags if f not in chosen]
    false_alarms = [d for d in decoys if d in chosen]
    raw = round(100 * (len(found) - len(false_alarms)) / len(red_flags)) if red_flags else 0
    return {"found": found, "missed": missed, "false_alarms": false_alarms,
            "score_pct": max(0, min(100, raw)), "total_red_flags": len(red_flags)}


def passed(outputs: dict) -> bool:
    return outputs["score_pct"] >= 67
