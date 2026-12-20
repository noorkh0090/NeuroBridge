"""Offline launcher contracts. No desktop capture or device execution."""
from contextlib import ExitStack, redirect_stdout
import numpy as np
from importlib import import_module
from io import StringIO
from pathlib import Path
import sys
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nb

live = import_module("08_live_upscaling")


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))

    def test_defaults_refresh_duplicate_titles_and_return(self):
        runtime = Mock(GAME_SIZES=live.GAME_SIZES)
        selection = runtime.window_selection
        selection.visible_windows.return_value = [(7, 8, "Private"), (9, 10, "Private")]
        selection.identity.return_value = 10
        selection.source_geometry.return_value = (1280, 720), (1282, 759), (1, 38, 1280, 720)
        runtime.main.return_value = 0
        answers = ["r", "0", "invalid", "2", "6", "", "", "", "y", "q"]
        with patch.object(nb, "client_size", side_effect=lambda h, monitor=False: (1920,1080) if monitor else (1280,720)), patch.object(nb, "binaries"), \
                patch("builtins.input", side_effect=answers):
            self.assertEqual(nb.menu(runtime), 0)
        runtime.main.assert_called_once_with(
            ["--window-handle", "9", "--input-resolution", "1280x720", "--spatial", "--processing-cap",
             "30", "--stats", "--seconds", "10"], selected_owner=10)
        self.assertIn("Client: 1280x720 | WGC: 1282x759 | Crop: 1280x720", self.output.getvalue())
        self.assertIn("Invalid window", self.output.getvalue())

    def test_presets_and_runtime_parser(self):
        for n, expected in enumerate([(), ("--fused-color",), ("--direct-bgr",),
                                      ("--fused-color", "--direct-bgr")], 1):
            with patch("builtins.input", side_effect=[str(n), "0", "2", "c", "n", "n"]):
                args = nb.configure(77, (1600, 900))
            self.assertEqual(args[8:], [*expected, "--continuous"])
            with TemporaryDirectory() as tmp, patch.object(live, "execute") as execute, \
                    patch.object(Path, "is_file", return_value=True):
                execute.side_effect = lambda a, d, s, r: r.update(status="manual_exit")
                self.assertEqual(live.main(args + ["--output-dir", tmp], selected_owner=88), 0)
                actual = execute.call_args.args[0]
                self.assertTrue(actual.game_mode and actual.borderless and actual.continuous)
                self.assertEqual((actual.queue_depth, actual.processing_cap, actual.mode), (2, 0, "npu"))
                self.assertFalse(actual.stats)

    def test_owner_and_size_rejection(self):
        row = (1, 2, "Test", (1280, 720))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", side_effect=[3, 2]), \
                patch.object(live.window_selection, "source_geometry", return_value=((642, 362), (642, 362), (0, 0, 642, 362))) as size:
            with self.assertRaisesRegex(ValueError, "changed"):
                nb.inspect_source(live, row)
            size.assert_not_called()
            with self.assertRaisesRegex(ValueError, "changed"):
                nb.inspect_source(live, row)

    def test_silksong_crop_and_borderless(self):
        validate = live.window_selection.validate_geometry
        for w, h in live.FUSED_SIZES:
            for x, y, right, bottom in [(0, 0, 0, 0), (1, 38, 1, 1), (2, 57, 3, 2)]:
                info = dict(client_wh=[w, h], resolution_wh=[w+x+right, h+y+bottom], crop_xywh=[x,y,w,h])
                self.assertEqual(validate(info)[0], (w, h))
        row = (1, 2, "Silksong", (1280, 720))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", return_value=2), \
                patch.object(live.window_selection, "source_geometry",
                             return_value=(row[3], (1282, 759), (1, 38, 1280, 720))):
            self.assertEqual(nb.inspect_source(live, row), row[3])
        self.assertIn("Client: 1280x720 | WGC: 1282x759 | Crop: 1280x720",
                      self.output.getvalue())

    def test_invalid_crop_and_unsupported_client(self):
        for crop in [(-1, 0, 1280, 720), (3, 0, 1280, 720), (0, 40, 1280, 720), (0, 0, 1280, 719)]:
            with self.assertRaises(ValueError):
                live.window_selection.validate_geometry(dict(client_wh=[1280,720], resolution_wh=[1282,759],
                                                            crop_xywh=crop))
        row = (1, 2, "Test", (800, 600))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", return_value=2), \
                patch.object(live.window_selection, "source_geometry", return_value=(row[3], row[3], (0,0,800,600))):
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                nb.inspect_source(live, row)

    def test_game_limits_and_bypass(self):
        with patch.object(nb, "client_size", return_value=(2560, 1440)), patch.object(nb, "inspect_source") as inspect:
            for source in live.GAME_SIZES:
                w, h = nb.output_size(source, (2560, 1440))
                self.assertTrue(w <= 1920 and h <= 1080)
                self.assertLessEqual(abs(w*source[1] - h*source[0]), max(source))
                row = (1, 2, "Fixture", source)
                with patch("builtins.input", side_effect=["", "", ""]):
                    args = nb.game(live, row)
                if source == (1920, 1080):
                    self.assertIsNone(args)
                else:
                    self.assertIn("--spatial", args)
                    with TemporaryDirectory() as tmp, patch.object(live, "execute") as execute, \
                            patch.object(Path, "is_file", return_value=True):
                        execute.side_effect = lambda a,d,s,r: r.update(status="completed")
                        self.assertEqual(live.main(args + ["--output-dir", tmp], selected_owner=2), 0)
                        parsed = execute.call_args.args[0]
                        self.assertIsNone(parsed.presenter_exe)
                        self.assertEqual(parsed.mode, "capture")
            self.assertEqual(inspect.call_count, 5)
            with patch("builtins.input", return_value="3"), self.assertRaisesRegex(ValueError, "fractional"):
                nb.game(live, (1, 2, "Fixture", (1600, 900)))
            for removed in [(640,360), (960,540)]:
                with self.assertRaises(ValueError):
                    nb.game(live, (1, 2, "Fixture", removed))
        self.assertEqual(nb.output_size((1280,720),(1366,768)),(1365,768))

    def test_partial_and_spatial_reporting(self):
        from session_report import recover
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            result = dict(status="interrupted", continuous=True, partial_pipeline=dict(accepted=4, completed=3))
            self.assertIsNone(recover(folder, result)["capture_fps"])
            native = dict(status="interrupted", measurement_start_qpc_seconds=2, measurement_elapsed_s=1,
                          capture_sequence_count=8, live_mailbox=dict(read_back=7))
            path = folder / "window_capture_test.json"
            path.write_text(json.dumps(native))
            (folder / "presentation.json").write_text(json.dumps(dict(submitted_for_presentation=3,
                submissions=[dict(return_qpc_s=t) for t in (2,2.5,3)])))
            report = recover(folder, result)
            self.assertEqual((report["unused_readbacks"],report["useful_fps"],report["unfinished"]), (3,2,1))
            native.update(spatial_processed=6, spatial_submitted=5)
            path.write_text(json.dumps(native))
            report = recover(folder, dict(mode="spatial"))
            self.assertEqual((report["readbacks"],report["input_drops"],report["output_drops"]), (0,2,1))
            self.assertIsNone(report["request_mean_ms"])

    def test_detail_contract(self):
        row = (1, 2, "Private", (1280, 720))
        with patch.object(nb, "client_size", return_value=(1920,1080)), patch.object(nb, "inspect_source"), \
                patch("builtins.input", side_effect=["3", "", ""]):
            args = nb.game(live, row)
        self.assertEqual(args, nb.trial_args(row, "detail") + nb.detail_options(1))
        with TemporaryDirectory() as tmp, patch.object(live, "execute") as execute, patch.object(Path, "is_file", return_value=True):
            execute.side_effect = lambda a,d,s,r: r.update(status="completed")
            self.assertEqual(live.main(args + ["--output-dir", tmp], selected_owner=2), 0)
            parsed = execute.call_args.args[0]
            self.assertTrue(parsed.early_admission and parsed.direct_bgr and parsed.detail)
            self.assertEqual((parsed.mode, parsed.queue_depth, parsed.size), ("npu", 1, (1280,720)))
            for bad in (["--queue-depth","3"], ["--spatial"], ["--fused-color"], ["--processing-cap","50"]):
                with self.assertRaises(SystemExit):
                    live.main(args + bad, selected_owner=2)

    def test_duplicate_acknowledgement(self):
        with ExitStack() as stack:
            mailbox = live.Mailbox(stack, (16, 16), True, True, True)
            mailbox.deduplicate = True
            frame = np.zeros_like(mailbox.rgb)
            mailbox.rgb.fill(0)
            for seq in (1, 2, 3):
                if seq == 3:
                    mailbox.rgb[-1, -1, 1] = 1
                t = live.perf_counter_ns()/1e9
                live.HEADER.pack_into(mailbox.mapping, 0, seq, seq-1, seq, 0, t, t, t+1)
                result = mailbox.read(np.ones_like(frame) if seq == 2 else frame)
                self.assertEqual(result is None, seq == 2)
                self.assertEqual(live.HEADER.unpack_from(mailbox.mapping)[1], seq)
                self.assertFalse(mailbox.requested)
                if seq == 2:
                    self.assertIsNone(mailbox.read(frame))
                    self.assertTrue(mailbox.requested)
            self.assertEqual(mailbox.duplicates, 1)
            self.assertEqual(frame[-1, -1, 1], 1)

    def test_detail_reuse_and_oracle(self):
        rng = np.random.default_rng(42)
        b = live.Detail(np.empty((360,640,3), np.uint8))
        self.assertEqual(b.pixels.shape, (720,1280,3))
        self.assertFalse(np.shares_memory(b.image, b.pixels))
        storage = b.pixels.ctypes.data
        for _ in range(3):
            source = rng.integers(0,256,b.image.shape,dtype=np.uint8)
            b.image[:] = source
            b.preprocess()
            expected = live.image.OptimizedBuffers(b.low)
            expected.preprocess()
            np.testing.assert_allclose(b.input_tensor.data, expected.input_tensor.data, atol=2e-7)
            y = rng.random((720,1280),dtype=np.float32)
            b.output_tensor.data[0,0] = y
            live.live_postprocess(b)
            self.assertEqual(storage, b.pixels.ctypes.data)
            self.assertTrue(live.same_pixels(source,b.image))
            self.assertTrue(live.same_pixels(y,b.output_tensor.data[0,0]))
            oracle = live.detail_reference(source,y)
            self.assertTrue(live.same_pixels(b.pixels,oracle))
            self.assertLessEqual(live.cv2.norm(b.pixels,source,live.cv2.NORM_INF),6)
            oracle[0,0,0] ^= 1
            self.assertFalse(live.same_pixels(b.pixels,oracle))

    def test_phase_parser_and_timing(self):
        from session_report import pacing_metrics
        row = (7, 9, "Fixture", (1280, 720))
        with TemporaryDirectory() as tmp, patch.object(live, "execute") as execute, patch.object(Path, "is_file", return_value=True):
            execute.side_effect = lambda a,d,s,r: r.update(status="completed")
            for mode in ("detail", "spatial"):
                args = nb.trial_args(row, mode) + ["--phase-pacing", "--output-dir", tmp]
                self.assertEqual(live.main(args, selected_owner=9), 0)
                self.assertTrue(execute.call_args.args[0].phase_pacing)
                with self.assertRaises(SystemExit):
                    live.main(args + ["--processing-cap", "46"], selected_owner=9)
        capture = dict(capture_sequence_count=4, opportunities=[
            [1,0,"submitted",1000000], [2,17000000,"pacing",0],
            [3,34000000,"capacity",0], [4,68000000,"submitted",69000000]])
        stats = pacing_metrics(capture, [], True)
        self.assertEqual(stats["mean_interval_ms"], 68)
        self.assertEqual(stats["occupied_bins_without_attempt"], 1)
        capture["capture_sequence_count"] += 1
        self.assertIsNone(pacing_metrics(capture, [], True)["mean_interval_ms"])

    def test_comparison_and_partial_stop(self):
        row = (7, 9, "Private", (1280, 720))
        for status, pacing in (("completed", False), ("completed", True), ("thermal_stop", True), ("manual_exit", False)):
            def run(args, selected_owner):
                self.assertEqual(selected_owner,9)
                self.assertEqual("--phase-pacing" in args, args[-1].endswith("_phase"))
                dest = Path(args[-1]) / "external_window_test"
                dest.mkdir(parents=True)
                data = dict(status=status, session=dict(display_wh=[1920,1080], useful_fps=12), verification=[{}])
                (dest/"metrics.json").write_text(json.dumps(data))
                return 4 if status == "thermal_stop" else 0

            with TemporaryDirectory() as tmp, patch.object(nb, "listing", return_value=[row]), \
                    patch.object(nb, "client_size", return_value=(1920,1080)), patch.object(nb,"inspect_source"), \
                    patch.object(nb,"binaries"), patch.object(nb,"sleep") as delay, \
                    patch("builtins.input", side_effect=["1","y"]), patch.object(live,"main",side_effect=run):
                self.assertEqual(nb.benchmark(live, Path(tmp), pacing) == 0, status == "completed")
                raw = next(Path(tmp).glob("*/comparison.json")).read_text()
                self.assertNotIn("Private", raw)
                cases = json.loads(raw)["cases"]
                self.assertEqual(cases[0]["session"]["useful_fps"], 12)
                if status == "completed":
                    policies = ["strict","phase"] if pacing else ["strict"]
                    self.assertEqual([(c["mode"], c["policy"]) for c in cases],
                                     [(m,p) for m in ("spatial","detail") for p in policies])
                    self.assertEqual([c.args for c in delay.call_args_list], [(25,)]*(len(cases)-1))
                else:
                    self.assertEqual(len(cases), 1)
                    delay.assert_not_called()

    def test_overlap_retirement(self):
        slots = [Mock(buffers=live.Detail(np.empty((16,16,3), np.uint8))) for _ in range(2)]
        mailbox = Mock()
        pipeline = live.Pipeline(slots, mailbox, 2, size=(32,32))
        pipeline.overlap = pipeline.phase = True
        now = live.perf_counter_ns()
        for i, slot in enumerate(slots):
            slot.submitted_ns = now
            slot.completion.ready.is_set.return_value = bool(i)
            pipeline.active.append((pipeline.free.popleft(), i+1, 0, now, now+10**9, now, now, now, now, now, i+1))
            slot.buffers.image.fill(i)
        pipeline.retire()
        self.assertFalse(pipeline.free)
        mailbox.request_frame.assert_not_called()
        slots[0].completion.ready.is_set.return_value = True
        with patch.object(live, "wait_request", side_effect=[now+2,now+1]), \
                patch.object(live, "live_postprocess") as post:
            pipeline.retire()
            self.assertEqual(post.call_count,2)
        self.assertEqual(list(pipeline.completed),[1,2])
        self.assertEqual(list(pipeline.free),slots)
        self.assertEqual([r[0] for r in pipeline.released],[1,2])
        self.assertFalse(np.shares_memory(slots[0].buffers.image,slots[1].buffers.image))
        self.assertFalse(np.shares_memory(slots[0].buffers.output_tensor.data,slots[1].buffers.output_tensor.data))
        mailbox.request_frame.assert_called_with(True)

    def test_saved_demand(self):
        from session_report import demand_metrics
        folder = nb.ROOT / "results/comparison_20261220T113227.722849Z/detail_phase"
        def read(pattern):
            return json.loads(next(folder.glob("*/"+pattern)).read_text())
        report = demand_metrics(read("window_capture*"), read("metrics.json"), read("presentation.json")["submissions"])
        self.assertEqual(report["matched_readbacks"],205)
        self.assertEqual(report["no_demand"]["after_ready"],61)
        self.assertEqual(report["no_demand"]["after_return"],55)
        self.assertIsNone(report["next_grant_minus_ready_mean_ms"])

    def test_overlap_fixture(self):
        source = Mock(pid=9)
        source.poll.return_value = None
        source.wait.side_effect = [nb.subprocess.TimeoutExpired("fixture",25)]*2 + [0]
        def run(args, selected_owner):
            self.assertEqual(selected_owner,9)
            dest = Path(args[-1])/"external_window_test"
            dest.mkdir(parents=True)
            (dest/"metrics.json").write_text(json.dumps(dict(status="completed",verification=[{}],
                session=dict(display_wh=[1920,1080],useful_fps=10))))
            return 0
        with TemporaryDirectory() as tmp, patch.object(nb.subprocess,"Popen",return_value=source), \
                patch.object(nb,"binaries"), patch.object(nb,"inspect_source"), \
                patch.object(nb,"client_size",side_effect=lambda h,monitor=False:(1920,1080) if monitor else (1280,720)), \
                patch.object(live.window_selection,"visible_windows",return_value=[(8,1,"Other"),(2,9,"NeuroBridge capture test")]), \
                patch.object(live.window_selection,"identity",return_value=9), patch.object(nb.ct,"WinDLL") as user, \
                patch.object(live,"main",side_effect=run) as main:
            self.assertEqual(nb.overlap_benchmark(live,Path(tmp)),0)
            user.return_value.PostMessageW.assert_called_once()
            commands = [c.args[0] for c in main.call_args_list]
            self.assertEqual([("--overlap-demand" in c,c[c.index("--queue-depth")+1]) for c in commands],
                             [(False,"1"),(True,"1"),(True,"2")])
        with TemporaryDirectory() as tmp, patch.object(live,"execute") as execute, patch.object(Path,"is_file",return_value=True):
            execute.side_effect = lambda a,d,s,r: r.update(status="completed")
            self.assertEqual(live.main(commands[-1][:-2]+["--output-dir",tmp], selected_owner=9),0)
            self.assertEqual(execute.call_args.args[0].queue_depth,2)

    def test_performance_matrix(self):
        fixture = Mock(returncode=0)
        fixture.poll.return_value = None
        def run(args,selected_owner):
            raw = Path(args[-1])/"external_window_test"
            raw.mkdir(parents=True)
            (raw/"window_capture_test.json").write_text(json.dumps(dict(measurement_start_qpc_seconds=1)))
            (raw/"metrics.json").write_text(json.dumps(dict(status="completed",verification=[{}],
                session=dict(display_wh=[1920,1080],useful_fps=10,capture_fps=15,elapsed_s=10))))
            return 0
        with TemporaryDirectory() as tmp, patch.object(nb,"binaries"), patch.object(nb,"inspect_source"), \
                patch.object(nb,"client_size",return_value=(1920,1080)), patch.object(nb,"sleep") as wait, \
                patch.object(live,"main",side_effect=run) as launch:
            def run_fixture(runtime,dest,trial):
                (dest/"source").mkdir(parents=True)
                (dest/"source/window_capture_test.json").write_text(json.dumps(dict(paint_return_qpc_s=[1,2,11])))
                return nb.compare(runtime,dest,(1,2,"Test",(1280,720)),fixture=fixture,trial=trial)
            with patch.object(nb,"overlap_benchmark",side_effect=run_fixture):
                self.assertEqual(nb.performance(live,Path(tmp)),0)
            self.assertEqual([c.args for c in wait.call_args_list], [(25,)]*6)
            report=json.loads(next(Path(tmp).glob("performance_*/comparison.json")).read_text())
            self.assertEqual(report["status"],"completed")
            self.assertEqual(len(report["cases"]),7)
            for call,trial in zip(launch.call_args_list,nb.performance_plan()):
                args=call.args[0]
                self.assertIn("--"+trial["mode"],args)
                self.assertEqual(int(args[args.index("--processing-cap")+1]),trial["cap"])
                if trial["mode"]=="detail":
                    self.assertEqual(int(args[args.index("--queue-depth")+1]),trial["depth"])

    def test_performance_rates(self):
        row = (7,9,"Fixture",(1280,720))
        with TemporaryDirectory() as tmp, patch.object(live,"execute") as execute, patch.object(Path,"is_file",return_value=True), \
                patch.object(nb,"client_size",return_value=(1920,1080)), patch.object(nb,"inspect_source"):
            execute.side_effect = lambda a,d,s,r: r.update(status="completed")
            for mode in ("2","3","4"):
                for rate in ("0","30","45","60"):
                    with patch("builtins.input",side_effect=[mode,rate,"10"]):
                        args = nb.game(live,row)
                    self.assertEqual(live.main(args+["--output-dir",tmp],selected_owner=9),0)
                    parsed = execute.call_args.args[0]
                    self.assertEqual(parsed.processing_cap,int(rate))
                    self.assertEqual(parsed.queue_depth,2 if mode=="4" else 1)
                    if mode!="2":
                        self.assertTrue(parsed.direct_bgr and parsed.early_admission and parsed.overlap_demand
                                        and parsed.phase_pacing and parsed.fresh_input)

    def test_freshness_before_copy(self):
        with ExitStack() as stack:
            mailbox = live.Mailbox(stack,(16,16),True,True,True)
            mailbox.max_pending_ns = 20_000_000
            t = live.perf_counter_ns()/1e9
            live.HEADER.pack_into(mailbox.mapping,0,1,0,1,0,t-.021,t-.002,t+1)
            with patch.object(live,"copy_pixels") as copy:
                self.assertTrue(mailbox.read(np.empty_like(mailbox.rgb))[-1])
                copy.assert_not_called()
            self.assertEqual(live.HEADER.unpack_from(mailbox.mapping)[1],1)

    def test_performance_partial_and_delivery(self):
        plan = list(nb.performance_plan())
        self.assertEqual([r["cap"] for r in plan],[30,45,60,0,30,30,30])
        self.assertEqual([r["source_hz"] for r in plan],[120]*4+[60]*3)
        def run(runtime,dest,trial):
            folder = dest/"comparison_test"
            raw = folder/"session"
            raw.mkdir(parents=True)
            (dest/"source").mkdir()
            (dest/"source/window_capture_test.json").write_text(json.dumps({"paint_return_qpc_s":[1,2,3,4]}))
            (raw/"window_capture_test.json").write_text(json.dumps({"measurement_start_qpc_seconds":2}))
            case = dict(status="completed",record="session/metrics.json",session=dict(elapsed_s=2,capture_fps=0.5))
            (folder/"comparison.json").write_text(json.dumps(dict(cases=[case])))
            return 0
        with TemporaryDirectory() as tmp, patch.object(nb,"overlap_benchmark",side_effect=run), \
                patch.object(nb,"sleep",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                nb.performance(live, Path(tmp))
            report = json.loads(next(Path(tmp).glob("*/comparison.json")).read_text())
            self.assertEqual(report["status"],"interrupted")
            self.assertEqual(report["cases"][0]["paint_fps"],1)
            self.assertEqual(report["cases"][0]["wgc_fps"],0.5)

    def test_missing_binaries(self):
        with TemporaryDirectory() as tmp, patch.object(nb, "RELEASE", Path(tmp)):
            with self.assertRaisesRegex(RuntimeError, "nb build"):
                nb.binaries(False)
            for target in nb.TARGETS[:2]:
                (nb.RELEASE / (target + ".exe")).write_bytes(b"fixture")
            nb.binaries(False)
            with self.assertRaisesRegex(RuntimeError, "fused_color"):
                nb.binaries(True)

    def test_cancel_and_watchdog_stop(self):
        with patch.object(nb, "listing", return_value=[(1, 2, "Game", (960, 540))]), \
                patch.object(nb, "binaries"), patch.object(nb, "game", return_value=["--spatial"]), \
                patch.object(live, "main", return_value=4) as launch:
            with patch("builtins.input", side_effect=EOFError):
                self.assertEqual(nb.main([]), 130)
            launch.assert_not_called()
            with patch("builtins.input", side_effect=["1", "y"]):
                self.assertEqual(nb.menu(live), 4)
            launch.assert_called_once()
