"""Build check_reviewer_benchmark.html: a second reviewer that sees only the criteria and reviewer 1's
extracted elements, decision and rationale (never the article), at reasoning effort none and medium.

    python3 check_reviewer.py --effort none ; python3 check_reviewer.py --effort medium
    python3 evaluate_examples.py --results r1_ta=results/none --results r1_ft=results/medium \
      --results ck_none=results/check_none_ta --results ck_none=results/check_none_ft \
      --results only_none=results/checkonly_none_ta --results only_none=results/checkonly_none_ft \
      --results ck_med=results/check_medium_ta --results ck_med=results/check_medium_ft \
      --results only_med=results/checkonly_medium_ta --results only_med=results/checkonly_medium_ft \
      --results luna_haiku=results/dual_ta --results luna_haiku=results/dual_ft \
      --json check_comparison.json
    python3 build_check_report.py
"""
import html
import json
import os
import re

os.chdir(os.path.dirname(os.path.abspath(__file__)))
R = json.load(open("check_comparison.json"))
TA, FT = R["title_abstract"], R["full_text"]
ST = {"none": json.load(open("check_stats_none.json")), "medium": json.load(open("check_stats_medium.json"))}
e = html.escape
DS = {"juice": "Juice", "fiber": "Fiber", "meijboom": "Meijboom_2022", "prediabetes": "prediabetes"}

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


# ---- title/abstract
TA_RUNS = [("r1_ta", "Reviewer 1 alone"), ("ck_none", "+ check · none"), ("ck_med", "+ check · medium"),
           ("only_none", "checker decides · none"), ("only_med", "checker decides · medium"),
           ("luna_haiku", "+ Haiku reads abstract")]
tot = {k: [0, 0, 0, 0.0] for k, _ in TA_RUNS}  # kept, total, reads, cost
ta_rows, reads_rows = [], []
for k_ds, label in DS.items():
    d = TA[f"{k_ds}_ta"]
    cells, rc = [], []
    for k, _ in TA_RUNS:
        m = d[k]
        a, b = map(int, m["final"].split("/"))
        t = tot[k]; t[0] += a; t[1] += b; t[2] += m["ai_includes"]; t[3] += m["cost"]
        cells.append(f"{m['final']}<span class='sub'>sens {m['sens']:.3f} · spec {m['spec']:.3f}</span>")
        rc.append(f"{m['ai_includes']:,}<span class='sub'>${m['cost']:.3f}</span>")
    ta_rows.append([e(label)] + cells); reads_rows.append([e(label)] + rc)
ta_rows.append(["<b>All four reviews</b>"] + [f"<b>{tot[k][0]}/{tot[k][1]}</b>" for k, _ in TA_RUNS])
reads_rows.append(["<b>All four reviews</b>"] + [f"<b>{tot[k][2]:,}</b><span class='sub'>${tot[k][3]:.2f}</span>" for k, _ in TA_RUNS])

# ---- full text
FT_RUNS = [("r1_ft", "Reviewer 1 alone"), ("ck_none", "+ check · none"), ("ck_med", "+ check · medium"),
           ("only_none", "checker decides · none"), ("only_med", "checker decides · medium"),
           ("luna_haiku", "+ Haiku reads PDF")]
ft_rows = []
for k_ds, label in (("juice", "Juice (85 PDFs)"), ("fiber", "Fiber (44 PDFs)")):
    d = FT[f"{k_ds}_ft"]
    for i, (k, lab) in enumerate(FT_RUNS):
        m = d[k]
        ft_rows.append([e(label) if i == 0 else "", e(lab), f"{m['recall']:.3f}", f"{m['spec']:.3f}",
                        f"{m['tp']}/{m['fn']}/{m['fp']}/{m['tn']}", f"${m['cost']:.3f}"])
