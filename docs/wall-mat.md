# 展墙装裱 · 32 挂位配幅单与实裁回执台账

一面展墙接活：32 幅照片按挂位号分四段、每段八幅。照片与框窗高均为 300mm；照片宽
200mm，店里有货的框窗宽 203mm。裁台用整毫米卡纸，每幅左右分担 1mm 与 2mm
（`200 + 1 + 2 = 203`，两边都装得下）。本文给出每个挂位号的左右裁宽、最少翻尺方案，
以及第一幅裁反后的实裁台账与交班核对。

机器可读底稿：[`fixtures/wall-mat-orders.json`](../fixtures/wall-mat-orders.json)；
领域实现：[`domain/wall_mat.py`](../domain/wall_mat.py)；测试：
[`tests/test_wall_mat.py`](../tests/test_wall_mat.py)。

## 结论

- 每段采用同一条回文模板（按挂位号从左到右）：**宽右、宽右、宽左、宽左、宽左、宽左、宽右、宽右**，
  记作 `RRLLLLRR`（R = 2mm 宽边在右，即左裁 1 / 右裁 2；L = 2mm 宽边在左，即左裁 2 / 右裁 1）。
- 四段重复同一模板，段界 `R…R | R…R` 同向衔接，**整墙序列为
  `RRLLLLRRRRLLLLRRRRLLLLRRRRLLLLRR`，本身左右对称**。
- 全墙宽边在右 16 幅、宽边在左 16 幅；**左右卡纸总宽各 48mm，整墙相等**。
- 每段都是 4 宽左 / 4 宽右（幅数差 0 ≤ 2）；每段前四幅 `RRLL`、后四幅 `LLRR`，
  半截挂出时也是 2:2。
- 师傅按挂位号挨张裁，全程只需 **8 次换向翻靠尺**，换向发生在第
  **3、7、11、15、19、23、27、31** 幅下刀前。这是满足全部条件的全局最小值
  （精确枚举 + 动态规划核验：最优序列共 38 条，本方案是其中最规整的一条）。
- 选右起模板而不是左起镜像 `LLRRRRLL`×4：它与开单时“多出来的 1mm 张张都在右边”
  的既有默认方向一致，第 1 挂位原定就是宽边在右，裁台靠尺初始状态无需先翻一次。

## 32 张配幅单（逐号定稿）

“换向翻尺”列表示该幅相对上一挂位宽边方向发生变化、需要停手翻靠尺（第 1 幅无前置方向）。

| 挂位号 | 段 | 宽边方向 | 左裁 mm | 右裁 mm | 换向翻尺 |
|---:|---:|:---|---:|---:|:---|
|  1 | 1 | 宽边在右 | 1 | 2 | — |
|  2 | 1 | 宽边在右 | 1 | 2 | — |
|  3 | 1 | 宽边在左 | 2 | 1 | 是 |
|  4 | 1 | 宽边在左 | 2 | 1 | — |
|  5 | 1 | 宽边在左 | 2 | 1 | — |
|  6 | 1 | 宽边在左 | 2 | 1 | — |
|  7 | 1 | 宽边在右 | 1 | 2 | 是 |
|  8 | 1 | 宽边在右 | 1 | 2 | — |
|  9 | 2 | 宽边在右 | 1 | 2 | — |
| 10 | 2 | 宽边在右 | 1 | 2 | — |
| 11 | 2 | 宽边在左 | 2 | 1 | 是 |
| 12 | 2 | 宽边在左 | 2 | 1 | — |
| 13 | 2 | 宽边在左 | 2 | 1 | — |
| 14 | 2 | 宽边在左 | 2 | 1 | — |
| 15 | 2 | 宽边在右 | 1 | 2 | 是 |
| 16 | 2 | 宽边在右 | 1 | 2 | — |
| 17 | 3 | 宽边在右 | 1 | 2 | — |
| 18 | 3 | 宽边在右 | 1 | 2 | — |
| 19 | 3 | 宽边在左 | 2 | 1 | 是 |
| 20 | 3 | 宽边在左 | 2 | 1 | — |
| 21 | 3 | 宽边在左 | 2 | 1 | — |
| 22 | 3 | 宽边在左 | 2 | 1 | — |
| 23 | 3 | 宽边在右 | 1 | 2 | 是 |
| 24 | 3 | 宽边在右 | 1 | 2 | — |
| 25 | 4 | 宽边在右 | 1 | 2 | — |
| 26 | 4 | 宽边在右 | 1 | 2 | — |
| 27 | 4 | 宽边在左 | 2 | 1 | 是 |
| 28 | 4 | 宽边在左 | 2 | 1 | — |
| 29 | 4 | 宽边在左 | 2 | 1 | — |
| 30 | 4 | 宽边在左 | 2 | 1 | — |
| 31 | 4 | 宽边在右 | 1 | 2 | 是 |
| 32 | 4 | 宽边在右 | 1 | 2 | — |

