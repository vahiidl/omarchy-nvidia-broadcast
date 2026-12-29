#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
lab=$(mktemp -d)
trap 'rm -rf "$lab"' EXIT
export HOME=$lab XDG_RUNTIME_DIR="$lab"
unset WAYLAND_DISPLAY DISPLAY DBUS_SESSION_BUS_ADDRESS HYPRLAND_INSTANCE_SIGNATURE
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/missing
file="$lab/clip sample.mp4"
ffmpeg -v error -f lavfi -i testsrc2=size=640x360:rate=15 -f lavfi -i sine=sample_rate=48000 -t 1 -c:v libx264 -threads 2 -c:a aac "$file"
echo unchanged >"$lab/clip sample-video.mp4"
effects=(video cpu)
[[ ${1:-} != --gpu ]] || effects+=(alpha blur denoiser dereverb dereverb_denoiser studio_voice_low_latency)
for fx in "${effects[@]}"; do
  echo "Testing $fx"
  timeout 90 python3 -B media.py file --effect "$fx" --input "$file"
  out="$lab/clip sample-$fx.mp4"
  if [[ $fx == video ]]; then out="$lab/clip sample-video-2.mp4"; fi
  if [[ $fx == alpha ]]; then
    out="$lab/clip sample-alpha.mov"
    ffprobe -v error -show_entries stream=pix_fmt -of csv=p=0 "$out" |grep -x argb >/dev/null
    ffmpeg -v error -i "$out" -frames:v 1 -pix_fmt rgba -f rawvideo pipe:1 | python3 -c 'import sys; b=sys.stdin.buffer.read(); assert len(b)==640*360*4 and min(b[3::4])==0; assert all(b[i:i+3]==bytes(3) for i in range(0,len(b),4) if not b[i+3])'
  fi
  ffprobe -v error -show_entries stream=codec_type,duration -of json "$out" |jq -e '(.streams | length == 2) and all(.streams[]; (.duration|tonumber) > 0.9 and (.duration|tonumber) < 1.1)'
done
if [[ ${1:-} == --gpu ]]; then
  ffmpeg -v error -display_rotation 90 -i "$file" -c copy "$lab/portrait.mp4"
  python3 -B media.py file --effect alpha --input "$lab/portrait.mp4"
  ffprobe -v error -select_streams v -show_entries stream=width,height -of json "$lab/portrait-alpha.mov" | jq -e '.streams[0] | .width==360 and .height==640'
fi
grep -q unchanged "$lab/clip sample-video.mp4"
ffmpeg -v error -f lavfi -i sine=sample_rate=48000:duration=1 "$lab/audio.wav"
python3 -B media.py file --effect cpu --input "$lab/audio.wav"
test -s "$lab/audio-cpu.wav"
