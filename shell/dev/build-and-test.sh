#!/bin/sh
# Runs inside the polaris-dev container with the project root mounted at /src:
# builds in /tmp, runs all tests and renders the screenshots into $SHOTS.
#   build-and-test.sh [all|test|shots]      env: SHOTS, SIZES, SCENES, BUILD_DIR
set -e
build="${BUILD_DIR:-/tmp/build}"
what="${1:-all}"
cmake -S /src/shell -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$build"
if [ "$what" != "shots" ]; then
    ctest --test-dir "$build" --output-on-failure
fi
[ "$what" = "test" ] && exit 0

rm -rf /tmp/shot
export FAKE_POLARIS_STATE=/tmp/shot/fake FAKE_MEDIA_STATE=/tmp/shot/media FAKE_MEDIA_ITEMS=1
export XDG_RUNTIME_DIR=/tmp/shot/run
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
export POLARIS_LAUNCH=/src/shell/dev/fake-polaris-launch POLARIS_MEDIA=/src/shell/dev/fake-polaris-media
export POLARIS_ACCOUNTS=/src/accounts/bin/polaris-accounts POLARIS_GREET=/src/accounts/bin/polaris-greet
export POLARIS_SOCKET="$XDG_RUNTIME_DIR/fake.sock"
export PATH="/src/shell/dev/fake-tools:$PATH"
printf '{"url":"http://192.168.1.42:8787","pin":"4821"}' > "$XDG_RUNTIME_DIR/polaris-remote.json"
# a bright custom picture: the hardest case for text on the home screen
magick -size 1920x1080 gradient:'#f4e7c5-#c9dff2' /tmp/shot/bright.png
export POLARIS_SHOT_WALLPAPER=/tmp/shot/bright.png
python3 /src/shell/dev/fake-compositor.py "$POLARIS_SOCKET" </dev/null >/tmp/shot/compositor.log 2>&1 &
pids="$!"

# run <name> <accounts caller> [shell options]
run() {
    name="$1"; caller="$2"; shift 2
    d="/tmp/shot/$name"
    mkdir -p "$d/config/polaris" "$d/state/polaris"
    touch "$d/state/polaris/shell-welcomed"
    # THEME=light and SCALE=huge render the other looks
    echo "{\"remote\":{\"phone\":true},\"ui\":{\"theme\":\"${THEME:-dark}\",\"scale\":\"${SCALE:-medium}\"}}" > "$d/config/polaris/config.json"
    python3 /src/shell/dev/fake-accounts.py "$d/accounts" --as "$caller" >"$d/accounts.log" 2>&1 &
    pids="$pids $!"
    while ! grep -q ready "$d/accounts.log" 2>/dev/null; do sleep 0.2; done
    XDG_CONFIG_HOME="$d/config" XDG_STATE_HOME="$d/state" XDG_CACHE_HOME="$d/cache" \
    POLARIS_ACCOUNTS_SOCKET="$d/accounts/accounts.sock" GREETD_SOCK="$d/accounts/greetd.sock" \
    POLARIS_DEVICE_CONFIG="$d/accounts/state/device.json" QT_QPA_PLATFORM=offscreen \
        "$build/polaris-shell" "$@" --screenshots "${SHOTS:-/tmp/screenshots}" \
        --sizes "${SIZES:-1920x1080,1500x800}" ${SCENES:+--scenes "$SCENES"}
}
sleep 1
run session jirka
run greeter greeter --greeter
kill $pids
