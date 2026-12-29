#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
lab=$(mktemp -d)
trap 'rm -rf "$lab"' EXIT
env -i HOME="$lab" XDG_RUNTIME_DIR="$lab" PATH=/usr/bin LANG=C.UTF-8 DBUS_SYSTEM_BUS_ADDRESS=unix:path=/missing \
  dbus-run-session -- bash -eu -o pipefail <<'LAB'
pipewire >"$HOME/log" 2>&1 & pipe=$!
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
sleep .5
wireplumber >"$HOME/wp" 2>&1 &
sleep .8
pw-cli create-node adapter '{ factory.name=support.null-audio-sink node.name=test-speaker node.description=Test media.class=Audio/Sink object.linger=true audio.position=[ FL FR ] priority.session=1000 }'
pw-cli create-node adapter '{ factory.name=support.null-audio-sink node.name=other node.description=Other media.class=Audio/Sink object.linger=true audio.position=[ FL FR ] priority.session=1400 }'
sleep .5
serial=$(python3 -B media.py devices |jq -er '.[]|select(.label=="Test")|.value')
python3 -B media.py speakers --effect rnnoise --target "$serial" >"$HOME/job" 2>&1 & job=$!
sleep 1
cat "$HOME/job"
pw-link -io
pw-dump|jq -e 'any(.[]; .info.props["node.name"]=="omarchy.broadcast.speakers" and .info.props["media.class"]=="Audio/Sink")'
ffmpeg -nostdin -v error -f lavfi -i sine=sample_rate=48000:duration=2 -f f32le pipe:1 |pw-play --target=omarchy.broadcast.speakers --raw --rate=48000 --channels=1 --format=f32 - &
sleep 1
cat "$HOME/job"
pw-link -l >"$HOME/links"
grep -A1 '^omarchy.broadcast.playback:output_FL' "$HOME/links" | grep -q 'test-speaker:playback_FL'
pw-cli destroy "$(pw-dump|jq -er '.[]|select(.info.props["node.name"]=="test-speaker")|.id')"
sleep 1
pw-link -l >"$HOME/links"
if grep -A1 '^omarchy.broadcast.playback:' "$HOME/links" |grep -q 'other:'; then exit 1; fi
if kill -0 "$job" 2>/dev/null; then kill -TERM "$job"; fi
wait "$job" || grep -q 'Stream stopped' "$HOME/job"
sleep .3
pw-dump|jq -e 'all(.[]; .info.props["node.name"]!="omarchy.broadcast.speakers")'
python3 -B - <<'PY'
import media, time, subprocess as sp
source = ["ffmpeg","-nostdin","-v","error","-re","-f","lavfi","-i","color=blue@0.5:size=1280x720:rate=30,format=bgra","-f","rawvideo","pipe:1"]
with media.pipeline([(source,None),(media.alpha_output(),None)]) as jobs:
    time.sleep(2)
    assert all(p.poll() is None for p in jobs)
    sp.run(["gst-launch-1.0","-q","pipewiresrc","target-object="+media.CAMERA,
            "num-buffers=3","!","video/x-raw,format=BGRA","!","filesink","location="+str(media.Path.home()/"raw")],
           timeout=8,check=True)
    pixels=(media.Path.home()/"raw").read_bytes()
    assert len(pixels)==1280*720*4*3 and 126<=pixels[3]<=129, (len(pixels),pixels[:4])
PY
LAB
