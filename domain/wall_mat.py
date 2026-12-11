"""展墙装裱 · 32 挂位配幅单与实裁回执台账。

一面展墙 32 幅照片，按挂位号分四段、每段八幅。照片与框窗高均为 300mm，
照片宽 200mm，有货框窗宽 203mm；水平 3mm 余量用整毫米卡纸拆成左右 1mm/2mm，
即每幅恰有一侧宽边（2mm）、另一侧窄边（1mm）。

配幅规则（来自客订确认）：

* 每段挂完 8 幅，宽边在左与宽边在右的幅数差最多 2（即每侧 3/4/5 幅）；
* 整墙 32 幅挂齐，左右两边卡纸总宽相等（各 48mm，即宽边左右各 16 幅）；
* 一段只挂到半截（段内前 4 个挂位）也要匀称，前 4 幅宽边左右各 2；
* 师傅按挂位号挨张裁，宽边方向每变一次就要停手翻靠尺，换向次数最少。

严格满足以上规则时，每段至少需要 2 次段内换向（否则前 4 幅不可能 2:2），
整墙最少 8 次换向。典范解取每段同一条回文模板 ``RRLLLLRR``（R 表示宽边在
右、L 表示宽边在左），四段重复且段界同向衔接，整墙序列本身左右对称；并沿用
开单时“多出的 1mm 张张在右边”的默认方向，使第一挂位原定宽边在右。

实裁记录按 (墙号, 挂位号) 落账：回执号是业务幂等键，同一挂位号至多一条实裁
记录；回执重试原样返回，不重复计数。第一幅被裁反时，台账同时保留“原定”与
“实际”，并给出是否反向。
"""
from functools import lru_cache

from domain.contract import require_int, require_text
from runtime.errors import BusinessError

# ---- 本面展墙的固定工艺参数（整毫米） ---------------------------------------
PHOTO_WIDTH_MM = 200
PHOTO_HEIGHT_MM = 300
WINDOW_WIDTH_MM = 203
NARROW_MM = 1
WIDE_MM = 2
SEGMENT_COUNT = 4
POSITIONS_PER_SEGMENT = 8
HALF_SEGMENT = POSITIONS_PER_SEGMENT // 2
TOTAL_POSITIONS = SEGMENT_COUNT * POSITIONS_PER_SEGMENT  # 32

DEFAULT_WALL_ID = "wall-exhibition-01"

SIDE_LEFT = "left"   # 宽边（2mm）在照片左侧
SIDE_RIGHT = "right"  # 宽边（2mm）在照片右侧
_SIDE_LABEL = {SIDE_LEFT: "宽边在左", SIDE_RIGHT: "宽边在右"}
# 每段的回文模板：两个宽右、四个宽左、两个宽右。
_TEMPLATE_RIGHT_START = "RRLLLLRR"
# 左右镜像（模板本身回文，镜像即 R/L 互换）：两个宽左、四个宽右、两个宽左。
_TEMPLATE_LEFT_START = "LLRRRRLL"
_TIE_BREAK = "minimum_flips; identical palindrome segment repeated; keep the opened default wide side on the right at position 1"


# ---- 纯计算：构造与校验 ------------------------------------------------------
def widths_for(wide_side):
    """返回某宽边方向下的 (左裁宽, 右裁宽)，单位毫米。"""
    if wide_side == SIDE_LEFT:
        return WIDE_MM, NARROW_MM
    if wide_side == SIDE_RIGHT:
        return NARROW_MM, WIDE_MM
    raise BusinessError("wide_side must be 'left' or 'right'", 400, code="invalid_field")


def canonical_lines(start_wide_side=SIDE_RIGHT):
    """生成 32 行典范配幅（按挂位号 1..32 排序）。"""
    if start_wide_side == SIDE_RIGHT:
        template = _TEMPLATE_RIGHT_START
    elif start_wide_side == SIDE_LEFT:
        template = _TEMPLATE_LEFT_START
    else:
        raise BusinessError("start_wide_side must be 'left' or 'right'", 400,
                           code="invalid_field")
    if len(template) != POSITIONS_PER_SEGMENT:
        raise RuntimeError("segment template must be eight positions")
    lines = []
    previous_side = None
    for segment_no in range(1, SEGMENT_COUNT + 1):
        for offset, symbol in enumerate(template):
            position_no = (segment_no - 1) * POSITIONS_PER_SEGMENT + offset + 1
            wide_side = SIDE_RIGHT if symbol == "R" else SIDE_LEFT
            left_cut, right_cut = widths_for(wide_side)
            lines.append({
                "wall_id": None,  # 由持久化层填入
                "position_no": position_no,
                "segment_no": segment_no,
                "wide_side": wide_side,
                "wide_side_label": _SIDE_LABEL[wide_side],
                "left_cut_mm": left_cut,
                "right_cut_mm": right_cut,
                "flip_before": 0 if previous_side is None or previous_side == wide_side else 1,
            })
            previous_side = wide_side
    return lines


