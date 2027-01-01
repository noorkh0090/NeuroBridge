"""No hardware sessions or optional tooling required by these checks."""
import unittest
from unittest.mock import Mock, patch
import qualify
from metrics import summarize_trial

gaming=qualify.fixture.gaming


def evidence():
    return dict(mode="D",start_ms=0,requested_s=1,qpc_hz=1000,rate=30000,split=True,
        size=(1280,720),output=(1920,1080),preference="Smooth",samples=[],
        complete=True,child_exited=True,preview_released=True,execution_device="NPU",
        source=[[0,0,1,3,4,1],[0,0,14,15,3,2]],
        attempts=[[1,1,2,3,4,5,6,7,1,1,1],[2,7,8,9,16,10,11,12,1,0,1],
                  [3,15,16,0,0,19,20,21,1,0,0]],
        stages79b=[[.1,2,2.5,7,8,2,3.1,5,0,1,0,0],[.1,8,8.5,12,13,8,9.1,10,0,1,0,0],
                   [.1,-1,-1,21,22,-1,-1,19,0,0,5,0]],
        preview_events=[[11,6,0,0,1,3,1],[11,11,0,0,1,3,1]], replay="neural")


class Scheduling(unittest.TestCase):
    def test_only_supported_abi(self):
        for policy in (768,772):
            self.assertEqual(gaming.launch.configuration((1280,720),(1920,1080),"D","play",policy,2)[5],policy)
            for size,code,depth in [((1600,900),"D",2),((1280,720),"A",2),
                                    ((1280,720),"S",2),((1280,720),"D",1)]:
                with self.assertRaises(ValueError):
                    gaming.launch.configuration(size,(1920,1080),code,"monitor",policy,depth)

    def test_select_8r(self):
        row=(8,9,"",(1280,720))
        with patch.object(gaming.nb,"listing",return_value=[row]),patch.object(gaming,"validate"), \
             patch.object(gaming.nb,"client_size",return_value=(1920,1080)), \
             patch.object(gaming,"available",return_value={"8":"D"}),patch.object(gaming,"play") as play, \
             patch("builtins.input",side_effect=["1","8r","2",""]):
            gaming.main()
            play.assert_called_once_with(row,"D",False,backend="HWND",smooth=True,split=True)

    def test_independent_control(self):
        for smooth in (False,True):
            cases=[row for row in qualify.cases("matched") if row[2]==smooth]
            self.assertEqual({(r[0],r[1]) for r in cases},{("D",False),("sharp",False),("D",True)})
            self.assertEqual({r[3:] for r in cases},{(30000,720)})

    def test_fallback_and_late(self):
        trial=evidence()
        s=summarize_trial(trial,{"samples":[]})
        self.assertEqual((s["positive"],s["neural_positive"],s["matched"]),(2,1,2))
        self.assertEqual((s["unused_requests"],s["expired"],s["packed"]),(1,1,2))
        self.assertEqual(s["admission"]["waiting_copy"],1)
        self.assertEqual(s["path_changes"],1)
        self.assertIsNone(s["renderer_gpu_percent"])
        trial["preview_events"]=[[11,6,0,0,1,0,1]]
        partial=summarize_trial(trial,{"samples":[]})
        self.assertEqual(partial["matched"],1)
        self.assertIsNone(partial["positive_per_s"])
        trial["preview_events"]=[]
        self.assertIsNone(summarize_trial(trial,{"samples":[]})["neural_fraction"])

    def test_wrong_result_or_ownership(self):
        for idx,value in ((0,1),(9,1),(4,8)):
            trial=evidence()
            trial["attempts"][1][idx]=value
            with self.assertRaises(ValueError):
                summarize_trial(trial,{"samples":[]})
        for key,value in (("replay","Sharp"),("execution_device","GPU"),("preview_released",False)):
            trial=evidence()
            trial[key]=value
            with self.assertRaises(ValueError):
                summarize_trial(trial,{"samples":[]})
