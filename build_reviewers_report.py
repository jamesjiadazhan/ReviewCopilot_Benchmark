"""Build ai_reviewers_benchmark.html: single reviewer vs two AI reviewers (include on conflict
or a GPT-6.1 Terra arbiter), from reviewer_comparison.json, dual_agreement.json, arbiter_stats.json.

    python3 dual_reviewer.py && python3 arbiter.py --merge-only
    python3 evaluate_examples.py --results luna1_none=results/none --results luna1_med=results/medium \
      --results luna2_none=results/luna2_none --results luna2_med=results/luna2_medium \
      --results haiku_low=results/haiku_low --results haiku_medium=results/haiku_medium \
      --results l2_incl=results/union_ta --results l2_incl=results/union_ft \
      --results l2_terra=results/arb_ta --results l2_terra=results/arb_ft \
      --results lh_incl=results/dual_ta --results lh_incl=results/dual_ft --json reviewer_comparison.json
    python3 build_reviewers_report.py
"""
import csv
import html
import json
import os
import re

csv.field_size_limit(10**9)
os.chdir(os.path.dirname(os.path.abspath(__file__)))
R = json.load(open("reviewer_comparison.json"))
AG = json.load(open("dual_agreement.json"))
ARB = json.load(open("arbiter_stats.json"))
TA, FT = R["title_abstract"], R["full_text"]
e = html.escape

style = re.search(r"<style>.*?</style>", open("luna_effort_benchmark.html").read(), re.S).group(0)
style = style.replace("</style>", """
:root { --s-x2: #8e6bd6; --s-terra: #b07d00; --s-lh: #00b894; --s-haiku: #f47230; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --s-x2: #a283e6; --s-terra: #e0b040; --s-lh: #00a888; --s-haiku: #e76624; } }
:root[data-theme="dark"] { --s-x2: #a283e6; --s-terra: #e0b040; --s-lh: #00a888; --s-haiku: #e76624; }
.chart svg { max-width: 760px; }
table.text td, table.text th { text-align: left !important; font-family: var(--font-body); white-space: normal; }
.verdict { border-left: 4px solid var(--accent); }
nav.top { display: flex; gap: 16px; flex-wrap: wrap; font-size: 14px; }
nav.top a { color: var(--accent); }
tr.total td { font-weight: 600; background: var(--bg); }
table.t2 td:nth-child(2), table.t2 th:nth-child(2) { text-align: left; font-family: var(--font-body); white-space: normal; }
</style>""")

DS = {"juice": "Juice", "fiber": "Fiber", "meijboom": "Meijboom_2022", "prediabetes": "prediabetes"}
# (key, label, colour, in charts?)
TA_RUNS = [("original", "Original (GPT-4 era)", "--s-orig", True),
           ("luna1_none", "Luna alone", "--s-none", True),
           ("luna2_none", "Luna alone, run 2", "--s-orig2", False),
           ("l2_incl", "Luna × 2, include conflicts", "--s-x2", True),
           ("l2_terra", "Luna × 2 + Terra arbiter", "--s-terra", True),
           ("haiku_low", "Haiku alone", "--s-haiku", False),
           ("lh_incl", "Luna + Haiku, include conflicts", "--s-lh", True)]
FT_RUNS = [("orig. 1", "Original run 1", "--s-orig", True), ("orig. 2", "Original run 2", "--s-orig2", False),
           ("luna1_med", "Luna alone", "--s-none", True), ("luna2_med", "Luna alone, run 2", "--s-orig2", False),
           ("l2_incl", "Luna × 2, include conflicts", "--s-x2", True),
           ("l2_terra", "Luna × 2 + Terra arbiter", "--s-terra", True),
           ("haiku_medium", "Haiku alone", "--s-haiku", False),
           ("lh_incl", "Luna + Haiku, include conflicts", "--s-lh", True)]


