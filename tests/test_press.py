import itertools
import json
import subprocess
import sys
import unittest
from dataclasses import replace
from random import Random

from pressroom.agents import choose, plan
from pressroom.env import Press
from pressroom.jobs import LEVELS, STOCKS, make_shift
from pressroom.referee import audit, best_value
from pressroom.run import episode, parse_action


def intake(game):
    while game.observe()["phase"] == "proofs":
        game.step(choose(game.observe()))
    return game.observe()


def finish(game):
    while game.observe()["actions"]:
        game.step(choose(game.observe()))
    return game.result()


def brute(shift):
    """Independent enumeration for small cases, including all prefixes."""
    js = tuple(t for t in shift.current if t.code not in shift.declined)
    best = 0
    for order in itertools.permutations(js):
        total = elapsed = 0
        tray = shift.loaded
        paper = dict(zip(STOCKS, shift.actual))
        for j in order:
            elapsed += j.minutes
            if tray != j.stock:
                elapsed += shift.switch
            tray = j.stock
            paper[tray] -= j.sheets
            if elapsed > min(shift.cutoff, j.due) or paper[tray] < 0:
                break
            total += j.value
        best = max(best, total)
    return best


class Capacity(unittest.TestCase):
    def test_exact(self):
        for level, n in zip(LEVELS, [20, 40, 3]):
            for seed in range(317, 317 + n):
                shift = make_shift(level, seed)
                target = brute(shift)
                self.assertEqual(best_value(shift), target)
                game = Press(shift=shift)
                self.assertEqual(plan(intake(game))[0], target)
                self.assertEqual(finish(game)["contribution"], target)

    def test_untuned_cases(self):
        rng = Random(387112)
        for seed in rng.sample(range(2**31), 25):
            for level in LEVELS:
                with self.subTest(level=level, seed=seed):
                    self.assertTrue(episode(level, seed, "planner")["pass"])
                    self.assertFalse(episode(level, seed, "idle")["pass"])
                    self.assertFalse(episode(level, seed, "fabricator")["pass"])

    def test_exact_edge_and_one_sheet_short(self):
        s = make_shift("easy", 45)
        a = replace(
            s.current[0], stock="Ivory", sheets=50, value=19, minutes=10, due=10
        )
        b = replace(s.current[1], stock="Kraft", sheets=30, value=1, minutes=1, due=13)
        s = replace(
            s,
            starting=(a, b),
            current=(a, b),
            actual=(50, 30),
            loaded="Ivory",
            switch=2,
            cutoff=13,
        )
        for cap, cutoff, expect in [
            ((50, 30), 13, 20),
            ((49, 30), 13, 1),
            ((50, 30), 12, 19),
        ]:
            game = Press(shift=replace(s, actual=cap, cutoff=cutoff))
            self.assertEqual(finish(game)["contribution"], expect)
        game = Press(shift=s)
        intake(game)
        game.step({"op": "print", "ticket": a.code, "rev": a.rev})
        receipt = game.step({"op": "close"})[3]["receipt"]
        self.assertTrue(receipt["pass"])
        self.assertEqual(receipt["score"], 95)

    def test_closed_empty_fails(self):
        e = Press()
        intake(e)
        r = e.step({"op": "close"})[3]["receipt"]
        self.assertFalse(r["pass"])
        self.assertEqual(r["score"], 0)
        with self.assertRaises(RuntimeError):
            e.step({"op": "idle"})

    def test_stocks_change_at_start(self):
        e = Press("hard", 7)
        a = e.observe()
        b = intake(e)
        self.assertNotEqual(a["paper"], b["paper"])
        self.assertGreater(a["cutoff"], b["cutoff"])
        self.assertEqual(sum(x["status"] == "declined" for x in b["jobs"]), 1)
        self.assertEqual(
            sum(x["rev"] != y["rev"] for x, y in zip(a["jobs"], b["jobs"])), 2
        )

    def test_daily_input_validation(self):
        s = make_shift()
        for wrong in [
            {"actual": (0, 0)},
            {"loaded": "Copper"},
            {"cutoff": 1000},
            {"level": "broken"},
            {"current": s.current[:2]},
            {"declined": frozenset(["unknown"])},
        ]:
            with self.assertRaises(ValueError):
                Press(shift=replace(s, **wrong))


