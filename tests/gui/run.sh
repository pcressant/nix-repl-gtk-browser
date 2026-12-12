#!/usr/bin/env bash
# Headless interface test: Xvfb + accessibility bus + xdotool.
# Usage (from the root, inside `nix develop`): tests/gui/run.sh
# Needs: xvfb-run, dbus-run-session, xdotool, at-spi2-core, python3 + pygobject.
# The scenarios check English text: the application runs with LANGUAGE=en.
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
# Never on the real screen: GTK would prefer Wayland if it finds one.
unset WAYLAND_DISPLAY
export GDK_BACKEND=x11
if [ "${1:-}" != "--inner" ]; then
  # The bus configuration shipped with dbus itself: /etc/dbus-1 exists on
  # NixOS but not on every system (GitHub runners).
  dbus_conf=$(dirname "$(readlink -f "$(command -v dbus-daemon)")")/../share/dbus-1/session.conf
  exec env SCENARIO="${SCENARIO:-}" APP_CMD="${APP_CMD:-}" APP_ARGS="${APP_ARGS:-}" ORCA_LOG="${ORCA_LOG:-}" APP_LANGUAGE="${APP_LANGUAGE:-}" dbus-run-session --config-file="$dbus_conf" -- xvfb-run -a -s "-screen 0 1280x900x24" "$0" --inner
fi
libexec=${AT_SPI_LIBEXEC:-$(dirname "$(readlink -f "$(command -v at-spi-bus-launcher 2>/dev/null || echo /nonexistent)")")}
if [ ! -x "$libexec/at-spi-bus-launcher" ]; then
  libexec=$(nix eval --raw --impure --expr '(import <nixpkgs> {}).at-spi2-core.outPath')/libexec
fi
# Without an explicit layout, xdotool and GTK decode keys differently.
setxkbmap -layout us 2>/dev/null || echo "warning: setxkbmap failed" >&2
# A window manager, so that keyboard focus follows windows as on a real
# desktop (dialogs, back to the main window).
openbox >/dev/null 2>&1 &
"$libexec/at-spi-bus-launcher" --launch-immediately >/dev/null 2>&1 &
sleep 1
"$libexec/at-spi2-registryd" >/dev/null 2>&1 &
sleep 1
if [ -n "${ORCA_LOG:-}" ]; then
  # A real Orca, fully isolated from yours:
  #  - separate process namespace: it sees (and replaces) no existing Orca;
  #  - throwaway HOME, XDG_* and XDG_RUNTIME_DIR: not your config, your
  #    speech-dispatcher or your audio; what it would say is read from its log.
  sandbox=$(mktemp -d)
  mkdir -p "$sandbox/run" && chmod 700 "$sandbox/run"
  env -u PULSE_SERVER -u PIPEWIRE_REMOTE HOME="$sandbox" XDG_CONFIG_HOME="$sandbox/config" \
    XDG_DATA_HOME="$sandbox/data" XDG_CACHE_HOME="$sandbox/cache" XDG_RUNTIME_DIR="$sandbox/run" \
    unshare --user --map-current-user --pid --fork --mount-proc \
    orca --debug-file "$ORCA_LOG" >/dev/null 2>&1 &
  sleep 4
fi
export NIXREPLBROWSER_LOG=$(mktemp)
export LANGUAGE=${APP_LANGUAGE:-en} LC_MESSAGES=C.UTF-8
export XDG_CONFIG_HOME=$(mktemp -d)
cd "$root"
${APP_CMD:-python3 -B -m nixreplbrowser} ${APP_ARGS:---timeout 3 --file tests/fixture.nix} >"$XDG_CONFIG_HOME/app.log" 2>&1 &
app=$!
python3 -B "${SCENARIO:-$here/scenario.py}" "$NIXREPLBROWSER_LOG"
status=$?
kill $app 2>/dev/null
if [ $status -ne 0 ]; then
  echo "--- application log"; grep -v -i "dbus\|portal" "$XDG_CONFIG_HOME/app.log" | tail -40
fi
exit $status
