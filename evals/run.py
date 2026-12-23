"""Parser + reader evals against Bedrock (needs AWS_PROFILE for the app account).

  python -m evals.run                         # configured models, text cases (+ screenshots if present)
  python -m evals.run --candidate haiku-4.5   # one candidate from config/models.yaml
  python -m evals.run --suite matrix          # every candidate → scorecard

Screenshot cases: put images in evals/private/ (git-ignored; keep the master copies in S3 under evals/private/)
each with a sidecar <name>.yaml: {today: YYYY-MM-DD, steps: 81234, week_end: YYYY-MM-DD | null, ok: true}.
Results → evals/results/<timestamp>.json. Code checks are exact; there is no judge model.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import date
from pathlib import Path

import yaml

os.environ.setdefault("APPHUB_USAGE", "off")

from stepchallenge import llm, parse
from stepchallenge.domain import weeks
from stepchallenge.settings import load_config

HERE = Path(__file__).parent
NAMES = {"Clayton": "clayton", "Ashley": "ashley"}


def _key(name: str, sender: str) -> str | None:
    return NAMES[sender] if name.strip().lower() in ("me", "i", "myself") else NAMES.get(name.strip().title())


def text_case(c: dict, today: date, overrides: dict | None) -> dict:
    sender = c.get("sender", "Clayton")
    t0 = time.monotonic()
    try:
        p = parse.parse_text(c["text"], today=today, sender=sender, names=list(NAMES), overrides=overrides)
    except llm.ModelError as e:
        return {"id": c["id"], "ok": False, "error": str(e)}
    exp = c["expect"]
    got = {"intent": p.intent}
    ok = p.intent == exp["intent"]
    if exp["intent"] == "entry":
        try:
            got["entries"] = [[_key(e.person, sender), e.steps, weeks.resolve(e.week, today).isoformat()]
                              for e in p.entries]
        except Exception as e:
            got["entries"] = f"error: {e}"
        ok = ok and got["entries"] == exp["entries"]
    if exp["intent"] == "question":
        got["question"] = p.question
        ok = ok and p.question == exp["question"]
    m = p.model or {}
    return {"id": c["id"], "ok": ok, "got": got, "want": exp, "model": m.get("model_id"),
            "cost_usd": m.get("cost_usd"), "ms": int((time.monotonic() - t0) * 1000)}


def screenshot_cases(overrides: dict | None) -> list[dict]:
    out = []
    for img in sorted((HERE / "private").glob("*")):
        fmt = parse.image_format(img.name)
        side = img.with_suffix(".yaml")
        if not fmt or not side.exists():
            continue
        exp = yaml.safe_load(side.read_text())
        t0 = time.monotonic()
        try:
            r = parse.read_screenshot(img.read_bytes(), fmt, today=date.fromisoformat(str(exp["today"])),
                                      overrides=overrides)
        except llm.ModelError as e:
            out.append({"id": img.name, "ok": False, "error": str(e)})
            continue
        got = {"ok": r.ok, "steps": r.steps, "week_end": r.week.isoformat() if r.week else None}
        want = {"ok": exp.get("ok", True), "steps": exp.get("steps"), "week_end": exp.get("week_end")}
        m = r.model or {}
        out.append({"id": img.name, "ok": got == want, "got": got, "want": want, "model": m.get("model_id"),
                    "cost_usd": m.get("cost_usd"), "ms": int((time.monotonic() - t0) * 1000)})
    return out


def run(overrides: dict | None, label: str) -> dict:
    spec = yaml.safe_load((HERE / "cases" / "text.yaml").read_text())
    today = date.fromisoformat(spec["today"])
    rows = [text_case(c, today, overrides) for c in spec["cases"]] + screenshot_cases(overrides)
    passed = sum(r["ok"] for r in rows)
    cost = sum(r.get("cost_usd") or 0 for r in rows)
    print(f"\n== {label}: {passed}/{len(rows)} passed · ${cost:.4f}")
    for r in rows:
        if not r["ok"]:
            print(f"  FAIL {r['id']}: got {r.get('got') or r.get('error')} want {r.get('want')}")
    return {"label": label, "passed": passed, "total": len(rows), "cost_usd": round(cost, 5), "rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["default", "matrix"], default="default")
    ap.add_argument("--candidate")
    a = ap.parse_args()
    cands = load_config("models").get("candidates") or {}
    if a.suite == "matrix":
        results = [run(o, name) for name, o in cands.items()]
    elif a.candidate:
        results = [run(cands[a.candidate], a.candidate)]
    else:
        results = [run(None, "configured")]
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(results, indent=1, default=str))
    print("\nscorecard:")
    for r in results:
        print(f"  {r['label']:<14} {r['passed']:>3}/{r['total']}  ${r['cost_usd']:.4f}")
    print(f"→ {path}")


if __name__ == "__main__":
    main()