def _segment_report(segment_no, segment_lines):
    left_wide = sum(1 for line in segment_lines if line["wide_side"] == SIDE_LEFT)
    right_wide = len(segment_lines) - left_wide
    first_half = segment_lines[:HALF_SEGMENT]
    second_half = segment_lines[HALF_SEGMENT:]

    def half(count_lines):
        left = sum(1 for line in count_lines if line["wide_side"] == SIDE_LEFT)
        right = len(count_lines) - left
        return {
            "positions": [line["position_no"] for line in count_lines],
            "left_wide_count": left,
            "right_wide_count": right,
            "balanced": left == right,
        }

    flips = sum(line["flip_before"] for line in segment_lines)
    gap = abs(left_wide - right_wide)
    return {
        "segment_no": segment_no,
        "position_range": [segment_lines[0]["position_no"], segment_lines[-1]["position_no"]],
        "pattern": "".join("R" if line["wide_side"] == SIDE_RIGHT else "L"
                          for line in segment_lines),
        "left_wide_count": left_wide,
        "right_wide_count": right_wide,
        "count_gap": gap,
        "within_segment_rule": gap <= 2,
        "first_half": half(first_half),
        "second_half": half(second_half),
        "half_balanced": half(first_half)["balanced"] and half(second_half)["balanced"],
        "segment_flips": flips,
    }


def evaluate(lines):
    """对任意配幅序列做全部业务约束核验，返回汇总报告。"""
    ordered = sorted(lines, key=lambda line: line["position_no"])
    if len(ordered) != TOTAL_POSITIONS:
        raise BusinessError("wall layout must contain exactly 32 positions", 400,
                            code="layout_incomplete")
    if [line["position_no"] for line in ordered] != list(range(1, TOTAL_POSITIONS + 1)):
        raise BusinessError("position numbers must be exactly 1..32", 400,
                            code="layout_positions")
    left_total = sum(line["left_cut_mm"] for line in ordered)
    right_total = sum(line["right_cut_mm"] for line in ordered)
    left_wide = sum(1 for line in ordered if line["wide_side"] == SIDE_LEFT)
    right_wide = TOTAL_POSITIONS - left_wide
    flip_count = sum(line["flip_before"] for line in ordered)
    segments = [
        _segment_report(segment_no, [
            line for line in ordered if line["segment_no"] == segment_no
        ])
        for segment_no in range(1, SEGMENT_COUNT + 1)
    ]
    segment_rule_ok = all(item["within_segment_rule"] for item in segments)
    half_rule_ok = all(item["first_half"]["balanced"] for item in segments)
    wall_equal = left_total == right_total
    width_fit = all(
        line["left_cut_mm"] + line["right_cut_mm"] == WINDOW_WIDTH_MM - PHOTO_WIDTH_MM
        for line in ordered
    )
    return {
        "total_positions": TOTAL_POSITIONS,
        "left_wide_count": left_wide,
        "right_wide_count": right_wide,
        "left_total_mm": left_total,
        "right_total_mm": right_total,
        "totals_balanced": wall_equal,
        "width_split_fits_window": width_fit,
        "flip_count": flip_count,
        "segments": segments,
        "segment_rule_ok": segment_rule_ok,
        "half_balance_ok": half_rule_ok,
        "constraints_ok": segment_rule_ok and half_rule_ok and wall_equal and width_fit,
    }


