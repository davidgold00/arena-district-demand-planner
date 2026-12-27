import datetime as dt
import json
from pathlib import Path
import unittest
import numpy as np
from planner import choose,slots,historical,build_cases,capture
from review import review,verify_model

class PlannerTests(unittest.TestCase):
    def test_contiguous_and_ties(self):
        self.assertEqual(choose([1,4,3,5]),2)
        self.assertEqual(choose([2,2,2,2]),0)
    def test_evening_cutoff_and_half_hour(self):
        t=dt.datetime(2024,10,12,19,30)
        self.assertEqual([x.hour for x in slots(t)],[20,21,22,23])
        self.assertEqual(slots(t.replace(hour=20)),[])
        self.assertEqual(slots(t.replace(hour=13)),[])
    def test_prior_history_buffer(self):
        t=dt.datetime(2024,10,12,20)
        rows={t-dt.timedelta(days=7*d):float(100*d) for d in range(1,13)}
        rows[t]=1e9
        self.assertEqual(historical(t,rows),800.)
        self.assertIsNone(historical(t,{t:1}))
    def test_missing_candidate_excludes_both(self):
        g={"scheduled":"2024-10-12T19:00","venue_confirmed":True}
        cases,ex=build_cases([g],{})
        self.assertEqual(cases,[])
        self.assertEqual(ex,{"missing_station_hour":1})
    def test_capture_equal_slots(self):
        self.assertEqual(capture({"actual":np.array([10,20,30,40])},1),50)
        with self.assertRaises(ValueError):capture({"actual":np.array([10,20,30,40])},3)
class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.r=json.loads(Path("results/benchmark.json").read_text())
    def test_conflict_abstains(self):
        p=review(self.r,"2024-12-06")
        self.assertEqual(p["status"],"abstain_schedule_conflict")
        self.assertIsNone(p["suggested_window"])
    def test_retains_baseline_and_hides_outcomes(self):
        date=self.r["review_cases"][0]["scheduled"][:10]
        p=review(self.r,date)
        self.assertEqual(p["suggested_window"],self.r["review_cases"][0]["baseline_window"])
        self.assertNotIn("baseline_entries",str(p))
    def test_model_citations(self):
        p=review(self.r,self.r["review_cases"][0]["scheduled"][:10])
        self.assertEqual(verify_model(lambda _:'{"citations":["S1","S2","F1","G1"]}',p)["status"],"needs_human_review")
        self.assertEqual(verify_model(lambda _:'{"citations":["BAD"]}',p)["status"],"agent_abstained")
    def test_observed_totals_match_budget(self):
        h=self.r["holdout"];cs=self.r["review_cases"]
        self.assertEqual(h["hours"],2*len(cs))
        self.assertEqual(h["baseline_entries"],sum(x["baseline_entries"] for x in cs))
        self.assertEqual(h["challenger_entries"],sum(x["challenger_entries"] for x in cs))
if __name__=="__main__":unittest.main()
