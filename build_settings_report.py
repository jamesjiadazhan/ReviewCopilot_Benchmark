"""Build settings_benchmark.html: articles per API call (1 vs 2) and parallel calls (6 vs 50).

    python3 evaluate_examples.py --results b2_run1=results/none --results b2_run2=results/luna2_none \
      --results b1_w50=results/b1_w50 --results ft_run1=results/medium --results ft_run2=results/luna2_medium \
      --results ft_w50=results/ft_w50 --json batch_comparison.json
    python3 build_settings_report.py
"""
import glob
import html
import json
import os
import re

os.chdir(os.path.dirname(os.path.abspath(__file__)))
R = json.load(open("batch_comparison.json"))
TA, FT = R["title_abstract"], R["full_text"]
e = html.escape
DS = {"juice": "Juice", "fiber": "Fiber", "meijboom": "Meijboom_2022", "prediabetes": "prediabetes"}


def run_info(folder, name):
    """(elapsed seconds, input tokens, output tokens, workers, batch) of the newest finished run."""
    for f in sorted(glob.glob(f"{folder}/*/run_config.json"), key=os.path.getmtime, reverse=True):
        c = json.load(open(f))
        if c["settings"].get("name") == name and c.get("status", "done") == "done":
            s = c["summary"]
            return s["elapsed_sec"], s["input_tokens"], s["output_tokens"], c["settings"].get("workers"), c["settings"].get("batch_size")
    raise SystemExit(f"missing run {folder} {name}")


style = re.search(r"<style>.*?</style>", open("luna_effort_benchmark.html").read(), re.S).group(0)
style = style.replace("</style>", """
nav.top { display: flex; gap: 16px; flex-wrap: wrap; font-size: 14px; } nav.top a { color: var(--accent); }
tr.total td { font-weight: 600; background: var(--bg); }
.verdict { border-left: 4px solid var(--accent); }
</style>""")


def table(head, rows, total_last=False):
    th = "".join(f'<th class="num">{e(h)}</th>' if i else f"<th>{e(h)}</th>" for i, h in enumerate(head))
    body = ""
    for n, r in enumerate(rows):
        cls = ' class="total"' if total_last and n == len(rows) - 1 else ""
        body += f"<tr{cls}>" + "".join(f'<td class="num">{c}</td>' if i else f"<td>{c}</td>" for i, c in enumerate(r)) + "</tr>"
    return f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


RUNS = [("b2_run1", "results/none", "2 per call · run 1"), ("b2_run2", "results/luna2_none", "2 per call · run 2"),
        ("b1_w50", "results/b1_w50", "1 per call")]
# ---- accuracy per dataset
acc_rows, tot = [], {k: [0, 0, 0, 0, 0.0, 0, 0] for k, _, _ in RUNS}  # final, n, reads, adv_kept, cost, in, out
for k_ds, label in DS.items():
    d = TA[f"{k_ds}_ta"]
    cells = []
    for key, folder, _ in RUNS:
        m = d[key]
        a, b = map(int, m["final"].split("/"))
        el, it, ot, w, bs = run_info(folder, f"{k_ds}_ta")
        t = tot[key]
        t[0] += a; t[1] += b; t[2] += m["ai_includes"]; t[4] += m["cost"]; t[5] += it; t[6] += ot
        cells.append(f"{m['final']}<span class='sub'>sens {m['sens']:.3f} · spec {m['spec']:.3f}</span>")
    acc_rows.append([e(label)] + cells)
acc_rows.append(["<b>All four reviews</b>"] + [f"<b>{tot[k][0]}/{tot[k][1]}</b>" for k, _, _ in RUNS])

reads_rows = []
for k_ds, label in DS.items():
    d = TA[f"{k_ds}_ta"]
    reads_rows.append([e(label)] + [f"{d[k]['ai_includes']:,}<span class='sub'>${d[k]['cost']:.3f}</span>" for k, _, _ in RUNS])
reads_rows.append(["<b>All four reviews</b>"] + [f"<b>{tot[k][2]:,}</b><span class='sub'>${tot[k][4]:.2f} · {tot[k][5] / 1e6:.1f}M in / {tot[k][6] / 1e6:.2f}M out tokens</span>" for k, _, _ in RUNS])

# ---- speed
speed_rows, t6, t50 = [], 0.0, 0.0
for k_ds, label in DS.items():
    a = run_info("results/none", f"{k_ds}_ta"); b = run_info("results/b1_w50", f"{k_ds}_ta")
    n = int(TA[f"{k_ds}_ta"]["b1_w50"]["final"].split("/")[1])
    t6 += a[0]; t50 += b[0]
    speed_rows.append([e(label) + " · title/abstract", f"{a[0]:.0f} s", f"{b[0]:.0f} s", f"{a[0] / b[0]:.1f}×"])
ft_speed = []
for k_ds, label in (("juice", "Juice · full text (85 PDFs)"), ("fiber", "Fiber · full text (44 PDFs)")):
    a = run_info("results/medium", f"{k_ds}_ft"); b = run_info("results/ft_w50", f"{k_ds}_ft")
    t6 += a[0]; t50 += b[0]
    speed_rows.append([e(label), f"{a[0]:.0f} s", f"{b[0]:.0f} s", f"{a[0] / b[0]:.1f}×"])
speed_rows.append(["<b>All six runs</b>", f"<b>{t6 / 60:.1f} min</b>", f"<b>{t50 / 60:.1f} min</b>", f"<b>{t6 / t50:.1f}×</b>"])