@lru_cache(maxsize=1)
def optimum():
    """精确枚举段模板 + 动态规划，求最小换向次数与最优整墙序列条数。

    段内模板要求：8 幅中宽边左右幅数差 <=2（即每侧 3..5），且前 4 幅 2:2
    （半截匀称）。整墙还要求宽边左右各 16（总宽相等）。返回 (最小换向数, 最优条数)。
    """
    patterns = []
    for bits in _iter_eight():
        right_count = sum(1 for bit in bits if bit == SIDE_RIGHT)
        left_count = POSITIONS_PER_SEGMENT - right_count
        if abs(left_count - right_count) > 2:
            continue
        first_half_right = sum(1 for bit in bits[:HALF_SEGMENT] if bit == SIDE_RIGHT)
        if first_half_right != HALF_SEGMENT // 2:  # 前 4 幅必须 2:2
            continue
        internal = sum(bits[i] != bits[i + 1] for i in range(POSITIONS_PER_SEGMENT - 1))
        signed = 2 * right_count - POSITIONS_PER_SEGMENT  # 段内 R-L，∈ {-2,0,2}
        patterns.append((tuple(bits), signed, internal))

    # 状态：(已完成段数, 段方向差累计, 末位方向) -> (最小换向, 达到该最小值的路径数)
    dp = {(0, 0, None): (0, 1)}
    for _ in range(SEGMENT_COUNT):
        next_dp = {}
        for (done, signed_sum, last), (cost, ways) in dp.items():
            for bits, signed, internal in patterns:
                boundary = 0 if last is None or last == bits[0] else 1
                key = (done + 1, signed_sum + signed, bits[-1])
                candidate = (cost + internal + boundary, ways)
                old = next_dp.get(key)
                if old is None or candidate[0] < old[0]:
                    next_dp[key] = candidate
                elif candidate[0] == old[0]:
                    next_dp[key] = (old[0], old[1] + ways)
        dp = next_dp
    finals = [(cost, ways) for (done, signed_sum, _last), (cost, ways) in dp.items()
              if done == SEGMENT_COUNT and signed_sum == 0]
    minimum = min(cost for cost, _ways in finals)
    count = sum(ways for cost, ways in finals if cost == minimum)
    return minimum, count


def _iter_eight():
    # 延迟导入仅为保持模块顶部轻量；itertools 是标准库。
    from itertools import product
    yield from product((SIDE_LEFT, SIDE_RIGHT), repeat=POSITIONS_PER_SEGMENT)


# ---- 持久化读取 --------------------------------------------------------------
def current_plan(conn, wall_id):
    return conn.execute("SELECT * FROM wall_mat_plans WHERE wall_id=?", (wall_id,)).fetchone()


def _line_rows(conn, wall_id):
    return conn.execute(
        "SELECT * FROM wall_mat_lines WHERE wall_id=? ORDER BY position_no",
        (wall_id,),
    ).fetchall()


def _line_dict(row):
    return {
        "wall_id": row["wall_id"],
        "position_no": row["position_no"],
        "segment_no": row["segment_no"],
        "wide_side": row["wide_side"],
        "wide_side_label": _SIDE_LABEL[row["wide_side"]],
        "left_cut_mm": row["left_cut_mm"],
        "right_cut_mm": row["right_cut_mm"],
        "flip_before": row["flip_before"],
    }


def sheet(conn, body, role):
    """一趟取回整墙 32 张配幅单及全部核对汇总（柜台逐号查的批量接口）。"""
    wall_id = require_text(body, "wall_id", limit=80)
    plan = current_plan(conn, wall_id)
    if plan is None:
        raise BusinessError("Wall mat plan does not exist", 404, code="plan_not_found")
    lines = [_line_dict(row) for row in _line_rows(conn, wall_id)]
    report = evaluate(lines)
    cut_count = conn.execute(
        "SELECT COUNT(*) AS n FROM wall_cut_receipts WHERE wall_id=?", (wall_id,)
    ).fetchone()["n"]
    return {
        "wall_id": wall_id,
        "revision": plan["revision"],
        "status": plan["status"],
        "job": {
            "photo_width_mm": plan["photo_width_mm"],
            "photo_height_mm": plan["photo_height_mm"],
            "window_width_mm": plan["window_width_mm"],
            "narrow_mm": plan["narrow_mm"],
            "wide_mm": plan["wide_mm"],
            "segment_count": plan["segment_count"],
            "positions_per_segment": plan["positions_per_segment"],
            "total_positions": plan["total_positions"],
        },
        "start_wide_side": plan["start_wide_side"],
        "pattern": plan["pattern"],
        "flip_count": plan["flip_count"],
        "minimum_flips": plan["minimum_flips"],
        "optimal": plan["flip_count"] == plan["minimum_flips"],
        "left_total_mm": plan["left_total_mm"],
        "right_total_mm": plan["right_total_mm"],
        "tie_break": plan["tie_break"],
        "source": plan["source"],
        "created_at": plan["created_at"],
        "cut_count": cut_count,
        "summary": report,
        "segments": report["segments"],
        "lines": lines,
    }