ft_kept = {k: sum(FT[f"{x}_ft"][k]["tp"] for x in ("juice", "fiber")) for k, _ in FT_RUNS}
ft_all = sum(FT[f"{x}_ft"]["r1_ft"]["tp"] + FT[f"{x}_ft"]["r1_ft"]["fn"] for x in ("juice", "fiber"))

# ---- what the checker did
agr_rows = []
for eff in ("none", "medium"):
    for name, label in [(f"{k}_ta", f"{v} · title/abstract") for k, v in DS.items()] + \
                       [("juice_ft", "Juice · full text"), ("fiber_ft", "Fiber · full text")]:
        x = ST[eff][name]
        agr_rows.append([e(label), eff, f"{x['checked']:,}", f"{x['conflicts']:,}",
                         f"{x['checker_include_r1_exclude']}", f"{x['checker_exclude_r1_include']}",
                         f"${x['cost_checker']:.3f}<span class='sub'>reviewer 1 ${x['cost_reviewer1']:.3f}</span>"])
cost = {eff: (sum(v["cost_checker"] for k, v in ST[eff].items() if k.endswith("_ta")),
              sum(v["cost_reviewer1"] for k, v in ST[eff].items() if k.endswith("_ta")),
              sum(v["cost_checker"] for k, v in ST[eff].items() if k.endswith("_ft")),
              sum(v["cost_reviewer1"] for k, v in ST[eff].items() if k.endswith("_ft"))) for eff in ST}
flips = {eff: (sum(v["checker_include_r1_exclude"] for k, v in ST[eff].items() if k.endswith("_ft")),
               sum(v["checker_exclude_r1_include"] for k, v in ST[eff].items() if k.endswith("_ft"))) for eff in ST}

r1, cn, cm, hk = (tot[k] for k in ("r1_ta", "ck_none", "ck_med", "luna_haiku"))


def more(t):
    return f"{t[2] / r1[2] - 1:+.0%}"


