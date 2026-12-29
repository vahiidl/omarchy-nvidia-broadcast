# <img src="docs/icon.svg" width="38" alt=""> NVIDIA Broadcast (Unofficial) for Omarchy

**0.2.2** · [Setup help](AGENTS.md) · [Compatibility](PLAN.md)

Use your camera and microphone with [omarchy-broadcast](https://github.com/rsd/omarchy-broadcast) from the Omarchy bar. Preview your video, replace a background, clean up your mic or add eye contact. Setup checks which effects your machine can run and helps you get the missing pieces.

Independent community plugin. NVIDIA does not provide or support this Linux integration. The NVIDIA Broadcast application, SDKs, models and credentials are separate. This plugin and the daemon come from different projects.

[![See eye contact, automatic framing, background blur, lighting, noise removal and replacement in 16 seconds](docs/demo.gif)](https://github.com/vahiidl/omarchy-nvidia-broadcast/releases/download/v0.2.2/broadcast-intro.mp4)

**[Watch with sound](https://github.com/vahiidl/omarchy-nvidia-broadcast/releases/download/v0.2.2/broadcast-intro.mp4)** · [Hear the three-second noise test](https://github.com/vahiidl/omarchy-nvidia-broadcast/releases/download/v0.2.2/noise-removal.mp4) · [See the plugin panel](preview.png)

The demo uses prerecorded footage processed offline. The voiceover is generated. At 9.48 seconds, the music drops out so you can compare the same recording before and after noise removal.

## Install

You need x86-64 Omarchy, Python 3, Git and an AUR helper. Tested with Omarchy 4.6.3 and the 0.57.7 daemon. Review the source before installation. Omarchy plugins run with your account's permissions.

```sh
omarchy plugin add https://github.com/vahiidl/omarchy-nvidia-broadcast.git --enable
```

1. Choose a bar position and click the waveform icon. If the daemon is missing, **Setup** opens automatically.
2. Choose **Install** next to **Broadcast backend** if missing. The terminal shows the AUR packages and asks before installing. Use matching kernel headers for v4l2loopback. On a new setup, review the virtual camera options and enable the daemon. With your approval, the wizard loads v4l2loopback and checks for the labeled device at `/dev/video10` before saving boot settings. If you already have a virtual camera, follow [the loopback guide](https://github.com/rsd/omarchy-broadcast/blob/main/docs/setup/loopback.md) to merge options safely.
3. For RTX effects, install the [Linux NGC CLI](https://org.ngc.nvidia.com/setup/installers/cli) and choose **Install** by the SDK you want. Already set up? Use **Add effects** to extend an existing SDK. The wizard detects your GPU and checks the selected catalog with your existing NGC session.
4. If the check fails, use **a** to request NVIDIA access, or **c** for first-time CLI setup. Review the recipe, license terms and download sizes, then confirm the local build and module install. Restart active services when convenient. Reopen **Setup** to check for missing effects. Run one wizard at a time. Adding models reuses installed backend modules. If a running service predates the new package, Setup suggests restarting it. **Repair** rebuilds the matching backend module without downloading the SDK again.
5. Turn on the devices you want. Choose **Omarchy Broadcast** and **Omarchy Broadcast Mic** in your meeting or recording app. Start preview in Camera or Tuning. It stays above the controls while you scroll or switch tabs. Stop preview, close the panel or change camera to release it.

| Choose | Standard effects | Optional features |
| --- | --- | --- |
| [VFX 1.3.0.0 Linux](https://catalog.ngc.nvidia.com/orgs/nvidia/maxine/resources/vfx_sdk_core) | Blur, image or video replacement, chair removal, video denoise | Relighting, upscale, HDR look, frame generation on supported output modes |
| [AFX 3.0.0 Linux](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/maxine/resources/maxine_linux_audio_effects_sdk) | Noise and room echo removal, Studio Voice and profiles | Headset restoration and [speaker focus by request](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/maxine/models/afx_speaker_focus) |
| [AR 1.2.0.0 Linux](https://catalog.ngc.nvidia.com/orgs/nvidia/maxine/resources/ar_sdk_core) | Eye contact and automatic framing | Look-away and framing options where exposed |

### If virtual camera setup fails

Check the running kernel’s headers and DKMS build. A failed module load leaves boot settings untouched. If saving the settings or checking the device again fails, the wizard attempts to remove only its own unchanged files. Check any reported paths under `/etc/modprobe.d/` and `/etc/modules-load.d/`. A working module can stay loaded until reboot. Leave cameras in use alone and retry after reboot if needed.

### Signing in once

Use one NVIDIA Developer Program account for the catalog and [personal key](https://org.ngc.nvidia.com/setup/personal-keys). Choose **NGC Catalog** access. Enter the key only in NVIDIA's terminal prompt. Press Enter to accept the format in brackets. For a personal account with one organization, Enter usually also accepts that organization and `no-team`. If multiple organizations are listed, choose the one granted Maxine access. [NVIDIA's walkthrough](https://docs.nvidia.com/ngc/ngc-catalog-user-guide) covers accounts and access.

The wizard downloads through NVIDIA's authenticated CLI and the [pinned SDK recipes](https://github.com/rsd/omarchy-nvidia-sdks/tree/cd5b27b936be74489bf3d95adbd041dbedd8cd87). A core download alone lacks the feature libraries and GPU-specific models. NVIDIA controls access. Keep the resulting packages private. Review NVIDIA's applicable licence and the recipe's unofficial Arch compatibility shim before use.

**Prefer an agent?** Ask it to read [AGENTS.md](AGENTS.md), check your GPU and installed modules, then help you get the SDKs for the effects you want. Keep login and key entry in your own terminal.

## Controls and privacy

- **Camera** switches sources, starts a local preview and controls video effects. Choose a gallery item to replace the background. **Don’t replace background** is selected whenever replacement is inactive, including while blur is on. Selecting it during replacement returns to the original background. Put images in the `omarchy-broadcast` subfolder of your Pictures directory and video in the corresponding Videos subfolder. Reopen the panel.
- **Mic** selects a device, gain, processing, default routing and supported effects. Broadcast Mic persists at login. Disabling processing passes through raw audio. Turning off the virtual microphone may switch apps to a physical mic. Use your app or hardware to mute. Idle passthrough with zero clients is normal.
- **Tuning** groups hardware settings into Picture, Framing, Exposure and Output. Scroll anywhere over a slider and drag to edit. Under **Output**, enable **Hide the camera when an effect can't run** if you need to hide unprocessed frames during failures or startup. Check your away image and fallback choice before a call.
- **Setup** reports package versions, modules and unavailable stages separately. The daemon decides which effects can run together. It may fall back to raw video or audio. A selected stage alone cannot prove successful processing during a call.

## Tools

Open **Tools** to run a task locally. Closing the panel keeps it running. Reopen Tools to stop sharing, cancel an export or see where your copy was saved. Stop live tools before restarting the backend or updating the plugin. No tools start automatically.

| Task | How to use it | Required Arch packages |
| --- | --- | --- |
| Speakers | Choose the physical output and a filter. Start it, then choose **Broadcast Speakers** in the calling app. For speech only, 48 kHz mono. Switch the app back before stopping. | pipewire-audio and either AFX or ffmpeg with noise-suppression-for-voice for RNNoise |
| Process a recording | Choose an effect before opening a file. CPU audio and video denoise work without an SDK. AFX offers noise, echo, both together or low-latency Studio Voice. VFX offers blur or an alpha channel. | ffmpeg, zenity for the file picker |
| Transparent camera | Turn on the existing virtual camera first and close other clients. Start sharing, then select **Broadcast-Alpha** in a PipeWire client that accepts BGRA at 1280×720, 30 fps. A highlighted camera indicates sharing. Horizontal bars also show **LIVE**. | VFX, ffmpeg, gstreamer, gst-plugin-pipewire, gst-plugins-base-libs |

The GPU tools need **gcc** and the corresponding local SDK above. The plugin compiles small helpers from source in your private runtime directory. AFX uses the first GPU's architecture. Hardware support and available GPU memory affect which combinations work.

- **Sharing** uses the already processed Broadcast output, including any previous effects. Starting it can wake the physical camera. Apps may ignore transparency and display black. Segmentation can reveal parts of the background. Test with a safe scene before sharing. The speaker filter adds latency and leaves routing choices to your app and PipeWire.
- **Files** stay local. Use a regular file on a writable filesystem with hard links. Exports keep the first picture and audio tracks, omit extra tracks and may re-encode. Outputs are MP4, mono WAV for audio alone or a large lossless RGB+alpha MOV with AAC audio for transparent video. The original stays in place. Allow plenty of free disk space. Prefer constant-rate recordings with matching start times. Alpha and blur convert to constant frame rate and accept up to 4K and 120 fps, subject to NVIDIA limits.
- **Automation** uses the daemon CLI and local commands described in [AGENTS.md](AGENTS.md). There is no MCP server in this plugin.

## Updates and recovery

- Update a Git-managed widget with `omarchy plugin update vahid.nvidia-broadcast`. A hand-copied installation needs manual replacement. Keep any backup outside the plugins directory.
- Opening **Setup** with a running backend checks four public GitHub files over HTTPS. Results stay in memory for 15 minutes. Disable automatic checks in the bar widget settings with `checkUpdates` set to false. **Check now** requests a fresh comparison. No device identifiers, local files or credentials are sent by the version check.
- **Update** appears only for newer SDK recipes or a higher backend version number. Backend comparisons use the upstream Cargo version and omit Git commits and AUR revisions. SDK checks cover package versions and rebuilds. The wizard builds only the revision pinned in this release. If a newer recipe exists, Setup shows its version and links to the SDK guide. Update the plugin for newer pinned recipes. The wizard leaves newer installed SDKs in place. Backend installs preserve the existing `-git` or `-bin` family.
- If NVIDIA access is pending, the core supports CPU audio. For open-model backgrounds, install [ONNX Runtime](https://github.com/rsd/omarchy-onnxruntime/blob/main/INSTALL.md) 1.29 or newer and rerun base setup.
- If the widget fails, use `omarchy plugin disable vahid.nvidia-broadcast`. Your devices remain available through the daemon CLI. Re-enable with `omarchy plugin enable vahid.nvidia-broadcast` or remove with `omarchy plugin remove vahid.nvidia-broadcast`.
- To retire the backend too, switch apps to physical devices first. Restore default mic routing with `omarchy-broadcast mic restore-default` if you changed it, then use `omarchy-broadcast mic off`. Disable only services you enabled. Follow the [backend](https://github.com/rsd/omarchy-broadcast/blob/main/INSTALL.md) and [SDK removal instructions](https://github.com/rsd/omarchy-nvidia-sdks/blob/main/INSTALL.md). Preserve shared loopback options and any unrelated modules.

## Demo and credits

The [panel preview](preview.png) shows the actual Omarchy widget with simulated device data and an offline blur sample. The demo uses [camera footage](https://www.pexels.com/video/woman-talking-and-looking-at-the-camera-8048241/) and [monitor footage](https://www.pexels.com/video/woman-communicating-through-the-computer-8048441/) by Antoni Shkraba under the [Pexels license](https://www.pexels.com/license/). The original clips are silent. Sound generated the narration, music and transition effects. The person shown has no affiliation with this project. The MIT license covers the plugin code. Third-party footage remains under its own terms.

[Diagnostics, terminal setup and test coverage](AGENTS.md) · [MIT licence](LICENSE)
