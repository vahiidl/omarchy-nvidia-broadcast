# Compatibility and test coverage

Version 0.2.2 targets Omarchy 4.6.3 and [omarchy-broadcast 0.57.7](https://github.com/rsd/omarchy-broadcast/blob/main/docs/cli-json.md), settings schema 1. The daemon owns the primary camera and microphone. Hardware and installed modules determine which settings appear.

| Area | Supported in the panel | What to check on your machine |
| --- | --- | --- |
| Camera | Camera selection, privacy, live preview, blur, replacement, denoise | Check the processed virtual output in a call. Verify privacy behavior when effects fail. |
| Advanced video | Relighting, enhancement, HDR look and generated output modes when advertised | VFX needs the corresponding libraries and models. Check camera input rate and output mode. |
| Face | Eye contact and automatic framing | Install AR and check both stages in the daemon. |
| Mic | Source, gain, default routing, noise, echo, Studio Voice and optional effects | Some combinations conflict. Speaker focus needs a separate entitlement. |
| Setup | Local detection, release comparisons and guided installation | The user approves NVIDIA terms, package builds and system changes. |
| Tools | Speaker filtering, alpha output, local file processing | Check application routing, latency, BGRA support and output quality. |

The tools run separately from the daemon. The [NVIDIA desktop application](https://www.nvidia.com/en-us/geforce/broadcasting/broadcast-app/release-notes/) has its own integration with MCP. Agent access here uses local commands.

The [tests](AGENTS.md#development) exercise simulated setup and failures, the real slider under QtTest and the themed panel in a private Wayland session. They use mock inputs and a synthetic preview. They do not authenticate with NVIDIA, install packages, capture hardware, or verify a live call.

Further device testing should cover first-time setup with each SDK, a same-version model addition, a real package upgrade, and a microphone changing during an active call.