def table(head, rows, cls="", text=False):
    if text:
        th = "".join(f"<th>{e(h)}</th>" for h in head)
        body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        return f'<div class="table-wrap"><table class="text"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'
    th = "".join(f'<th class="num">{e(h)}</th>' if i else f"<th>{e(h)}</th>" for i, h in enumerate(head))
    body = "".join(f'<tr class="{c}">' + "".join(f'<td class="num">{x}</td>' if i else f"<td>{x}</td>" for i, x in enumerate(r)) + "</tr>"
                   for r, c in (rows if rows and isinstance(rows[0], tuple) else [(r, "") for r in rows]))
    return f'<div class="table-wrap"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def chart(groups, runs, getter, cid, lo=0.0):
    runs = [r for r in runs if r[3]]
    bar, gap, ggap, left, width = 14, 3, 18, 120, 640
    plot_w = width - left - 56
    gh = len(runs) * bar + (len(runs) - 1) * gap
    height = len(groups) * (gh + ggap) + 24
    x = lambda v: left + (max(v, lo) - lo) / (1 - lo) * plot_w
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{cid}">']
    for t in [lo + i * (1 - lo) / 4 for i in range(5)]:
        out.append(f'<line class="grid" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="0" y2="{height - 20}"/>'
                   f'<text x="{x(t):.1f}" y="{height - 4}" text-anchor="middle">{t:.2f}</text>')
    y = 4
    for glabel, data in groups:
        out.append(f'<text x="{left - 10}" y="{y + gh / 2 + 4:.1f}" text-anchor="end" style="font-weight:600;fill:var(--ink)">{e(glabel)}</text>')
        for key, label, color, _ in runs:
            v = getter(data[key]) if data.get(key) else None
            if v is not None:
                w = max(x(v) - left, 2)
                out.append(f'<g><title>{e(glabel)} · {e(label)}: {v:.3f}</title>'
                           f'<rect class="bar" x="{left}" y="{y}" width="{w:.1f}" height="{bar}" rx="3" style="fill:var({color})"/>'
                           f'<text x="{left + w + 6:.1f}" y="{y + bar - 3}" style="font-size:11px">{v:.3f}</text></g>')
            y += bar + gap
        y += ggap - gap
    out.append(f'<line class="base" x1="{left}" x2="{left}" y1="0" y2="{height - 20}"/></svg>')
    return "".join(out)


def legend(runs):
    return '<div class="legend">' + "".join(f'<span><i class="swatch" style="background:var({c})"></i>{e(l)}</span>'
                                            for _, l, c, ch in runs if ch) + "</div>"


def mark(vals):
    vv = [v for v in vals if v is not None]
    b = max(vv) if vv else None
    return ["–" if v is None else (f'<span class="best">{v:.3f}</span>' if v == b else f"{v:.3f}") for v in vals]


ta_groups = [(DS[k], TA[f"{k}_ta"]) for k in DS]
ft_groups = [("Juice (85 PDFs)", FT["juice_ft"]), ("Fiber (44 PDFs)", FT["fiber_ft"])]

# ---- totals per strategy
tot = {}
for key, *_ in TA_RUNS:
    kept = n = reads = 0
    cost = 0.0
    for _, d in ta_groups:
        a, b = map(int, d[key]["final"].split("/"))
        kept += a; n += b; reads += d[key]["ai_includes"]; cost += d[key]["cost"] or 0
    tot[key] = (kept, n, reads, cost)
ftt = {}
for key, *_ in FT_RUNS:
    t = [sum(d[key][f] for _, d in ft_groups) for f in ("tp", "fn", "fp", "tn")]
    ftt[key] = (*t, sum(d[key]["cost"] or 0 for _, d in ft_groups))

