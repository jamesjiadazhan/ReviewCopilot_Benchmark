"""Second reviewer in CHECK mode: it never sees the article. It gets only the review's criteria and
reviewer 1's extracted framework elements, decision and rationale, and makes its own decision.

    OPENAI_API_KEY=... python3 check_reviewer.py --effort none     # checker = GPT-6 Luna, effort none
    OPENAI_API_KEY=... python3 check_reviewer.py --effort medium
    python3 check_reviewer.py --effort none --merge-only           # rebuild from saved checker outputs

Reviewer 1 is Luna run 1 (results/none for title/abstract, results/medium for full text), the same
run used as reviewer 1 in every other benchmark. The checker runs through ReviewCopilot's own code
(jobs._check_ta -> screening.check_prompt), with 2 articles per call at title/abstract and 1 at
full text, 50 parallel calls. Two combination rules are written, each scored by evaluate_examples.py:
  results/check_<effort>_ta|ft      include on conflict (the app's default rule)
  results/checkonly_<effort>_ta|ft  the checker's decision is final (for comparison only)
Checker statistics go to check_stats_<effort>.json.
"""
import argparse
import csv
import glob
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

csv.field_size_limit(10**9)
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
REPO = os.environ.get("REPO", os.path.join(HERE, "..", "ReviewCopilot"))
sys.path.insert(0, REPO)
from reviewcopilot import cli, jobs, llm  # noqa: E402
from reviewcopilot.frameworks import resolve_elements  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--effort", choices=["none", "low", "medium", "high"], required=True)
ap.add_argument("--model", default="gpt-6-luna")
ap.add_argument("--merge-only", action="store_true")
ap.add_argument("--only", nargs="*")
args = ap.parse_args()

SETS = {"juice_ta": "results/none", "fiber_ta": "results/none", "meijboom_ta": "results/none",
        "prediabetes_ta": "results/none", "juice_ft": "results/medium", "fiber_ft": "results/medium"}
RAW = f"results/check_raw_{args.effort}"


def newest(folder, name, pattern):
    for f in sorted(glob.glob(os.path.join(folder, "*", pattern)), key=os.path.getmtime, reverse=True):
        cfg = json.load(open(os.path.join(os.path.dirname(f), "run_config.json")))
        if cfg["settings"].get("name") == name and cfg.get("status", "done") == "done":
            return f, cfg
    raise SystemExit(f"missing reviewer-1 run {folder} {name}")


def load(path):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        return list(csv.DictReader(fh))


def settings_for(name):
    ns = argparse.Namespace(criteria=f"criteria/{name}.json", framework=None, element=None, criterion=[],
                            additional=None, strict=False, missing_threshold=None)
    s = cli.build_criteria(ns)
    s.update(batch_size=2 if name.endswith("_ta") else 1, workers=50, max_retries=3, name=f"check_{name}")
    return s


def run_checker(name, rows, key, s):
    """Returns {record key: (decision, rationale)} and the checker's token usage / cost."""
    elements = resolve_elements(s["framework"], s.get("custom_elements"))
    cfg = llm.ModelConfig.from_request({"provider": "openai", "model": args.model, "effort": args.effort,
                                        "temperature": 0 if args.effort == "none" else None})
    rv = {"second": cfg, "mode": "check", "conflict": "include", "arbiter": None}
    job = jobs.Job("ta" if name.endswith("_ta") else "ft", cfg, s, tempfile.mkdtemp(), rv)
    first = []
    for r in rows:
        out = {k: r.get(k, "") for k, _, _ in elements}
        out.update(Decision=r.get("AI_Decision", ""), Rationale=r.get("AI_Rationale", ""))
        rec = {"id": r[key]}
        first.append((rec, out, (0, 0, 0.0) if r.get("Stage", "AI") in ("AI", "") else None))
    first = [f for f in first if jobs._final(f[1], f[2])]  # pre-AI exclusions / errors are not re-checked
    bs = s["batch_size"]
    batches = [first[i:i + bs] for i in range(0, len(first), bs)]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=s["workers"]) as pool:
        parts = list(pool.map(lambda b: jobs._check_ta(job, b, elements, s, stage="ta" if name.endswith("_ta") else "ft"), batches))
    out = {}
    for p in parts:
        for rid, (o, u) in p.items():
            d = jobs._final(o, u)
            out[rid] = (d or "Error", o.get("Rationale", ""))
    stats = {"sent": len(first), "errors": sum(v[0] == "Error" for v in out.values()),
             "input_tokens": job.in_tokens, "output_tokens": job.out_tokens, "cost": job.cost,
             "elapsed_sec": time.time() - t0, "log": job.log[-20:]}
    return out, stats


