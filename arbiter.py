"""Two independent Luna runs; a third model (GPT-6.1 Terra) decides only the conflicts.

    OPENAI_API_KEY=... python3 arbiter.py            # screens the conflicts with Terra, then merges
    python3 arbiter.py --merge-only                  # re-merge from existing Terra runs (no API calls)

For each dataset:
  1. compare Luna run 1 (results/none or results/medium) with Luna run 2 (results/luna2_*);
  2. write the records the two runs disagree on (a CSV for title/abstract, a folder of
     symlinked PDFs for full text) and screen only those with the arbiter model;
  3. final decision = the shared Luna decision when the runs agree, else the arbiter's.
The merged runs go to results/arb_ta and results/arb_ft, scored by evaluate_examples.py like
any other run. Statistics go to arbiter_stats.json.
"""
import argparse
import csv
import glob
import json
import os
import subprocess
import sys

csv.field_size_limit(10**9)
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
REPO = os.environ.get("REPO", os.path.join(HERE, "..", "ReviewCopilot"))

ap = argparse.ArgumentParser()
ap.add_argument("--merge-only", action="store_true")
ap.add_argument("--model", default="gpt-6.1-terra")
ap.add_argument("--effort", default="medium")
args = ap.parse_args()

SETS = {  # name: (run 1, run 2, full-text PDF root or None)
    "juice_ta": ("results/none", "results/luna2_none", None),
    "fiber_ta": ("results/none", "results/luna2_none", None),
    "meijboom_ta": ("results/none", "results/luna2_none", None),
    "prediabetes_ta": ("results/none", "results/luna2_none", None),
    "juice_ft": ("results/medium", "results/luna2_medium", "data/Juice/full_text_screening/All"),
    "fiber_ft": ("results/medium", "results/luna2_medium", "data/Fiber/full_text_screening"),
}
WORK = "results/arbiter_inputs"
ARB_OUT = "results/arbiter_runs"


def newest(folder, name, pattern):
    files = sorted(glob.glob(os.path.join(folder, "*", pattern)), key=os.path.getmtime, reverse=True)
    for f in files:
        cfg = json.load(open(os.path.join(os.path.dirname(f), "run_config.json")))
        if cfg["settings"].get("name") == name and cfg.get("status", "done") == "done":
            return f, cfg
    return None, None


def load(path):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        return list(csv.DictReader(fh))


def dec(r):
    d = (r.get("AI_Decision") or "").strip().lower()
    return "include" if d == "include" else "exclude" if d == "exclude" else "none"


