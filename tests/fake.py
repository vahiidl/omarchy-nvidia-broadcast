#!/usr/bin/python3
import json
import os
import sys
import signal
import time
from pathlib import Path

args = sys.argv[1:]
name = Path(sys.argv[0]).name
home = Path.home()


def send(kind, **values):
    print(json.dumps(dict(v=1, type=kind, **values)), flush=True)


def group(label, *settings):
    send("settings_group", schema=1, camera="camera:1", group=dict(label=label, settings=settings))


def item(key, label, value, **extra):
    kind = "bool" if type(value) is bool else "enum" if type(value) is str else "int"
    return dict(id=key, label=label, value=value, type=kind, enabled=True,
                scope="camera" if key.startswith("camera.") else "global", **extra)


if name == "pw-dump":
    print(json.dumps([{"type":"PipeWire:Interface:Node","info":{"props":{"node.name":"speaker","node.description":"Studio headphones","media.class":"Audio/Sink","object.serial":17}}}]))
elif name in ("pw-play", "pw-record", "ffmpeg"):
    (home / name).write_text(str(os.getpid()))
    time.sleep(20)
elif name == "nvidia-smi":
    print("NVIDIA GeForce RTX 4070, 605.40, 8.9")
elif name == "curl" and (home / "online").exists():
    if "Cargo.toml" in args[-1]:
        print('version = "0.57.7"')
    else:
        version = "1.3.0.0-4" if "vfx" in args[-1] else "3.0.0.12-3" if "afx" in args[-1] else "1.2.0.0-2"
        print("pkgver=" + version.split("-")[0] + "\npkgrel=" + version.split("-")[1])
elif name == "pacman":
    if (home / "online").exists():
        print("maxine-afx-sdk-local 3.0.0.12-3")
    print("omarchy-broadcast-git 0.57.7\nmaxine-vfx-sdk-local 1.2.0.0-2")
elif name == "hyprctl":
    print("[]")
elif name != "omarchy-broadcast":
    sys.exit(1)
elif args[0] == "preview":
    (home / "preview").write_text(str(os.getpid()))
    def delayed_stop(*_):
        time.sleep(0.25)
        sys.exit(0)
    signal.signal(signal.SIGTERM, delayed_stop)
    seq = 0
    while True:
        seq += 1
        send("frame", seq=seq, path=os.environ["XDG_RUNTIME_DIR"] + "/omarchy-broadcast/preview.jpg")
        time.sleep(0.1)
elif not args[-1:] == ["--json"]:
    (home / "mutation").write_text(json.dumps(args))
    print("Rejected <img src='bad'>", file=sys.stderr)
    sys.exit(1)
elif (home / "offline").exists():
    sys.exit(3)
elif args[0] == "status":
    send("snapshot", enabled=True, state="idle", active_camera="camera:1",
         active_camera_name="Studio <camera>", output_mode="1920×1080 at 30 fps",
         interface_revision=28, settings_schema=1, mic=dict(state="passthrough"))
elif args[0] == "settings":
    group("Capture", item("camera.focus.pan", "Pan", 0, min=-90, max=90, step=5))
    group("Image", *[item("camera.image." + label.lower(), label, value, min=0, max=100, step=1)
                     for label, value in [("Brightness", 55), ("Contrast", 80), ("Saturation", 64),
                                          ("Sharpness", 60), ("Backlight compensation", 15)]])
    group("White balance", item("camera.white_balance.auto", "Automatic white balance", True))
    group("Exposure", item("camera.exposure.gain", "Gain", 12, min=0, max=50, step=1))
    group("Background", item("effect.background.mode", "Effect", "blur",
          options=[dict(label=k.title(), value=k) for k in ["none", "blur", "replace"]]),
          item("effect.background.blur_strength", "Blur strength", 60, min=0, max=100, step=1, unit="%"))
    group("Video", item("effect.video.denoise", "Noise removal", True),
          dict(item("effect.video.hdr", "HDR look", False), enabled=False, disabled_reason="Not installed"))
    group("Microphone", item("mic.input.enabled", "Noise and echo processing", True),
          item("mic.input.device", "Input device", "default", options=[dict(label="System default",value="default")]))
    group("Noise removal", item("mic.noise.enabled", "Noise removal", True),
          item("mic.noise.strength", "Strength", 80, min=0, max=100, step=1, unit="%"))
    group("Studio Voice", item("mic.voice.enabled", "Studio voice", False))
elif args[0] == "config":
    send("config_group", schema=1, group=dict(settings=[item("effect.privacy","Hide camera if an effect fails",False, editable=True)]))
elif args[0] == "modules":
    if (home / "online").exists():
        send("module", module=dict(id="br.com.dias.maxine-afx", status="available", stages=[
            dict(id="mic-focus", available=False, reason="Models not installed")]))
    send("module", module=dict(id="br.com.dias.maxine-vfx", status="available", stages=[
        dict(id="background", available=True, selected=True), dict(id="hdr", available=False, reason="Not installed")]))
elif args[0] == "media":
    send("media_item", path="/tmp/Studio image.png", label="Studio")
