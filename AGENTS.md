# Helping someone set up Broadcast

Work from the plugin root, usually `~/.config/omarchy/plugins/vahid.nvidia-broadcast`. Keep the camera and microphone off unless the user chooses to use them. Leave a working configuration in place. Never ask for a key, read NGC credentials, accept terms for someone else or upload SDK material.

## Choose a path

1. Run `python3 -B broadcast.py doctor` for JSON with installed packages, GPUs, driver, modules, selected stages and missing components. The GPU query may wake a sleeping GPU. A failed query is inconclusive. Confirm with `nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv` on the host. Require an RTX/Tensor Core GPU, driver 570.26+ and [a supported exact model architecture](https://github.com/rsd/omarchy-nvidia-sdks/blob/main/docs/gpu-support.md). For example, CC 8.9 needs sm_89. Never round. Review all GPUs on hybrid machines.
2. Match the user's effects to the table in [README](README.md). Run `python3 -B setup.py base` in a visible terminal for the backend. The wizard asks before AUR, system and service changes. Preserve local installations and review any provider change. Use [the source build guide](https://github.com/rsd/omarchy-broadcast/blob/main/docs/building.md) for a custom daemon.
3. Open the appropriate NVIDIA catalog link from the README. Help the user request access using their account. They must review the terms themselves. For a request, help draft a truthful description of the specific effect, GPU, OS and intended use. The user submits it. The wizard probes the chosen SDK with the existing CLI first. Use the configuration option only after a failed check. The user completes it privately in their terminal.
4. Run only the chosen command in that terminal. `python3 -B setup.py vfx` offers standard or all video models. `python3 -B setup.py ar` includes gaze, landmarks and face detection. `python3 -B setup.py afx` includes the 48 kHz voice models and optionally 16 to 48 kHz headset restoration and gated speaker focus. Show the proposed download, disk use, source revision and package changes before proceeding. Allow several times the download size for building.
5. Existing NGC downloads go under `~/Downloads/maxine` for VFX, `ar-sdk/` and `afx-sdk/` within it for the others. Press Enter to check for missing files, or choose l for a complete local download. Review what configure finds, including older optional features and additional GPUs, before replacing an SDK. Build folders and private pacman archives stay in `~/.cache/omarchy-nvidia-broadcast/`. Keep a previous working archive for rollback. To restore it, review its name and version with `pacman -Qp`, then use `sudo pacman -U` on that archive with user approval.
6. Verify with `omarchy-broadcast modules list`, `omarchy-broadcast status` and `omarchy-broadcast mic`. Ask the user to test an actual call or opt into preview before claiming an effect works. Avoid posting hardware IDs, paths, logs or key material.

## Diagnosis

- **Access**. A 401 or 403 can mean a missing entitlement, incorrect organization or expired key. Recheck Get Access with the same account. A 402 on speaker focus can skip that feature even on a successful build. Request access or omit the feature. [Manual NGC commands](https://github.com/rsd/omarchy-nvidia-sdks/blob/cd5b27b936be74489bf3d95adbd041dbedd8cd87/docs/download.md) cover separate core, library and model downloads. Use the official CLI and avoid sharing signed URLs.
- **Partial module**. Check the stage list, then choose Add effects. For a rebuild from the terminal use the SDK command with `--extras`. Compare against GitHub with `python3 -B broadcast.py doctor --online` only when requested. A failed online check reports an unknown update status. The bundled comparison is available for offline diagnosis. The panel checks GitHub when Setup opens with the daemon running unless checkUpdates is false. Results are reused for 15 minutes. This compares Arch recipes only. Build only the revision pinned in broadcast.py. If a newer recipe is listed, use the manual guide or update the plugin first. Keep newer installed SDKs intact.
- **Backend**. If the daemon is stopped use Setup → Start daemon. Check the user journal for omarchy-broadcastd, omarchy-broadcast-mic and omarchy-broadcast-audiod. If the loopback step failed, check kernel headers, DKMS, `/etc/modprobe.d/omarchy-broadcast.conf` and `/etc/modules-load.d/v4l2loopback.conf`. Compare with the example in `/usr/share/doc/omarchy-broadcast/examples/modprobe.d/`. Repair or undo only files the wizard created after checking for later changes. Never unload an in-use module. See [loopback](https://github.com/rsd/omarchy-broadcast/blob/main/docs/setup/loopback.md) and [mic](https://github.com/rsd/omarchy-broadcast/blob/main/docs/setup/microphone.md).

## Local tools

Run `python3 -B media.py devices` for current PipeWire output serials. The widget launches one foreground process per task. The speaker destination, effect choices and job results live in the widget. Running jobs outlive the panel. Shell exit, unloading the widget or stopping a task ends its pipeline. Close the app stream first and reselect your original output if needed.

For a file the user selected, use `python3 -B media.py file --effect cpu --input /absolute/path/to/clip.mp4`. For playback with explicit consent use `python3 -B media.py speakers --effect rnnoise --target SERIAL` with the selected serial. Stop with Ctrl+C. Only start `python3 -B media.py camera` on explicit request to share video. It opens the virtual loopback and can cause capture even with no viewer. No tools directly set a system default. If a failed export leaves a hidden .broadcast- directory, check its contents and confirm no active export before cleanup.

## Development

DragSlider.qml leaves wheel events to the page and commits on release. Broadcast.qml owns the shell IPC, transient UI, preview lease and argv-only writes. broadcast.py reads the CLI JSON and metadata. setup.py serializes interactive installations with a file lock. media.py owns the private pipeline and temporary outputs. native/ contains the streaming workers built against local SDKs at runtime. Omarchy owns placement and refreshIntervalSec (2–120 seconds). For example set it to 10 from bar settings to refresh less often while open. The daemon persists effects, device and configuration changes. Do not edit its state files. Add labels to i18n/en.json and use plain text for external data.

Run from the root with Arch's vercmp, jq, ImageMagick, qt6-declarative, Quickshell, Omarchy, Sway, D-Bus and grim installed.

```sh
omarchy plugin validate .
bash tests/lint.sh
python3 -B -m unittest discover -s tests -b
bash tests/slider.sh
bash tests/files.sh
timeout 30 bash tests/pipewire.sh
# Optional, with the local AFX and VFX SDKs and an NVIDIA GPU
bash tests/files.sh --gpu
bash tests/render.sh
THEME=catppuccin-latte bash tests/render.sh /tmp/broadcast-light
```

The lint test maps Quickshell's qs imports in a temporary directory and rejects warnings in both widget and test QML. The render test overrides and restores text colors and font sizes in its private shell. The media tests generate short synthetic clips. The PipeWire test needs the Tools dependencies in README, jq and WirePlumber. It starts an isolated server with dummy playback devices, checks unplug behavior and reads synthetic BGRA frames. The render test uses a disposable home, private headless compositor and session bus, fake devices, rejected writes and a synthetic preview JPEG. It checks the pinned preview across scrolling, tab changes, a delayed stop, restart and close. Inspect the captures for overflow, contrast, raw markup and disabled states. Real NGC authentication, package installation, hardware processing and calls require separate user testing. Keep raw test captures and personal data out of source control. The curated preview.png uses demo footage and simulated device data. Check both orientations of the live indicator with the isolated render test. The idle waveform uses the bar palette. During transparent sharing a camera replaces it and horizontal bars display LIVE.