def inspect_line(conn, body, role):
    """按墙号 + 挂位号查单张配幅单。"""
    wall_id = require_text(body, "wall_id", limit=80)
    position_no = require_int(body, "position_no", 1, TOTAL_POSITIONS)
    plan = current_plan(conn, wall_id)
    if plan is None:
        raise BusinessError("Wall mat plan does not exist", 404, code="plan_not_found")
    row = conn.execute(
        "SELECT * FROM wall_mat_lines WHERE wall_id=? AND position_no=?",
        (wall_id, position_no),
    ).fetchone()
    if row is None:
        raise BusinessError("Position is not on this wall", 404, code="position_not_on_wall")
    return {"wall_id": wall_id, "line": _line_dict(row),
            "segment_no": row["segment_no"],
            "wall_totals_mm": {"left": plan["left_total_mm"], "right": plan["right_total_mm"]}}


def list_plans(conn, body, role):
    """列出已开的展墙配幅单（分页游标为墙号）。"""
    cursor = require_text(body, "after", limit=80, default="", allow_empty=True)
    maximum = require_int(body, "limit", 1, 100, default=25)
    rows = conn.execute(
        "SELECT wall_id,status,start_wide_side,pattern,flip_count,minimum_flips,"
        "left_total_mm,right_total_mm,created_at FROM wall_mat_plans "
        "WHERE wall_id>? ORDER BY wall_id LIMIT ?",
        (cursor, maximum + 1),
    ).fetchall()
    entries = [dict(row) for row in rows[:maximum]]
    return {"entries": entries, "after": entries[-1]["wall_id"] if len(rows) > maximum else None}


# ---- 开单（下发配幅单） ------------------------------------------------------
def issue(conn, body, role):
    """为一面墙定下 32 个挂位号的左右裁宽；同墙号同模板重试为幂等。"""
    wall_id = require_text(body, "wall_id", limit=80)
    start_wide_side = body.get("start_wide_side", SIDE_RIGHT)
    if start_wide_side not in (SIDE_LEFT, SIDE_RIGHT):
        raise BusinessError("start_wide_side must be 'left' or 'right'", 400,
                           code="invalid_field")
    source = require_text(body, "source", limit=80, default=role)

    existing = current_plan(conn, wall_id)
    if existing is not None:
        if existing["status"] == "withdrawn":
            raise BusinessError("Wall plan is withdrawn", 409, code="withdrawn")
        if existing["start_wide_side"] != start_wide_side:
            raise BusinessError(
                "Wall id already has a different issued template; use the same "
                "start_wide_side or a new wall id",
                409, code="plan_exists",
            )
        result = sheet(conn, {"wall_id": wall_id}, role)
        result["idempotent"] = True
        return result

    lines = canonical_lines(start_wide_side)
    for line in lines:
        line["wall_id"] = wall_id
    report = evaluate(lines)
    if not report["constraints_ok"]:
        raise BusinessError("Canonical layout failed its own constraints", 500,
                            code="layout_invalid")
    minimum_flips, optimal_count = optimum()
    if report["flip_count"] != minimum_flips:
        raise RuntimeError("Canonical layout is not optimal")
    pattern = "".join("R" if line["wide_side"] == SIDE_RIGHT else "L" for line in lines)

    conn.execute(
        "INSERT INTO wall_mat_plans (wall_id,photo_width_mm,photo_height_mm,"
        "window_width_mm,narrow_mm,wide_mm,segment_count,positions_per_segment,"
        "total_positions,start_wide_side,pattern,flip_count,minimum_flips,"
        "left_total_mm,right_total_mm,tie_break,source) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (wall_id, PHOTO_WIDTH_MM, PHOTO_HEIGHT_MM, WINDOW_WIDTH_MM, NARROW_MM, WIDE_MM,
         SEGMENT_COUNT, POSITIONS_PER_SEGMENT, TOTAL_POSITIONS, start_wide_side, pattern,
         report["flip_count"], minimum_flips, report["left_total_mm"],
         report["right_total_mm"], _TIE_BREAK, source),
    )
    conn.executemany(
        "INSERT INTO wall_mat_lines (wall_id,position_no,segment_no,wide_side,"
        "left_cut_mm,right_cut_mm,flip_before) VALUES (?,?,?,?,?,?,?)",
        [(line["wall_id"], line["position_no"], line["segment_no"], line["wide_side"],
          line["left_cut_mm"], line["right_cut_mm"], line["flip_before"]) for line in lines],
    )
    result = sheet(conn, {"wall_id": wall_id}, role)
    result["idempotent"] = False
    result["optimal_sequence_count"] = optimal_count
    return result