# ---- full-text run-to-run variation
ft_rows = []
for k_ds, label in (("juice", "Juice (85 PDFs)"), ("fiber", "Fiber (44 PDFs)")):
    d = FT[f"{k_ds}_ft"]
    for key, lab in (("ft_run1", "run 1 · 6 parallel"), ("ft_run2", "run 2 · 6 parallel"), ("ft_w50", "run 3 · 50 parallel")):
        m = d[key]
        ft_rows.append([e(label) if key == "ft_run1" else "", e(lab), f"{m['recall']:.3f}", f"{m['spec']:.3f}",
                        f"{m['tp']}/{m['fn']}/{m['fp']}/{m['tn']}", f"${m['cost']:.3f}"])

b1, b2a, b2b = tot["b1_w50"], tot["b2_run1"], tot["b2_run2"]
cost_up = b1[4] / ((b2a[4] + b2b[4]) / 2) - 1
reads_down = 1 - b1[2] / ((b2a[2] + b2b[2]) / 2)

page = f"""<title>Screening Settings Benchmark</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="How many articles per API call, and how many parallel calls, for AI screening with ReviewCopilot.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
{style}
<div class="wrap">
<header>
  <nav class="top"><a href="index.html">← Benchmark home</a><a href="luna_effort_benchmark.html">Luna reasoning effort</a><a href="ai_reviewers_benchmark.html">AI reviewer strategies</a><a href="check_reviewer_benchmark.html">Checker reviewer</a><a href="https://github.com/jamesjiadazhan/ReviewCopilot">ReviewCopilot app</a></nav>
  <div class="eyebrow">ReviewCopilot · validation benchmark · December 2026</div>
  <h1>Screening Settings Benchmark</h1>
  <p class="lede">Two throughput settings, tested with GPT-6 Luna on the four published reviews: how many title/abstract <b>articles go into one API call</b> (1 or 2), and how many <b>API calls run in parallel</b> (6 or 50). Title/abstract runs used effort <code>none</code> at temperature 0; full text used effort <code>medium</code>.</p>
</header>

<section aria-labelledby="h-find">
  <div class="section-head"><h2 id="h-find">Key findings</h2></div>
  <div class="findings">
    <div class="finding verdict"><div class="k">Articles per API call</div><div class="v">Keep 2</div><p>One article per call kept {b1[0]} of {b1[1]} finally included studies, against {b2a[0]} and {b2b[0]} for two per call: no gain in recall. It was stricter: {reads_down:.0%} fewer records to read and higher specificity on every review. But it cost {cost_up:.0%} more, because the instructions are sent once per article.</p></div>
    <div class="finding verdict"><div class="k">Parallel calls</div><div class="v">50: {t6 / t50:.1f}× faster</div><p>All six runs finished with <b>0 errors</b> at 50 parallel calls. The four reviews plus both full-text sets took {t50 / 60:.1f} min, against {t6 / 60:.1f} min at 6 parallel calls. Parallelism does not change the decisions, only the speed. 50 is now the default.</p></div>
    <div class="finding"><div class="k">Full text varies between runs</div><div class="v">Juice: 17–20 of 22</div><p>At effort <code>medium</code> (default temperature), three identical full-text runs kept 20, 20 and 17 of the 22 Juice studies. Use a second reviewer, or review the excluded PDFs, when every study matters.</p></div>
  </div>
</section>

<section aria-labelledby="h-batch">
  <div class="section-head"><h2 id="h-batch">Articles per API call (title/abstract)</h2><p class="lede">Two independent runs at 2 articles per call show the run-to-run variation; differences smaller than that are noise. Cells show finally included studies kept, with sensitivity and specificity against the human title/abstract decisions.</p></div>
  {table(["Review"] + [r[2] for r in RUNS], acc_rows, True)}
  <h3>Records to read and cost</h3>
  {table(["Review"] + [r[2] for r in RUNS], reads_rows, True)}
</section>

<section aria-labelledby="h-par">
  <div class="section-head"><h2 id="h-par">Parallel API calls</h2><p class="lede">Wall time of each run. The 6-parallel title/abstract runs sent 2 articles per call; the 50-parallel runs sent 1, so they made twice as many calls and were still about 4× faster. Measured on one OpenAI account; providers' rate limits differ, and the app retries rate-limited calls automatically.</p></div>
  {table(["Run", "6 parallel calls", "50 parallel calls", "Speed-up"], speed_rows, True)}
</section>

<section aria-labelledby="h-ft">
  <div class="section-head"><h2 id="h-ft">Full text: three identical runs</h2><p class="lede">Same model, settings and PDFs. Reasoning models at effort <code>medium</code> run at their default temperature, so decisions vary between runs.</p></div>
  {table(["Dataset", "Run", "Recall", "Specificity", "TP/FN/FP/TN", "Cost"], ft_rows)}
</section>

<section aria-labelledby="h-rec">
  <div class="section-head"><h2 id="h-rec">Defaults in ReviewCopilot</h2></div>
  <ul class="plain">
    <li><b>2 articles per API call</b> at title/abstract (1 per call at full text). Choose 1 under <i>4 · Title/Abstract → Articles per API call</i> if fewer records to read is worth about 28% more cost.</li>
    <li><b>50 parallel calls</b> for both stages. Lower it if your provider account has tight rate limits.</li>
    <li>OpenAI <b>Flex processing</b> (Model tab) halves the price of GPT-6 Luna and GPT-6.1 Terra, at the cost of slower responses.</li>
  </ul>
</section>

<footer>Run 16–18 December 2026 with GPT-6 Luna. Scores: <a href="batch_comparison.json">batch_comparison.json</a>.</footer>
</div>
"""
open("settings_benchmark.html", "w").write(page)
print("wrote settings_benchmark.html", f"cost +{cost_up:.1%}", f"reads -{reads_down:.1%}", f"speed {t6 / t50:.2f}x", t6, t50)
