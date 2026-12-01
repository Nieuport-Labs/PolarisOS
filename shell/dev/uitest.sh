#!/bin/sh
# inside polaris-dev: build in /tmp and run the interface test (optionally single functions)
set -e
cmake -S /src/shell -B /tmp/build -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null 2>&1
cmake --build /tmp/build > /tmp/b.log 2>&1 || { grep -E -A12 "error|FAILED" /tmp/b.log | head -40; exit 1; }
cd /tmp/build
export QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QTEST_FUNCTION_TIMEOUT=300000 QTEST_DISABLE_STACK_DUMP=1
timeout -s KILL "${LIMIT:-560}" tests/tst_ui "$@" > /tmp/t.log 2>&1 || echo "rc $?"
grep -E "^(FAIL|PASS|QWARN|Totals|   Loc|   Actual|   Expected)|^ |FAIL!|qrc:" /tmp/t.log | grep -v "^PASS" | grep -v "Destroyed while process" | head -${LINES_MAX:-120}
