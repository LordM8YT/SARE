# macOS

## Packaged clients

The build workflow prepares separate `SARE-macos-aarch64-test.zip` (Apple Silicon)
and `SARE-macos-x86_64-test.zip` (Intel) client packages. Extract the matching ZIP
into a writable folder and run `./sa-launcher` from Terminal. Packaged updates
use the launcher's architecture, including under Rosetta. These executables are
unsigned, without an app bundle or notarization.

Mac packages are added to a release some time after the Windows and Linux ones, so
the latest release may not have them yet. Take the newest one that does from
[all releases](https://github.com/LordM8YT/SARE/releases). The launcher finds it by itself.

## Building from source

The native runtime uses wgpu with Metal, winit for windows, Kira/CPAL for audio (CoreAudio), and gilrs for controllers. It reads original game data directly; it does not launch the Windows game executable or require Wine for rendering.

Install Rust plus your original PC San Andreas installation:

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
bash start-sare-macos.sh --game-dir "/path/to/Grand Theft Auto San Andreas"
```

Alternatively set `GTA_SA_DIR` to the original installation directory. The launcher will ask for the game directory on first launch. `start-freeroam-macos.sh` is the macOS counterpart for direct runtime startup.

Original installation paths are resolved case-insensitively, including Windows path separators in GTA manifests. Use a Metal-capable GPU. Settings are stored in `~/Library/Application Support/SAFreeroam/settings.json`, or `$XDG_CONFIG_HOME/sa-freeroam/settings.json` if XDG_CONFIG_HOME is set.

Metal has been exercised on Apple Silicon Macs. Compilation and basic startup are verified; gameplay testing continues. macOS always uses Metal through the Automatic renderer: `--renderer vulkan` and `--renderer dx12` are refused, and a saved choice of either goes back to Automatic.