summary_rows = []
strategies = [("Original (GPT-4 era)", "original", "orig. 1"), ("Luna alone", "luna1_none", "luna1_med"),
              ("Luna alone, run 2", "luna2_none", "luna2_med"), ("Luna × 2, include conflicts", "l2_incl", "l2_incl"),
              ("Luna × 2 + Terra arbiter", "l2_terra", "l2_terra"), ("Haiku alone", "haiku_low", "haiku_medium"),
              ("Luna + Haiku, include conflicts", "lh_incl", "lh_incl")]
for label, kt, kf in strategies:
    k, n, reads, c = tot[kt]
    tp, fn, fp, tn, cf = ftt[kf]
    summary_rows.append([f"<b>{e(label)}</b>", f"{k}/{n}", f"{reads:,}",
                         "–" if kt == "original" else f"${c:.2f}", f"{tp}/{tp + fn}", f"{fp}",
                         "–" if kt == "original" else f"${cf:.2f}"])

ds_rows = []
for k, label in DS.items():
    rows = list(csv.DictReader(open(f"results/dual_ta/{k}_ta/title_abstract_results.csv", encoding="utf-8-sig")))
    h = [r["Human_Decision"] for r in rows]
    ds_rows.append([e(label), f"{len(rows):,}", f"{sum(x.startswith('Full_text') for x in h):,}",
                    f"{sum(x == 'Full_text_include' for x in h):,}",
                    f"{sum(x in ('Title_abstract_exclude', 'general_exclude') for x in h):,}"])


def per_ds(key, runs, groups, fmt="f3"):
    rows = []
    for g, d in groups:
        if fmt == "final":
            rows.append([e(g)] + [f"{d[r[0]]['final']}" for r in runs])
        elif fmt == "reads":
            rows.append([e(g)] + [f"{d[r[0]]['ai_includes']:,}<span class='sub'>saved {d[r[0]]['saved']:.1%}</span>" for r in runs])
        else:
            rows.append([e(g)] + mark([d[r[0]].get(key) for r in runs]))
    return table(["Dataset"] + [r[1] for r in runs], rows)


ft_rows = []
for g, d in ft_groups:
    for key, label, _, _ in FT_RUNS:
        m = d[key]
        ft_rows.append([e(g) if key == "orig. 1" else "", e(label), f"{m['recall']:.3f}", f"{m['spec']:.3f}",
                        f"{m['tp']}/{m['fn']}/{m['fp']}/{m['tn']}", "–" if m["cost"] is None else f"${m['cost']:.3f}"])

agr_rows = []
for key, pair in (("union_ta", "Luna run 1 vs run 2"), ("union_ft", "Luna run 1 vs run 2"),
                  ("dual_ta", "Luna vs Haiku"), ("dual_ft", "Luna vs Haiku")):
    for name, a in AG[key].items():
        if name == "description":
            continue
        arb = ARB.get(name) if key.startswith("union") else None
        agr_rows.append([e(pair), e(DS[name.split("_")[0]] + (" · TA" if name.endswith("_ta") else " · full text")),
                         f"{a['n']:,}", f"{a['agreement']:.1%}", f"{a['kappa']:.3f}", f"{a['conflicts']}",
                         f"{arb['arbiter_included']} / {arb['arbiter_excluded']}" if arb else "–"])

L1, L2I, L2T, LH = tot["luna1_none"], tot["l2_incl"], tot["l2_terra"], tot["lh_incl"]
F1, F2I, F2T, FH = ftt["luna1_med"], ftt["l2_incl"], ftt["l2_terra"], ftt["lh_incl"]
arb_cost = sum(v["cost_arbiter"] for v in ARB.values())
n_conf = sum(v["conflicts"] for v in ARB.values())

