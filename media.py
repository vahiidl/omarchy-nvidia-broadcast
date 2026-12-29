"""One foreground job per widget action. No permanent PipeWire configuration."""
import argparse
import contextlib
import ctypes
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time
from fractions import Fraction

from broadcast import loopback, read, records

ROOT = Path(__file__).resolve().parent
SDK = Path("/opt/nvidia/maxine")
AUDIO = ("denoiser", "dereverb", "dereverb_denoiser", "studio_voice_low_latency")
MOVIES = ("alpha", "blur", "video")
FF = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-filter_threads", "3"]
INPUT = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2,mp3,wav,matroska,webm,flac,ogg"]
SINK = "omarchy.broadcast.speakers"
CAMERA = "omarchy.broadcast.alpha"


def tell(message):
    print(message, flush=True)


def sinks():
    nodes = json.loads(read("pw-dump", "-N", limit=16*2**20) or "[]")
    choices = []
    for node in nodes:
        if node.get("type") != "PipeWire:Interface:Node":
            continue
        p = node.get("info", {}).get("props", {})
        name = p.get("node.name", "")
        if (p.get("media.class") != "Audio/Sink" or p.get("node.virtual") in (True, "true")
                or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,180}", name) or name == SINK):
            continue
        serial = str(p.get("object.serial", ""))
        if re.fullmatch(r"[0-9]{1,15}", serial) and int(serial) > 0:
            choices.append(dict(value=serial, label=str(p.get("node.description", name))[:100]))
    return choices[:64]


def audio_model(effect):
    folder = "studio_voice" if effect.startswith("studio_voice") else effect
    cap = (read("nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader") or "").splitlines()
    if not cap or not re.fullmatch(r"\d{1,2}\.\d", cap[0]):
        raise RuntimeError("Cannot detect the primary GPU. Check nvidia-smi.")
    arch = "sm_" + cap[0].replace(".", "")
    model = SDK / "afx/features" / folder / "models" / arch / (effect + "_48k.trtpkg")
    if not model.is_file():
        raise RuntimeError("Install the AFX 48 kHz models for " + arch + " in Setup.")
    return str(model)


def worker(tmp, key):
    """Compile the selected worker privately. SDK library paths apply only to that child."""
    audio = key == "afx"
    source = "voice" if audio else "matte"
    path = SDK / ("afx/nvafx" if audio else "videofx")
    config = Path(f"/usr/share/maxine-{key}/maxine-{key}.env")
    if not config.is_file() or not (path / "include").is_dir():
        raise RuntimeError("Install the Maxine " + key.upper() + " SDK in Setup.")
    if not shutil.which("g++"):
        raise RuntimeError("Install the gcc package to compile the Maxine helper.")
    settings = dict(line.split("=", 1) for line in config.read_text().splitlines()
                    if "=" in line and not line.startswith("#"))
    libraries = settings["LD_LIBRARY_PATH"]
    env = dict(os.environ, LD_LIBRARY_PATH=libraries,
               LD_PRELOAD=settings["MAXINE_" + key.upper() + "_OS_RELEASE_SHIM"],
               MAXINE_OS_RELEASE=settings["MAXINE_OS_RELEASE"])
    target = tmp / source
    libs = ["-lnv_audiofx"] if audio else ["-lVideoFX", "-lNVCVImage"]
    tell("Preparing Maxine " + key.upper() + "…")
    sp.run(["g++", "-std=c++17", "-O2", str(ROOT / "native" / (source + ".cpp")),
            "-I" + str(path / "include"), "-L" + str(path / "lib"), "-Wl,-rpath-link," + libraries,
            *libs, "-o", str(target)], check=True, timeout=60, stdout=sp.DEVNULL)
    return [str(target)], env


# The launcher and its children are single-threaded at fork. On Linux a
# direct pipe can otherwise keep sharing after the controlling process dies.
PR_SET_PDEATHSIG = 1
prctl = ctypes.CDLL(None, use_errno=True).prctl


def follow_owner(pid, sig=signal.SIGKILL):
    if prctl(PR_SET_PDEATHSIG, sig, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "Cannot supervise media task")
    if os.getppid() != pid or pid == 1:
        os.kill(os.getpid(), sig)


