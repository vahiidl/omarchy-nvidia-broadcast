"""Read-only adapter between the Omarchy widget, Arch and omarchy-broadcast."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

CLI = "omarchy-broadcast"
REPO = "rsd/omarchy-nvidia-sdks"
REV = "cd5b27b936be74489bf3d95adbd041dbedd8cd87"
BASE = {"vfx": "1.3.0.0-4", "afx": "3.0.0.12-3", "ar": "1.2.0.0-2"}
ARCHS = {"7.5", "8.0", "8.6", "8.9", "9.0", "10.0", "12.0"}
CONFIG = {"effect.privacy", "effect.privacy_mode", "effect.fallback_image", "output.mode", "output.aspect", "output.placeholder"}


def _collect(process, deadline, remaining):
    """Drain both pipes under one byte budget. Retain only complete stdout."""
    output = bytearray()
    with selectors.DefaultSelector() as streams:
        for pipe in (process.stdout, process.stderr):
            streams.register(pipe, selectors.EVENT_READ)
        while streams.get_map():
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            for key, _ in streams.select(left):
                # One extra byte distinguishes an exact fit from overflow.
                chunk = os.read(key.fd, min(65536, remaining + 1))
                if not chunk:
                    streams.unregister(key.fd)
                    continue
                if len(chunk) > remaining:
                    return None
                remaining -= len(chunk)
                if key.fileobj is process.stdout:
                    output.extend(chunk)
    left = deadline - time.monotonic()
    if left <= 0 or process.wait(timeout=left) != 0:
        return None
    return output.decode().strip()


def read(*cmd, timeout=4, limit=2**20):
    if limit < 0 or timeout <= 0:
        return None
    deadline = time.monotonic() + timeout
    try:
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, bufsize=0, start_new_session=True) as process:
            try:
                return _collect(process, deadline, limit)
            finally:
                # Stop the probe and any helpers holding its pipes before Popen waits.
                if process.returncode is None:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None


def records(*args):
    raw = read(CLI, *args, "--json")
    if raw is None:
        return None
    try:
        rows = [json.loads(line) for line in raw.splitlines()]
        if all(isinstance(r, dict) and r.get("v") == 1 for r in rows):
            return rows
    except (ValueError, RecursionError):
        pass
    return None


def gpus():
    raw = read("nvidia-smi", "--query-gpu=name,driver_version,compute_cap",
               "--format=csv,noheader")
    cards = []
    for row in csv.reader((raw or "").splitlines(), skipinitialspace=True):
        if len(row) != 3:
            continue
        name, driver, cc = row
        arch = "sm_" + cc.replace(".", "") if cc in ARCHS else ""
        issue = ""
        if not arch or "GTX" in name:
            issue = "No supported RTX model match"
        elif not re.fullmatch(r"\d+\.\d+(?:\.\d+)*", driver) or tuple(
                map(int, driver.split("."))) < (570, 26):
            issue = "Check driver (570.26+ required)"
        cards.append(dict(name=name[:100], driver=driver[:32], arch=arch, issue=issue))
    return cards


def packages():
    names = [f"maxine-{k}-sdk-local" for k in BASE]
    for suffix in ("git", "bin"):
        names.extend([f"{CLI}-{suffix}", f"{CLI}-onnx-{suffix}"])
        names.extend(f"{CLI}-maxine-{k}-{suffix}" for k in BASE)
    # Query the local database once. A named query fails on any missing package.
    listing = read("pacman", "-Q")
    if not listing:
        return None
    return {p[0]: p[1] for line in listing.splitlines()
            if len(p := line.split()) == 2 and p[0] in names}


def upstream(key):
    if key == "base":
        url = "https://raw.githubusercontent.com/rsd/omarchy-broadcast/main/Cargo.toml"
    else:
        url = f"https://raw.githubusercontent.com/{REPO}/main/maxine-{key}/PKGBUILD"
    raw = read("curl", "-q", "-fsS", "--max-time", "6", "--max-filesize", "65536",
               "--proto", "=https", url, timeout=7) or ""
    if key == "base":
        match = re.search(r'^version = "([0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5})"$', raw, re.M)
        return match[1] if match else None
    return recipe_version(raw)


def recipe_version(raw):
    version = re.findall(r"^pkgver=([0-9]{1,5}(?:\.[0-9]{1,5}){1,4})$", raw, re.M)
    release = re.findall(r"^pkgrel=(\d{1,5})$", raw, re.M)
    if len(version) == len(release) == 1:
        return version[0] + "-" + release[0]
    return None


def compare(installed, target):
    if not installed or not target:
        return "unknown"
    diff = read("vercmp", installed, target)
    if diff == "-1":
        return "rebuild" if installed.split("-")[0] == target.split("-")[0] else "update"
    return {"0": "equal", "1": "newer"}.get(diff, "unknown")


def loopback():
    for path in Path("/sys/class/video4linux").glob("video*/name"):
        try:
            if path.read_text().strip() == "Omarchy Broadcast":
                return "/dev/" + path.parent.name
        except OSError:
            continue
    return ""


def versions():
    keys = ["base", *BASE]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(keys, pool.map(upstream, keys)))


def pending_restart():
    """Only flag local installs newer than the running module host."""
    raw = read("systemctl", "--user", "show", "--timestamp=unix", "-p", "Id,ActiveEnterTimestamp",
               CLI + "d.service", CLI + "-audiod.service")
    times = {}
    for block in (raw or "").split("\n\n"):
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        stamp = fields.get("ActiveEnterTimestamp", "").removeprefix("@")
        if stamp.isdigit() and int(stamp):
            times[fields.get("Id")] = int(stamp)
    result = set()
    database = Path("/var/lib/pacman/local")
    for key in BASE:
        started = times.get(CLI + ("-audiod.service" if key == "afx" else "d.service"))
        if not started:
            continue
        for prefix in (f"maxine-{key}-sdk-local", f"{CLI}-maxine-{key}-git", f"{CLI}-maxine-{key}-bin"):
            try:
                if any(p.stat().st_mtime > started + 1 for p in database.glob(prefix + "-*/desc")):
                    result.add(key)
                    break
            except OSError:
                continue
    return result


def doctor(online=False, cached=None):
    pkgs = packages()
    rows = records("modules", "list")
    modules = {r["module"]["id"]: r["module"] for r in rows or [] if r.get("type") == "module"}
    targets = versions() if online else cached or {}
    backend = next((v for k, v in (pkgs or {}).items() if k in (CLI+"-git", CLI+"-bin")), "")
    release = re.match(r"(?:[0-9]+:)?([0-9]+\.[0-9]+\.[0-9]+)", backend)
    version = release[1] if release else ""
    base = dict(installed=version, target=targets.get("base"),
                comparison=compare(version, targets.get("base")))
    stale = pending_restart() if rows else set()
    sdks = []
    for key, baseline in BASE.items():
        name = f"maxine-{key}"
        installed = (pkgs or {}).get(name + "-sdk-local", "")
        module = modules.get("br.com.dias." + name, {})
        status = module.get("status", "absent" if rows else "unknown")
        stages = module.get("stages", [])[:32]
        latest = targets.get(key)
        target = latest or baseline
        sdks.append(dict(key=key, installed=installed, target=target, pinned=baseline,
                         pinnedComparison=compare(installed, baseline),
                         comparison=compare(installed, target), online=bool(latest),
                         restart=key in stale, module=status, reason=module.get("reason", "")[:240],
                         selected=[s["id"] for s in stages if s.get("selected")],
                         missing=missing_stages(stages),
                         issues=list(dict.fromkeys(s["reason"][:180] for s in stages
                              if not s.get("available") and s.get("reason")
                              and not not_installed(s["reason"])))))
    return dict(sdks=sdks, cards=gpus(), packages=pkgs, ngc=bool(shutil.which("ngc")),
                loopback=loopback(), cli=bool(shutil.which(CLI)), checked=online or bool(cached),
                versions=targets, backend=base)


def cached_versions(args):
    if len(args) != 4:
        return None
    return {k: v if re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){1,4}(?:-[0-9]{1,5})?", v) else None
            for k, v in zip(["base", *BASE], args)}


def not_installed(reason):
    return reason.lower() in ("not installed", "models not installed", "module not installed")


def missing_stages(stages):
    return [s["id"] for s in stages if not s.get("available") and not_installed(s.get("reason", ""))]


def category(key):
    if key.startswith(("camera.capture.", "camera.focus.")):
        return "framing"
    if key.startswith("camera.exposure."):
        return "exposure"
    if key.startswith("camera."):
        return "picture"
    return "output"


def groups(rows, config=False):
    result = []
    for r in rows:
        if r.get("type") != ("config_group" if config else "settings_group"):
            continue
        if r.get("schema") != 1:
            raise ValueError("Unsupported settings schema")
        group = r["group"]
        for s in group["settings"]:
            key = s["id"]
            if config:
                if key not in CONFIG:
                    continue
                s["enabled"] = bool(s.get("enabled") and s.get("editable"))
                s["config"] = True
            elif not re.fullmatch(r"(camera|mic|effect)\.[a-zA-Z0-9_.-]{1,100}", key):
                continue
            if s["type"] not in ("bool", "enum", "int", "path"):
                continue
            if s.get("scope") == "camera":
                if not r.get("camera"):
                    continue
                s["camera"] = r["camera"]
            s["group"] = "Output & privacy" if config else group["label"]
            s["page"] = "mic" if key.startswith("mic.") else (
                "tune" if config or key.startswith("camera.") else "camera")
            if s["page"] == "tune":
                s["category"] = category(key)
            s["needsInstall"] = not s["enabled"] and not_installed(s.get("disabled_reason", ""))
            result.append(s)
    return result[:200]


def gallery(kind):
    return [dict(value=r["path"], label=r["label"][:120]) for r in
            records("media", "list", kind) or [] if r.get("type") == "media_item"
            and r["path"].startswith("/") and len(r["path"]) <= 4096][:200]


STAGES = {
    "vfx": {"background": "Background effects", "denoise": "Video denoise",
            "enhance": "Super resolution", "hdr": "HDR", "relight": "Relighting",
            "frame-generation": "Frame generation"},
    "afx": {"mic-denoise": "Noise removal", "mic-dereverb": "Echo removal",
            "mic-enhance": "Studio Voice", "mic-focus": "Speaker focus",
            "mic-bandwidth": "Headset restoration"},
    "ar": {"eye-contact": "Eye contact", "auto-frame": "Auto frame"},
}


def additions(controls, rows, stale=None):
    if not rows:
        for control in controls:
            control["needsInstall"] = False
        return []
    modules = {r["module"]["id"]: r["module"] for r in rows if r.get("type") == "module"}
    result = []
    for key, names in STAGES.items():
        module = modules.get("br.com.dias.maxine-" + key)
        if module and module.get("status") != "available":
            continue
        if module:
            missing = [names[k] for k in missing_stages(module.get("stages", [])) if k in names]
        else:
            missing = list(names.values())
        if missing:
            result.append(dict(key=key, names=missing, extra=bool(module), restart=key in (stale or ()),
                               page="mic" if key == "afx" else "camera"))
    covered = {item["key"] for item in result}
    for control in controls:
        key = control["id"]
        sdk = "afx" if key.startswith("mic.") else "ar" if key.startswith(
            ("effect.eye_contact.", "effect.auto_frame.")) else "vfx"
        if sdk not in covered:
            control["needsInstall"] = False
    return result


def view():
    if not shutil.which(CLI):
        return dict(error="Install omarchy-broadcast in Setup.")
    state = records("status")
    if not state or state[0].get("type") != "snapshot":
        return dict(error="Daemon unavailable. Open Setup to start or repair it.")
    snap = state[0]
    data = dict(snapshot=snap, controls=[], error="")
    settings = records("settings")
    if snap.get("settings_schema") != 1 or not settings:
        data["error"] = "Settings unavailable. Check CLI and daemon versions."
        return data
    controls = groups(settings)
    config = records("config", "show")
    controls.extend(groups(config or [], True))
    if not config:
        data["error"] = "Cannot read output and privacy settings."
    for s in controls:
        if s["id"] == "effect.fallback_image":
            s["type"] = "enum"
            s["options"] = [dict(value="", label="None")] + gallery("away")
        if s["id"] == "effect.background.mode":
            data["gallery"] = gallery("background")
    data["addOns"] = additions(controls, records("modules", "list"), pending_restart())
    data["controls"] = controls
    return data


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["view"]:
            print(json.dumps(view()))
        else:
            print(json.dumps(doctor("--online" in sys.argv, cached_versions(sys.argv[2:]))))
    except (TypeError, KeyError, ValueError, AttributeError, IndexError):
        print(json.dumps(dict(error="Invalid response. Check omarchy-broadcast versions.")))
