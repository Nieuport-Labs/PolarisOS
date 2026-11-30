#!/bin/sh
# Runs inside the polaris-dev container with the project root mounted at /src:
# builds in /tmp, runs all tests and renders the screenshots into shell/screenshots.
#   build-and-test.sh [all|test|shots]      env: SHOTS, SIZES, SCENES, BUILD_DIR
set -e
build="${BUILD_DIR:-/tmp/build}"
what="${1:-all}"
cmake -S /src/shell -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$build"
if [ "$what" != "shots" ]; then
    ctest --test-dir "$build" --output-on-failure
fi
if [ "$what" != "test" ]; then
    export XDG_CONFIG_HOME=/tmp/shot/config XDG_STATE_HOME=/tmp/shot/state XDG_CACHE_HOME=/tmp/shot/cache
    export XDG_RUNTIME_DIR=/tmp/shot/run FAKE_POLARIS_STATE=/tmp/shot/fake
    rm -rf /tmp/shot
    mkdir -p "$XDG_RUNTIME_DIR" "$XDG_STATE_HOME/polaris" "$XDG_CONFIG_HOME/polaris"
    chmod 700 "$XDG_RUNTIME_DIR"
    touch "$XDG_STATE_HOME/polaris/shell-welcomed"
    printf '{"url":"http://192.168.1.42:8787","pin":"4821"}' > "$XDG_RUNTIME_DIR/polaris-remote.json"
    echo '{"remote":{"phone":true}}' > "$XDG_CONFIG_HOME/polaris/config.json"
    export POLARIS_LAUNCH=/src/shell/dev/fake-polaris-launch POLARIS_SOCKET="$XDG_RUNTIME_DIR/fake.sock"
    export PATH="/src/shell/dev/fake-tools:$PATH"
    # a bright custom picture: the hardest case for the credit line
    magick -size 1920x1080 gradient:'#f4e7c5-#c9dff2' /tmp/shot/bright.png
    export POLARIS_SHOT_WALLPAPER=/tmp/shot/bright.png
    python3 /src/shell/dev/fake-compositor.py "$POLARIS_SOCKET" </dev/null >/tmp/shot/compositor.log 2>&1 &
    fake=$!
    sleep 1
    QT_QPA_PLATFORM=offscreen "$build/polaris-shell" --screenshots "${SHOTS:-/src/shell/screenshots}" \
        --sizes "${SIZES:-1920x1080,1500x800}" ${SCENES:+--scenes "$SCENES"}
    kill "$fake"
fi