每幅左右宽度之和都是 3mm，恰好补齐 `203 − 200`；高度方向照片与框窗同为 300mm，不另留余量。

## 分段核对

| 段 | 挂位号 | 段内模板 | 宽左幅数 | 宽右幅数 | 幅数差 | 前四幅（半截） | 后四幅 | 段内换向 |
|---:|:---|:---|---:|---:|---:|:---|:---|---:|
| 1 | 1–8 | `RRLLLLRR` | 4 | 4 | 0 | `RRLL`（2:2） | `LLRR`（2:2） | 2 |
| 2 | 9–16 | `RRLLLLRR` | 4 | 4 | 0 | `RRLL`（2:2） | `LLRR`（2:2） | 2 |
| 3 | 17–24 | `RRLLLLRR` | 4 | 4 | 0 | `RRLL`（2:2） | `LLRR`（2:2） | 2 |
| 4 | 25–32 | `RRLLLLRR` | 4 | 4 | 0 | `RRLL`（2:2） | `LLRR`（2:2） | 2 |

整墙：宽左 16 幅 ×2mm + 宽右 16 幅 ×1mm = **左卡纸总宽 48mm**；
宽右 16 幅 ×2mm + 宽左 16 幅 ×1mm = **右卡纸总宽 48mm**。

## 为什么 8 次换向是最少

把每幅方向记为 L/R。约束等价于：

1. 每段 8 幅中两侧幅数 ∈ {3,4,5}（差 ≤2）；
2. 每段前 4 幅必须 2L2R（半截匀称）；
3. 四段合计恰好 16L16R（总宽相等）；
4. 目标是相邻挂位方向不同的次数最少（跨段界同样计数）。

**下界**：若一段内部只有 0 或 1 次换向，该段至多是两个连续方向块
`O^a T^(8−a)`。幅数差规则要求块长 `a ∈ {3,4,5}`；此时前四幅必为
`OOOO`（a≥4）或 `OOOT`（a=3），都不是 2:2，与半截匀称矛盾。
所以每段至少 2 次段内换向，四段合计至少 8 次；段界换向只会增加。
本方案每段恰有 2 次段内换向，且三个段界都同向衔接（0 次界上换向），达到下界 8。
`wall_mat.optimum()` 对全部 84 个合法段模板做动态规划，核验最小换向数就是 8、
达到该值的整墙序列共 38 条；上表方案是其中唯一“四段完全相同回文模板 + 整墙回文 +
沿用右宽默认起步”的解。

## 第一幅裁反的实裁对账

第一幅（挂位号 1）下刀时把宽边裁反，其余 31 幅未动；晚到的实裁记录登回后，
系统按 **墙号 `wall-exhibition-01` + 挂位号 `1`** 同时保留原定与实际：

| 挂位 | 原定（配幅单） | 实际（实裁回执） | 结论 |
|---:|:---|:---|:---|
| 1 | 宽边在右：左裁 1 / 右裁 2 | 宽边在左：左裁 2 / 右裁 1 | `cut_reversed`（裁反） |
| 2–32 | 按上表 | 照单裁，实际与原定一致 | `cut_as_ordered` |

32 条实裁全部登回后的对账结果：

- 第一段实际为 5 幅宽左 / 3 幅宽右，幅数差 2，**仍是规则允许的最大差，段约束合得上**；
  第二至四段保持 4:4。
- 配幅单口径的整墙左右总宽仍是 48/48（定单没有被改写，“原定”可查）。
- 实裁口径因第一幅反转变为左 49mm / 右 47mm：台账如实报告 `totals_balanced=false`
  并保留 `reversed=true` 标记，不把事故掩盖成平衡；是否重裁第一幅由店方按凭证决定。
- 回执以 `receipt_ref` 为业务幂等键：同一回执号相同内容重试只返回原记录
  （`replayed=true`），交班统计的 `cut_count` 始终等于不同挂位号数；
  同一挂位号用新回执号重复登记会被拒（`already_cut`），同一回执号换内容会被拒
  （`receipt_conflict`）。调度层另支持 HTTP `Idempotency-Key` / CLI `--request-key`
  去重。
