import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import broadcast as b
import setup as wizard


class CommandOutput(unittest.TestCase):
    def probe(self, code, **options):
        return b.read(sys.executable, "-I", "-S", "-c", "import os, time\n" + code, **options)

    def test_shared_byte_budget(self):
        code = "os.write(1, 'é'.encode()); os.write(2, b'log')"
        self.assertEqual(self.probe(code, limit=5), "é")
        self.assertIsNone(self.probe(code, limit=4))
        self.assertEqual(self.probe("pass", limit=0), "")
        self.assertIsNone(self.probe("os.write(1, b' ')", limit=0))

    def test_drain_both_pipes(self):
        code = "os.write(2, b'x' * 262144); os.write(1, b'a' * 262144)"
        self.assertEqual(self.probe(code, limit=524288), "a" * 262144)

    def test_overflow_stops_writer_before_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fd in (1, 2):
                with self.subTest(fd=fd):
                    # The first chunk looks complete. Never accept it as a result.
                    marker = Path(tmp) / str(fd)
                    code = (f"with open({str(marker)!r}, 'w') as f: f.write(str(os.getpid()))\n"
                            f"os.write(1, b'[]'); os.write({fd}, b'!'); time.sleep(8)")
                    start = time.monotonic()
                    self.assertIsNone(self.probe(code, timeout=4, limit=2))
                    self.assertLess(time.monotonic() - start, 2)
                    with self.assertRaises(ProcessLookupError):
                        os.kill(int(marker.read_text()), 0)

    def test_discard_incomplete_results(self):
        for tail in ("raise SystemExit(1)", "os.write(1, bytes([255]))",
                     "time.sleep(5)", "os.close(1); os.close(2); time.sleep(5)"):
            with self.subTest(tail=tail):
                start = time.monotonic()
                self.assertIsNone(self.probe("os.write(1, b'[]'); " + tail, timeout=0.25))
                self.assertLess(time.monotonic() - start, 2)


