"""达标循环骨架：判定器与循环解耦，预算必带。零第三方依赖。

设计前提（写在最前面，因为决定了整个结构）：

  循环本身不难，难的是「达标」由谁判。
  所以这里把判定器做成外部注入的接口，循环只管调度和预算，
  完全不知道「达标」是怎么判的。

  换判定器不用动循环——这是这个骨架存在的全部理由。

三个必备件（缺一个就不成立）：
  1. 判定器   —— 判断这一轮达不达标
  2. 反馈     —— 告诉下一轮哪里不对（没有它，重跑一遍还是同样的错）
  3. 预算     —— 轮数/成本/时间上限（没有它就是死循环）

一个刻意的设计：**判定结果分三档可靠度**。
  DETERMINISTIC 机器可验证  → 可全自动
  RULE          规则阈值    → 要人先定线
  SUBJECTIVE    主观质量    → 必须留人
第三档如果硬做成自动循环，模型会给自己打高分，循环看起来在跑，实际空转。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class Reliability(Enum):
    """判定器的可靠度。这个不是给循环用的，是给人看的。"""
    DETERMINISTIC = "机器可验证"     # 结构化输出、有客观对错
    RULE = "规则阈值"                # 有明确业务线，但线是人定的
    SUBJECTIVE = "主观质量"          # 只能人判，或必须抽检


class Verdict(Enum):
    PASS = "达标"
    FAIL = "不达标"
    UNSURE = "判定不了"              # 判定器自己不确定，应转人工


@dataclass
class JudgeResult:
    verdict: Verdict
    score: Optional[float] = None
    # 反馈给下一轮的具体信息。空字符串等于没有反馈。
    feedback: str = ""
    detail: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Judge:
    """判定器。

    fn: 接收 (attempt_output, context) 返回 JudgeResult
    reliability: 可靠度，决定循环是否敢自动重试
    """
    fn: Callable[[Any, Dict[str, Any]], JudgeResult]
    reliability: Reliability
    name: str = "unnamed"

    def __call__(self, output: Any, ctx: Dict[str, Any]) -> JudgeResult:
        return self.fn(output, ctx)


@dataclass
class Budget:
    """预算。三个上限都设，不要只设一个。

    ★ 语义要说清：max_rounds 指**总轮数上限**（含首轮），不是"重试次数"。
    之前实现里它在轮末检查，导致 max_rounds=3 实际跑了 4 轮；
    现在改成轮首检查，语义与名字一致。要"最多重试 N 次"请传 max_rounds=N+1。
    """
    max_rounds: int = 3
    max_cost: float = 1.0
    max_seconds: float = 60.0

    def exceeded(self, rounds: int, cost: float, elapsed: float) -> Optional[str]:
        """rounds 传的是「已完成的轮数」。因为检查发生在开始新一轮之前，
        所以用 >=：已完成 3 轮、上限 3 轮 → 不该再开第 4 轮。"""
        if rounds >= self.max_rounds:
            return f"轮数达上限（已完成 {rounds} / 上限 {self.max_rounds}）"
        if cost > self.max_cost:
            return f"成本超限（{cost:.2f} > {self.max_cost:.2f}）"
        if elapsed > self.max_seconds:
            return f"时间超限（{elapsed:.1f}s > {self.max_seconds:.0f}s）"
        return None


@dataclass
class Round:
    index: int
    output: Any
    verdict: Verdict
    score: Optional[float]
    feedback: str
    cost: float


@dataclass
class LoopResult:
    passed: bool
    rounds: List[Round]
    reason: str                # 为什么停
    best: Optional[Round]      # 最好的一轮（未达标时也返回，诚实一点）
    needs_human: bool          # 是否建议转人工


def run(
    produce: Callable[[Optional[str], int], Any],
    judge: Judge,
    budget: Optional[Budget] = None,
    context: Optional[Dict[str, Any]] = None,
    on_round: Optional[Callable[[Round], None]] = None,
    cost_of: Optional[Callable[[Any], float]] = None,
) -> LoopResult:
    """跑一个达标循环。

    produce(feedback, round_index) -> 本轮产出
        feedback 是上一轮的判定反馈；第一轮传 None。
        这一点很重要：**没有反馈的重跑等于重复。**
    judge(output, context) -> JudgeResult
    """
    budget = budget or Budget()
    context = context or {}
    cost_of = cost_of or (lambda _: 0.0)

    rounds: List[Round] = []
    feedback: Optional[str] = None
    total_cost = 0.0
    started = time.monotonic()

    # 主观判定的可靠度最低，循环不该在无人值守时重试它
    if judge.reliability is Reliability.SUBJECTIVE:
        ctx_note = "（主观判定：建议首轮后即转人工抽检，不要自动重试）"
    else:
        ctx_note = ""

    while True:
        idx = len(rounds) + 1

        # ★ 预算检查必须在开始新一轮之前做。
        #   之前放在每轮跑完之后，导致 max_rounds=3 实际跑了 4 轮——
        #   多跑一轮就多一次真实调用、多一份成本。
        over = budget.exceeded(len(rounds), total_cost, time.monotonic() - started)
        if over:
            best = max(rounds, key=lambda x: x.score or 0.0) if rounds else None
            return LoopResult(False, rounds, f"{over}，停止（返回最好的一轮）", best, True)

        output = produce(feedback, idx)
        cost = cost_of(output)
        total_cost += cost

        jr = judge(output, context)
        r = Round(index=idx, output=output, verdict=jr.verdict,
                  score=jr.score, feedback=jr.feedback, cost=cost)
        rounds.append(r)
        if on_round:
            on_round(r)

        if jr.verdict is Verdict.PASS:
            best = max(rounds, key=lambda x: x.score or 0.0)
            return LoopResult(True, rounds, f"第 {idx} 轮达标{ctx_note}", best, False)

        if jr.verdict is Verdict.UNSURE:
            best = max(rounds, key=lambda x: x.score or 0.0)
            return LoopResult(False, rounds, f"第 {idx} 轮判定器不确定，转人工{ctx_note}", best, True)

        # 主观判定：不自动重试，直接交人
        if judge.reliability is Reliability.SUBJECTIVE:
            best = max(rounds, key=lambda x: x.score or 0.0)
            return LoopResult(False, rounds,
                              f"第 {idx} 轮不达标；主观判定不自动重试，转人工{ctx_note}",
                              best, True)

        if not jr.feedback.strip():
            # 没有反馈就重跑 = 重复同样的错。宁可停下。
            best = max(rounds, key=lambda x: x.score or 0.0)
            return LoopResult(False, rounds,
                              f"第 {idx} 轮不达标但判定器没给反馈；重跑无意义，转人工",
                              best, True)

        feedback = jr.feedback
