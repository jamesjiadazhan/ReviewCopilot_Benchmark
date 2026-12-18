"""Combine two AI reviewers: a record is included when EITHER reviewer includes it
(a conflict between the two is resolved as "include", so it goes on to the next stage).

    python3 dual_reviewer.py                      # builds results/dual_* and results/control_*
    python3 evaluate_examples.py --results ...    # then score them like any other run

For each dataset it writes a combined *_results.csv (with both reviewers' decisions and
rationales) plus a run_config.json whose cost is the sum of the two runs, so that
evaluate_examples.py scores it exactly like a single run. Agreement statistics
(conflicts, Cohen's kappa) are written to dual_agreement.json.
"""
import csv
import glob
import json
import os

csv.field_size_limit(10**9)
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

# (output label, reviewer A folder, reviewer B folder, datasets, description)
COMBOS = [
    ("dual_ta", "results/none", "results/haiku_low",
     ["juice_ta", "fiber_ta", "meijboom_ta", "prediabetes_ta"], "Luna (none) + Haiku (low)"),
    ("dual_ft", "results/medium", "results/haiku_medium",
     ["juice_ft", "fiber_ft"], "Luna (medium) + Haiku (medium)"),
    # Control: a second Luna pass instead of a second model, to separate "two passes"
    # from "two different models".
    ("control_ta", "results/none", "results/low",
     ["juice_ta", "fiber_ta", "meijboom_ta", "prediabetes_ta"], "Luna (none) + Luna (low)"),
    ("control_ft", "results/medium", "results/low",
     ["juice_ft", "fiber_ft"], "Luna (medium) + Luna (low)"),
    # Two independent runs at the same (recommended) settings.
    ("union_ta", "results/none", "results/luna2_none",
     ["juice_ta", "fiber_ta", "meijboom_ta", "prediabetes_ta"], "Luna run 1 + Luna run 2 (none, T=0)"),
    ("union_ft", "results/medium", "results/luna2_medium",
     ["juice_ft", "fiber_ft"], "Luna run 1 + Luna run 2 (medium)"),
]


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


def inc(r):
    return (r.get("AI_Decision") or "").strip().lower() == "include"


def inc_or_failed(r):
    """A record a reviewer could not judge (error/refusal) goes forward, like a conflict."""
    return (r.get("AI_Decision") or "").strip().lower() in ("include", "error", "")


def kappa(a, b):
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


agreement = {}
for label, fa, fb, names, desc in COMBOS:
    out_root = os.path.join("results", label)
    for name in names:
        pattern = "title_abstract_results.csv" if name.endswith("_ta") else "full_text_results.csv"
        key = "id" if name.endswith("_ta") else "file_name"
        pa, ca = newest(fa, name, pattern)
        pb, cb = newest(fb, name, pattern)
        if not (pa and pb):
            print(f"skip {label}/{name}: missing run ({fa if not pa else fb})")
            continue
        A, B = load(pa), {r[key]: r for r in load(pb)}
        rows, da, db, n_failed = [], [], [], 0
        for r in A:
            b = B.get(r[key])
            if b is None:
                continue
            ia, ib = inc_or_failed(r), inc_or_failed(b)
            failed = [x for x, rr in (("A", r), ("B", b)) if not inc(rr) and inc_or_failed(rr)]
            da.append(ia); db.append(ib)
            row = dict(r)
            row["Reviewer_A_Decision"] = r.get("AI_Decision", "")
            row["Reviewer_A_Rationale"] = r.get("AI_Rationale", "")
            row["Reviewer_B_Decision"] = b.get("AI_Decision", "")
            row["Reviewer_B_Rationale"] = b.get("AI_Rationale", "")
            row["Conflict"] = "yes" if ia != ib else "no"
            row["AI_Decision"] = "Include" if (ia or ib) else "Exclude"
            row["AI_Rationale"] = ("Both reviewers included." if ia and ib else
                                   "Conflict: included by reviewer A only." if ia else
                                   "Conflict: included by reviewer B only." if ib else "Both reviewers excluded.")
            if failed:
                row["AI_Rationale"] += f" Reviewer {'/'.join(failed)} returned no decision (error/refusal), counted as include."
                n_failed += 1
            rows.append(row)
        job = os.path.join(out_root, f"{name}")
        os.makedirs(job, exist_ok=True)
        with open(os.path.join(job, pattern), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
        cost = (ca["summary"].get("cost") or 0) + (cb["summary"].get("cost") or 0)
        cfg = {"status": "done", "settings": {"name": name},
               "model": {"model": f"{ca['model']['model']}+{cb['model']['model']}",
                         "effort_sent": f"{ca['model'].get('effort_sent')}/{cb['model'].get('effort_sent')}",
                         "temperature_sent": None},
               "summary": {"cost": cost, "n_records": len(rows)},
               "reviewers": {"A": {"run": os.path.dirname(pa), **ca["model"]},
                             "B": {"run": os.path.dirname(pb), **cb["model"]}},
               "rule": "include if either reviewer includes"}
        json.dump(cfg, open(os.path.join(job, "run_config.json"), "w"), indent=1)
        n_conf = sum(x != y for x, y in zip(da, db))
        agreement.setdefault(label, {"description": desc})[name] = {
            "n": len(rows), "a_includes": sum(da), "b_includes": sum(db),
            "both_include": sum(x and y for x, y in zip(da, db)),
            "conflicts": n_conf, "a_only": sum(x and not y for x, y in zip(da, db)),
            "b_only": sum(y and not x for x, y in zip(da, db)),
            "no_decision": n_failed, "agreement": 1 - n_conf / len(rows), "kappa": kappa(da, db), "cost": cost,
            "cost_a": ca["summary"].get("cost"), "cost_b": cb["summary"].get("cost")}
        a = agreement[label][name]
        print(f"{label:11}{name:15} n={a['n']:5} A={a['a_includes']:4} B={a['b_includes']:4} "
              f"conflicts={n_conf:4} (A only {a['a_only']}, B only {a['b_only']})  kappa={a['kappa']:.3f}  ${cost:.3f}")

json.dump(agreement, open("dual_agreement.json", "w"), indent=1)
print("Agreement statistics: dual_agreement.json")