class Adapter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = self.home = Path(tmp.name)
        env = patch.dict(os.environ, {"HOME": str(home), "PATH": str(home),
                                     "XDG_RUNTIME_DIR": str(home)}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        for cmd in ("omarchy-broadcast", "pacman", "hyprctl", "omarchy", "nvidia-smi", "systemctl",
                    "sudo", "git", "makepkg", "curl", "yay"):
            fake = home / cmd
            fake.write_bytes(Path("tests/fake.py").read_bytes())
            fake.chmod(0o700)
        (home / "vercmp").symlink_to("/usr/bin/vercmp")

    def test_partial(self):
        with patch.object(b, "upstream", side_effect=AssertionError):
            result = b.doctor()
        vfx, afx, ar = result["sdks"]
        self.assertEqual(vfx["missing"], ["hdr"])
        self.assertEqual(vfx["selected"], ["background"])
        self.assertEqual(vfx["comparison"], "update")
        self.assertEqual(ar["module"], "absent")
        self.assertFalse(afx["installed"])
        self.assertEqual(result["cards"][0]["arch"], "sm_89")
        self.assertFalse((self.home / "mutation").exists())

    def test_versions(self):
        self.assertEqual(b.compare("3.0-1", "3.0-2"), "rebuild")
        self.assertEqual(b.compare("4.0-2", "3.0-2"), "newer")
        self.assertEqual(b.compare("3.0-2", "3.0-2"), "equal")
        self.assertEqual(b.compare("", "3.0-2"), "unknown")
        with patch.object(b, "read", return_value="pkgver=1.2.3\npkgrel=4"):
            self.assertEqual(b.upstream("ar"), "1.2.3-4")
        with patch.object(b, "read", return_value="pkgver=$(false)\npkgrel=4"):
            self.assertIsNone(b.upstream("ar"))
        self.assertTrue(all(not s["online"] for s in b.doctor(True)["sdks"]))

    def test_unknown_gpu(self):
        for line in ["", "GTX 1660, 590.1, 7.5", "RTX, 560.50, 8.6", "RTX, 610.1, 8.7"]:
            with patch.object(b, "read", return_value=line), self.assertRaises(RuntimeError):
                wizard.architecture()

    def test_view(self):
        data = b.view()
        controls = {s["id"]: s for s in data["controls"]}
        self.assertFalse(controls["effect.video.hdr"]["enabled"])
        self.assertTrue(controls["effect.privacy"]["config"])
        self.assertEqual(controls["camera.focus.pan"]["camera"], "camera:1")
        self.assertNotIn("camera", controls["mic.input.enabled"])
        self.assertIn(" ", data["gallery"][0]["value"])
        self.assertFalse((self.home / "mutation").exists())

    def test_offline(self):
        (self.home / "offline").touch()
        self.assertIn("Daemon", b.view()["error"])
        (self.home / b.CLI).unlink()
        self.assertIn("Install", b.view()["error"])
        self.assertEqual(b.doctor()["sdks"][0]["module"], "unknown")

    def test_selection(self):
        with patch.object(wizard, "confirm", return_value=True):
            self.assertEqual(wizard.selection("vfx"), ["--preset", "all"])
            audio = wizard.selection("afx")[1]
            self.assertIn("studio_voice-48k", audio)
            self.assertIn("superres-16k_to_48k", audio)
            self.assertIn("speaker_focus-48k", audio)
            self.assertEqual(wizard.selection("ar")[1], "broadcast")
        with patch.object(wizard, "confirm", return_value=False):
            self.assertTrue(wizard.sdk("ar", {"maxine-ar-sdk-local": "5.0-1"}))

    def test_wrong_recipe(self):
        with patch.object(wizard, "run") as run, patch.object(wizard, "confirm", return_value=True), patch("builtins.input", return_value="l"):
            with self.assertRaisesRegex(RuntimeError, "revision"):
                wizard.sdk("ar", {})
            self.assertEqual(run.call_count, 3)

    def test_backend(self):
        with patch.object(wizard, "offer", return_value=False) as offer:
            wizard.backend("ar", {"omarchy-broadcast-git": "1", "omarchy-broadcast-maxine-vfx-git": "1"})
            self.assertEqual(offer.call_args_list[0].args, ("yay", "-S", "omarchy-broadcast-git",
                "omarchy-broadcast-maxine-vfx-git", "omarchy-broadcast-maxine-ar-git"))
            self.assertIn("try-restart", offer.call_args_list[-1].args)

    def test_pending_restart(self):
        for key in ("afx", "vfx"):
            path = self.home / f"maxine-{key}-sdk-local-1-2/desc"
            path.parent.mkdir()
            path.touch()
            os.utime(path, (100, 100))
        times = ("Id=omarchy-broadcastd.service\nActiveEnterTimestamp=@99\n\n"
                 "Id=omarchy-broadcast-audiod.service\nActiveEnterTimestamp=@50")
        with patch.object(b, "read", return_value=times), patch.object(b, "Path", return_value=self.home):
            self.assertEqual(b.pending_restart(), {"afx"})

    def test_repair_module(self):
        packages = {"omarchy-broadcast-git":"1", "omarchy-broadcast-maxine-vfx-git":"1",
                    "maxine-vfx-sdk-local":"1"}
        with patch("sys.argv", ["setup.py", "vfx", "--repair-module"]), patch.object(
                wizard, "packages", return_value=packages), patch.object(wizard, "sdk") as sdk, patch.object(
                wizard, "offer", return_value=False) as offer:
            wizard.main()
            sdk.assert_not_called()
            self.assertIn("omarchy-broadcast-maxine-vfx-git", offer.call_args_list[0].args)

    def test_existing_module(self):
        with patch.object(wizard, "offer", return_value=False) as offer:
            wizard.backend("afx", {"omarchy-broadcast-git":"1", "omarchy-broadcast-maxine-afx-git":"1"})
            self.assertEqual(offer.call_count, 1)
            self.assertIn("try-restart", offer.call_args.args)

    def test_busy_wizard(self):
        with patch("sys.argv", ["setup.py", "vfx"]), patch.object(wizard, "install", side_effect=lambda args: wizard.main()):
            with self.assertRaisesRegex(RuntimeError, "Another Broadcast setup"):
                wizard.main()

    def test_conflict(self):
        with patch.object(wizard, "loopback", return_value=""), patch.object(wizard, "read",
                return_value="options v4l2loopback devices=2"), patch.object(wizard, "run") as run:
            wizard.virtual_camera()
            run.assert_not_called()

    def test_build(self):
        def simulate(*args, **kwargs):
            if args[0] == "git":
                return wizard.REV
            if args[0] == "pacman":
                return "maxine-ar-sdk-local " + b.BASE["ar"]
        with patch.dict(os.environ, MAXINE_AR_ARCHS="sm_75"), patch.object(wizard, "run"), \
                patch.object(wizard, "read", side_effect=simulate), patch.object(wizard, "offer") as offer, \
                patch.object(wizard, "confirm", return_value=True), patch("builtins.input", return_value="l"), \
                patch.object(wizard, "architecture", return_value="sm_89"), \
                patch.object(subprocess, "run") as make, \
                patch.object(subprocess, "check_output", return_value="/tmp/test.pkg.tar"):
            wizard.sdk("ar", {})
            self.assertNotIn("MAXINE_AR_ARCHS", make.call_args.kwargs["env"])
            self.assertEqual(offer.call_args.args[:3], ("sudo","pacman","-U"))

    def test_existing_account(self):
        for key, tag in [("afx", "maxine_linux_audio_effects_sdk:3.0.0"),
                         ("ar", "ar_sdk_core:1.2.0.0_linux"), ("vfx", "vfx_sdk_core:1.3.0.0_linux")]:
            with patch.object(wizard.shutil, "which", return_value="/usr/bin/ngc"), \
                    patch.object(subprocess, "run") as call, patch("builtins.input", side_effect=AssertionError):
                call.return_value.returncode = 0
                wizard.connect(key, b.BASE[key])
                self.assertEqual(call.call_count, 1)
                self.assertIn("nvidia/maxine/" + tag, call.call_args.args[0])
                for stream in ("stdin", "stdout", "stderr"):
                    self.assertEqual(call.call_args.kwargs[stream], subprocess.DEVNULL)

    def test_ngc_guided_retry(self):
        with patch.object(wizard.shutil, "which", return_value="/usr/bin/ngc"), \
                patch.object(wizard, "catalog_access", side_effect=[False, False, True]), \
                patch.object(wizard, "visit") as visit, patch.object(wizard, "run") as run, \
                patch("builtins.input", side_effect=["a", "", "c", "n"]):
            wizard.connect("vfx", b.BASE["vfx"])
            visit.assert_called_once_with("vfx")
            run.assert_called_once_with("ngc", "config", "set")

    def test_update_pins_and_rechecks(self):
        self.assertEqual(wizard.update_source("ar", "1.1-1", b.BASE["ar"]), b.REV)
        with self.assertRaises(RuntimeError):
            wizard.update_source("ar", "1.4-1", b.BASE["ar"])
        with patch.object(wizard, "read", side_effect=AssertionError):
            with self.assertRaisesRegex(RuntimeError, "Update the plugin"):
                wizard.update_source("ar", "1.3-1", "2.0-1")

    def test_extras_keep_newer_sdk(self):
        with patch.object(wizard, "run", side_effect=AssertionError):
            with self.assertRaisesRegex(RuntimeError, "Keeping the installed SDK"):
                wizard.sdk("ar", {"maxine-ar-sdk-local": "2.0-1"}, extras=True)

    def test_online_and_cached(self):
        (self.home / "online").touch()
        result = b.doctor(True)
        self.assertEqual(result["backend"]["comparison"], "equal")
        self.assertEqual([s["comparison"] for s in result["sdks"]], ["update","equal","unknown"])
        with patch.object(b, "upstream", side_effect=AssertionError):
            self.assertEqual(b.doctor(cached=result["versions"])["sdks"], result["sdks"])

    def test_install_groups(self):
        data = b.view()
        by_key = {row["key"]: row for row in data["addOns"]}
        self.assertEqual(by_key["vfx"]["names"], ["HDR"])
        self.assertTrue(by_key["vfx"]["extra"])
        self.assertFalse(by_key["ar"]["extra"])
        self.assertEqual(b.missing_stages([dict(id="hdr", reason="GPU busy")]), [])
        settings = [dict(needsInstall=True)]
        self.assertEqual(b.additions(settings, None), [])
        self.assertFalse(settings[0]["needsInstall"])
