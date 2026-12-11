"""CLI and HTTP command table for 框选 · 独立影像冲印店画框配幅推荐."""
from domain import print_runs, protect_zones, frames, stock, briefs, wall_mat

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'finished-print': (print_runs.apply, TEAM),
    'inspect-finished-print': (print_runs.inspect, ALL),
    'history-finished-print': (print_runs.history, TEAM),
    'withdraw-finished-print': (print_runs.withdraw, ADMIN),
    'list-finished-print': (print_runs.available, ALL),
    'keep-zone': (protect_zones.apply, TEAM),
    'inspect-keep-zone': (protect_zones.inspect, ALL),
    'history-keep-zone': (protect_zones.history, TEAM),
    'withdraw-keep-zone': (protect_zones.withdraw, ADMIN),
    'list-keep-zone': (protect_zones.available, ALL),
    'frame-profile': (frames.apply, TEAM),
    'inspect-frame-profile': (frames.inspect, ALL),
    'history-frame-profile': (frames.history, TEAM),
    'withdraw-frame-profile': (frames.withdraw, ADMIN),
    'list-frame-profile': (frames.available, ALL),
    'frame-stock': (stock.apply, TEAM),
    'inspect-frame-stock': (stock.inspect, ALL),
    'history-frame-stock': (stock.history, TEAM),
    'withdraw-frame-stock': (stock.withdraw, ADMIN),
    'list-frame-stock': (stock.available, ALL),
    'fitting-brief': (briefs.apply, TEAM),
    'inspect-fitting-brief': (briefs.inspect, ALL),
    'history-fitting-brief': (briefs.history, TEAM),
    'withdraw-fitting-brief': (briefs.withdraw, ADMIN),
    'list-fitting-brief': (briefs.available, ALL),
}

# Reads and policy-sensitive outcomes observe the newest upstream versions.
NO_REPLAY = frozenset({
    'inspect-finished-print',
    'history-finished-print',
    'withdraw-finished-print',
    'list-finished-print',
    'keep-zone',
    'inspect-keep-zone',
    'history-keep-zone',
    'withdraw-keep-zone',
    'list-keep-zone',
    'inspect-frame-profile',
    'history-frame-profile',
    'withdraw-frame-profile',
    'list-frame-profile',
    'frame-stock',
    'inspect-frame-stock',
    'history-frame-stock',
    'withdraw-frame-stock',
    'list-frame-stock',
    'fitting-brief',
    'inspect-fitting-brief',
    'history-fitting-brief',
    'withdraw-fitting-brief',
    'list-fitting-brief',
})


from domain import frame_room
OPERATIONS['recommend-frame-fit'] = (frame_room.list_fits, ('viewer', 'operator', 'admin'))
NO_REPLAY = NO_REPLAY | {'recommend-frame-fit'}


OPERATIONS['hold-frame-fit'] = (frame_room.issue, TEAM)
OPERATIONS['inspect-frame-hold'] = (frame_room.inspect_hold, ALL)
OPERATIONS['release-frame-hold'] = (frame_room.release, TEAM)
NO_REPLAY = NO_REPLAY | {'hold-frame-fit','inspect-frame-hold','release-frame-hold'}

# 展墙装裱：32 挂位四段配幅单 + 实裁回执台账（wall_mat）。
# 主名按业务术语命名，另登记一组贴近题面用词的别名，指向同一处理器。
_WALL_READS = (
    'inspect-wall-mat', 'wall-mat-sheet', 'inspect-wall-layout',
    'inspect-wall-position', 'inspect-wall-order', 'list-wall-mats',
    'inspect-wall-cut', 'inspect-cut-record', 'list-wall-cuts',
    'wall-cut-handover', 'cut-handover',
)
OPERATIONS.update({
    'wall-mat-plan': (wall_mat.issue, TEAM),
    'wall-layout': (wall_mat.issue, TEAM),
    'inspect-wall-mat': (wall_mat.sheet, ALL),
    'wall-mat-sheet': (wall_mat.sheet, ALL),
    'inspect-wall-layout': (wall_mat.sheet, ALL),
    'inspect-wall-position': (wall_mat.inspect_line, ALL),
    'inspect-wall-order': (wall_mat.inspect_line, ALL),
    'list-wall-mats': (wall_mat.list_plans, ALL),
    'wall-cut-receipt': (wall_mat.register_cut, TEAM),
    'cut-record': (wall_mat.register_cut, TEAM),
    'inspect-wall-cut': (wall_mat.inspect_cut, ALL),
    'inspect-cut-record': (wall_mat.inspect_cut, ALL),
    'list-wall-cuts': (wall_mat.list_cuts, ALL),
    'wall-cut-handover': (wall_mat.handover, ALL),
    'cut-handover': (wall_mat.handover, ALL),
})
NO_REPLAY = NO_REPLAY | frozenset(_WALL_READS)
