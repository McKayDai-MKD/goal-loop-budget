"""达标循环骨架的行为测试。零依赖。"""

from __future__ import annotations

import sys
import unittest

sys.path.insert(0, ".")

from goalloop.core import Budget, Judge, JudgeResult, Reliability, Verdict, run


def mk_judge(fn, rel=Reliability.DETERMINISTIC):
    return Judge(fn, rel, "test")


class TestConvergence(unittest.TestCase):
    def test_passes_first_round(self):
        j = mk_judge(lambda o, c: JudgeResult(Verdict.PASS, 1.0))
        res = run(lambda fb, i: "ok", j)
        self.assertTrue(res.passed)
        self.assertEqual(len(res.rounds), 1)

    def test_passes_second_round_with_feedback(self):
        def judge_fn(output, ctx):
            if output != "fixed":
                return JudgeResult(Verdict.FAIL, 0.3, feedback="改成 fixed")
            return JudgeResult(Verdict.PASS, 1.0)

        def produce(fb, idx):
            return "fixed" if fb else "broken"

        res = run(produce, mk_judge(judge_fn))
        self.assertTrue(res.passed)
        self.assertEqual(len(res.rounds), 2)

    def test_feedback_reaches_producer(self):
        """反馈必须真的传给第二轮，否则循环只是重复。"""
        seen = []

        def produce(fb, idx):
            seen.append(fb)
            return "x"

        def judge_fn(o, c):
            return JudgeResult(Verdict.FAIL, 0.1, feedback="用这个方法") if o == "x" else \
                JudgeResult(Verdict.PASS, 1.0)

        run(produce, mk_judge(judge_fn), Budget(max_rounds=2))
        self.assertIsNone(seen[0])          # 第一轮没有反馈
        self.assertEqual(seen[1], "用这个方法")


class TestStops(unittest.TestCase):
    def test_subjective_stops_after_first(self):
        j = mk_judge(lambda o, c: JudgeResult(Verdict.FAIL, 0.8, "再好点"), Reliability.SUBJECTIVE)
        res = run(lambda fb, i: "x", j, Budget(max_rounds=99))
        self.assertFalse(res.passed)
        self.assertTrue(res.needs_human)
        self.assertEqual(len(res.rounds), 1, "主观判定不该自动重试")

    def test_empty_feedback_stops(self):
        j = mk_judge(lambda o, c: JudgeResult(Verdict.FAIL, 0.4, ""))
        res = run(lambda fb, i: "x", j, Budget(max_rounds=99))
        self.assertFalse(res.passed)
        self.assertTrue(res.needs_human)
        self.assertEqual(len(res.rounds), 1, "没有反馈的重跑无意义")

    def test_unsure_goes_to_human(self):
        j = mk_judge(lambda o, c: JudgeResult(Verdict.UNSURE))
        res = run(lambda fb, i: "x", j)
        self.assertTrue(res.needs_human)
        self.assertEqual(len(res.rounds), 1)

    def test_round_budget(self):
        """max_rounds 是总轮数上限（含首轮），跑满就停，不多跑一轮。"""
        calls = {"n": 0}

        def judge_fn(o, c):
            calls["n"] += 1
            return JudgeResult(Verdict.FAIL, 0.5, "继续")

        res = run(lambda fb, i: "x", mk_judge(judge_fn), Budget(max_rounds=3))
        self.assertFalse(res.passed)
        self.assertIn("轮数达上限", res.reason)
        self.assertEqual(len(res.rounds), 3, "不该跑第 4 轮——多一轮就多一次真实调用")
        self.assertEqual(calls["n"], 3)

    def test_cost_budget(self):
        j = mk_judge(lambda o, c: JudgeResult(Verdict.FAIL, 0.5, "继续"))
        res = run(lambda fb, i: "x", j, Budget(max_rounds=99, max_cost=1.5),
                  cost_of=lambda o: 1.0)
        self.assertFalse(res.passed)
        self.assertIn("成本超限", res.reason)

    def test_returns_best_round(self):
        """未达标时也要返回最好的一轮，而不是什么都没有。"""
        scores = [0.2, 0.9, 0.4]
        counter = {"i": 0}

        def judge_fn(o, c):
            s = scores[min(counter["i"], 2)]
            counter["i"] += 1
            return JudgeResult(Verdict.FAIL, s, "继续")

        res = run(lambda fb, i: "x", mk_judge(judge_fn), Budget(max_rounds=3))
        self.assertIsNotNone(res.best)
        self.assertAlmostEqual(res.best.score, 0.9)


class TestBudget(unittest.TestCase):
    def test_exceeded_reports_which(self):
        b = Budget(max_rounds=2, max_cost=1.0, max_seconds=10)
        self.assertIn("轮数", b.exceeded(3, 0, 0))
        self.assertIsNone(b.exceeded(1, 0, 0), "已完成 1 轮、上限 2 轮，应允许继续")
        self.assertIn("成本", b.exceeded(1, 2.0, 0))
        self.assertIn("时间", b.exceeded(1, 0, 20))
        self.assertIsNone(b.exceeded(1, 0.5, 5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
