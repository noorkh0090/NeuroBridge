"""Offline trace checks and launcher contracts. No live windows or devices."""
import gzip
import json
import threading
import unittest
from unittest.mock import Mock, patch

import suite77 as suite
import gaming
import history
from flips import flip_endpoint, transition_metrics


class Qualification(unittest.TestCase):
    def test_historical_paint_ids(self):
        r=history.historical()
        self.assertEqual((r["paints"],r["unique"],r["n"]),(270,262,267))
        self.assertEqual([round(x,2) for x in [r["mean"],*r["p95_p99"]]],[6.22,7.34,8.71])

    def test_refresh_identity_and_wait(self):
        source=[[0,5,6,7,1,1,0,0,0,0,0,0,0,0],
                [10,11,12,13,1,2,0,1,2,22,0,0,0,2]]
        b=dict(bounds=[5,19],source=source)
        f=flip_endpoint(b,1000)
        self.assertEqual((f["coverage"],f["age"]["mean"]),(.5,22))
        source[1][13]=3
        self.assertIsNone(flip_endpoint(b,1000)["age"])
        source[1][5]=1
        with self.assertRaises(ValueError):
            flip_endpoint(b,1000)

    def test_preview_repeated_marker_and_busy(self):
        b=dict(bounds=[0,50],source=[[1,2,3,4],[5,6,7,8]],
               rows=[[0,0,1,0,0,0,10,11,1],[0,0,1,0,0,0,20,21,1],[0,0,2,0,0,0,30,31,2]],
               preview_flips=[[1,0,1,1,1,17],[2,0,2,2,2,34],[0]*6])
        self.assertEqual(flip_endpoint(b,1000)["n"],1)
        b["preview_flips"].pop()
        with self.assertRaises(ValueError):
            flip_endpoint(b,1000)

    def test_only_like_pairs(self):
        def row(mode,rate,age):
            return dict(mode=mode,source_mhz=rate,round=1,
                        metrics=dict(source_fps=40,endpoint=dict(age=dict(mean=age))))
        r=dict(blocks=[row("native720",0,30),row("ring",1,80),row("native1080",0,90)])
        self.assertFalse(suite.pairs(r,"endpoint"))
        r["blocks"][1]["source_mhz"]=0
        self.assertEqual(suite.pairs(r,"endpoint")[0]["increment_ms"],50)
        self.assertFalse(suite.pairs(r,"dxgi"))

    def test_confirmation_order(self):
        groups=suite.schedule("confirm")
        self.assertEqual(groups[0],groups[3][::-1])
        self.assertEqual(groups[1],groups[2][::-1])
        for group in groups:
            self.assertEqual(len({m.startswith("paced_") for m,on in group}),1)

    def test_archived_transition(self):
        with gzip.open(history.ROOT/"results/phase77_20261228T100714.993602Z/raw.json.gz") as f:
            data=json.load(f)
        report=suite.analyze(data)
        self.assertTrue(report["complete"])
        self.assertEqual(len(report["blocks"]),16)
        for row in report["blocks"]:
            m=row["metrics"]
            self.assertTrue(m["exact_replay"])
            self.assertEqual(m["marker_loss"],0)
            self.assertLessEqual(m["dxgi"]["n"],m["cohort_unique"])
            s=m["segments"]
            self.assertGreater(s["heavy"]["gpu_ms"]["mean"],s["light"]["gpu_ms"]["mean"])
            if row["arm"]!="adaptive":
                self.assertFalse(any(k["cap_changes"] for k in s.values()))
        with self.assertRaises(ValueError):
            transition_metrics(dict(bounds=[0,1],source=[]))


