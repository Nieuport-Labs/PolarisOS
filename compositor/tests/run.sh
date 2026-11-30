#!/bin/sh
# Build and run the end-to-end tests. Usage: tests/run.sh [pytest arguments]
# BUILD (default /tmp/build) is kept outside the source tree. SANITIZE=1 builds
# with AddressSanitizer and UBSan.
set -e
src=$(cd "$(dirname "$0")/.." && pwd)
BUILD=${BUILD:-/tmp/build}
options=""
if [ "${SANITIZE:-}" = 1 ]; then
	options="-Db_sanitize=address,undefined"
	export ASAN_OPTIONS=detect_leaks=0
	export UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1
fi
[ -f "$BUILD/build.ninja" ] || meson setup "$BUILD" "$src" -Dtests=enabled $options
ninja -C "$BUILD"
cd "$src/tests"
POLARIS_BUILD="$BUILD" PYTHONDONTWRITEBYTECODE=1 exec pytest -p no:cacheprovider "$@" .
