#!/usr/bin/env bash
# Final validation pipeline (FROZEN_V2_PROTOCOL.md). Stages are run one at a time:
#   scripts/run_final_validation.sh count                       offline request count (no network)
#   VISTA_INFERENCE_AUTHORIZED=yes scripts/run_final_validation.sh infer-S
#   VISTA_INFERENCE_AUTHORIZED=yes scripts/run_final_validation.sh infer-I      (only after the I reference is adjudicated)
#   VISTA_INFERENCE_AUTHORIZED=yes scripts/run_final_validation.sh retry-S|retry-I   (one streaming retry of failed requests)
#   scripts/run_final_validation.sh evaluate "S:fresh"          or "I:fresh,S:fresh" (offline; reads the response cache only)
#   scripts/run_final_validation.sh analyze  "S"                or "I,S" (offline)
# Inference stages refuse to run unless VISTA_INFERENCE_AUTHORIZED=yes is set by the researcher. The API key is read by
# the client at run time from $MINDROUTER_API_KEY or ~/.mindrouter_key; this script never reads or prints it.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
MODELS=openai/gpt-oss-120b,mistral-small:22b,llama3.1:8b
REF_I=data/fresh/industrial/reference_adjudicated.json
OUT=experiments/processed_outputs

need_auth() {
  if [ "${VISTA_INFERENCE_AUTHORIZED:-}" != "yes" ]; then
    echo "REFUSED: inference requires explicit researcher authorisation (set VISTA_INFERENCE_AUTHORIZED=yes)." >&2; exit 2
  fi
}
need_ref_i() {
  if [ ! -f "$REF_I" ]; then
    echo "REFUSED: $REF_I does not exist. The protocol forbids running any LLM or method on dataset I before its reference is adjudicated." >&2; exit 3
  fi
  # Amendment 2 reference: approved rev2 (researcher, 2026-12-15; FULL_REFERENCE_REREVIEW.md). The original v0 reference
  # results/objective_reference/reference_objective_179_scorer_format.json is kept unchanged as audit history.
  OBJ=results/objective_reference/approved_rev2/reference_objective_179_scorer_format_rev2.json
  OBJ_SHA=cff1d65841d02a625e6a51173e90db2433d594b85a78f6b4ce05cda8dffa9612
  ADOPT=final_validation/AMENDMENT_2_ADOPTION.md
  if [ -f "$ADOPT" ]; then
    # Path C (proposed Amendment 2): documentation-grounded reference instead of human annotation. Allowed only if the
    # researcher has signed the adoption record AND the reference in use is byte-identical to the committed objective one.
    if ! grep -q '^Adopted: yes$' "$ADOPT" || ! grep -Eq '^Researcher: [^[ ].+' "$ADOPT"; then
      echo "REFUSED: $ADOPT is not signed (needs lines 'Adopted: yes' and 'Researcher: <name>')." >&2; exit 3
    fi
    if ! cmp -s "$REF_I" "$OBJ" || ! git diff --quiet HEAD -- "$OBJ" || ! git ls-files --error-unmatch "$OBJ" >/dev/null 2>&1; then
      echo "REFUSED: under Amendment 2, $REF_I must be an unmodified copy of the committed $OBJ." >&2; exit 3
    fi
    if [ "$(shasum -a 256 "$OBJ" | cut -d' ' -f1)" != "$OBJ_SHA" ] || ! grep -q "^Reference-SHA256: $OBJ_SHA$" "$ADOPT"; then
      echo "REFUSED: the reference checksum differs from $OBJ_SHA, or the adoption record does not name it (line 'Reference-SHA256: $OBJ_SHA')." >&2; exit 3
    fi
    echo "NOTE: Path C (Amendment 2) reference in use; Tier 3 items are indeterminate and excluded from the confirmatory analysis." >&2
  elif [ ! -f results/fresh_annotation/AGREEMENT_PRE_ADJUDICATION.md ]; then
    echo "REFUSED: no pre-adjudication agreement report; import the two independent annotations and the adjudication first." >&2; exit 3
  fi
  if ! git diff --quiet fresh-data-freeze-r2 -- data/fresh/industrial/processed data/fresh/industrial/clusters.json; then
    echo "REFUSED: dataset I differs from tag fresh-data-freeze-r2 (amendment 1 fixes the sample)." >&2; exit 3
  fi
  $PY -c "import json,glob,sys
ref=json.load(open('$REF_I'))
n=sum(len(json.load(open(f))['target']['attributes']) for f in glob.glob('data/fresh/industrial/processed/I_*.json') if 'instances' not in f)
m=sum(len(v) for v in ref.values())
sys.exit(0 if (n==m==179) else (print(f'REFUSED: reference covers {m} of {n} items (expected 179)', file=sys.stderr) or 3))"
}
check_freeze() {
  if ! git diff --quiet v2-freeze -- src/; then echo "REFUSED: src/ differs from tag v2-freeze." >&2; exit 4; fi
}

