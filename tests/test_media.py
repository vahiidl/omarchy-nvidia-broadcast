import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import media as m


class Media(unittest.TestCase):
    def test_devices(self):
        def device(name, serial, **props):
            return {"type":"PipeWire:Interface:Node",
                    "info":{"props":{"node.name":name, "object.serial":serial,
                                     "media.class":"Audio/Sink", **props}}}
        nodes = [device("one", 4), device("bad", -2), device(m.SINK, 6),
                 device("mic", 9, **{"media.class":"Audio/Source"}),
                 device("virtual", 5, **{"node.virtual":True})]
        with patch.object(m, "read", return_value=json.dumps(nodes)):
            self.assertEqual(m.sinks(), [{"value":"4","label":"one"}])
            with self.assertRaises(RuntimeError):
                m.speaker_commands(None, "rnnoise", "6")
            commands = m.speaker_commands(None, "rnnoise", "4")
            self.assertIn("--target=4", commands[-1][0])

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "original.wav"
            path.write_bytes(b"first")
            output = path.with_name("copy.wav")
            output.write_bytes(b"second")
            path.with_name("original-cpu.wav").symlink_to(path)
            self.assertEqual(m.publish(output, path, "cpu").name, "original-cpu-2.wav")
            self.assertEqual(path.read_bytes(), b"first")

    def test_no_implicit_camera(self):
        for state in [None, [], [{"enabled":False}], [{"enabled":True}]]:
            with patch.object(m, "records", return_value=state), self.assertRaises(RuntimeError):
                m.camera_state()
        with patch.object(m, "loopback", return_value="/dev/null"), self.assertRaises(RuntimeError):
            m.camera_commands(None)

    def test_pipeline_cleanup(self):
        with self.assertRaises(InterruptedError):
            with m.pipeline([(["/usr/bin/sleep", "20"], None)]) as children:
                raise InterruptedError()
        self.assertIsNotNone(children[0].poll())
        with self.assertRaises(RuntimeError):
            m.process([(["/usr/bin/false"], None)])

    def test_device_changes(self):
        for state in [dict(active_camera="old", enabled=True, error="failure"),
                      dict(active_camera="new", enabled=True)]:
            with patch.object(m, "records", return_value=[state]), self.assertRaises(RuntimeError):
                m.camera_state("old")

    def test_failed_downstream(self):
        import time
        start = time.monotonic()
        with self.assertRaises(RuntimeError):
            m.process([(["/usr/bin/sleep", "5"], None), (["/usr/bin/false"], None)])
        self.assertLess(time.monotonic() - start, 3)

    def test_owner_exit(self):
        import subprocess
        import sys
        probe = """import os, media
with media.pipeline([(["/usr/bin/sleep","8"],None)]) as jobs:
    os._exit(0)
"""
        result = subprocess.run([sys.executable, "-B", "-c", probe], capture_output=True, timeout=4)
        self.assertEqual(result.returncode, 0, result.stderr)
