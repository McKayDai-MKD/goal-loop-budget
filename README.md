# 达标循环：跑完不算完，达标才算完

[![tests](https://github.com/McKayDai-MKD/goal-loop-budget/actions/workflows/tests.yml/badge.svg)](https://github.com/McKayDai-MKD/goal-loop-budget/actions/workflows/tests.yml) [![Python](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](https://github.com/McKayDai-MKD/goal-loop-budget/blob/main/pyproject.toml) [![dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)](https://github.com/McKayDai-MKD/goal-loop-budget) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/McKayDai-MKD/goal-loop-budget/blob/main/LICENSE)

一个**骨架**，不是产品。约 200 行，零第三方依赖。

它要解决的是：流程跑完了，但结果不对，怎么办。

## 核心设计

**判定器和循环解耦。** 循环只管调度、预算和转人工，完全不知道"达标"是怎么判的。

```python
run(produce, judge=Judge(fn, Reliability.DETERMINISTIC), budget=Budget(...))
```

换判定器不用动循环。这是这个骨架存在的全部理由。

## 三个必备件，缺一个就废

| 必备件 | 作用 | 缺了会怎样 |
|---|---|---|
| **判定器** | 判断这一轮达不达标 | 不知道要不要重跑 |
| **反馈** | 告诉下一轮哪里不对 | 重跑一遍还是同样的错 |
| **预算** | 轮数/成本/时间上限 | 死循环，烧钱 |

**最容易被忽略的是"反馈"。** 判定不达标就整轮重跑，但不把"哪里不对"传下去，第二次跑出来还是一样——这不是循环，是重复。

代码里有个刻意的保护：**判定器返回失败但没给反馈时，骨架直接停下转人工**，不浪费下一轮。

## ★判定器分三档可靠度

这是这个骨架最重要的设计。判定标准从哪来，决定了能不能全自动。

| 档次 | 什么时候能用 | 能全自动吗 | 骨架的行为 |
|---|---|---|---|
| `DETERMINISTIC` 机器可验证 | 结构化输出、有客观对错（字段完整、金额对账、代码能否编译） | ✅ | 正常重试 |
| `RULE` 规则阈值 | 有明确业务线（响应超 3s、引用未命中原文） | ⚠️ 要人先定线 | 正常重试 |
| `SUBJECTIVE` 主观质量 | 文案好不好、答案是否有用 | ❌ | **首轮后即转人工，不自动重试** |

第三档如果硬做成自动循环，模型会给自己打高分，循环看起来在跑，实际空转。

这不是猜测。一项 2025 年的基准测试测了 14 个模型：**模型未能发现自身输出中相同错误的平均比例为 64.5%**——而那些错误如果出现在用户输入里，它们本来能发现。

## 四个场景，跑给你看

```bash
python demos/scenarios.py
```

| 场景 | 结果 |
|---|---|
| 机器可验证 + 有具体反馈 | 第 2 轮达标收敛 |
| 主观判定（模型自评文案） | 首轮后转人工，不空转 |
| 判定器只说"不行"不给反馈 | 主动停下，不重复无效重跑 |
| 永远不达标 | 跑满预算上限，返回最好的一轮 |

```bash
python -m unittest discover -s tests -v    # 10 个测试
```

## 预算的语义（踩过一次）

`max_rounds` 是**总轮数上限（含首轮）**，不是"重试次数"。

第一版实现在每轮**跑完之后**才检查预算，导致 `max_rounds=3` 实际跑了 4 轮。
多跑一轮，就多一次真实调用、多一份成本。

现在改成**开始新一轮之前**检查，语义与名字一致。要"最多重试 N 次"请传 `max_rounds=N+1`。

## 它主张什么

1. **判定权不能给生成方**。模型评自己，看不到自己的偏差。
2. **没有反馈的重跑没有意义**。骨架会主动停下，而不是白白烧钱。
3. **预算不是兜底补丁，是收敛失败时的诚实出口**。返回"未达标，这是最好的一版"比无限重试诚实。
4. **主观质量必须留人**。这不是技术不够，是判定标准本身不可机器化。

## 它不主张什么

- 不是完整的多智能体外层循环（这里只有一个执行体）
- 不内置任何 LLM 调用——判定器由你注入，它可以是规则、可以是查询、可以是外部模型
- 不解决"判定标准从哪来"。这是业务问题，代码给不了答案

## 相关

- 配套文章：控制权演进系列 · 第 3 页《循环与达标》

这一组仓库在回答同一件事：**智能体把多少决定权交出去，责任怎么跟上。** 每个仓库只管其中一段，可以单独使用。

| 仓库 | 管哪一段 |
|---|---|
| [`agent-pitfalls`](https://github.com/McKayDai-MKD/agent-pitfalls) | 一定会撞上的故障集：结构化输出、截断、容量预估、并发诊断、状态恢复 |
| [`agent-permission-guard`](https://github.com/McKayDai-MKD/agent-permission-guard) | 流程边界：模型想出来的流程能不能执行（许可校验） |
| [`goal-loop-budget`](https://github.com/McKayDai-MKD/goal-loop-budget)（本仓库） | 什么时候停下来问人：达标循环与预算 |
| [`fsm-replay-limits`](https://github.com/McKayDai-MKD/fsm-replay-limits) | 存档能撑住多少次改动：状态机存档与回放 |
| [`rag-cited`](https://github.com/McKayDai-MKD/rag-cited) | 答案的责任：说得对不对、出处在哪、不知道就说不知道 |
| [`copilot-mcp`](https://github.com/McKayDai-MKD/copilot-mcp) | 数据边界：一次工具调用能看到什么 |


## 许可

MIT

## 适用范围与限制

- **这是骨架，不是产品。** 约 200 行，给的是结构，不是完整实现。
- 判定器只支持两种可靠性等级（确定性 / 主观）。多级置信、加权评分这类需求要自己扩展。
- 预算与重试策略是朴素的计数式，没有做指数退避、没有做跨进程持久化。
- 适合「先确认该不该重试」的阶段；不适合直接承载线上长任务。