case "${1:-}" in
  count)
    for P in S:fresh I:fresh; do $PY scripts/count_pending_requests.py --pairs "$P" --models "$MODELS"; done ;;
  infer-S)
    need_auth; check_freeze
    $PY scripts/run_inference.py --run final_v2_S --pairs S:fresh --models "$MODELS" --workers 4 ;;
  infer-I)
    need_auth; need_ref_i; check_freeze
    $PY scripts/run_inference.py --run final_v2_I --pairs I:fresh --models "$MODELS" --workers 4 ;;
  retry-S|retry-I)
    need_auth; check_freeze
    P=${1#retry-}; [ "$P" = I ] && need_ref_i
    $PY scripts/run_inference.py --run "final_v2_${P}_stream_retry" --pairs "$P:fresh" --models "$MODELS" --workers 2 --stream ;;
  evaluate)
    check_freeze
    PAIRS=${2:?pairs selector, e.g. S:fresh or I:fresh,S:fresh}
    case "$PAIRS" in *I*) need_ref_i ;; esac
    TAG=$(echo "$PAIRS" | tr -cd 'IS')
    $PY scripts/evaluate.py --pairs "$PAIRS" --posthoc --no-embedding --models "$MODELS" --out "$OUT/final_${TAG}_v1.csv"
    VISTA_VERSION=2 $PY scripts/evaluate.py --pairs "$PAIRS" --v2 --no-embedding --models "$MODELS" --out "$OUT/final_${TAG}_v2.csv" ;;
  analyze)
    SCOPES=${2:?scopes, e.g. S or I,S}
    TAG=$(echo "$SCOPES" | tr -cd 'IS')
    V1=$OUT/final_${TAG}_v1.csv; V2=$OUT/final_${TAG}_v2.csv
    CL=data/fresh/industrial/clusters.json   # amendment 1: dependent pairs merged into one cluster
    $PY analysis/confirmatory_v2.py --v1 "$V1" --v2 "$V2" --scopes "$SCOPES" --proposer llm --label confirmatory --clusters "$CL" --out results/v2/confirmatory_$TAG
    # sensitivity: original pair-level clusters (frozen protocol before amendment 1)
    $PY analysis/confirmatory_v2.py --v1 "$V1" --v2 "$V2" --scopes "$SCOPES" --proposer llm --label exploratory --out results/v2/confirmatory_${TAG}_sens_pairclusters
    $PY analysis/confirmatory_v2.py --v1 "$V1" --v2 "$V2" --scopes "$SCOPES" --proposer llm --label exploratory --no-rescore --clusters "$CL" --out results/v2/confirmatory_${TAG}_sens_norescore
    case "$SCOPES" in *I*)
      # pre-declared sensitivity (DECISION_LOG D14.2): dataset I without the header-only meters I_04 and I_06
      for f in "$V1" "$V2"; do
        $PY -c "import pandas as p,sys;d=p.read_csv(sys.argv[1],low_memory=False);d[~d.pair_id.isin(['I_04','I_06'])].to_csv(sys.argv[2],index=False)" "$f" "${f%.csv}_noI04I06.csv"
        [ -f "${f%.csv}_failures.csv" ] && cp "${f%.csv}_failures.csv" "${f%.csv}_noI04I06_failures.csv"
      done
      $PY analysis/confirmatory_v2.py --v1 "${V1%.csv}_noI04I06.csv" --v2 "${V2%.csv}_noI04I06.csv" --scopes I --proposer llm --label exploratory --clusters "$CL" --out results/v2/confirmatory_${TAG}_sens_noI04I06
      if [ -f final_validation/AMENDMENT_2_ADOPTION.md ]; then
        # Amendment 2, Addendum A (pre-specified before inference): SECONDARY sensitivity analysis excluding the three
        # deliberately withheld NO_MATCH items (final_validation/NO_MATCH_ABSENCE_CLASSES.csv). Same four-test family and
        # Holm adjustment, I tests recomputed on the reduced set, S unchanged. The code's 'confirmatory' label is needed
        # only to compute the tests; the output is secondary and never replaces the primary analysis.
        for f in "$V1" "$V2"; do
          $PY -c "import pandas as p,sys
w=p.read_csv('final_validation/NO_MATCH_ABSENCE_CLASSES.csv'); w=w[w.absence_class=='deliberately_withheld']
k=set(zip(w.pair_id,w.target)); d=p.read_csv(sys.argv[1],low_memory=False)
m=[(a,b) in k for a,b in zip(d.pair_id,d.target)]; assert sum(m)>0, 'no withheld items found'
d[[not x for x in m]].to_csv(sys.argv[2],index=False)" "$f" "${f%.csv}_noWithheld.csv"
          [ -f "${f%.csv}_failures.csv" ] && cp "${f%.csv}_failures.csv" "${f%.csv}_noWithheld_failures.csv"
        done
        $PY analysis/confirmatory_v2.py --v1 "${V1%.csv}_noWithheld.csv" --v2 "${V2%.csv}_noWithheld.csv" --scopes "$SCOPES" --proposer llm --label confirmatory --clusters "$CL" --out results/v2/confirmatory_${TAG}_SECONDARY_sens_noWithheld
        echo "SECONDARY sensitivity analysis (Amendment 2 Addendum A); not the primary analysis." > results/v2/confirmatory_${TAG}_SECONDARY_sens_noWithheld/README.txt
      fi ;;
    esac ;;
  *) sed -n 2,10p "$0"; exit 1 ;;
esac