@contextlib.contextmanager
def pipeline(commands):
    owner = os.getpid()
    jobs = []
    try:
        for cmd, env in commands:
            prev = jobs[-1].stdout if jobs else None
            job = sp.Popen(cmd, stdin=prev or sp.DEVNULL, env=env,
                           preexec_fn=lambda: follow_owner(owner),
                           stdout=sp.PIPE if len(jobs)+1 < len(commands) else sp.DEVNULL)
            jobs.append(job)
            if prev:
                prev.close()
        yield jobs
    finally:
        for job in reversed(jobs):
            if job.poll() is None:
                job.terminate()
        for job in jobs:
            try:
                job.wait(2)
            except sp.TimeoutExpired:
                job.kill()
                job.wait()
            if job.stdout:
                job.stdout.close()


def process(commands):
    with pipeline(commands) as jobs:
        while True:
            status = [p.poll() for p in jobs]
            if any(status):
                raise RuntimeError("Processing failed. Check the codec, SDK models and available space.")
            if None not in status:
                return
            time.sleep(.1)


def probe(path):
    raw = read("ffprobe", "-v", "error", *INPUT, "-show_entries",
               "stream=codec_type,width,height,avg_frame_rate,start_time:stream_disposition=attached_pic:stream_side_data=rotation",
               "-of", "json", str(path), timeout=12)
    if not raw:
        raise RuntimeError("Cannot read this file. Try a local MP4, MOV, WAV or MP3.")
    return [s for s in json.loads(raw)["streams"] if not s.get("disposition", {}).get("attached_pic")]


def video_shape(stream):
    w, h = stream["width"], stream["height"]
    for item in stream.get("side_data_list", []):
        angle = item.get("rotation", 0)
        if angle % 90:
            raise RuntimeError("Export an upright copy of this rotated clip first.")
        if angle % 180:
            w, h = h, w
    fps = Fraction(stream["avg_frame_rate"])
    if not (1 <= fps <= 120 and 16 <= w <= 4096 and 16 <= h <= 4096 and w*h <= 4096*2160):
        raise RuntimeError("Choose video up to 4K and 120 fps.")
    return w, h, str(fps)


def voice_process(tmp, effect):
    if effect == "cpu":
        return (FF + ["-f", "f32le", "-ar", "48000", "-ac", "1", "-i", "pipe:0",
                      "-af", "afftdn=nf=-28", "-f", "f32le", "pipe:1"], None)
    if effect == "rnnoise":
        return (FF + ["-probesize", "32", "-analyzeduration", "0", "-f", "f32le", "-ar", "48000",
                      "-ac", "1", "-i", "pipe:0", "-af",
                      "ladspa=f=librnnoise_ladspa:p=noise_suppressor_mono:c=c0=35|c1=200|c2=0|c3=0",
                      "-flush_packets", "1", "-f", "f32le", "pipe:1"], None)
    model = audio_model(effect)
    cmd, env = worker(tmp, "afx")
    return cmd + [effect, model], env


def publish(out, original, label):
    for i in range(1, 1000):
        suffix = "" if i == 1 else f"-{i}"
        name = original.with_name(f"{original.stem}-{label}{suffix}{out.suffix}")
        try:
            os.link(out, name)
            return name
        except FileExistsError:
            continue
    raise RuntimeError("No unused output filename.")