summary = {}
os.makedirs(RAW, exist_ok=True)
for name, folder in SETS.items():
    if args.only and name not in args.only:
        continue
    ta = name.endswith("_ta")
    pattern = "title_abstract_results.csv" if ta else "full_text_results.csv"
    key = "id" if ta else "file_name"
    p1, c1 = newest(folder, name, pattern)
    rows = load(p1)
    s = settings_for(name)
    raw_path = os.path.join(RAW, f"{name}.json")
    if args.merge_only:
        saved = json.load(open(raw_path))
        chk, st = {k: tuple(v) for k, v in saved["decisions"].items()}, saved["stats"]
    else:
        print(f"{name}: checking {len(rows)} reviewer-1 decisions with {args.model} ({args.effort})", file=sys.stderr)
        chk, st = run_checker(name, rows, key, s)
        json.dump({"decisions": chk, "stats": st}, open(raw_path, "w"), indent=1)

    agree = conflicts = flip_in = flip_out = 0
    merged = {"check": [], "checkonly": []}
    for r in rows:
        d1 = (r.get("AI_Decision") or "").strip().capitalize()
        dc, rat = chk.get(r[key], ("", ""))
        base = dict(r, Reviewer_1_Decision=d1, Reviewer_2_Decision=dc or "", Reviewer_2_Rationale=rat)
        if not dc or dc == "Error" or d1 not in ("Include", "Exclude"):
            c = dict(base, Conflict="")
            merged["check"].append(c); merged["checkonly"].append(c)
            continue
        if dc == d1:
            agree += 1
            c = dict(base, Conflict="no")
            merged["check"].append(c); merged["checkonly"].append(c)
            continue
        conflicts += 1
        flip_in += dc == "Include"; flip_out += dc == "Exclude"
        merged["check"].append(dict(base, Conflict="yes", AI_Decision="Include"))
        merged["checkonly"].append(dict(base, Conflict="yes", AI_Decision=dc))
    for rule, out_rows in merged.items():
        out = os.path.join("results", f"{rule}_{args.effort}_{'ta' if ta else 'ft'}", name)
        os.makedirs(out, exist_ok=True)
        cols = list(dict.fromkeys(k for r in out_rows for k in r))
        with open(os.path.join(out, pattern), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader(); w.writerows(out_rows)
        cost = (c1["summary"]["cost"] or 0) + st["cost"]
        json.dump({"status": "done", "settings": {"name": name},
                   "model": {"model": f"gpt-6-luna + {args.model} check",
                             "effort_sent": f"{c1['model'].get('effort_sent')}/{args.effort}",
                             "temperature_sent": f"{c1['model'].get('temperature_sent')}/{0.0 if args.effort == 'none' else 'default'}"},
                   "summary": {"cost": cost, "n_records": len(out_rows)},
                   "rule": "include on conflict" if rule == "check" else "checker decides"},
                  open(os.path.join(out, "run_config.json"), "w"), indent=1)
    summary[name] = {"n": len(rows), "checked": st["sent"], "errors": st["errors"], "agreed": agree,
                     "conflicts": conflicts, "checker_include_r1_exclude": flip_in,
                     "checker_exclude_r1_include": flip_out, "cost_reviewer1": c1["summary"]["cost"],
                     "cost_checker": st["cost"], "checker_input_tokens": st["input_tokens"],
                     "checker_output_tokens": st["output_tokens"], "checker_sec": st["elapsed_sec"]}
    x = summary[name]
    print(f"{name:15} checked {x['checked']:5} errors {x['errors']:3} conflicts {conflicts:4} "
          f"(checker include {flip_in}, exclude {flip_out}) cost ${st['cost']:.3f} {st['elapsed_sec']:.0f}s")

path = f"check_stats_{args.effort}.json"
old = json.load(open(path)) if os.path.exists(path) and args.only else {}
old.update(summary)
json.dump(old, open(path, "w"), indent=1)
