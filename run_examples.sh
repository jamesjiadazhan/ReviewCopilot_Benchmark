#!/usr/bin/env bash
# Re-run the four published example reviews (Juice, Fiber, Meijboom_2022, prediabetes)
# with any model, then compare against the human decisions and the original outputs.
# Lives outside the repo; set REPO if the ReviewCopilot checkout is not the sibling folder.
#
#   EFFORT=none ./run_examples.sh openai gpt-6-luna            # all datasets, both stages
#   ./run_examples.sh anthropic claude-haiku-5-5 juice_ta fiber_ft
#
# Every dataset runs at temperature 0, as in the published results (criteria/<name>.temperature).
# Models that only allow their default temperature (GPT-6, GPT-5.6, current
# Claude) ignore it; run_config.json records "temperature_sent". For a model that is not in the
# catalog, set INPUT_PRICE / OUTPUT_PRICE (USD per 1M tokens), e.g. gpt-4.1-mini: 0.40 / 1.60.
# Reasoning effort: EFFORT=none|low|medium|high|xhigh (default low). WORKERS = parallel calls
# (default 6); BATCH = title/abstract articles per API call (default: the app's). Results go to
# workspace/examples/results_<EFFORT>/ unless OUT is set.
# Needs the provider's API key in its environment variable (e.g. OPENAI_API_KEY).
# Costs real money: run `examples/run_examples.sh <provider> <model> --estimate` first.
set -e
COMP="$(cd "$(dirname "$0")" && pwd)"
REPO="${REPO:-$COMP/../ReviewCopilot}"
cd "$COMP"
PROVIDER=${1:?provider}; MODEL=${2:?model}; shift 2
ESTIMATE=0
if [ "${1:-}" = "--estimate" ]; then ESTIMATE=1; shift; fi
ALL="juice_ta fiber_ta meijboom_ta prediabetes_ta juice_ft fiber_ft"
SETS=${*:-$ALL}

EX=data
EFFORT=${EFFORT:-low}
OUT=${OUT:-results/$EFFORT}
mkdir -p "$EX" "$OUT"
for z in Juice Fiber Meijboom_2022 prediabetes; do
  [ -d "$EX/$z" ] || unzip -q -o "datasets/$z.zip" -x '__MACOSX/*' '*.DS_Store' -d "$EX"
done

data_args() {
  case $1 in
    juice_ta)       echo "--input $EX/Juice/title_abstract_screening/Juice_human_final.csv" ;;
    fiber_ta)       echo "--input $EX/Fiber/title_abstract_screening/Fiber_human_final.csv" ;;
    meijboom_ta)    echo "--input $EX/Meijboom_2022/results/Meijboom_2022_human_final.csv" ;;
    prediabetes_ta) echo "--input $EX/prediabetes/results/prediabetes_human_final.csv" ;;
    juice_ft)       echo "--pdf-dir $EX/Juice/full_text_screening/All" ;;
    fiber_ft)       echo "--pdf-dir $EX/Fiber/full_text_screening" ;;
  esac
}

for name in $SETS; do
  stage=${name##*_}
  kw=(); [ -f "criteria/$name.keywords" ] && kw=(--exclude-keywords "$(cat criteria/$name.keywords)")
  extra=()
  [ -f "criteria/$name.temperature" ] && extra+=(--temperature "$(cat criteria/$name.temperature)")
  [ -n "${INPUT_PRICE:-}" ] && extra+=(--input-price "$INPUT_PRICE")
  [ -n "${OUTPUT_PRICE:-}" ] && extra+=(--output-price "$OUTPUT_PRICE")
  hum=(); [ "$stage" = ta ] && hum=(--human-col Human_Decision --human-include Full_text_include --human-include Full_text_exclude)
  if [ $ESTIMATE = 1 ]; then
    "$REPO/reviewcopilot.sh" estimate --stage $stage $(data_args $name) --criteria criteria/$name.json "${kw[@]}" "${extra[@]}" \
      --provider "$PROVIDER" --model "$MODEL" --effort "$EFFORT" \
      | python3 -c "import json,sys;d=json.load(sys.stdin);print('$name', d['n_records'], 'records, estimated \$%.3f' % d['selected_model']['cost'])"
    continue
  fi
  echo "Screening $name with $MODEL ..." >&2
  "$REPO/reviewcopilot.sh" screen --stage $stage $(data_args $name) --criteria criteria/$name.json "${kw[@]}" "${hum[@]}" "${extra[@]}" \
    --provider "$PROVIDER" --model "$MODEL" --effort "$EFFORT" --workers "${WORKERS:-6}" ${BATCH:+--batch-size "$BATCH"} --max-cost 5 --name "$name" --out "$OUT" --quiet > "$OUT/$name.result.json" &
done
wait
[ $ESTIMATE = 1 ] || python3 evaluate_examples.py --examples "$EX" --results "$EFFORT=$OUT"
