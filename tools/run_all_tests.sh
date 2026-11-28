#!/bin/sh
# ZAL-TEST-SUITE — one command that runs every check in the collection.
# Exit code is the number of failed suites, so CI can use it directly.
cd "$(dirname "$0")/.." || exit 2
PY="${PYTHON:-python3}"
fail=0; pass=0
run() {
  name="$1"; shift
  printf '%-34s ' "$name"
  if out="$("$@" 2>&1)"; then
    printf 'PASS\n'; pass=$((pass+1))
  else
    case "$out" in *"SKIP"*) printf 'SKIP\n'; return 0;; esac
    printf 'FAIL\n'; echo "$out" | tail -3 | sed 's/^/    /'; fail=$((fail+1))
  fi
}
echo "ZAL-TEST-SUITE"
echo "------------------------------------------"
run "environment (awaken_check)"   $PY -I tools/awaken_check.py
run "published figures (space)"    $PY -I tools/space_check.py
run "topic matching"               $PY -I tools/topicmatch.py --selftest
run "ASHA protocol"                $PY -I tools/asha.py --selftest
run "benchmark harness"            $PY -I tools/bench/test_bench.py
run "agent governance"             $PY -I tools/autogenesis/test_autogenesis.py
run "KAVEH binary analysis"        $PY -I tools/kaveh_t/test_kaveh.py
run "JAVIDAN backup + recovery"    $PY -I tools/javidan/test_javidan2.py
run "ZAL OS runtime + ledger"      $PY -I tools/zalos/test_zalos.py
run "organ coverage"               $PY -I tools/organ_audit.py .
run "project inventory"            $PY -I tools/inventory.py .
echo "------------------------------------------"
echo "$pass passed, $fail failed"
exit $fail
