"""Interactive setup, always run in the user's own terminal. No unattended mode."""
import argparse
import fcntl
import os
import platform
import re
import secrets
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from broadcast import BASE, CLI, REPO, REV, compare, gpus, loopback, packages, read, recipe_version

CAT = "https://catalog.ngc.nvidia.com/orgs/nvidia/"
LINKS = {
    "vfx": CAT + "maxine/resources/vfx_sdk_core",
    "ar": CAT + "maxine/resources/ar_sdk_core",
    "afx": CAT + "teams/maxine/resources/maxine_linux_audio_effects_sdk",
    "focus": CAT + "teams/maxine/models/afx_speaker_focus",
    "ngc": "https://org.ngc.nvidia.com/setup/installers/cli",
    "key": "https://org.ngc.nvidia.com/setup/personal-keys",
    "manual": f"https://github.com/{REPO}/blob/{REV}/docs/download.md",
    "base": "https://github.com/rsd/omarchy-broadcast/blob/main/INSTALL.md",
}
AUDIO = "denoiser-48k,dereverb-48k,dereverb_denoiser-48k,studio_voice-48k,superres-16k_to_48k"


def confirm(question):
    return input(question + " [y/N] ").strip().lower() in {"y", "yes"}


def run(*args, cwd=None, data=None):
    cmd = list(map(str, args))
    print("+", shlex.join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=cwd, input=data)


def offer(*args, cwd=None):
    if confirm("Run " + shlex.join(list(map(str, args))) + "?"):
        run(*args, cwd=cwd)
        return True
    return False