# ---- 实裁回执台账 ------------------------------------------------------------
def _receipt_dict(row):
    return {
        "receipt_ref": row["receipt_ref"],
        "wall_id": row["wall_id"],
        "position_no": row["position_no"],
        "actual_wide_side": row["actual_wide_side"],
        "actual_wide_side_label": _SIDE_LABEL[row["actual_wide_side"]],
        "actual_left_cut_mm": row["actual_left_cut_mm"],
        "actual_right_cut_mm": row["actual_right_cut_mm"],
        "source": row["source"],
        "recorded_at": row["recorded_at"],
    }


def _cut_view(conn, receipt, line_row, *, replayed):
    planned_side = line_row["wide_side"]
    actual_side = receipt["actual_wide_side"]
    reversed_cut = actual_side != planned_side
    planned_left, planned_right = widths_for(planned_side)
    return {
        "wall_id": receipt["wall_id"],
        "position_no": receipt["position_no"],
        "segment_no": line_row["segment_no"],
        "receipt_ref": receipt["receipt_ref"],
        "source": receipt["source"],
        "recorded_at": receipt["recorded_at"],
        "replayed": replayed,
        "reversed": reversed_cut,
        "cut_status": "cut_reversed" if reversed_cut else "cut_as_ordered",
        "planned": {
            "wide_side": planned_side,
            "wide_side_label": _SIDE_LABEL[planned_side],
            "left_cut_mm": planned_left,
            "right_cut_mm": planned_right,
        },
        "actual": {
            "wide_side": actual_side,
            "wide_side_label": _SIDE_LABEL[actual_side],
            "left_cut_mm": receipt["actual_left_cut_mm"],
            "right_cut_mm": receipt["actual_right_cut_mm"],
        },
    }


def register_cut(conn, body, role):
    """登记一条实裁回执。

    同一 ``receipt_ref`` 的相同内容重试原样返回（不重复计数）；同一挂位号已有
    实裁记录而回执号不同则拒绝——一幅照片只允许真的下一次刀。
    """
    wall_id = require_text(body, "wall_id", limit=80)
    position_no = require_int(body, "position_no", 1, TOTAL_POSITIONS)
    actual_side = body.get("actual_wide_side")
    if actual_side not in (SIDE_LEFT, SIDE_RIGHT):
        raise BusinessError("actual_wide_side must be 'left' or 'right'", 400,
                           code="invalid_field")
    receipt_ref = require_text(body, "receipt_ref", limit=80)
    source = require_text(body, "source", limit=80, default=role)

    plan = current_plan(conn, wall_id)
    if plan is None:
        raise BusinessError("Wall mat plan does not exist", 404, code="plan_not_found")
    line_row = conn.execute(
        "SELECT * FROM wall_mat_lines WHERE wall_id=? AND position_no=?",
        (wall_id, position_no),
    ).fetchone()
    if line_row is None:
        raise BusinessError("Position is not on this wall", 404, code="position_not_on_wall")

    actual_left, actual_right = widths_for(actual_side)

    same_receipt = conn.execute(
        "SELECT * FROM wall_cut_receipts WHERE receipt_ref=?", (receipt_ref,)
    ).fetchone()
    if same_receipt is not None:
        if (same_receipt["wall_id"] != wall_id
                or same_receipt["position_no"] != position_no
                or same_receipt["actual_wide_side"] != actual_side
                or same_receipt["actual_left_cut_mm"] != actual_left
                or same_receipt["actual_right_cut_mm"] != actual_right):
            raise BusinessError("Receipt ref was already used with different cut content",
                                409, code="receipt_conflict")
        return _cut_view(conn, same_receipt, line_row, replayed=True)

    same_position = conn.execute(
        "SELECT * FROM wall_cut_receipts WHERE wall_id=? AND position_no=?",
        (wall_id, position_no),
    ).fetchone()
    if same_position is not None:
        raise BusinessError(
            "This position already has a cut receipt; one sheet is cut once",
            409, code="already_cut",
        )

    conn.execute(
        "INSERT INTO wall_cut_receipts (receipt_ref,wall_id,position_no,actual_wide_side,"
        "actual_left_cut_mm,actual_right_cut_mm,source) VALUES (?,?,?,?,?,?,?)",
        (receipt_ref, wall_id, position_no, actual_side, actual_left, actual_right, source),
    )
    saved = conn.execute(
        "SELECT * FROM wall_cut_receipts WHERE receipt_ref=?", (receipt_ref,)
    ).fetchone()
    return _cut_view(conn, saved, line_row, replayed=False)


