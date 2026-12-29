"""Virtual camera setup with real file operations confined to a disposable root."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import setup as wizard


class CameraSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.options = self.root / "modprobe.d" / "omarchy-broadcast.conf"
        self.boot = self.root / "modules-load.d" / "v4l2loopback.conf"
        self.device = self.root / "video10"
        example = self.root / "example"
        example.write_text("# Backend example\n" + wizard.CAMERA_CONFIG + "\n")
        self.enterContext(patch.multiple(wizard, OPTIONS=self.options, BOOT=self.boot,
                                        CAMERA=self.device, MODULE=self.root / "module", EXAMPLE=example))
        self.enterContext(patch.object(wizard, "read", return_value=""))
        self.confirm = self.enterContext(patch.object(wizard, "confirm", return_value=True))
        self.enterContext(patch.object(wizard.time, "sleep"))
        self.node = self.enterContext(patch.object(Path, "is_char_device", return_value=True))
        self.active = False
        self.enterContext(patch.object(wizard, "loopback", side_effect=self.output))
        self.run = self.enterContext(patch.object(wizard, "run", side_effect=self.command))

    def output(self):
        return str(self.device) if self.active else ""

    def command(self, sudo, tool, *args, data=None):
        self.assertEqual(sudo, "sudo")
        if tool == "modprobe":
            self.assertEqual(args, ("--first-time", "v4l2loopback", "devices=1", "video_nr=10",
                                    "card_label=Omarchy Broadcast", "exclusive_caps=1", "max_buffers=4"))
            self.active = True
            return
        self.assertIn(tool, ("install", "ln", "unlink"))
        self.assertTrue(self.node.called)
        self.assertTrue(Path(args[-1]).is_relative_to(self.root))
        subprocess.run(["/usr/bin/" + tool, *args], input=data, check=True, stderr=subprocess.PIPE)

    def check_clean(self):
        for folder in (self.options.parent, self.boot.parent):
            self.assertEqual(list(folder.glob("*")), [])

    def test_load_fails_before_writes(self):
        self.run.side_effect = subprocess.CalledProcessError(1, ["modprobe"])
        with self.assertRaises(subprocess.CalledProcessError):
            wizard.virtual_camera()
        self.assertEqual(self.run.call_args.args[1], "modprobe")
        self.run.assert_called_once()
        self.check_clean()

    def test_device_missing_after_load(self):
        self.node.return_value = False
        with self.assertRaises(RuntimeError):
            wizard.virtual_camera()
        self.run.assert_called_once()
        self.check_clean()

    def test_delayed_device_and_success(self):
        self.node.side_effect = [False, True, True]
        wizard.virtual_camera()
        self.assertEqual(self.options.read_text(), wizard.CAMERA_CONFIG + "\n")
        self.assertEqual(self.boot.read_text(), "v4l2loopback\n")
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_disappearing_device_rolls_back_both(self):
        self.node.side_effect = [True] + [False] * 30
        with self.assertRaises(RuntimeError):
            wizard.virtual_camera()
        self.check_clean()

    def test_failed_second_install_cleans_staging(self):
        def partial(*args, **kwargs):
            if args[1] == "install" and args[-1].parent == self.boot.parent:
                self.boot.parent.mkdir()
                args[-1].write_bytes(b"partial")
                raise subprocess.CalledProcessError(1, ["install"])
            self.command(*args, **kwargs)
        self.run.side_effect = partial
        with self.assertRaises(subprocess.CalledProcessError):
            wizard.virtual_camera()
        self.check_clean()

    def test_interrupted_after_first_link(self):
        def interrupt(*args, **kwargs):
            self.command(*args, **kwargs)
            if args[-1] == self.options:
                raise KeyboardInterrupt
        self.run.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            wizard.virtual_camera()
        self.check_clean()

    def test_concurrent_boot_file_preserved(self):
        def compete(*args, **kwargs):
            if args[-1] == self.boot and args[1] == "ln":
                self.boot.write_text("v4l2loopback\n")
            self.command(*args, **kwargs)
        self.run.side_effect = compete
        with self.assertRaises(subprocess.CalledProcessError):
            wizard.virtual_camera()
        self.assertEqual(self.boot.read_text(), "v4l2loopback\n")
        self.assertFalse(self.options.exists())
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_edited_options_survive_failure(self):
        def edit(*args, **kwargs):
            if args[-1] == self.boot and args[1] == "ln":
                self.options.write_text("# edited\n")
                raise subprocess.CalledProcessError(1, ["ln"])
            self.command(*args, **kwargs)
        self.run.side_effect = edit
        with self.assertRaises(subprocess.CalledProcessError):
            wizard.virtual_camera()
        self.assertEqual(self.options.read_text(), "# edited\n")
        self.assertFalse(self.boot.exists())
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_unrecognized_example_never_loaded(self):
        wizard.EXAMPLE.write_text("options v4l2loopback devices=2\n")
        wizard.virtual_camera()
        self.run.assert_not_called()
        self.check_clean()

    def test_declined_or_existing_files(self):
        self.confirm.return_value = False
        wizard.virtual_camera()
        self.options.parent.mkdir()
        self.options.symlink_to(self.root / "missing")
        self.confirm.return_value = True
        wizard.virtual_camera()
        self.run.assert_not_called()
        self.assertTrue(self.options.is_symlink())
