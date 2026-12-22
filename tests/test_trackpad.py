"""Hardware-free checks for touch counting and binding recovery."""
import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch, Mock, MagicMock

ROOT = Path(__file__).resolve().parents[1]
probe = runpy.run_path(str(ROOT / "qoob-test.py"))
auto = runpy.run_path(str(ROOT / "qoob-multitouch.py"))


class TouchTests(unittest.TestCase):
    def detect(self, frames):
        r, w = os.pipe()
        with os.fdopen(r, "rb") as stream, os.fdopen(w, "wb", buffering=0) as writer:
            for frame in frames:
                for code, value in frame:
                    writer.write(probe["EVENT"].pack(0, 0, 3, code, value))
                writer.write(probe["EVENT"].pack(0, 0, 0, 0, 0))
            return probe["detect"](stream, 0.05)

    def test_three_contacts_in_one_frame(self):
        frame = [(47, 0), (57, 7), (53, 10), (54, 20),
                 (47, 1), (57, 8), (47, 2), (57, 9)]
        self.assertEqual(self.detect([frame]), 3)

    def test_separate_taps_are_not_concurrent(self):
        first = [(47, 0), (57, 7), (53, 10), (54, 20)]
        self.assertEqual(self.detect([first, [(57, -1)], [(47, 1), (57, 8)]]), 1)

    def test_no_coordinates(self):
        self.assertEqual(self.detect([[(57, 1), (47, 1), (57, 2)]]), 0)


class BindingTests(unittest.TestCase):
    def test_descriptor_mismatch_skips_device(self):
        device = Mock()
        device.__truediv__ = Mock(return_value=Mock())
        apply = auto["activate"]
        write = Mock()
        with patch.dict(apply.__globals__, driver=lambda _: "magicmouse",
                        matches=lambda _: False, write=write):
            apply(device)
        write.assert_not_called()

    def test_failed_bind_restores_original_driver(self):
        state = ["magicmouse"]
        device = Mock()
        device.__truediv__ = Mock(return_value=Mock())
        def write(_, name, action):
            if action == "unbind":
                state.remove(name)
            elif name == "hid-multitouch":
                raise OSError("bind failed")
            else:
                state.append(name)
        apply = auto["activate"]
        with patch.dict(apply.__globals__, driver=lambda _: next(iter(state), None),
                        matches=lambda _: True, HID=MagicMock(), write=write):
            with self.assertRaisesRegex(OSError, "bind failed"):
                apply(device)
        self.assertEqual(state, ["magicmouse"])
