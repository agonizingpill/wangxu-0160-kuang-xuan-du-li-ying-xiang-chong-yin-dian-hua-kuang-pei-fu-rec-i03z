# 框选 · 独立影像冲印店画框配幅推荐

石堤冲印社给顾客实测相纸和画框槽口。尾台量尺确认后，接单员标记人脸或题名等不可裁区域，系统在当前可售框批里给出裁边和卡纸宽度，装框员复核凭证后领用库存。

## 工作台命令

| 操作 | HTTP / CLI 命令 | 主输入 | 结果字段 |
|---|---|---|---|
| 实际冲印成品 | `finished-print` | order_ref, actual_width_mm, actual_height_mm, coated_surface, measure_station | orientation, area_sq_mm |
| 不可覆盖和裁除区域 | `keep-zone` | left_bp, top_bp, right_bp, bottom_bp, subject | zone_width_mm, zone_height_mm |
| 画框规格与内槽 | `frame-profile` | sku, visible_width_mm, visible_height_mm, bed_width_mm, bed_height_mm, finish, allow_turn, price_cents | rebate_width_mm, rebate_height_mm, sku_mark |
| 库存批与验收损耗 | `frame-stock` | lot_sku, bin_code, counted, damaged, on_sale | usable_units, storage_lane |
| 客订配幅留边确认 | `fitting-brief` | margin_mm, mat_limit_mm, crop_limit_bp, copies, allow_rotation | required_opening_width, required_opening_height |

首次启动需要 Python 3.11.2，无需安装依赖。数据库默认写到 `data/service.sqlite3`。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app wall-demo
python3 -m app commands --role operator
python3 -m app call inspect-fitting-brief --body '{"ref": "fit-coast"}' 
python3 -m unittest
pytest -q
docker compose up -d --build --wait
```

HTTP 的 `POST /session` 接收 `role` 与 `password`，业务指令由 `POST /commands/<命令>` 执行。观测、操作、管理角色的本地开发密码依次为 `viewer-demo`、`operator-demo`、`admin-demo`。

每个业务命令都有 `inspect-`、`history-`、`withdraw-` 和 `list-` 对应入口。首次登记使用 0 版；更新携带 `expected_revision`。查询会逐层核对发布或撤回记录。只有管理角色可撤回记录，历史读取限于操作和管理角色。

运行说明见 [HTTP 命令](docs/http.md)、[持久化](docs/persistence.md)、[业务操作](docs/workflow.md)。采用 MIT 许可证。


## 在线接口

计算实测成品/内槽/可见开窗在整数毫米下的可行裁边。保留区坐标向外取整，裁切和遮盖各算一份，支持可转框及卡纸限宽。按有效损失、加卡纸总宽、比例差和价格排序。

```sh
python3 -m app call recommend-frame-fit --body '{"fitting": "fit-coast", "finish": "oak"}'
```

确认数据的在线传播时，查询 `inspect-fitting` 可读取持久化回执。

## 展墙装裱 · 32 挂位配幅单与实裁台账

一面展墙 32 幅照片分四段、每段八幅；照片宽 200mm、框窗宽 203mm，左右留边为整毫米的
1mm 与 2mm。`domain/wall_mat.py` 在“每段宽窄幅数差 ≤2、半截四幅 2:2、整墙左右卡纸
总宽相等、换向翻尺最少”的约束下，给出典范配幅：每段重复回文模板 `RRLLLLRR`
（宽右、宽右、宽左、宽左、宽左、宽左、宽右、宽右），全程仅 8 次换向，整墙左右各 48mm。
第一幅裁反时，`wall-cut-receipt` 按回执号幂等登账，`inspect-wall-cut` 凭墙号+挂位号
对照原定与实际，`wall-cut-handover` 逐号标明是否真的下过刀。

完整 32 行定单、最优性证明与事故对账见 [展墙配幅说明](docs/wall-mat.md)，
机器可读底稿见 `fixtures/wall-mat-orders.json`。

```sh
python3 -m app wall-demo                                   # 回放开单→第一幅裁反→重试→交班
python3 -m app call inspect-wall-mat --body '{"wall_id":"wall-exhibition-01"}'
python3 -m app call wall-cut-receipt --role operator \
  --body '{"wall_id":"wall-exhibition-01","position_no":1,"actual_wide_side":"left","receipt_ref":"RCV-0001"}'
python3 -m app call inspect-wall-cut --body '{"wall_id":"wall-exhibition-01","position_no":1}'
python3 -m app call wall-cut-handover --body '{"wall_id":"wall-exhibition-01"}'
```

批量配幅接口一趟返回 32 张单，本机经调度入口中位约 7–10ms、经 HTTP 中位约 9.5ms，
满足一趟不超过 40 毫秒；`tests/test_wall_mat.py` 含 18 个契约、台账、幂等、权限、
性能与 HTTP 端到端用例。