def inspect_cut(conn, body, role):
    """凭墙号 + 挂位号查清原定宽边与实际宽边（未下刀时 actual 为 null）。"""
    wall_id = require_text(body, "wall_id", limit=80)
    position_no = require_int(body, "position_no", 1, TOTAL_POSITIONS)
    plan = current_plan(conn, wall_id)
    if plan is None:
        raise BusinessError("Wall mat plan does not exist", 404, code="plan_not_found")
    line_row = conn.execute(
        "SELECT * FROM wall_mat_lines WHERE wall_id=? AND position_no=?",
        (wall_id, position_no),
    ).fetchone()
    if line_row is None:
        raise BusinessError("Position is not on this wall", 404, code="position_not_on_wall")
    receipt = conn.execute(
        "SELECT * FROM wall_cut_receipts WHERE wall_id=? AND position_no=?",
        (wall_id, position_no),
    ).fetchone()
    if receipt is None:
        planned_left, planned_right = widths_for(line_row["wide_side"])
        return {
            "wall_id": wall_id,
            "position_no": position_no,
            "segment_no": line_row["segment_no"],
            "cut_status": "not_cut",
            "reversed": None,
            "planned": {
                "wide_side": line_row["wide_side"],
                "wide_side_label": _SIDE_LABEL[line_row["wide_side"]],
                "left_cut_mm": planned_left,
                "right_cut_mm": planned_right,
            },
            "actual": None,
        }
    return _cut_view(conn, receipt, line_row, replayed=False)


def list_cuts(conn, body, role):
    """列出实裁回执（可按墙号过滤），附每幅是否与单一致。"""
    wall_id = body.get("wall_id")
    if wall_id is not None:
        wall_id = require_text(body, "wall_id", limit=80)
    maximum = require_int(body, "limit", 1, 200, default=100)
    if wall_id:
        rows = conn.execute(
            "SELECT r.*, l.wide_side AS planned_wide_side, l.segment_no AS segment_no "
            "FROM wall_cut_receipts r JOIN wall_mat_lines l "
            "ON l.wall_id=r.wall_id AND l.position_no=r.position_no "
            "WHERE r.wall_id=? ORDER BY r.position_no LIMIT ?",
            (wall_id, maximum),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT r.*, l.wide_side AS planned_wide_side, l.segment_no AS segment_no "
            "FROM wall_cut_receipts r JOIN wall_mat_lines l "
            "ON l.wall_id=r.wall_id AND l.position_no=r.position_no "
            "ORDER BY r.wall_id, r.position_no LIMIT ?",
            (maximum,),
        ).fetchall()
    entries = []
    for row in rows:
        item = _receipt_dict(row)
        item["segment_no"] = row["segment_no"]
        item["planned_wide_side"] = row["planned_wide_side"]
        item["reversed"] = row["actual_wide_side"] != row["planned_wide_side"]
        entries.append(item)
    return {"entries": entries, "count": len(entries)}


