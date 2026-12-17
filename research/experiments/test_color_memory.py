"""CPU array, native marker and Win32 protocol checks without timed work."""
from contextlib import ExitStack
import ctypes as ct
import unittest
from unittest.mock import patch
import numpy as np

from color_memory import live, native, differences, ReusedBuffers, image


class ColorTests(unittest.TestCase):
    def test_fixture_and_pitch(self):
        dll = native()
        w, h = 389, 61
        src = np.zeros((h, w+5, 4), np.uint8)
        src[24, 24, :3] = (100, 49, 212)
        src[4, 4, :3] = (146, 82, 25)
        dst = np.empty((h, w, 3), np.uint8)
        self.assertFalse(dll.pack_frame(src.ctypes.data, 4*w-1, dst.ctypes.data, w, h, True))
        for marker in (1, 2, 65535):
            word = marker | ((marker ^ 65535) << 16)
            for bit in range(32):
                src[55, 12 + bit*12, :3] = 255 if word & (1 << bit) else 0
            for direct in (False, True):
                self.assertTrue(dll.pack_frame(src.ctypes.data, src.strides[0], dst.ctypes.data, w, h, direct))
                self.assertEqual(dll.decode_frame(dst.ctypes.data, w, h, direct), marker)
                self.assertEqual(dll.decode_frame(dst.ctypes.data, w, h, not direct), -1)
                dst[55, 12] ^= 255
                self.assertEqual(dll.decode_frame(dst.ctypes.data, w, h, direct), -1)

    def test_format_isolation_and_reuse(self):
        open_map = live.bind(live.kernel, "OpenFileMappingW", ct.c_void_p, ct.c_uint, ct.c_int, ct.c_wchar_p)
        for early in (False, True):
            for direct in (False, True):
                with ExitStack() as stack:
                    m = live.Mailbox(stack, (17, 19), True, early, direct)
                    for bgr, suffix in ((False, ".pixels"), (True, ".bgr24-v1.pixels")):
                        handle = open_map(2, False, m.name + suffix)
                        if handle:
                            stack.callback(live.close_handle, handle)
                        self.assertEqual(bool(handle), bgr == direct)
                    dest = np.empty_like(m.rgb)
                    for seq in (1, 2):
                        self.assertIsNone(m.read(dest))
                        self.assertEqual(m.requested, early)
                        m.rgb[:] = (seq, 44, 200) if direct else (200, 44, seq)
                        live.HEADER.pack_into(m.mapping, 0, seq, seq-1, seq, 0, 1., 1., 2.)
                        with patch.object(live, "perf_counter_ns", return_value=1_005_000_000):
                            self.assertEqual(m.read(dest)[0], seq)
                        self.assertTrue((dest == (seq, 44, 200)).all())
                        self.assertEqual(live.HEADER.unpack_from(m.mapping)[1], seq)
                        self.assertFalse(m.requested)
                self.assertTrue(m.mapping.closed)

    def test_scratch_and_rounding(self):
        frame = np.zeros((19, 23, 3), np.uint8)
        ref = image.OptimizedBuffers(frame)
        candidate = ReusedBuffers(frame)
        for colors in ((255, 0, 0), (0, 255, 255), (0, 0, 0)):
            frame[:] = colors
            for b in (ref, candidate):
                b.preprocess()
                b.output_tensor.data.flat[:] = (np.arange(255, dtype=np.float32) + .5) / 255
                b.postprocess()
            self.assertEqual(differences(candidate.pixels, ref.pixels), 0)
            candidate.pixels[-1, -1, 0] ^= 1
            self.assertEqual(differences(candidate.pixels, ref.pixels), 1)
        for _, ycc, bgr, _ in candidate.blocks:
            self.assertTrue(np.shares_memory(ycc, candidate.low_ycc))
            self.assertTrue(np.shares_memory(bgr, candidate.bgr_float))
            self.assertFalse(np.shares_memory(ycc, bgr))


if __name__ == "__main__":
    unittest.main()