class Launcher(unittest.TestCase):
    def test_cancel_joins_preview_before_return(self):
        ready,stop,closed=threading.Event(),threading.Event(),threading.Event()
        dll=Mock()
        def worker(*args):
            ready.set()
            stop.wait(2)
            closed.set()
        dll.start63.side_effect=worker
        dll.state63.side_effect=lambda _: ready.is_set()
        dll.stop63.side_effect=stop.set
        with self.assertRaises(KeyboardInterrupt):
            gaming.launch.session(dll,1,2,(1280,720),(1920,1080),"S","play",89,2,
                                  Mock(side_effect=KeyboardInterrupt))
        self.assertTrue(stop.is_set() and closed.is_set())

    def test_delayed_events_and_ambiguous_chains(self):
        events=gaming.SourceEvents()
        def event(t,chain=1):
            return [chain,t,0,0,0,10,0]
        events.add([event(9),event(10),event(13)],10,1,2)
        self.assertIsNone(events.summary(1,2)["observed_process_presents_s"])
        events.add([event(19),event(20)],10,1,2)
        self.assertEqual(events.summary(1,2)["observed_process_presents_s"],3)
        events.add([event(18,2)],10,1,2)
        self.assertTrue(events.summary(1,2)["ambiguous"])
        self.assertIsNone(events.summary(1,2)["observed_process_presents_s"])

    def test_confirmation_endpoints(self):
        with gzip.open(history.ROOT/"results/phase77_20261228T164544.095066Z/raw.json.gz") as f:
            data=json.load(f)
        r=suite.analyze(data)
        self.assertEqual(len(r["paired"]),4)
        self.assertEqual(sum(b["metrics"]["endpoint_expected"] for b in r["blocks"]),1144)
        data["rounds"][0]["blocks"][1]["visible"][-1]=False
        data["rounds"][1]["blocks"][1]["events"][1]=[]
        partial=suite.analyze(data)
        self.assertEqual([b["round"] for b in partial["paired"]],[2,3])

    def test_selection(self):
        rows=[(1,2,"same",(1280,720)),(3,4,"same",(1280,720))]
        self.assertEqual(gaming.choose(rows,"2"),rows[1])
        for bad in ("","0","3","-1","2.0"):
            with self.assertRaises(ValueError):
                gaming.choose(rows,bad)
        with patch.object(gaming.windows,"identity",return_value=9):
            with self.assertRaises(ValueError):
                gaming.validate(rows[0])
        with patch.object(gaming.windows,"identity",return_value=2), \
             patch.object(gaming.nb,"client_size",return_value=(1024,576)):
            with self.assertRaises(ValueError):
                gaming.validate(rows[0])

    def test_cap_and_modes(self):
        size=(1280,720)
        for mode in gaming.POLICY:
            out=gaming.output(size,(3840,2160),mode)
            self.assertEqual(out,(1920,1080))
            for level in ("play","monitor"):
                config=gaming.launch.configuration(size,out,"S",level,gaming.POLICY[mode],2)
                self.assertEqual(config[6:],[2,0,0])
            with self.assertRaises(ValueError):
                gaming.output(size,size,mode)
            with self.assertRaises(ValueError):
                gaming.output((1234,600),out,mode)
        self.assertEqual(gaming.output(size,size,"native"),size)

    def test_focus_loss_cancels_and_omits_identity(self):
        dll=Mock()
        thread=Mock()
        def session(*args,**kwargs):
            self.assertTrue(kwargs["interactive"])
            self.assertEqual(args[5:9],("S","play",88,2))
            args[9](thread)
        with patch.object(gaming,"validate"), patch.object(gaming,"Guard"), \
             patch.object(gaming,"passive_gate"), patch.object(gaming,"Observer") as observer, \
             patch.object(gaming.nb,"client_size",return_value=(1920,1080)), \
             patch.object(gaming.user,"GetForegroundWindow",side_effect=[1,2]), \
             patch.object(gaming.launch,"session",side_effect=session):
            r=gaming.run((1,2,"private",(1280,720)),"sharp",dll=dll)
            self.assertFalse(r["complete"])
            self.assertNotIn("private",str(r))
            observer.assert_not_called()
            gaming.Guard.assert_not_called()
            gaming.passive_gate.assert_not_called()
            dll.state63.assert_not_called()

    def test_desktop_borderless(self):
        size=(1920,1080)
        with patch.object(gaming.nb,"client_size",return_value=size), \
             patch.object(gaming.windows,"source_geometry",return_value=(size,size,(0,0,*size))), \
             patch("builtins.print") as report:
            gaming.explain_size((1,2,"",size))
            self.assertIn("WGC 1920",str(report.call_args_list))
            self.assertIn("Internal render resolution is unavailable",str(report.call_args_list))
            with self.assertRaises(ValueError):
                gaming.output(size,size,"easu")

    def test_missing_sensor_only_blocks_qualification(self):
        with patch.object(gaming,"validate"), patch.object(gaming,"Guard",side_effect=RuntimeError("sensor")), \
             patch.object(gaming.nb,"client_size",return_value=(1920,1080)), \
             patch.object(gaming,"focus_source"), patch.object(gaming.launch,"session") as session:
            row=(1,2,"",(1280,720))
            gaming.run(row,"rcas",stats=True,dll=Mock(),recover=True)
            self.assertTrue(session.call_args.kwargs["interactive"])
            with self.assertRaisesRegex(RuntimeError,"sensor"):
                gaming.run(row,"rcas",seconds=10,dll=Mock())
            session.assert_called_once()

    def test_watchdog_failure_prevents_capture(self):
        with patch.object(gaming,"validate"), patch.object(gaming,"Guard"), \
             patch.object(gaming,"passive_gate",side_effect=RuntimeError("unsafe")), \
             patch.object(gaming.nb,"client_size",return_value=(1920,1080)), \
             patch.object(gaming.launch,"session") as session:
            with self.assertRaisesRegex(RuntimeError,"unsafe"):
                gaming.run((1,2,"",(1280,720)),"pass",dll=Mock(),qualification=True)
            session.assert_not_called()