def handover(conn, body, role):
    """交班报告：逐号标明是否真的下过刀，并汇总段/整墙的计划与实裁口径。"""
    wall_id = require_text(body, "wall_id", limit=80)
    plan = current_plan(conn, wall_id)
    if plan is None:
        raise BusinessError("Wall mat plan does not exist", 404, code="plan_not_found")
    lines = [_line_dict(row) for row in _line_rows(conn, wall_id)]
    receipts = {
        row["position_no"]: row
        for row in conn.execute(
            "SELECT * FROM wall_cut_receipts WHERE wall_id=?", (wall_id,)
        ).fetchall()
    }

    report_lines = []
    for line in lines:
        receipt = receipts.get(line["position_no"])
        item = {
            "wall_id": wall_id,
            "position_no": line["position_no"],
            "segment_no": line["segment_no"],
            "planned_wide_side": line["wide_side"],
            "planned_left_cut_mm": line["left_cut_mm"],
            "planned_right_cut_mm": line["right_cut_mm"],
            "cut": receipt is not None,
        }
        if receipt is not None:
            item.update({
                "receipt_ref": receipt["receipt_ref"],
                "actual_wide_side": receipt["actual_wide_side"],
                "actual_left_cut_mm": receipt["actual_left_cut_mm"],
                "actual_right_cut_mm": receipt["actual_right_cut_mm"],
                "reversed": receipt["actual_wide_side"] != line["wide_side"],
                "recorded_at": receipt["recorded_at"],
            })
        report_lines.append(item)

    cut_positions = sorted(receipts)
    uncut_positions = [line["position_no"] for line in lines if line["position_no"] not in receipts]
    by_segment = []
    for segment_no in range(1, SEGMENT_COUNT + 1):
        segment_lines = [item for item in report_lines if item["segment_no"] == segment_no]
        cut_here = [item["position_no"] for item in segment_lines if item["cut"]]
        actual_left_wide = sum(
            1 for item in segment_lines if item.get("actual_wide_side") == SIDE_LEFT
        )
        actual_right_wide = sum(
            1 for item in segment_lines if item.get("actual_wide_side") == SIDE_RIGHT
        )
        cut_here_count = len(cut_here)
        gap = abs(actual_left_wide - actual_right_wide) if cut_here_count else None
        by_segment.append({
            "segment_no": segment_no,
            "total_positions": POSITIONS_PER_SEGMENT,
            "cut_count": cut_here_count,
            "cut_positions": cut_here,
            "uncut_positions": [item["position_no"] for item in segment_lines if not item["cut"]],
            "actual_left_wide_count": actual_left_wide,
            "actual_right_wide_count": actual_right_wide,
            "actual_count_gap": gap,
            "actual_within_segment_rule": None if gap is None else gap <= 2,
        })

    actual_left_total = sum(r["actual_left_cut_mm"] for r in receipts.values())
    actual_right_total = sum(r["actual_right_cut_mm"] for r in receipts.values())
    actual_left_wide = sum(1 for r in receipts.values() if r["actual_wide_side"] == SIDE_LEFT)
    actual_right_wide = len(receipts) - actual_left_wide
    plan_report = evaluate(lines)
    reversed_positions = [item["position_no"] for item in report_lines if item.get("reversed")]
    reconciliation = {
        # 配幅单从未被实裁记录改写：定单口径的段/半截/整墙约束始终成立。
        "order_sheet_constraints_ok": plan_report["constraints_ok"],
        "plan_segment_rule_ok": plan_report["segment_rule_ok"],
        "plan_half_balance_ok": plan_report["half_balance_ok"],
        "plan_wall_totals_balanced": plan_report["totals_balanced"],
        # 台账与 32 个挂位一一对应，重试不产生重复行。
        "ledger_covers_all_positions": len(cut_positions) == TOTAL_POSITIONS,
        "receipt_rows": len(receipts),
        "distinct_cut_positions": len(cut_positions),
        # 实裁口径：已登记各段的幅数差是否仍在“最多差两幅”内。
        "actual_segment_rule_ok": all(
            segment["actual_within_segment_rule"] is not False for segment in by_segment
        ),
        "actual_wall_totals_balanced": actual_left_total == actual_right_total,
        "reversed_positions": reversed_positions,
    }

    return {
        "wall_id": wall_id,
        "total_positions": TOTAL_POSITIONS,
        "receipt_rows": len(receipts),
        "distinct_cut_positions": len(cut_positions),
        "cut_count": len(cut_positions),
        "remaining_count": TOTAL_POSITIONS - len(cut_positions),
        "all_cut": len(cut_positions) == TOTAL_POSITIONS,
        "cut_positions": cut_positions,
        "uncut_positions": uncut_positions,
        "by_segment": by_segment,
        "lines": report_lines,
        "reconciliation": reconciliation,
        "plan": {
            "flip_count": plan["flip_count"],
            "minimum_flips": plan["minimum_flips"],
            "left_total_mm": plan["left_total_mm"],
            "right_total_mm": plan["right_total_mm"],
            "totals_balanced": plan["left_total_mm"] == plan["right_total_mm"],
        },
        "actual": {
            "cut_count": len(receipts),
            "left_wide_count": actual_left_wide,
            "right_wide_count": actual_right_wide,
            "left_total_mm": actual_left_total,
            "right_total_mm": actual_right_total,
            "totals_balanced": actual_left_total == actual_right_total,
            "complete": len(receipts) == TOTAL_POSITIONS,
        },
    }


