# 请求字段和参照关系

- `finished-print` 读取 order_ref, actual_width_mm, actual_height_mm, coated_surface, measure_station，关联 无外部记录。示例请求 `{"ref": "print-coast", "order_ref": "CST-082", "actual_width_mm": 200, "actual_height_mm": 300, "coated_surface": "lustre", "measure_station": "尾台尺规"}`。
- `keep-zone` 读取 left_bp, top_bp, right_bp, bottom_bp, subject，关联 print_runs。示例请求 `{"ref": "zone-coast", "left_bp": 1500, "top_bp": 2000, "right_bp": 8500, "bottom_bp": 8500, "subject": "两人和右下日期", "print_runs": "print-coast"}`。
- `frame-profile` 读取 sku, visible_width_mm, visible_height_mm, bed_width_mm, bed_height_mm, finish, allow_turn, price_cents，关联 无外部记录。示例请求 `{"ref": "profile-timber", "sku": "TIMBER-2030", "visible_width_mm": 192, "visible_height_mm": 282, "bed_width_mm": 198, "bed_height_mm": 292, "finish": "oak", "allow_turn": true, "price_cents": 11900}`。
- `frame-stock` 读取 lot_sku, bin_code, counted, damaged, on_sale，关联 frames。示例请求 `{"ref": "stock-timber", "lot_sku": "TIMBER-2030", "bin_code": "B-02", "counted": 3, "damaged": 1, "on_sale": true, "frames": "profile-timber"}`。
- `fitting-brief` 读取 margin_mm, mat_limit_mm, crop_limit_bp, copies, allow_rotation，关联 protect_zones。示例请求 `{"ref": "fit-coast", "margin_mm": 5, "mat_limit_mm": 20, "crop_limit_bp": 1300, "copies": 1, "allow_rotation": true, "protect_zones": "zone-coast"}`。

## 展墙配幅与实裁台账（wall_mat）

固定工艺：照片 200×300mm、框窗 203×300mm，左右留边 1mm/2mm；墙号下 32 个挂位号，分四段每段八幅。种子墙号 `wall-exhibition-01`。

- `wall-mat-plan`（别名 `wall-layout`，operator/admin）读取 wall_id（1–80 字符）、可选 `start_wide_side`（`right` 默认 / `left`）、可选 `source`；返回 32 行 `lines`（position_no, segment_no, wide_side=`left|right`, wide_side_label, left_cut_mm, right_cut_mm, flip_before）、`pattern`、`flip_count`=8、`minimum_flips`=8、`left_total_mm`=48、`right_total_mm`=48、`segments` 与 `summary.constraints_ok`；同墙号同模板重试幂等（`idempotent=true`），换模板返回 409 `plan_exists`。
- `inspect-wall-mat`（别名 `wall-mat-sheet`、`inspect-wall-layout`，全部角色）读取 wall_id，一趟返回整墙 32 张单与核对汇总，并带 `cut_count`。
- `inspect-wall-position`（别名 `inspect-wall-order`，全部角色）读取 wall_id、position_no（1–32），返回单张配幅行与墙总宽。
- `list-wall-mats` 读取 after（墙号游标）、limit（1–100，默认 25）。
- `wall-cut-receipt`（别名 `cut-record`，operator/admin）读取 wall_id、position_no（1–32）、`actual_wide_side`（`left|right`）、`receipt_ref`（1–80，业务幂等键）、可选 source；返回 `planned`、`actual`、`reversed`、`cut_status`（`cut_as_ordered|cut_reversed`）、`replayed`。同回执号同内容重试返回原记录；同挂位号不同回执号返回 409 `already_cut`；同回执号不同内容返回 409 `receipt_conflict`。
- `inspect-wall-cut`（别名 `inspect-cut-record`，全部角色）读取 wall_id、position_no；未下刀返回 `cut_status="not_cut"`、`actual=null`。
- `list-wall-cuts` 读取可选 wall_id、limit（1–200），返回回执列表及 `reversed`。
- `wall-cut-handover`（别名 `cut-handover`，全部角色）读取 wall_id；返回 `cut_count`、`distinct_cut_positions`、`cut_positions`、`uncut_positions`、`all_cut`、逐号 `lines[].cut`，`by_segment`（实裁左右宽幅数与 `actual_within_segment_rule`）、`reconciliation`（定单口径约束、台账覆盖、实裁段规则、`reversed_positions`）和 `plan`/`actual` 双口径总宽。

完整定单与情景对账见 [wall-mat.md](wall-mat.md)。