def catalog_access(key, target):
    """Probe the selected core without reading credentials or exposing CLI output."""
    version = target.split("-")[0]
    tag = (f"maxine_linux_audio_effects_sdk:{'.'.join(version.split('.')[:3])}"
           if key == "afx" else f"{key}_sdk_core:{version}_linux")
    try:
        probe = subprocess.run(["ngc", "registry", "resource", "info", "nvidia/maxine/" + tag,
                                "--format_type", "json"], stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        return probe.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def visit(name):
    print(LINKS[name])
    if shutil.which("xdg-open"):
        subprocess.run(["xdg-open", LINKS[name]], check=False)


def connect(key, target):
    if not shutil.which("ngc"):
        print("Install NVIDIA’s Linux CLI and add ngc to PATH.", LINKS["ngc"])
        if confirm("Open NVIDIA’s CLI installer page?"):
            visit("ngc")
        if not shutil.which("ngc"):
            raise RuntimeError("Rerun setup after installing ngc, or choose local downloads.")
    while True:
        print("Checking access to the", key.upper(), "catalog with your existing NGC setup…", flush=True)
        if catalog_access(key, target):
            print("SDK catalog available. Individual models may require additional access.")
            return
        print("Could not verify access. Check your connection first. For a new account, "
              "sign in on NVIDIA’s page and choose Get Access.", LINKS[key])
        choice = input("[Enter] Retry   [a] Access page   [c] Configure NGC   [q] Stop  ").lower().strip()
        if choice == "a":
            visit(key)
            input("Press Enter after completing access in the browser.")
        elif choice == "c":
            print("Choose a personal key with the NGC Catalog service.", LINKS["key"])
            if confirm("Open the key page?"):
                visit("key")
            print("Enter your key only in NVIDIA’s next prompt. Press Enter to accept [ascii]. "
                  "If your only organization is already in brackets, press Enter again. "
                  "Otherwise choose the organization with Maxine access. "
                  "Accept [no-team] for a personal account unless you need a specific team.")
            run("ngc", "config", "set")
        elif choice != "":
            raise RuntimeError("Stopped before downloading.")


def architecture():
    cards = gpus()
    valid = []
    for card in cards:
        print(card["name"], card["driver"], card["arch"], card["issue"])
        if not card["issue"] and card["arch"] not in valid:
            valid.append(card["arch"])
    if not valid:
        raise RuntimeError("Cannot verify GPU. Check nvidia-smi and supported Tensor Core hardware. "
                           "Use base setup for CPU effects or follow the manual guide.")
    if (len(valid) == 1 and len(cards) == 1 and "RTX" in cards[0]["name"]):
        return valid[0]
    if not confirm("Confirm RTX / Tensor Core hardware and use " + ", ".join(valid) + "?"):
        raise RuntimeError("GPU selection cancelled.")
    return ",".join(valid)


def selection(key, extras=False):
    if extras and key == "vfx":
        return ["--preset", "all"]
    if key == "vfx" and confirm("Add relighting, upscale, HDR and frame generation to blur, "
                                 "replacement and denoise?"):
        return ["--preset", "all"]
    if key == "afx" and (extras or confirm("Add headset restoration to noise, echo and Studio Voice?")):
        print("Speaker focus needs separate NVIDIA approval.", LINKS["focus"])
        focus = confirm("Include speaker focus with approved access?")
        return ["--features", AUDIO + (",speaker_focus-48k" if focus else "")]
    return ["--preset", "broadcast"]


def update_source(key, installed, expected):
    if not installed or compare(installed, expected) not in ("update", "rebuild"):
        raise RuntimeError("No matching upgrade. Refresh Setup and check again.")
    if expected != BASE[key]:
        raise RuntimeError("Update the plugin for this recipe or follow the manual SDK guide.")
    return REV


def sdk(key, pkgs, update=None, extras=False):
    name = f"maxine-{key}-sdk-local"
    old = pkgs.get(name)
    print("NVIDIA access and terms", LINKS[key])
    print("Manual downloads and troubleshooting", LINKS["manual"])
    target = update or BASE[key]
    revision = update_source(key, old, target) if update else REV
    print("Package", name, "· installed", old or "none", "· proposed", target)
    if old and not update and not extras:
        if not confirm("Rebuild to add models? No skips straight to the module."):
            return True
    if old and compare(old, target) in ("newer", "unknown"):
        raise RuntimeError("Keeping the installed SDK. Update the plugin or see https://github.com/rsd/omarchy-nvidia-sdks/blob/main/INSTALL.md")
    if extras:
        print("Adding optional effects rebuilds the package. Only the NGC option fetches missing files.")
    arch = architecture()
    dest = Path.home() / "Downloads/maxine"
    if key != "vfx":
        dest /= key + "-sdk"
    print("Download cache", dest, "· free space in home (GiB)", shutil.disk_usage(Path.home()).free // 2**30)
    print("Allow several times the download size for packaging. Builds require base-devel, "
          "git, nvidia-utils and Python. Arch uses the recipe's unofficial compatibility shim.")
    choice = input("[Enter] Check for missing downloads with NGC   [l] Local files only   [q] Stop  ").strip().lower()
    if choice not in ("", "l"):
        return False
    fetch = not choice
    if fetch:
        connect(key, target)
        options = selection(key, extras)
    print("Third-party build scripts", f"https://github.com/{REPO}/tree/{revision}")
    if not confirm("Fetch this pinned recipe into a fresh private build directory for review?"):
        return False
    cache = Path.home() / ".cache/omarchy-nvidia-broadcast"
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    work = Path(tempfile.mkdtemp(dir=cache))
    run("git", "init", "-q", work)
    run("git", "fetch", "--depth=1", "https://github.com/" + REPO + ".git", revision, cwd=work)
    run("git", "checkout", "--detach", revision, cwd=work)
    if read("git", "-C", str(work), "rev-parse", "HEAD") != revision:
        raise RuntimeError("Unexpected recipe revision")
    folder = work / ("maxine-" + key)
    if update and recipe_version((folder / "PKGBUILD").read_text()) != target:
        raise RuntimeError("Wrong package version in the checkout. Refresh and retry.")
    print("Review download.sh, configure.sh, PKGBUILD, dependencies and licences in", folder)
    if not confirm("Trust the reviewed recipes and agree to the applicable NVIDIA terms?"):
        return False
    if fetch:
        cmd = ["./download.sh", "--archs", arch, "--dest", dest, *options]
        print("401/403 → check key, organization, Get Access and terms. "
              "402 → request the gated model or continue with standard effects.")
        # The recipe checks the cache, lists sizes and asks before fetching.
        run(*cmd, cwd=folder)
    run("./configure.sh", "--src", dest, cwd=folder)
    print("Build includes all available features for", arch,
          "· replacing a package can remove previously installed models absent from this cache.")
    if not confirm("Build this selection locally?"):
        return False
    run("./configure.sh", "--src", dest, "--archs", arch, "--features", "all", "--write", cwd=folder)
    # Environment otherwise overrides selection.conf, even after the wizard confirms it.
    env = os.environ.copy()
    for field in ("ARCHS", "FEATURES", "SRC"):
        env.pop(f"MAXINE_{key.upper()}_{field}", None)
    env.update(PKGDEST=str(folder), BUILDDIR=str(folder))
    print("+ makepkg --clean", flush=True)
    subprocess.run(["makepkg", "--clean"], cwd=folder, env=env, check=True)
    paths = subprocess.check_output(
        ["makepkg", "--packagelist"], cwd=folder, env=env, text=True).splitlines()
    if len(paths) != 1 or read("pacman", "-Qp", paths[0]) != name + " " + target:
        raise RuntimeError("Check build output manually in " + str(folder))
    return offer("sudo", "pacman", "-U", paths[0], cwd=folder)


CAMERA = Path("/dev/video10")
MODULE = Path("/sys/module/v4l2loopback")
OPTIONS = Path("/etc/modprobe.d/omarchy-broadcast.conf")
BOOT = Path("/etc/modules-load.d/v4l2loopback.conf")
EXAMPLE = Path("/usr/share/doc/omarchy-broadcast/examples/modprobe.d") / OPTIONS.name
CAMERA_CONFIG = 'options v4l2loopback devices=1 video_nr=10 card_label="Omarchy Broadcast" exclusive_caps=1 max_buffers=4'


def check_camera():
    # Allow udev to create the node. Never open a camera to test it.
    for _ in range(30):
        if loopback() == str(CAMERA) and CAMERA.is_char_device():
            return
        time.sleep(0.1)
    raise RuntimeError("Omarchy Broadcast did not appear at /dev/video10. Check DKMS and module options.")


def camera_file_matches(path, stage, expected):
    return (not path.is_symlink() and path.is_file() and path.samefile(stage)
            and path.stat().st_size == len(expected) and path.read_bytes() == expected)


def cleanup_camera_file(path, stage=None, expected=None):
    try:
        if not os.path.lexists(path):
            return
        # A concurrent installer may own the destination, even with identical text.
        if stage is not None and not camera_file_matches(path, stage, expected):
            print("Kept changed or unrelated file. Review", path)
            return
        run("sudo", "unlink", "--", path)
    except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        print("Could not clean up. Review", path, error)


def persist_camera():
    # Hidden siblings are ignored by both config readers. Hard links publish
    # without overwriting existing files and identify our writes during rollback.
    staged = []
    committed = False
    try:
        for path, data in ((OPTIONS, (CAMERA_CONFIG + "\n").encode()), (BOOT, b"v4l2loopback\n")):
            stage = path.with_name(f".omarchy-broadcast-{secrets.token_hex(16)}.tmp")
            staged.append((path, stage, data))
            run("sudo", "install", "-Dm644", "--", "/dev/stdin", stage, data=data)
            if stage.read_bytes() != data:
                raise RuntimeError("Could not verify staged settings for " + str(path))
        for path, stage, _ in staged:
            run("sudo", "ln", "-T", "--", stage, path)
        check_camera()
        for path, stage, data in staged:
            if not camera_file_matches(path, stage, data):
                raise RuntimeError("Camera settings changed during setup. Review " + str(path))
        committed = True
    finally:
        for path, stage, data in reversed(staged):
            if not committed:
                cleanup_camera_file(path, stage, data)
            cleanup_camera_file(stage)


def virtual_camera():
    output = loopback()
    if output:
        print("Camera output", output)
        return
    print("No Omarchy Broadcast loopback found. See step 4", LINKS["base"])
    options = read("modprobe", "--showconfig", timeout=8)
    if (options is None or any(line.split()[:2] == ["options", "v4l2loopback"]
                               for line in options.splitlines())
            or any(os.path.lexists(p) for p in (OPTIONS, BOOT, CAMERA)) or MODULE.exists()):
        print("Existing device, module or configuration, or unknown state. "
              "Merge manually if needed. No module will be unloaded.")
        return
    if not EXAMPLE.is_file():
        print("Missing backend example. Check", EXAMPLE)
        return
    lines = [line.strip() for line in EXAMPLE.read_text().splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if lines != [CAMERA_CONFIG]:
        print("The package example differs from the supported camera settings. Review", EXAMPLE)
        return
    print(CAMERA_CONFIG)
    print("Check matching kernel headers and DKMS first. Setup verifies the camera before saving",
          OPTIONS, "and", BOOT)
    if confirm("Load v4l2loopback now and enable it at boot if the camera works?"):
        run("sudo", "modprobe", "--first-time", *shlex.split(CAMERA_CONFIG)[1:])
        try:
            check_camera()
            persist_camera()
        except (OSError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt):
            print("The module may remain loaded for this session. Review", OPTIONS, "and", BOOT,
                  "before retrying after reboot. Do not unload a camera in use.")
            raise
        print("Output", CAMERA)


def backend(key, pkgs, repair=False):
    variant = next((v for v in ("git", "bin") if CLI + "-" + v in pkgs), "bin")
    core = CLI + "-" + variant
    if core not in pkgs and shutil.which(CLI):
        raise RuntimeError("Custom backend detected. Follow your installation's update guide.")
    wanted = [core] + sorted(p for p in pkgs if p.startswith(CLI + "-") and p.endswith("-" + variant) and p != core)
    if key == "base" and f"{CLI}-onnx-{variant}" not in wanted:
        if read("pacman", "-T", "onnxruntime>=1.29") == "":
            if confirm("Add ONNX background effects as an alternative to Maxine?"):
                wanted.append(f"{CLI}-onnx-{variant}")
        else:
            print("For open-model backgrounds install ONNX Runtime 1.29+ first, then retry base.",
                  "https://github.com/rsd/omarchy-onnxruntime/blob/main/INSTALL.md")
    if key != "base":
        module = f"{CLI}-maxine-{key}-{variant}"
        if module not in wanted:
            wanted.append(module)
    if key != "base" and not repair and core in pkgs and module in pkgs:
        print("The backend and", module, "are already installed. Skipping the AUR build.")
    else:
        print("AUR packages run third-party build code. Review changes and dependencies.")
        print("If unavailable, follow the source build guide linked from", LINKS["base"])
        if not shutil.which("yay"):
            print("Install with your AUR helper", *wanted)
        elif offer("yay", "-S", *wanted):
            run("systemctl", "--user", "daemon-reload")
    if not shutil.which(CLI):
        return
    if key == "base":
        virtual_camera()
        offer("systemctl", "--user", "enable", "--now", "omarchy-broadcastd")
    print("Restarting interrupts active calls. Inactive services stay inactive.")
    offer("systemctl", "--user", "try-restart", "omarchy-broadcastd", "omarchy-broadcast-audiod")
    print("Reopen Setup to verify selected stages. Gated effects can be skipped even after a successful build.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=["base", *BASE])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--update", metavar="VERSION")
    mode.add_argument("--extras", action="store_true")
    mode.add_argument("--repair-module", action="store_true")
    args = parser.parse_args()
    key = args.component
    if args.update is not None and (key == "base" or not re.fullmatch(
            r"[0-9]{1,5}(?:\.[0-9]{1,5}){1,4}-[0-9]{1,5}", args.update)):
        parser.error("Expected an SDK package version")
    if os.getuid() == 0 or platform.machine() != "x86_64":
        raise RuntimeError("Run as a regular user on x86_64 Omarchy.")
    cache = Path.home() / ".cache/omarchy-nvidia-broadcast"
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (cache / "setup.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another Broadcast setup is open. Finish it before starting a new one.")
        install(args)


def install(args):
    key = args.component
    pkgs = packages()
    if pkgs is None:
        raise RuntimeError("Cannot read the Arch package database.")
    print("Omarchy Broadcast ·", key.upper(), "setup")
    if args.repair_module:
        if key == "base" or f"maxine-{key}-sdk-local" not in pkgs:
            raise RuntimeError("Module repair needs an installed SDK. Reopen Setup.")
        backend(key, pkgs, repair=True)
    elif key == "base" or sdk(key, pkgs, args.update, args.extras):
        backend(key, pkgs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt, EOFError) as error:
        print("Setup stopped.", error, "\nKeep the download cache and retry.", LINKS["manual"])
        raise SystemExit(1)
    finally:
        try:
            input("Press Enter to close.")
        except (KeyboardInterrupt, EOFError):
            pass
