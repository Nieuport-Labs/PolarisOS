#!/bin/sh
# rebuild in the running dev container, then run the given test binary
cmake -S /src/shell -B /tmp/build >/dev/null 2>&1
cmake --build /tmp/build > /tmp/b.log 2>&1 || { grep -A12 -E "error:|FAILED" /tmp/b.log | head -30; exit 1; }
cd /tmp/build || exit 1
export QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QTEST_FUNCTION_TIMEOUT=250000 QTEST_DISABLE_STACK_DUMP=1
t="$1"; shift
timeout -s KILL 175 "tests/$t" "$@" > /tmp/t.log 2>&1
echo "rc $?"
grep -v "^0x" /tmp/t.log | grep -v "Destroyed while process" | head -150