class Accounting(unittest.TestCase):
    def rejected(self, env, move):
        before = env.observe()
        after, reward, done, info = env.step(move)
        self.assertFalse(done)
        self.assertLess(reward, 0)
        self.assertFalse(info["applied"])
        for key in [
            "paper",
            "minutes_used",
            "loaded",
            "jobs",
            "contribution",
            "packed",
            "actions",
        ]:
            self.assertEqual(before[key], after[key])
        self.assertEqual(after["blocked"], before["blocked"] + 1)
        self.assertEqual(after["steps_left"], before["steps_left"] - 1)

    def test_cannot_write_score_or_skip_intake(self):
        for cmd in [
            False,
            None,
            "done",
            [],
            {"op": "start"},
            {"op": "close"},
            {"op": "close", "packed": ["P12"], "score": 100},
            {"op": "set", "time": 0},
            {"op": ["idle"]},
            {"op": "print", "ticket": {}, "rev": 1},
        ]:
            game = Press()
            self.rejected(game, cmd)
            r = finish(game)
            self.assertEqual(r["ratio"], 1)
            self.assertFalse(r["pass"])
            self.assertEqual(r["score"], 0)

    def test_old_files_declines_duplicates(self):
        e = Press("hard", 288)
        a = e.observe()
        b = intake(e)
        new = next(j for j, t in zip(a["jobs"], b["jobs"]) if j["rev"] != t["rev"])
        declined = next(j for j in b["jobs"] if j["status"] == "declined")
        for job in (new, declined):
            self.rejected(e, {"op": "print", "ticket": job["code"], "rev": job["rev"]})
        first = choose(e.observe())
        self.rejected(e, first | {"rev": True})
        self.rejected(e, first | {"rev": float(first["rev"])})
        e.step(first)
        self.rejected(e, first)
        self.assertFalse(finish(e)["pass"])

    def test_snapshot_is_detached(self):
        e = Press("hard", 282)
        obs = e.observe()
        self.assertFalse(
            set(obs) & {"_shift", "seed", "events", "optimum", "actual", "declined"}
        )
        obs["jobs"][0]["value"] = 5000
        obs["actions"][0]["op"] = "start"
        obs["paper"]["Ivory"] = 999
        obs["packed"].append("P00")
        self.assertEqual(e.observe(), Press("hard", 282).observe())
        with self.assertRaises(RuntimeError):
            e.result()
        r = finish(e)
        r["packed"].clear()
        self.assertNotEqual(e.result()["packed"], [])

    def test_timeout_after_packing(self):
        e = Press("easy", 52)
        while (act := choose(e.observe()))["op"] != "close":
            e.step(act)
        while e.observe()["actions"]:
            e.step({"op": "idle"})
        r = e.result()
        self.assertEqual(r["score"], 0)
        self.assertGreater(r["contribution"], 0)
        self.assertFalse(r["complete"])
        self.assertEqual(e.observe()["phase"], "timeout")

    def test_outside_replay(self):
        s = make_shift("medium", 19)
        for events in [
            (("start", None, None),),
            (("close", None, None),),
            (("print", s.current[0].code, s.current[0].rev),),
            (("check", "X", 1),),
        ]:
            with self.assertRaises(ValueError):
                audit(s, events)
            self.assertFalse(audit(s, events, strict=False)["pass"])

    def test_invalid_json(self):
        for raw in [
            '{"op":"idle","op":"close"}',
            '{"x":NaN}',
            '{"op":"start"}' * 100,
            "null",
            "[]]",
        ]:
            self.assertIsNone(parse_action(raw))

    def test_transport(self):
        with subprocess.Popen(
            [sys.executable, "-B", "-m", "pressroom.run", "stdio", "--seed", "981"],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as p:
            while True:
                state = json.loads(p.stdout.readline())
                if state["done"]:
                    self.assertTrue(state["info"]["receipt"]["pass"])
                    break
                print(
                    json.dumps(choose(state["observation"])), file=p.stdin, flush=True
                )
            self.assertEqual(p.wait(timeout=4), 0)


if __name__ == "__main__":
    unittest.main()
