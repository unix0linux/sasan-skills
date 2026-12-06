#!/bin/sh
# ZAL-TEST-SUITE — one command that runs every check in the collection.
# Exit code is the number of failed suites, so CI can use it directly.
cd "$(dirname "$0")/.." || exit 2
PY="${PYTHON:-python3}"
fail=0; pass=0; skip=0
run() {
  name="$1"; shift
  printf '%-34s ' "$name"
  # SKIP is an EXIT CODE (77, the automake convention), never a word in the
  # output. It used to be `case "$out" in *"SKIP"*)`, and that is the fifth
  # defect class sitting in the instrument the whole project reads: a suite
  # that genuinely FAILED while printing the word SKIP anywhere -- including
  # a per-check "SKIP" line for one unmet precondition among many -- was
  # reported SKIP and counted as neither a pass nor a failure. Proved:
  #
  #   a suite that genuinely failed      SKIP
  #   pass=0 fail=0
  #
  # tools/liveiso/deskwiring.py prints exactly such a line on any machine
  # without root, so on a developer laptop a real failure there disappeared.
  out="$("$@" 2>&1)"; rc=$?
  if [ "$rc" = 0 ]; then
    printf 'PASS\n'; pass=$((pass+1))
  elif [ "$rc" = 77 ]; then
    printf 'SKIP\n'; skip=$((skip+1))
  else
    printf 'FAIL\n'; echo "$out" | tail -3 | sed 's/^/    /'; fail=$((fail+1))
  fi
}
echo "ZAL-TEST-SUITE"
echo "------------------------------------------"
run "environment (awaken_check)"   $PY -I tools/awaken_check.py
run "failure exits are real"         $PY -I tools/exitcheck.py
run "published figures (space)"    $PY -I tools/space_check.py
run "topic matching"               $PY -I tools/topicmatch.py --selftest
run "ASHA protocol"                $PY -I tools/asha.py --selftest
run "benchmark harness"            $PY -I tools/bench/test_bench.py
run "agent governance"             $PY -I tools/autogenesis/test_autogenesis.py
run "KAVEH binary analysis"        $PY -I tools/kaveh_t/test_kaveh.py
run "market watch ledger+diff"     $PY -I tools/watch/test_watch.py
run "source search"                $PY -I tools/srcsearch.py --selftest
run "claim vs tool output"         $PY -I tools/claimcheck.py --selftest
run "self-usage forecast"          $PY -I tools/usagepredict.py selftest
run "outside-model bridge"         $PY -I tools/outsider.py selftest
run "claim count regression"       $PY -I tools/claimcheck/test_claimcheck.py
run "live two-model chat"          $PY -I tools/livechat.py selftest
run "guards (timeouts, budgets, stops)" $PY -I tools/guards/test_guards.py
run "JAVIDAN backup + recovery"    $PY -I tools/javidan/test_javidan2.py
run "ZAL OS runtime + ledger"      $PY -I tools/zalos/test_zalos.py
run "Persian text linter"          $PY -I tools/persian_lint.py --selftest
run "defensive file scanner"       $PY -I tools/avscan.py --selftest
run "radio and orbital formulas"   $PY -I tools/radiocalc.py --selftest
run "zero-knowledge primitives"    $PY -I tools/zkdemo.py
run "multi-model scoreboard"       $PY -I tools/modelboard.py --selftest
run "trading backtester"           $PY -I tools/backtest.py --selftest
run "digital evolution"            $PY -I tools/alife.py --selftest
run "feasibility gap calculator"   $PY -I tools/gapcalc.py --selftest
run "argument structure checker"   $PY -I tools/argcheck.py --selftest
run "skill validator"              $PY -I tools/skillcheck.py --selftest
run "materials and quantum values" $PY -I tools/matcheck.py
run "team generator"               $PY -I tools/teamgen.py --selftest
run "skills in this repository"    $PY -I tools/skillcheck.py skills
run "organ coverage"               $PY -I tools/organ_audit.py .
run "work routing (offload)"         $PY -I tools/offload.py --selftest
run "brand index"                    $PY -I tools/brandcheck.py --selftest
run "brand index matches disk"       $PY -I tools/brandcheck.py
run "desktop data layer"             $PY -I tools/zalos/deskdata.py --selftest
run "desktop seed (known mission)"   $PY -I tools/zalos/deskseed.py --selftest
run "desktop render marker"          $PY -I tools/zalos/deskmarker.py --selftest
run "desk image wiring"              $PY -I tools/liveiso/deskwiring.py --selftest
run "privacy firewall, run for real" $PY -I tools/liveiso/torwallcheck.py --selftest
run "the test runner itself"         $PY -I tools/runnercheck.py --selftest
run "post-quantum key scanner"       $PY -I tools/dezh/dezhscan.py --selftest
run "the mutation harness itself"    $PY -I tools/mutate.py --selftest
run "desk application"               $PY -I desk/zaldesk.py --selftest
run "every file compiles"            $PY -I tools/compilecheck.py .
run "compile check can fail"         $PY -I tools/compilecheck.py --selftest
run "project inventory"            $PY -I tools/inventory.py .
echo "------------------------------------------"
# The skipped count is printed always, including when it is zero. A suite
# that quietly tested nothing and a suite that tested everything must not
# print the same line -- that is the whole reason the exit code above
# replaced a substring match.
echo "$pass passed, $fail failed, $skip skipped"
exit $fail