page = f"""<title>AI Reviewer Strategies</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Does a second AI reviewer, or an arbiter model, improve AI screening in systematic reviews? Benchmark on four published reviews.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
{style}
<div class="wrap">
<header>
  <nav class="top"><a href="index.html">← Benchmark home</a><a href="luna_effort_benchmark.html">Luna reasoning-effort benchmark</a><a href="check_reviewer_benchmark.html">Checker reviewer</a><a href="https://github.com/jamesjiadazhan/ReviewCopilot">ReviewCopilot app</a></nav>
  <div class="eyebrow">ReviewCopilot · validation benchmark · December 2026</div>
  <h1>AI Reviewer Strategies</h1>
  <p class="lede">Does screening with two AI reviewers beat one? GPT-6 Luna screened the four published ReviewCopilot reviews alone, twice (two independent runs), and alongside Claude Haiku 5.5. Conflicts between two reviewers were either <b>included</b> (sent on to the next stage) or decided by an <b>arbiter</b>, GPT-6.1 Terra. Every strategy is scored against the human decisions.</p>
</header>

<section aria-labelledby="h-find">
  <div class="section-head"><h2 id="h-find">Key findings</h2></div>
  <div class="findings">
    <div class="finding verdict"><div class="k">Luna × 2 + Terra arbiter</div><div class="v">Recall unchanged</div><p>{L2T[0]}/{L2T[1]} finally included studies kept at title/abstract (Luna alone {L1[0]}), and {F2T[0]}/{F2T[0] + F2T[1]} at full text (Luna alone {F1[0]}). The arbiter mostly <i>removed</i> records: fewer false positives at full text ({F2T[2]} vs {F1[2]}). Terra judged {n_conf} conflicts for ${arb_cost:.2f}.</p></div>
    <div class="finding verdict"><div class="k">Luna × 2, include conflicts</div><div class="v">+{L2I[0] - L1[0]} study</div><p>A second Luna run disagrees with the first on 0.4–8% of records even at temperature 0. Including those recovered {L2I[0] - L1[0]} study at title/abstract and {F2I[0] - F1[0]} at full text, for {L2I[2] - L1[2]} more records to read and twice the cost.</p></div>
    <div class="finding verdict"><div class="k">Luna + Haiku, include conflicts</div><div class="v">Highest recall</div><p>{LH[0]}/{LH[1]} at title/abstract and {FH[0]}/{FH[0] + FH[1]} at full text: the best of all strategies, because a different model makes different mistakes. The price: {LH[2] - L1[2]} more records to read and {FH[2] - F1[2]} more false-positive PDFs.</p></div>
  </div>
  <div class="note"><b>Verdict.</b> An arbiter makes screening <b>more precise, not more sensitive</b>: it can only rule on records the two reviewers already disagree on, and it excluded most of them. To raise recall, add a <b>different</b> model and include conflicts. To keep Luna's recall while trimming false positives, use two Luna runs with an arbiter. Neither reached the original GPT-4 runs' title/abstract recall ({tot['original'][0]}/{tot['original'][1]}), which came with far more records to read ({tot['original'][2]:,}).</div>
</section>

<section aria-labelledby="h-sum">
  <div class="section-head"><h2 id="h-sum">All strategies at a glance</h2><p class="lede">Totals over the four reviews (title/abstract) and the two full-text sets. "Records to read" = records the AI included, which humans then check.</p></div>
  {table(["Strategy", "TA: final includes kept", "TA: records to read", "TA cost", "FT: included kept", "FT: false positives", "FT cost"], summary_rows)}
  <p class="lede">Title/abstract settings: Luna effort <code>none</code> at temperature 0; Haiku effort <code>low</code>. Full text: effort <code>medium</code> for both. Terra used effort <code>medium</code> and saw only the conflicting records.</p>
</section>

<section aria-labelledby="h-data">
  <div class="section-head"><h2 id="h-data">Datasets</h2><p class="lede">Human decisions are the ground truth. Full text: Juice 85 PDFs (22 included), Fiber 44 PDFs (19 included).</p></div>
  {table(["Review", "Records", "Advanced to full text", "Finally included", "Excluded at title/abstract"], ds_rows)}
</section>

<section aria-labelledby="h-ta">
  <div class="section-head"><h2 id="h-ta">Title / abstract</h2></div>
  {legend(TA_RUNS)}
  <div class="panel"><h3>Recall: finally included studies kept</h3>
    <div class="chart">{chart(ta_groups, TA_RUNS, lambda m: m['final_recall'], 'Recall', 0.6)}</div>
    {per_ds(None, TA_RUNS, ta_groups, 'final')}</div>
  <div class="panel"><h3>Sensitivity: records humans advanced to full text, kept</h3>
    <div class="chart">{chart(ta_groups, TA_RUNS, lambda m: m['sens'], 'Sensitivity', 0.4)}</div>
    {per_ds('sens', TA_RUNS, ta_groups)}</div>
  <div class="panel"><h3>Specificity: records humans excluded, also excluded</h3>
    <div class="chart">{chart(ta_groups, TA_RUNS, lambda m: m['spec'], 'Specificity', 0.6)}</div>
    {per_ds('spec', TA_RUNS, ta_groups)}</div>
  <div class="panel"><h3>Records to read</h3>{per_ds(None, TA_RUNS, ta_groups, 'reads')}</div>
</section>

<section aria-labelledby="h-ft">
  <div class="section-head"><h2 id="h-ft">Full text</h2></div>
  {legend(FT_RUNS)}
  <div class="panel"><h3>Recall: included studies kept</h3><div class="chart">{chart(ft_groups, FT_RUNS, lambda m: m['recall'], 'FT recall', 0.4)}</div></div>
  <div class="panel"><h3>Specificity: excluded studies excluded</h3><div class="chart">{chart(ft_groups, FT_RUNS, lambda m: m['spec'], 'FT specificity', 0.4)}</div></div>
  {table(["Dataset", "Strategy", "Recall", "Specificity", "TP/FN/FP/TN", "Cost"], ft_rows, "t2")}
</section>

<section aria-labelledby="h-agr">
  <div class="section-head"><h2 id="h-agr">How often two reviewers disagree</h2><p class="lede">Conflicts are records one reviewer included and the other excluded. κ is Cohen's kappa. The last column shows how Terra decided the Luna-vs-Luna conflicts.</p></div>
  {table(["Pair", "Dataset", "Records", "Agreement", "κ", "Conflicts", "Terra: include / exclude"], agr_rows, "t2")}
</section>

<section aria-labelledby="h-method">
  <div class="section-head"><h2 id="h-method">Method</h2></div>
  <ul class="plain">
    <li>Original PICOS criteria and pre-AI keyword lists from each review's published script, unchanged. Scoring follows the original <code>human_decision_alignment.py</code>.</li>
    <li>Luna run 2 used exactly the same settings as run 1 (same prompt, temperature 0, seed). Differences between the runs are the model's own run-to-run variation.</li>
    <li>Arbiter: only records where the two Luna runs disagreed were sent to GPT-6.1 Terra (effort <code>medium</code>), with the same criteria; its decision is final. A reviewer error or refusal counts as a conflict and is included.</li>
    <li>One Meijboom abstract was refused by Haiku on all three attempts and counted as a conflict (included).</li>
    <li>Costs are API list prices at run time (Luna $0.10/$0.50, Haiku $0.10/$0.50, Terra $1/$5 per million input/output tokens).</li>
    <li>These strategies are built into ReviewCopilot: <b>Model → Second AI reviewer</b> in the app, or <code>--second-model</code>, <code>--conflict</code> and <code>--arbiter-model</code> on the command line.</li>
  </ul>
</section>

<footer>Run 16–18 December 2026. Source scripts and score files: <a href="https://github.com/jamesjiadazhan/ReviewCopilot_Benchmark">ReviewCopilot_Benchmark</a>.</footer>
</div>
"""
open("ai_reviewers_benchmark.html", "w").write(page)
print("wrote ai_reviewers_benchmark.html")
