# ReviewCopilot Benchmark

**Website: https://jamesjiadazhan.github.io/ReviewCopilot_Benchmark/**

This is the validation benchmark for [ReviewCopilot](https://github.com/jamesjiadazhan/ReviewCopilot), an open-source local app for AI-assisted screening in systematic reviews. Current AI models re-screen four published reviews with each review's original PICOS criteria, and every decision is scored against the human reviewers.

| Review | Stages | Records | Finally included |
|---|---|---:|---:|
| Juice (orange juice and inflammation) | title/abstract + full text (85 PDFs) | 1,183 | 22 |
| Fiber (fiber in enteral nutrition) | title/abstract + full text (44 PDFs) | 482 | 19 |
| Meijboom_2022 (TNFα biosimilar switching) | title/abstract | 882 | 37 |
| prediabetes (non-surgical interventions) | title/abstract | 3,506 | 45 |

## Reports

| Page | Question |
|---|---|
| [`index.html`](https://jamesjiadazhan.github.io/ReviewCopilot_Benchmark/) | Overview and recommendations |
| [`luna_effort_benchmark.html`](https://jamesjiadazhan.github.io/ReviewCopilot_Benchmark/luna_effort_benchmark.html) | Which reasoning effort should GPT-6 Luna use at each stage? |
| [`ai_reviewers_benchmark.html`](https://jamesjiadazhan.github.io/ReviewCopilot_Benchmark/ai_reviewers_benchmark.html) | Does a second AI reviewer, or an arbiter model, improve screening? |
| [`settings_benchmark.html`](https://jamesjiadazhan.github.io/ReviewCopilot_Benchmark/settings_benchmark.html) | How many articles per API call, and how many parallel calls? |
| [`check_reviewer_benchmark.html`](https://jamesjiadazhan.github.io/ReviewCopilot_Benchmark/check_reviewer_benchmark.html) | Does a second reviewer help if it sees only reviewer 1's extraction, decision and reason? |

**Headlines**
- **Title/abstract:** GPT-6 Luna at effort `none` and temperature 0 kept 117 of 123 finally included studies, for $0.88 across all four reviews.
- **Second reviewer:** adding Claude Haiku 5.5 as a second reviewer, and including the records the two disagreed on, raised this to 119 of 123. Humans had to read about 30% more records.
- **Arbiter:** two Luna runs with GPT-6.1 Terra deciding the conflicts left recall unchanged and trimmed false positives.
- **Checker reviewer:** a second Luna that sees only reviewer 1's extracted elements, decision and reason (not the article) left recall unchanged at effort none and medium, and lost studies when its decision was final.
- **Settings:** two articles per API call kept as many included studies as one, for 28% less. 50 parallel calls ran about 3.6× faster than 6, with no errors.

## Files

| Path | What it is |
|---|---|
| `effort_comparison.json` | Scores for the reasoning-effort runs |
| `reviewer_comparison.json` | Scores for every reviewer strategy |
| `dual_agreement.json` | Agreement between reviewer pairs: conflicts and Cohen's kappa |
| `arbiter_stats.json` | How the GPT-6.1 Terra arbiter decided the conflicts, and its cost |
| `batch_comparison.json` | Scores for 1 vs 2 articles per call, and the extra full-text run |
| `criteria/` | Each review's original PICOS criteria, pre-AI keywords and temperature, taken unchanged from the published scripts |
| `run_examples.sh` | Screens the datasets with any model through the ReviewCopilot CLI |
| `evaluate_examples.py` | Scores runs against the human decisions, following the original `human_decision_alignment.py` |
| `check_comparison.json`, `check_stats_none.json`, `check_stats_medium.json` | Scores and checker statistics for the checker-reviewer runs |
| `check_reviewer.py`, `build_check_report.py` | Run the checker on reviewer 1's saved results, and rebuild its report |
| `dual_reviewer.py`, `arbiter.py` | Combine two reviewers (include on conflict), or send the conflicts to an arbiter |
| `build_reviewers_report.py`, `build_settings_report.py` | Rebuild the reports from the score files and runs |

The raw datasets (records, abstracts, PDFs and the human decisions) and the per-record AI outputs are not included here. The Juice dataset ships with the app as `Juice.zip`.

## Reproduce
1. Clone [ReviewCopilot](https://github.com/jamesjiadazhan/ReviewCopilot) next to this folder, or set `REPO=/path/to/ReviewCopilot`.
2. Put the dataset zips in `datasets/`.
3. Run:

```bash
export OPENAI_API_KEY=...
./run_examples.sh openai gpt-6-luna --estimate                      # free cost estimate
EFFORT=none ./run_examples.sh openai gpt-6-luna juice_ta fiber_ta   # screen
python3 evaluate_examples.py --results none=results/none             # score
```

The same strategies are built into the app: **Model → Second AI reviewer**, or `--second-model`, `--conflict` and `--arbiter-model` on the command line.

## Citation

If you use ReviewCopilot or these results, please cite:

> Zhan J, Suvada K, Xu M, Tian W, Cara KC, Wallace TC, Ali MK. Accelerating the pace and accuracy of systematic reviews using AI: a validation study. *Systematic Reviews*. 2025;15:24. [doi:10.1186/s13643-025-02997-8](https://doi.org/10.1186/s13643-025-02997-8)
