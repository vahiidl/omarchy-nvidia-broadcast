#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
project=$PWD
out=${1:-/tmp/broadcast-images}
mkdir -p "$out"
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT
export HOME=$sandbox XDG_RUNTIME_DIR=$sandbox/run OMARCHY_PATH=/usr/share/omarchy
mkdir -p "$HOME"/{run,bin,shell}
cp tests/fake.py "$HOME/bin/fake"
chmod +x "$HOME/bin/fake"
touch "$HOME/online"
for c in pw-dump pw-play pw-record ffmpeg curl systemctl omarchy omarchy-broadcast hyprctl nvidia-smi pacman yay sudo xdg-open; do ln -s fake "$HOME/bin/$c"; done
export PATH="$HOME/bin:/usr/share/omarchy/bin:/usr/bin"
mkdir -p "$HOME/.local/state/omarchy/current"
ln -s "/usr/share/omarchy/themes/${THEME:-catppuccin}" "$HOME/.local/state/omarchy/current/theme"
mkdir -p "$XDG_RUNTIME_DIR/omarchy-broadcast"
magick -size 320x180 xc:navy "$XDG_RUNTIME_DIR/omarchy-broadcast/preview.jpg"
for f in /usr/share/omarchy/shell/*; do
  [[ ${f##*/} == shell.qml ]] || ln -s "$f" "$HOME/shell/"
done
cp tests/render.qml "$HOME/shell/shell.qml"
echo 'output * mode 1000x850' > "$HOME/sway.conf"
env -i LANG=C.UTF-8 HOME="$HOME" XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" PATH="$PATH" OMARCHY_PATH="$OMARCHY_PATH" \
  WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 \
  QT_QUICK_BACKEND=software QT_QPA_PLATFORM=wayland DBUS_SYSTEM_BUS_ADDRESS=unix:path=/nonexistent \
  HOLD_PREVIEW="${HOLD_PREVIEW:-0}" SOURCE="$project" OUT="$(realpath "$out")" dbus-run-session -- bash -eu <<'LAB'
sway -c "$HOME/sway.conf" >"$HOME/sway.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..60}; do [[ -S "$XDG_RUNTIME_DIR/wayland-1" ]] && break; sleep .1; done
export WAYLAND_DISPLAY=wayland-1
[[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]] || { cat "$HOME/sway.log"; exit 1; }
omarchy-plugin-validate "$SOURCE"
# Run the official strip inspection on the private display. Only the test
# compositor is available to this process, even on a logged-in machine.
unlink "$HOME/bin/hyprctl"
cat > "$HOME/bin/hyprctl" <<'STUB'
#!/usr/bin/bash
if [[ $1 == monitors ]]; then
  echo '[{"dpmsStatus":true}]'
elif [[ $1 == dispatch ]]; then
  # Only the official preview creates a config under our private TMPDIR.
  for dir in "$TMPDIR"/*/config; do
    if [[ -f $dir/shell.qml ]]; then
      timeout 20 quickshell -p "$dir" --no-color >"$dir/../log" 2>&1 </dev/null &
    fi
  done
fi
STUB
chmod +x "$HOME/bin/hyprctl"
mkdir "$HOME/tmp"
TMPDIR="$HOME/tmp" omarchy-agent-look-plugin "$SOURCE" --out "$OUT/bar.png"
timeout 45 qs -p "$HOME/shell" --no-color >"$OUT/render.log" 2>&1 || { tail -40 "$OUT/render.log"; exit 1; }
grep -E 'ERROR|WARN.*(Broadcast.qml|shell.qml)|TEST' "$OUT/render.log" || true
grep -q 'TEST OK' "$OUT/render.log"
test -s "$HOME/pw-record"
if kill -0 "$(cat "$HOME/pw-record")" 2>/dev/null; then exit 1; fi
test -s "$HOME/preview"
test -f "$HOME/released"
if kill -0 "$(cat "$HOME/preview")" 2>/dev/null; then exit 1; fi
jq -e '. == ["settings","set","--camera=camera:1","--","camera.focus.pan","-15"]' "$HOME/mutation"
! grep -Eq 'ERROR|WARN.*Broadcast.qml' "$OUT/render.log" || exit 1
LAB