page = f"""<title>Checker Reviewer Benchmark</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="A second AI reviewer that checks the first reviewer's extraction and decision, without the article.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
{style}
<div class="wrap">
<header>
  <nav class="top"><a href="index.html">← Benchmark home</a><a href="ai_reviewers_benchmark.html">AI reviewer strategies</a><a href="settings_benchmark.html">Screening settings</a><a href="https://github.com/jamesjiadazhan/ReviewCopilot">ReviewCopilot app</a></nav>
  <div class="eyebrow">ReviewCopilot · validation benchmark · December 2026</div>
  <h1>Checker Reviewer Benchmark</h1>
  <p class="lede">Can a second AI reviewer improve screening <b>without reading the article</b>? Reviewer 2 here sees only the review's eligibility criteria and reviewer 1's extracted framework elements (PICOS), decision and reason, and makes its own decision. Reviewer 1 is GPT-6 Luna (title/abstract at effort <code>none</code>, full text at <code>medium</code>); the checker is GPT-6 Luna at effort <code>none</code> or <code>medium</code>.</p>
</header>

<section aria-labelledby="h-find">
  <div class="section-head"><h2 id="h-find">Key findings</h2></div>
  <div class="findings">
    <div class="finding verdict"><div class="k">Title/abstract</div><div class="v">No gain: {cn[0]} of {r1[1]}</div><p>Including the records the checker disagreed on kept {cn[0]} (checker effort none) and {cm[0]} (medium) of the {r1[1]} finally included studies, the same as reviewer 1 alone ({r1[0]}). Humans would read {more(cn)} and {more(cm)} more records for nothing. Claude Haiku reading the abstracts itself kept {hk[0]} ({more(hk)} more records).</p></div>
    <div class="finding verdict"><div class="k">Full text</div><div class="v">No gain: {ft_kept['ck_none']} of {ft_all}</div><p>The checker only ever argued for exclusion at full text (effort none: {flips['none'][1]} records; medium: {flips['medium'][1]}), so it cannot recover studies reviewer 1 missed; reviewer 1 alone also kept {ft_kept['r1_ft']}. A checker can only judge what reviewer 1 wrote down: if reviewer 1 misread the article, the checker inherits the error. Haiku reading the PDFs kept {ft_kept['luna_haiku']}.</p></div>
    <div class="finding"><div class="k">None vs medium effort</div><div class="v">Medium is less wrong</div><p>Medium disagreed more often and leaned towards inclusion at title/abstract, but recovered no included study. When the checker's decision replaces reviewer 1's, it loses studies: {tot['only_none'][0]} (none) and {tot['only_med'][0]} (medium) of {r1[1]} at title/abstract, {ft_kept['only_none']} and {ft_kept['only_med']} of {ft_all} at full text. Do not use a checker as the final decision-maker.</p></div>
    <div class="finding"><div class="k">Cost</div><div class="v">Cheap, especially for full text</div><p>The checker never receives the article: at title/abstract it cost {cost['none'][0] / cost['none'][1]:.0%} (none) and {cost['medium'][0] / cost['medium'][1]:.0%} (medium) of reviewer 1; at full text {cost['none'][2] / cost['none'][3]:.0%} and {cost['medium'][2] / cost['medium'][3]:.0%}.</p></div>
  </div>
</section>

<section aria-labelledby="h-ta">
  <div class="section-head"><h2 id="h-ta">Title/abstract</h2><p class="lede">“+ check” includes a record when either reviewer includes it (the app's default conflict rule). “Checker decides” uses the checker's decision alone, for comparison. Cells show finally included studies kept, with sensitivity and specificity against the human title/abstract decisions.</p></div>
  {table(["Review"] + [l for _, l in TA_RUNS], ta_rows, True)}
  <h3>Records humans read, and total cost</h3>
  {table(["Review"] + [l for _, l in TA_RUNS], reads_rows, True)}
</section>

<section aria-labelledby="h-ft">
  <div class="section-head"><h2 id="h-ft">Full text</h2><p class="lede">Recall and specificity against the human final decisions.</p></div>
  {table(["Dataset", "Strategy", "Recall", "Specificity", "TP/FN/FP/TN", "Cost"], ft_rows)}
</section>

<section aria-labelledby="h-agr">
  <div class="section-head"><h2 id="h-agr">What the checker did</h2><p class="lede">Records the checker saw (reviewer 1's AI-screened records), how often it disagreed, and in which direction.</p></div>
  {table(["Dataset", "Checker effort", "Checked", "Disagreed", "Checker include, R1 exclude", "Checker exclude, R1 include", "Checker cost"], agr_rows)}
</section>

<section aria-labelledby="h-rec">
  <div class="section-head"><h2 id="h-rec">Using it in ReviewCopilot</h2></div>
  <ul class="plain">
    <li>Turn it on under <i>1 · Model → Second AI reviewer → What reviewer 2 sees → Reviewer 1's work only</i>, or with <code>--second-model … --second-mode check</code> on the command line.</li>
    <li>The results CSV shows both reviewers' decisions, reviewer 2's reason and a Conflict column, so you can audit where the checker disagreed.</li>
    <li><b>Recommendation:</b> for higher recall, use a second reviewer that reads the article itself (preferably a different model); see <a href="ai_reviewers_benchmark.html">AI reviewer strategies</a>. Check mode is a cheap audit of reviewer 1's reasoning: its disagreements point to records worth a human look, but in this benchmark it found no missed studies.</li>
  </ul>
</section>

<footer>Run 18 December 2026 with GPT-6 Luna. Scores: <a href="check_comparison.json">check_comparison.json</a>, <a href="check_stats_none.json">check_stats_none.json</a>, <a href="check_stats_medium.json">check_stats_medium.json</a>.</footer>
</div>
"""
open("check_reviewer_benchmark.html", "w").write(page)
print("wrote check_reviewer_benchmark.html", {k: tot[k][:3] for k in tot}, ft_kept)