- 交班报告 `wall-cut-handover` 逐号给出 `cut: true/false` 与 `cut_positions`，
  交班时能分清 32 幅里哪一幅真的下过刀；事故只发生在第 1 幅时，报告即为
  `cut_count=1, cut_positions=[1]`。报告顶层 `reconciliation` 块同时给出：定单口径
  约束是否仍全部成立（`order_sheet_constraints_ok`）、台账是否覆盖全部挂位、
  实裁各段幅数差是否仍 ≤2、以及 `reversed_positions=[1]`。

可直接重放整个情景（临时库，不碰正式数据）：

```sh
python3 -m app wall-demo
```

## 配幅接口与 40 毫秒

柜台“逐号查这 32 张单”的一趟批量接口是 `inspect-wall-mat`（别名
`wall-mat-sheet` / `inspect-wall-layout`），一次返回 32 行定单、分段汇总、
整墙 totals 与约束核验；单号查询用 `inspect-wall-position`（别名
`inspect-wall-order`），入参 `wall_id` + `position_no`。

实测（本机，SQLite + 每次调用独立连接并写审计事件）：批量一趟中位约 7–10ms、
51 次采样最大约 23ms；真实 HTTP 经登录令牌调用中位约 9.5ms、最大约 10ms，
均优于 **40ms** 预算。性能有测试守护：
`tests/test_wall_mat.py::WallInterfaceDispatchTests::test_batch_interface_returns_32_orders_in_one_pass_under_40ms`。

## 命令一览（均已注册到 `domain/commands.py`，HTTP 走 `POST /commands/<命令>`）

| 命令 | 角色 | 主输入 | 结果要点 |
|---|---|---|---|
| `wall-mat-plan`（别名 `wall-layout`） | operator/admin | `wall_id`，可选 `start_wide_side` | 下发/幂等取回 32 行配幅单与最优性核对 |
| `inspect-wall-mat`（别名 `wall-mat-sheet`、`inspect-wall-layout`） | 全部 | `wall_id` | 一趟返回 32 单 + 段/墙汇总 + `cut_count` |
| `inspect-wall-position`（别名 `inspect-wall-order`） | 全部 | `wall_id`, `position_no` | 单个挂位的左右裁宽 |
| `list-wall-mats` | 全部 | `after`, `limit` | 已开展墙配幅单分页 |
| `wall-cut-receipt`（别名 `cut-record`） | operator/admin | `wall_id`, `position_no`, `actual_wide_side`, `receipt_ref` | 登实裁；幂等重试；返回原定/实际/`reversed` |
| `inspect-wall-cut`（别名 `inspect-cut-record`） | 全部 | `wall_id`, `position_no` | 凭墙号+挂位号查原定与实际 |
| `list-wall-cuts` | 全部 | 可选 `wall_id`, `limit` | 实裁回执列表及反向标记 |
| `wall-cut-handover`（别名 `cut-handover`） | 全部 | `wall_id` | 交班：逐号是否下刀、切段计数、计划/实裁双口径汇总 |

CLI 示例（先 `python3 -m app seed` 会自动下发墙号 `wall-exhibition-01` 的本方案）：

```sh
python3 -m app call inspect-wall-mat --body '{"wall_id":"wall-exhibition-01"}'
python3 -m app call inspect-wall-position --body '{"wall_id":"wall-exhibition-01","position_no":1}'
python3 -m app call wall-cut-receipt --role operator \
  --body '{"wall_id":"wall-exhibition-01","position_no":1,"actual_wide_side":"left","receipt_ref":"RCV-WALL01-0001"}'
python3 -m app call inspect-wall-cut --body '{"wall_id":"wall-exhibition-01","position_no":1}'
python3 -m app call wall-cut-handover --body '{"wall_id":"wall-exhibition-01"}'
```

HTTP 示例：`POST /session` 取令牌后，`POST /commands/wall-cut-receipt` 带
`Authorization: Bearer <token>`，重试同一回执时可带 `Idempotency-Key` 头。
表结构见 [`domain/migrations/060_wall_mat.sql`](../domain/migrations/060_wall_mat.sql)。

## 验证

```sh
python3 -m unittest tests.test_wall_mat -v   # 18 个新用例
python3 -m unittest discover -q               # 全套 61 个用例
pytest -q                                    # 同样 61 passed
python3 -m app wall-demo                     # 题目情景完整回放 JSON
```