stats = {}
for name, (f1, f2, pdf_root) in SETS.items():
    ta = name.endswith("_ta")
    pattern = "title_abstract_results.csv" if ta else "full_text_results.csv"
    key = "id" if ta else "file_name"
    p1, c1 = newest(f1, name, pattern)
    p2, c2 = newest(f2, name, pattern)
    if not (p1 and p2):
        print(f"skip {name}: missing Luna run"); continue
    R1, R2 = load(p1), {r[key]: r for r in load(p2)}
    conflicts = [r for r in R1 if r[key] in R2 and dec(r) != dec(R2[r[key]])]
    arb_name = f"arb_{name}"
    arb_dec, arb_rat, ca = {}, {}, None
    if conflicts:
        os.makedirs(WORK, exist_ok=True)
        if ta:
            inp = os.path.join(WORK, f"{name}_conflicts.csv")
            cols = ["id", "title", "abstract", "Human_Decision"]
            with open(inp, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
                w.writeheader(); w.writerows(conflicts)
            data = ["--input", inp, "--id-col", "id", "--title-col", "title", "--abstract-col", "abstract",
                    "--exclude-keywords", "", "--min-words", "0"]
        else:
            inp = os.path.join(WORK, f"{name}_conflicts")
            os.makedirs(inp, exist_ok=True)
            for old in glob.glob(os.path.join(inp, "*")):
                os.remove(old)
            pdfs = {os.path.basename(p): p for p in glob.glob(os.path.join(pdf_root, "**", "*.pdf"), recursive=True)}
            for r in conflicts:
                os.symlink(os.path.abspath(pdfs[r["file_name"]]), os.path.join(inp, r["file_name"]))
            data = ["--pdf-dir", inp]
        if not args.merge_only:
            cmd = [os.path.join(REPO, "reviewcopilot.sh"), "screen", "--stage", "ta" if ta else "ft", *data,
                   "--criteria", f"criteria/{name}.json", "--provider", "openai", "--model", args.model,
                   "--effort", args.effort, "--workers", "6", "--max-cost", "5", "--name", arb_name,
                   "--out", ARB_OUT, "--quiet"]
            print(f"{name}: {len(conflicts)} conflicts -> {args.model} ({args.effort})", file=sys.stderr)
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode:
                print(res.stdout[-2000:], res.stderr[-2000:]); sys.exit(res.returncode)
        pa, ca = newest(ARB_OUT, arb_name, pattern)
        for r in load(pa):
            arb_dec[r[key]] = dec(r)
            arb_rat[r[key]] = r.get("AI_Rationale", "")

    rows, n_inc_arb = [], 0
    for r in R1:
        b = R2.get(r[key])
        if b is None:
            continue
        row = dict(r)
        row["Luna1_Decision"], row["Luna2_Decision"] = r.get("AI_Decision", ""), b.get("AI_Decision", "")
        row["Luna2_Rationale"] = b.get("AI_Rationale", "")
        if dec(r) == dec(b):
            row["Conflict"], row["Arbiter_Decision"], row["Arbiter_Rationale"] = "no", "", ""
        else:
            a = arb_dec.get(r[key], "none")
            # An arbiter error/refusal: keep the record (conservative), as for any unresolved conflict.
            final = "Include" if a in ("include", "none") else "Exclude"
            n_inc_arb += final == "Include"
            row["Conflict"], row["Arbiter_Decision"] = "yes", a.capitalize()
            row["Arbiter_Rationale"] = arb_rat.get(r[key], "")
            row["AI_Decision"] = final
            row["AI_Rationale"] = f"Luna runs disagreed; {args.model} decided: {arb_rat.get(r[key], '(no decision)')}"
        rows.append(row)

    out = os.path.join("results", "arb_ta" if ta else "arb_ft", name)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, pattern), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    cost_arb = (ca or {}).get("summary", {}).get("cost") or 0
    cost = (c1["summary"]["cost"] or 0) + (c2["summary"]["cost"] or 0) + cost_arb
    json.dump({"status": "done", "settings": {"name": name},
               "model": {"model": f"gpt-6-luna x2 + {args.model}",
                         "effort_sent": f"{c1['model'].get('effort_sent')}/{args.effort}", "temperature_sent": None},
               "summary": {"cost": cost, "n_records": len(rows)},
               "runs": {"luna1": os.path.dirname(p1), "luna2": os.path.dirname(p2),
                        "arbiter": os.path.dirname(pa) if conflicts else None},
               "rule": "agreed Luna decision; conflicts decided by the arbiter"},
              open(os.path.join(out, "run_config.json"), "w"), indent=1)
    same = sum(1 for r in R1 if r[key] in R2 and dec(r) == dec(R2[r[key]]))
    stats[name] = {"n": len(rows), "conflicts": len(conflicts), "agreement": same / len(rows),
                   "arbiter_included": n_inc_arb, "arbiter_excluded": len(conflicts) - n_inc_arb,
                   "luna1_includes": sum(dec(r) == "include" for r in R1),
                   "luna2_includes": sum(dec(r) == "include" for r in R2.values()),
                   "cost_luna1": c1["summary"]["cost"], "cost_luna2": c2["summary"]["cost"],
                   "cost_arbiter": cost_arb, "cost_total": cost}
    s = stats[name]
    print(f"{name:15} n={s['n']:5} conflicts={s['conflicts']:4} -> arbiter include {s['arbiter_included']}, "
          f"exclude {s['arbiter_excluded']}  cost ${cost:.3f} (arbiter ${cost_arb:.3f})")

json.dump(stats, open("arbiter_stats.json", "w"), indent=1)