# ---- 端到端情景回放（供 `python3 -m app wall-demo`） -------------------------
def demo():
    """在临时库里重放题目情景：开单 -> 第一幅裁反 -> 回执重试 -> 其余 31 幅照单。"""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from runtime import storage
    from runtime.errors import BusinessError

    with TemporaryDirectory(prefix="wall-mat-demo-") as directory:
        path = Path(directory) / "wall.sqlite3"
        with storage.transaction(path) as conn:
            plan = issue(conn, {
                "wall_id": DEFAULT_WALL_ID,
                "source": "柜台客订配幅确认",
            }, "operator")
            first_body = {
                "wall_id": DEFAULT_WALL_ID,
                "position_no": 1,
                "actual_wide_side": SIDE_LEFT,  # 原定右宽，师傅裁成左宽
                "receipt_ref": "RCV-WALL01-0001",
                "source": "裁台实裁登记",
            }
            first = register_cut(conn, first_body, "operator")
            retry = register_cut(conn, dict(first_body), "operator")
            lookup = inspect_cut(conn, {
                "wall_id": DEFAULT_WALL_ID, "position_no": 1,
            }, "viewer")
            rest = []
            for line in plan["lines"][1:]:
                rest.append(register_cut(conn, {
                    "wall_id": DEFAULT_WALL_ID,
                    "position_no": line["position_no"],
                    "actual_wide_side": line["wide_side"],
                    "receipt_ref": f"RCV-WALL01-{line['position_no']:04d}",
                    "source": "裁台实裁登记",
                }, "operator"))
            # 对第 5 幅的回执再重试一次，证明不重复计数。
            fifth_retry = register_cut(conn, {
                "wall_id": DEFAULT_WALL_ID, "position_no": 5,
                "actual_wide_side": plan["lines"][4]["wide_side"],
                "receipt_ref": "RCV-WALL01-0005",
            }, "operator")
            handover_report = handover(conn, {"wall_id": DEFAULT_WALL_ID}, "operator")
            duplicate = None
            try:
                register_cut(conn, {
                    "wall_id": DEFAULT_WALL_ID, "position_no": 5,
                    "actual_wide_side": plan["lines"][4]["wide_side"],
                    "receipt_ref": "RCV-WALL01-DUP-0005",
                }, "operator")
            except BusinessError as error:
                duplicate = error.payload()
            first_lookup_again = inspect_cut(conn, {
                "wall_id": DEFAULT_WALL_ID, "position_no": 1,
            }, "operator")
    return {
        "plan_summary": {
            "wall_id": plan["wall_id"],
            "pattern": plan["pattern"],
            "flip_count": plan["flip_count"],
            "minimum_flips": plan["minimum_flips"],
            "optimal_sequence_count": plan.get("optimal_sequence_count"),
            "left_total_mm": plan["left_total_mm"],
            "right_total_mm": plan["right_total_mm"],
            "constraints_ok": plan["summary"]["constraints_ok"],
            "lines": [
                {"position_no": line["position_no"], "segment_no": line["segment_no"],
                 "wide_side": line["wide_side"], "left_cut_mm": line["left_cut_mm"],
                 "right_cut_mm": line["right_cut_mm"], "flip_before": line["flip_before"]}
                for line in plan["lines"]
            ],
        },
        "first_cut": first,
        "first_retry": {"receipt_ref": retry["receipt_ref"], "replayed": retry["replayed"],
                        "cut_status": retry["cut_status"]},
        "first_lookup_by_wall_and_position": lookup,
        "rest_registered": len(rest),
        "fifth_retry": {"receipt_ref": fifth_retry["receipt_ref"],
                        "replayed": fifth_retry["replayed"]},
        "duplicate_position_rejected": duplicate,
        "handover": {
            "cut_count": handover_report["cut_count"],
            "distinct_cut_positions": handover_report["distinct_cut_positions"],
            "all_cut": handover_report["all_cut"],
            "cut_positions": handover_report["cut_positions"],
            "by_segment": handover_report["by_segment"],
            "reconciliation": handover_report["reconciliation"],
            "plan": handover_report["plan"],
            "actual": handover_report["actual"],
        },
        "first_lookup_final": first_lookup_again,
    }
