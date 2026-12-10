"""三个场景，演示判定器可靠度对循环行为的影响。

这三个场景不是虚构的，每一个都对应一种真实的生产事故：

  1. 机器可验证 + 有反馈  → 循环收敛，这是正常情况
  2. 主观判定            → 必须转人工，硬做自动循环会空转
  3. 无反馈              → 重跑等于重复同一个错，骨架会主动停下
"""

from __future__ import annotations

import sys

sys.path.insert(0, ".")

from goalloop.core import Budget, Judge, JudgeResult, Reliability, Verdict, run


def show(title: str, res) -> None:
    print(f"\n{'=' * 74}\n{title}\n{'=' * 74}")
    for r in res.rounds:
        fb = f"｜反馈: {r.feedback[:30]}" if r.feedback else ""
        print(f"  第{r.index}轮 {r.verdict.value:<5} score={r.score}{fb}")
    print(f"  → 结果: {'达标' if res.passed else '未达标'}｜停止原因: {res.reason}")
    if res.needs_human:
        print("  → 建议: 转人工")


# ---------------------------------------------------------------- 场景 1
def scenario_deterministic():
    """机器可验证：检查输出是否包含三个必填字段。"""

    def produce(feedback, idx):
        # 第一轮只给两个字段，judge 会指出缺哪个，第二轮补上
        if idx == 1:
            return {"title": "报告", "body": "内容"}
        return {"title": "报告", "body": "内容", "sources": ["a", "b"]}

    def judge_fn(output, ctx):
        required = ["title", "body", "sources"]
        missing = [k for k in required if k not in output]
        if missing:
            # 反馈要具体，只说"不合格"等于没反馈
            return JudgeResult(Verdict.FAIL, 0.5,
                               feedback=f"缺少字段：{'、'.join(missing)}，请补齐")
        return JudgeResult(Verdict.PASS, 1.0)

    j = Judge(judge_fn, Reliability.DETERMINISTIC, "字段完整性")
    res = run(produce, j, Budget(max_rounds=3, max_cost=3.0))
    show("场景 1｜机器可验证 + 有具体反馈 → 正常收敛", res)
    assert res.passed and len(res.rounds) == 2


# ---------------------------------------------------------------- 场景 2
def scenario_subjective():
    """主观判定：让模型评自己的文案，它永远说"还能更好"，循环不收敛。"""

    def produce(feedback, idx):
        return f"文案第{idx}版"

    def judge_fn(output, ctx):
        # 模拟真实的自我评估：分数总在 0.8 附近，就是过不了 0.9
        return JudgeResult(Verdict.FAIL, 0.78 + 0.02 * len(output) % 0.06,
                           feedback="措辞还可以更精炼一些")

    j = Judge(judge_fn, Reliability.SUBJECTIVE, "模型自评文案")
    res = run(produce, j, Budget(max_rounds=10, max_cost=10.0))
    show("场景 2｜主观判定 → 首轮后即转人工，不空转", res)
    assert not res.passed and res.needs_human and len(res.rounds) == 1


# ---------------------------------------------------------------- 场景 3
def scenario_no_feedback():
    """判定器只说"不达标"，不说哪里不对。重跑必然还是同样的错。"""

    def produce(feedback, idx):
        return "同样的产出"

    def judge_fn(output, ctx):
        return JudgeResult(Verdict.FAIL, 0.4, feedback="")   # ← 没有反馈

    j = Judge(judge_fn, Reliability.DETERMINISTIC, "只说不行")
    res = run(produce, j, Budget(max_rounds=5))
    show("场景 3｜无反馈 → 主动停下，不重复无效重跑", res)
    assert not res.passed and len(res.rounds) == 1


# ---------------------------------------------------------------- 场景 4
def scenario_budget():
    """判定器正常，但任务真的做不好。预算兜住。"""

    def produce(feedback, idx):
        return f"尝试{idx}"

    def judge_fn(output, ctx):
        return JudgeResult(Verdict.FAIL, 0.5, feedback=f"{output} 仍然不对，试试别的方法")

    j = Judge(judge_fn, Reliability.DETERMINISTIC, "永远不达标")
    res = run(produce, j, Budget(max_rounds=3, max_cost=10))
    show("场景 4｜上限兜住 → 跑满 3 轮就停，返回最好的一轮", res)
    assert not res.passed and len(res.rounds) == 3   # 上限 3 轮就 3 轮，不多跑


def main():
    print("达标循环骨架 · 四种场景")
    print("判定器与循环解耦；可靠性分三档；预算必带。")
    scenario_deterministic()
    scenario_subjective()
    scenario_no_feedback()
    scenario_budget()
    print(f"\n{'=' * 74}")
    print("结论")
    print("=" * 74)
    print("  机器可验证 + 有反馈   → 循环收敛，这是唯一能全自动的情况")
    print("  主观判定             → 硬做自动循环只会空转，首轮就该交人")
    print("  无反馈               → 重跑等于重复同一个错，骨架主动停")
    print("  预算                 → 是收敛失败时的诚实出口，不是兜底补丁")


if __name__ == "__main__":
    main()