def export(source, effect, tmp):
    if not source.is_file() or source.is_symlink():
        raise RuntimeError("Choose a regular local media file.")
    source = source.resolve()
    streams = probe(source)
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    sound = next((s for s in streams if s["codec_type"] == "audio"), None)
    if video and sound and effect != "video":
        offset = float(sound.get("start_time", 0)) - float(video.get("start_time", 0))
        if abs(offset) > .04:
            raise RuntimeError("Align the audio and video start times before using this effect.")
    if effect in MOVIES and not video:
        raise RuntimeError("This effect requires video.")
    if effect not in MOVIES and not sound:
        raise RuntimeError("This effect requires audio.")
    ext = ".mov" if effect == "alpha" else ".mp4" if video else ".wav"
    with tempfile.TemporaryDirectory(dir=source.parent, prefix=".broadcast-") as private:
        out = Path(private) / ("result" + ext)
        original = [*INPUT, "-i", str(source)]
        encode = ["-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "18",
                  "-pix_fmt", "yuv420p"]
        if effect in ("alpha", "blur"):
            width, height, fps = video_shape(video)
            tool, env = worker(tmp, "vfx")
            decode = FF + [*original, "-map", "0:V:0", "-an",
                           "-vf", "fps=" + fps, "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
            mux = FF + ["-f", "rawvideo", "-pixel_format", "bgra", "-video_size", f"{width}x{height}",
                        "-framerate", fps, "-i", "pipe:0", *original]
            if effect == "alpha":
                mux += ["-map", "0:v:0", "-c:v", "qtrle", "-pix_fmt", "argb"]
            else:
                mux += ["-filter_complex_threads", "3", "-filter_complex",
                        f"[1:V:0]fps={fps},gblur=sigma=24[bg];[bg][0:v]overlay=format=auto:shortest=1[result]",
                        "-map", "[result]", *encode]
            mux += ["-map", "1:a:0?", "-c:a", "aac", str(out)]
            commands = [(decode, None), (tool + [str(width), str(height), str(SDK/"videofx/lib/models")], env),
                        (mux, None)]
        elif effect == "video":
            commands = [(FF + original + ["-map", "0:V:0", "-map", "0:a:0?", "-vf", "hqdn3d",
                                          *encode, "-c:a", "aac", str(out)], None)]
        else:
            decode = FF + original + ["-map", "0:a:0", "-ac", "1", "-ar", "48000", "-f", "f32le", "pipe:1"]
            mux = FF + ["-f", "f32le", "-ar", "48000", "-ac", "1", "-i", "pipe:0"]
            if video:
                mux += original + ["-map", "1:V:0", "-map", "0:a:0", *encode, "-c:a", "aac"]
            mux.append(str(out))
            commands = [(decode, None), voice_process(tmp, effect), (mux, None)]
        tell("Processing a new copy…")
        process(commands)
        result = {s["codec_type"] for s in probe(out)}
        if (video and "video" not in result) or (sound and "audio" not in result):
            raise RuntimeError("Output stream missing. Original kept.")
        return publish(out, source, effect)


def speaker_commands(tmp, effect, serial):
    if serial not in [s["value"] for s in sinks()]:
        raise RuntimeError("Select an available playback device.")
    common = ["--raw", "--rate=48000", "--channels=1", "--format=f32", "--latency=480"]
    receive = ["pw-record", *common, "--target=0", "-P",
               '{ media.class = Audio/Sink node.virtual = true node.name = ' + SINK +
               ' node.description = "Broadcast Speakers" priority.session = 1 }', "-"]
    play = ["pw-play", *common, "--target=" + serial, "-P",
            "{ node.name = omarchy.broadcast.playback node.dont-fallback = true node.dont-reconnect = true }", "-"]
    return [(receive, None), voice_process(tmp, effect), (play, None)]


def camera_state(expected=None):
    rows = records("status")
    if not rows or rows[0].get("enabled") is not True or not rows[0].get("active_camera"):
        raise RuntimeError("Camera is off or disconnected.")
    if rows[0].get("error") or (expected and rows[0]["active_camera"] != expected):
        raise RuntimeError("Camera changed or failed. Sharing stopped.")
    return rows[0]


def camera_commands(tmp, expected=None):
    path = loopback()
    if not path or not re.fullmatch(r"/dev/video[0-9]+", path):
        raise RuntimeError("Omarchy Broadcast camera output missing.")
    sys_video = Path("/sys/class/video4linux", Path(path).name)
    if not sys_video.resolve().is_relative_to("/sys/devices/virtual/video4linux"):
        raise RuntimeError("Refusing to open a physical camera.")
    tool, env = worker(tmp, "vfx")
    snap = camera_state(expected)
    if snap.get("loopback_consumers", 0):
        raise RuntimeError("Close other virtual camera clients before starting alpha output.")
    capture = FF + ["-f", "v4l2", "-i", path, "-vf",
                    "fps=30,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
                    "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    return [(capture, None), (tool + ["1280", "720", str(SDK/"videofx/lib/models")], env),
            (alpha_output(), None)]


def alpha_output():
    return ["gst-launch-1.0", "-q", "fdsrc", "fd=0", "!", "rawvideoparse", "format=bgra",
            "width=1280", "height=720", "framerate=30/1", "!", "pipewiresink",
            "mode=provide", "sync=false", "stream-properties=props,media.class=Video/Source,"
            "node.name=" + CAMERA + ",node.description=Broadcast-Alpha"]


def live(commands, camera=None):
    with pipeline(commands) as jobs:
        time.sleep(.4)
        if all(p.poll() is None for p in jobs):
            tell("Sharing Broadcast-Alpha" if camera else "Select Broadcast Speakers in your app.")
        while all(p.poll() is None for p in jobs):
            if camera:
                camera_state(camera)
            time.sleep(.5)
        raise RuntimeError("Stream stopped. Check device, processing libraries and PipeWire.")


def dependencies(args):
    required = {}
    if args.task == "file":
        required.update(ffmpeg="ffmpeg", ffprobe="ffmpeg")
        if not args.input:
            required["zenity"] = "zenity"
    if args.task == "speakers":
        required.update({"pw-play":"pipewire-audio", "pw-record":"pipewire-audio"})
        if args.effect == "rnnoise":
            required["ffmpeg"] = "ffmpeg"
            if not Path("/usr/lib/ladspa/librnnoise_ladspa.so").is_file():
                raise RuntimeError("Install noise-suppression-for-voice to use RNNoise.")
    if args.task == "camera":
        required.update({"gst-launch-1.0":"gstreamer", "ffmpeg":"ffmpeg"})
        for element, package in (("pipewiresink", "gst-plugin-pipewire"), ("rawvideoparse", "gst-plugins-base-libs")):
            if read("gst-inspect-1.0", element) is None:
                raise RuntimeError("Check gstreamer and " + package + " for the transparent camera.")
    missing = {pkg for cmd, pkg in required.items() if not shutil.which(cmd)}
    if missing:
        raise RuntimeError("Install the Arch packages " + ", ".join(sorted(missing)) + ".")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["devices", "speakers", "camera", "file"])
    parser.add_argument("--effect", choices=[*AUDIO, *MOVIES, "cpu", "rnnoise"])
    parser.add_argument("--target")
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    if args.task == "devices":
        print(json.dumps(sinks()))
        return
    os.umask(0o077)
    dependencies(args)
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    with (runtime / ("omarchy-broadcast-" + args.task + ".lock")).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Already running in another panel.")
        with tempfile.TemporaryDirectory(dir=runtime) as work:
            tmp = Path(work)
            if args.task == "camera":
                device = camera_state()["active_camera"]
                live(camera_commands(tmp, device), device)
            elif args.task == "speakers" and args.effect in (*AUDIO[:3], "rnnoise"):
                live(speaker_commands(tmp, args.effect, args.target))
            elif args.task == "file" and args.effect in (*AUDIO, *MOVIES, "cpu"):
                source = args.input
                if not source:
                    path = sp.run(["zenity", "--file-selection", "--title=Choose a recording"],
                                  stdout=sp.PIPE, check=False)
                    if path.returncode == 1:
                        return
                    path.check_returncode()
                    source = Path(os.fsdecode(path.stdout.removesuffix(b"\n")))
                result = export(source, args.effect, tmp)
                tell("Saved " + result.name.replace("\n", " ")[:200] + " beside the original.")
            else:
                parser.error("Choose an effect for this task.")


if __name__ == "__main__":
    def cancel(*_):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, cancel)
    try:
        follow_owner(os.getppid(), signal.SIGTERM)
        main()
    except (OSError, KeyError, ValueError, ZeroDivisionError, RuntimeError, sp.SubprocessError) as error:
        print(str(error)[:250], file=sys.stderr)
        raise SystemExit(1)
