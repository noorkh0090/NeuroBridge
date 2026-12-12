"""Exercise static shape negotiation and external mailbox rules without capture."""

import ctypes as ct
import hashlib
import json
from contextlib import ExitStack, redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
import sys
from time import perf_counter_ns
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")
selection = live.window_selection


class ExternalWindowTest(unittest.TestCase):
    def test_static_workspace_and_exact_size(self):
        self.assertEqual(live.checked_size((481, 271)), (481, 271))
        with self.assertRaisesRegex(ValueError, "must match"):
            live.checked_size((640, 360), (512, 288))
        for invalid in ((15, 360), (1920, 1080), (640, 1081)):
            with self.assertRaisesRegex(ValueError, "workspace"):
                live.checked_size(invalid)

    def test_pinned_espcn_has_two_times_static_output_before_device_compile(self):
        root = live.image.MODEL_DIR
        metadata = json.loads((root / "provenance.json").read_text(encoding="utf-8"))
        model_path = root / metadata["file"]
        with model_path.open("rb") as stream:
            self.assertEqual(hashlib.file_digest(stream, "sha256").hexdigest(), metadata["sha256"])
        model = live.ov.Core().read_model(model_path)
        model.reshape({0: [1, 1, 271, 481]})
        self.assertEqual(list(model.output().shape), [1, 1, 542, 962])
        self.assertEqual(model.output().element_type, live.ov.Type.f32)

    def test_selector_requires_choice_and_rejects_presenter(self):
        def name(hwnd, buffer, _length):
            buffer.value = {30: "NeuroBridgeESPCNOutput", 40: "Progman"}.get(hwnd, "Source")
            return len(buffer.value)

        def pid(hwnd, pointer):
            ct.cast(pointer, ct.POINTER(selection.wt.DWORD))[0] = hwnd + 100
            return 1

        def enumerate_windows(callback, _):
            for window in (10, 20, 30, 40):
                callback(window, 0)
            return True

        with (patch.object(selection, "enum_windows", enumerate_windows),
              patch.object(selection, "visible", return_value=True),
              patch.object(selection, "iconic", return_value=False),
              patch.object(selection, "get_ancestor", side_effect=lambda hwnd, _: hwnd),
              patch.object(selection, "get_class", name),
              patch.object(selection, "get_title", name),
              patch.object(selection, "get_pid", pid),
              redirect_stdout(StringIO())):
            with self.assertRaisesRegex(ValueError, "separate"):
                selection.identity(30)
            with self.assertRaisesRegex(ValueError, "top-level application"):
                selection.identity(40)
            with patch("builtins.input", return_value="2"):
                self.assertEqual(selection.choose_window(), (20, 120))
            with patch("builtins.input", return_value=""):
                with self.assertRaises(KeyboardInterrupt):
                    selection.choose_window()

    def test_paint_timestamp_is_optional_only_for_external_source(self):
        frame = np.empty((17, 19, 3), dtype=np.uint8)
        for general in (True, False):
            with ExitStack() as stack:
                mailbox = live.Mailbox(stack, (19, 17), general)
                mailbox.rgb[:] = [11, 22, 33]
                now = perf_counter_ns() / 1e9
                live.HEADER.pack_into(mailbox.mapping, 0, 1, 0, 9, 0, now - .001, now, now + .1)
                if general:
                    data = mailbox.read(frame)
                    self.assertEqual(data[:2], (9, 0))
                    self.assertEqual(frame[0, 0].tolist(), [33, 22, 11])
                else:
                    with self.assertRaisesRegex(RuntimeError, "timestamps"):
                        mailbox.read(frame)
