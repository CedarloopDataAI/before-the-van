import copy
import json
import unittest
from pathlib import Path
from random import Random

from pressroom.agents import POLICIES, choose
from pressroom.env import Press
from pressroom.jobs import make_shift
from pressroom.referee import audit
from pressroom.student import START, rank
from pressroom.studio import simulate
from pressroom.train import train
from pressroom.verify import verify


def saved():
    demo = Path(__file__).resolve().parents[1] / "examples" / "run.json"
    return json.loads(demo.read_text())


class StudioTests(unittest.TestCase):
    def test_replay_and_mismatch(self):
        record = saved()
        self.assertTrue(verify(record)["pass"])
        wrong = copy.deepcopy(record)
        wrong["receipt"]["contribution"] += 1
        result = verify(wrong)
        self.assertFalse(result["pass"])
        self.assertTrue(result["dispatched"])
        self.assertEqual(result["audited"], record["receipt"])
        self.assertFalse(verify(record | {"moves": record["moves"][:-1]})["pass"])
        for arg in (
            {"mode": "finish"},
            {"seed": False},
            {"switch": 2.2},
            {"extra": -100},
            {"moves": record["moves"] + [{"op": "close"}]},
        ):
            with self.assertRaises(ValueError):
                verify(record | arg)

    def test_custom_setup_full_replay(self):
        for seed in [87, 126, 7287]:
            args = {
                "seed": seed,
                "level": "hard",
                "switch": 7,
                "extra": -7,
                "policy": "planner",
            }
            frames = simulate(args | {"mode": "finish"})["frames"]
            actions = [f["feedback"]["move"] for f in frames[1:]]
            saved = args | {"moves": actions, "receipt": frames[-1]["receipt"]}
            self.assertTrue(verify(saved)["pass"])
            self.assertEqual(simulate(saved)["frames"], frames)

    def test_teacher_never_prints_for_the_idle_policy(self):
        for mode in ("step", "finish", "proofs"):
            r = simulate({"mode": mode, "policy": "idle"})["frames"][-1]
            self.assertEqual(r["obs"]["packed"], [])
            self.assertEqual(r["obs"]["contribution"], 0)

    def test_reviewer_does_not_take_unearned_credit(self):
        s = make_shift()
        record = [("idle", None, None)] * (3 * len(s.current) + 6)
        res = audit(s, record, strict=False)
        self.assertEqual(res["problem"], "past_budget")
        self.assertFalse(res["pass"])
        self.assertFalse(audit(s, [("start", "X", 1)], strict=False)["pass"])

    def test_mixed_player_pick_a_different_policy(self):
        rng = Random(141920)
        for seed in range(100):
            game = Press("hard", seed)
            o = game.observe()
            while o["actions"]:
                if rng.random() < 0.15:
                    a = {"op": "print", "ticket": "invalid", "rev": 0}
                else:
                    a = rng.choice(o["actions"])
                o, _, _, _ = game.step(a)
            receipt = game.result()
            if o["blocked"] or o["phase"] == "timeout":
                self.assertFalse(receipt["pass"])
            self.assertLessEqual(receipt["contribution"], receipt["optimum"])

    def test_frozen_model_matches_baseline_at_start(self):
        for level in ("medium", "hard"):
            for seed in range(23, 30):
                e = Press(level, seed)
                while (o := e.observe())["actions"]:
                    action = rank(o, START)
                    self.assertEqual(action, choose(o, "rush"))
                    e.step(action)
            for policy in POLICIES:
                f = simulate({"mode": "finish", "level": level, "policy": policy})[
                    "frames"
                ][-1]
                self.assertIn("receipt", f)

    def test_reproducible_small_run(self):
        a = train(9933, rounds=2, population=4, batch=4)
        self.assertEqual(a, train(9933, rounds=2, population=4, batch=4))
        self.assertEqual(a["rollouts"], 32)
        self.assertEqual(a["unique_training_shifts"], 8)


if __name__ == "__main__":
    unittest.main()
