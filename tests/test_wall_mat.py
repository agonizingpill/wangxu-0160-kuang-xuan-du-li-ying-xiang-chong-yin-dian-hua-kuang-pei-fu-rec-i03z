"""展墙 32 挂位配幅单与实裁回执台账的业务与接口契约。

题面情景：四段各八幅；段内宽窄幅数差 <=2；整墙左右卡纸总宽相等；段挂到半截
（前四幅）也要 2:2 匀称；按挂位号挨张裁、换向最少。第一幅被裁反，晚到实裁记录
按墙号+挂位号可查原定/实际；回执重试不重复计数；交班能分清真下过刀的挂位。
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib import request as urlrequest

from domain import wall_mat
from runtime import dispatch, storage
from runtime.errors import BusinessError
from runtime.web import Handler
from tests.support import BusinessCase

REPO = Path(__file__).resolve().parents[1]
WALL = wall_mat.DEFAULT_WALL_ID
FLIP_POSITIONS = [3, 7, 11, 15, 19, 23, 27, 31]


class WallPlanContractTests(BusinessCase):
    kind = "briefs"

    def test_seed_installs_the_canonical_32_position_sheet(self):
        sheet = wall_mat.sheet(self.conn, {"wall_id": WALL}, "viewer")
        self.assertEqual(sheet["status"], "issued")
        self.assertEqual(sheet["job"], {
            "photo_width_mm": 200, "photo_height_mm": 300, "window_width_mm": 203,
            "narrow_mm": 1, "wide_mm": 2, "segment_count": 4,
            "positions_per_segment": 8, "total_positions": 32,
        })
        self.assertEqual(len(sheet["lines"]), 32)
        self.assertEqual(sheet["pattern"], "RRLLLLRR" * 4)
        self.assertEqual(sheet["flip_count"], 8)
        self.assertEqual(sheet["minimum_flips"], 8)
        self.assertTrue(sheet["optimal"])
        self.assertEqual((sheet["left_total_mm"], sheet["right_total_mm"]), (48, 48))
        summary = sheet["summary"]
        self.assertTrue(summary["constraints_ok"])
        self.assertTrue(summary["segment_rule_ok"])
        self.assertTrue(summary["half_balance_ok"])
        for segment in summary["segments"]:
            self.assertEqual((segment["left_wide_count"], segment["right_wide_count"]), (4, 4))
            self.assertEqual(segment["count_gap"], 0)
            self.assertTrue(segment["within_segment_rule"])
            self.assertTrue(segment["first_half"]["balanced"])
            self.assertTrue(segment["second_half"]["balanced"])
            self.assertEqual(segment["segment_flips"], 2)

    def test_each_position_has_the_exact_cut_widths_and_flip_points(self):
        wall_mat.issue(self.conn, {"wall_id": "wall-table"}, "operator")
        sheet = wall_mat.sheet(self.conn, {"wall_id": "wall-table"}, "viewer")
        by_pos = {line["position_no"]: line for line in sheet["lines"]}
        # 每幅左右之和恰为框窗-照片宽 = 3mm，且只能是 1/2 组合。
        for pos, line in by_pos.items():
            self.assertEqual(line["left_cut_mm"] + line["right_cut_mm"], 3)
            self.assertIn((line["left_cut_mm"], line["right_cut_mm"]), [(1, 2), (2, 1)])
        # 第一段逐号：右右左左左左右右（沿用开单时宽边在右的默认方向）。
        expected = {
            1: ("right", 1, 2), 2: ("right", 1, 2), 3: ("left", 2, 1),
            4: ("left", 2, 1), 5: ("left", 2, 1), 6: ("left", 2, 1),
            7: ("right", 1, 2), 8: ("right", 1, 2),
            9: ("right", 1, 2), 32: ("right", 1, 2), 31: ("right", 1, 2),
            30: ("left", 2, 1),
        }
        for pos, (side, left, right) in expected.items():
            line = by_pos[pos]
            self.assertEqual((line["wide_side"], line["left_cut_mm"], line["right_cut_mm"]),
                             (side, left, right), f"position {pos}")
        flips = [pos for pos, line in by_pos.items() if line["flip_before"]]
        self.assertEqual(sorted(flips), FLIP_POSITIONS)
        # 段界 8->9 与 16->17、24->25 同向衔接，不产生换向。
        self.assertEqual(by_pos[8]["wide_side"], by_pos[9]["wide_side"])
        self.assertEqual(by_pos[16]["wide_side"], by_pos[17]["wide_side"])
        self.assertEqual(by_pos[24]["wide_side"], by_pos[25]["wide_side"])

    def test_exact_solver_proves_eight_is_minimum_and_counts_all_optima(self):
        minimum, count = wall_mat.optimum()
        self.assertEqual((minimum, count), (8, 38))
        lines = wall_mat.canonical_lines(wall_mat.SIDE_RIGHT)
        report = wall_mat.evaluate(lines)
        self.assertEqual(report["flip_count"], minimum)
        self.assertTrue(report["constraints_ok"])

    def test_left_start_mirror_is_also_an_optimal_sheet(self):
        result = wall_mat.issue(self.conn, {
            "wall_id": "wall-mirror", "start_wide_side": "left",
        }, "operator")
        self.assertEqual(result["pattern"], "LLRRRRLL" * 4)
        self.assertEqual(result["flip_count"], 8)
        self.assertEqual((result["left_total_mm"], result["right_total_mm"]), (48, 48))
        first = wall_mat.inspect_line(self.conn, {"wall_id": "wall-mirror", "position_no": 1},
                                      "viewer")["line"]
        self.assertEqual((first["wide_side"], first["left_cut_mm"], first["right_cut_mm"]),
                         ("left", 2, 1))

    def test_issue_is_idempotent_but_template_change_is_rejected(self):
        first = wall_mat.issue(self.conn, {"wall_id": "wall-once"}, "operator")
        second = wall_mat.issue(self.conn, {"wall_id": "wall-once"}, "operator")
        self.assertFalse(first["idempotent"])
        self.assertTrue(second["idempotent"])
        self.assertEqual(second["revision"], first["revision"])
        with self.assertRaises(BusinessError) as failure:
            wall_mat.issue(self.conn, {
                "wall_id": "wall-once", "start_wide_side": "left",
            }, "operator")
        self.assertEqual(failure.exception.code, "plan_exists")

    def test_single_position_lookup_and_missing_references(self):
        found = wall_mat.inspect_line(self.conn, {"wall_id": WALL, "position_no": 1}, "viewer")
        self.assertEqual(found["line"]["wide_side"], "right")
        self.assertEqual(found["line"]["left_cut_mm"], 1)
        self.assertEqual(found["line"]["right_cut_mm"], 2)
        for position in range(1, 33):
            row = wall_mat.inspect_line(
                self.conn, {"wall_id": WALL, "position_no": position}, "viewer")["line"]
            self.assertEqual(row["position_no"], position)
        with self.assertRaises(BusinessError) as missing:
            wall_mat.sheet(self.conn, {"wall_id": "no-such-wall"}, "viewer")
        self.assertEqual(missing.exception.code, "plan_not_found")
        with self.assertRaises(BusinessError) as out_of_range:
            wall_mat.inspect_line(self.conn, {"wall_id": WALL, "position_no": 33}, "viewer")
        self.assertEqual(out_of_range.exception.status, 400)

    def test_list_plans_paginates_by_wall_id(self):
        wall_mat.issue(self.conn, {"wall_id": "aaa-wall"}, "operator")
        wall_mat.issue(self.conn, {"wall_id": "bbb-wall"}, "operator")
        page = wall_mat.list_plans(self.conn, {"limit": 2}, "viewer")
        ids = [entry["wall_id"] for entry in page["entries"]]
        self.assertEqual(ids, sorted(ids)[:2])
        self.assertIsNotNone(page["after"])
        next_page = wall_mat.list_plans(self.conn, {"after": page["after"], "limit": 10},
                                        "viewer")
        self.assertIn(WALL, [entry["wall_id"] for entry in next_page["entries"]])


class FirstCutReversalLedgerTests(BusinessCase):
    kind = "briefs"
    WID = "wall-incident"

    def setUp(self):
        super().setUp()
        wall_mat.issue(self.conn, {"wall_id": self.WID, "source": "柜台开单"}, "operator")

    def register(self, position, side, receipt, **extra):
        body = {"wall_id": self.WID, "position_no": position,
                "actual_wide_side": side, "receipt_ref": receipt}
        body.update(extra)
        return wall_mat.register_cut(self.conn, body, "operator")

    def test_first_sheet_reversal_is_traceable_by_wall_and_position(self):
        # 第一幅原定宽边在右（左1右2），师傅裁反成宽边在左（左2右1）。
        record = self.register(1, "left", "RCV-0001")
        self.assertFalse(record["replayed"])
        self.assertTrue(record["reversed"])
        self.assertEqual(record["cut_status"], "cut_reversed")
        self.assertEqual(record["planned"], {"wide_side": "right",
                                            "wide_side_label": "宽边在右",
                                            "left_cut_mm": 1, "right_cut_mm": 2})
        self.assertEqual(record["actual"], {"wide_side": "left",
                                           "wide_side_label": "宽边在左",
                                           "left_cut_mm": 2, "right_cut_mm": 1})
        lookup = wall_mat.inspect_cut(self.conn, {
            "wall_id": self.WID, "position_no": 1}, "viewer")
        self.assertEqual(lookup["cut_status"], "cut_reversed")
        self.assertIs(lookup["reversed"], True)
        self.assertEqual(lookup["planned"]["wide_side"], "right")
        self.assertEqual(lookup["actual"]["wide_side"], "left")
        # 未下刀的挂位查得到原定单，actual 为空。
        pending = wall_mat.inspect_cut(self.conn, {
            "wall_id": self.WID, "position_no": 2}, "viewer")
        self.assertEqual(pending["cut_status"], "not_cut")
        self.assertIsNone(pending["actual"])
        self.assertIsNone(pending["reversed"])

    def test_receipt_retry_does_not_recount_and_handover_sees_one_knife(self):
        first = self.register(1, "left", "RCV-0001")
        retry = self.register(1, "left", "RCV-0001")
        self.assertFalse(first["replayed"])
        self.assertTrue(retry["replayed"])
        handover = wall_mat.handover(self.conn, {"wall_id": self.WID}, "operator")
        self.assertEqual(handover["cut_count"], 1)
        self.assertEqual(handover["distinct_cut_positions"], 1)
        self.assertEqual(handover["receipt_rows"], 1)
        self.assertEqual(handover["cut_positions"], [1])
        self.assertEqual(len(handover["uncut_positions"]), 31)
        self.assertTrue(handover["lines"][0]["cut"])
        self.assertFalse(handover["lines"][1]["cut"])
        segment_one = handover["by_segment"][0]
        self.assertEqual(segment_one["cut_count"], 1)
        self.assertEqual(segment_one["cut_positions"], [1])
        recon = handover["reconciliation"]
        self.assertFalse(recon["ledger_covers_all_positions"])
        self.assertEqual(recon["reversed_positions"], [1])
        self.assertTrue(recon["order_sheet_constraints_ok"])
        self.assertTrue(recon["actual_segment_rule_ok"])

    def test_all_remaining_31_per_order_keeps_every_segment_within_rule(self):
        sheet = wall_mat.sheet(self.conn, {"wall_id": self.WID}, "viewer")
        self.register(1, "left", "RCV-0001")  # 事故：第一幅实际反向
        for line in sheet["lines"][1:]:
            self.register(line["position_no"], line["wide_side"],
                          f"RCV-{line['position_no']:04d}")
        # 第 5 幅回执再重试一次。
        fifth = sheet["lines"][4]
        retry = self.register(5, fifth["wide_side"], "RCV-0005")
        self.assertTrue(retry["replayed"])

        handover = wall_mat.handover(self.conn, {"wall_id": self.WID}, "operator")
        self.assertTrue(handover["all_cut"])
        self.assertEqual(handover["cut_count"], 32)
        self.assertEqual(handover["cut_positions"], list(range(1, 33)))
        self.assertEqual(handover["uncut_positions"], [])
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) AS n FROM wall_cut_receipts WHERE wall_id=?",
            (self.WID,)).fetchone()["n"], 32)

        # 事故后实际口径：第一段 5 左宽 / 3 右宽，差 2 仍在“最多差两幅”内；
        # 其余三段维持 4:4。
        segments = handover["by_segment"]
        self.assertEqual((segments[0]["actual_left_wide_count"],
                          segments[0]["actual_right_wide_count"]), (5, 3))
        self.assertEqual(segments[0]["actual_count_gap"], 2)
        self.assertTrue(segments[0]["actual_within_segment_rule"])
        for segment in segments[1:]:
            self.assertEqual((segment["actual_left_wide_count"],
                               segment["actual_right_wide_count"]), (4, 4))
            self.assertTrue(segment["actual_within_segment_rule"])
        # 配幅单口径整墙总宽仍相等；实裁口径如实反映第一幅反转造成的 2mm 偏差。
        self.assertTrue(handover["plan"]["totals_balanced"])
        self.assertEqual((handover["plan"]["left_total_mm"],
                          handover["plan"]["right_total_mm"]), (48, 48))
        self.assertEqual((handover["actual"]["left_total_mm"],
                          handover["actual"]["right_total_mm"]), (49, 47))
        self.assertFalse(handover["actual"]["totals_balanced"])
        # 交班逐行标记可区分真下过刀的 32 幅。
        self.assertTrue(all(item["cut"] for item in handover["lines"]))
        reversed_positions = [item["position_no"] for item in handover["lines"]
                              if item.get("reversed")]
        self.assertEqual(reversed_positions, [1])
        recon = handover["reconciliation"]
        self.assertTrue(recon["order_sheet_constraints_ok"])
        self.assertTrue(recon["plan_segment_rule_ok"])
        self.assertTrue(recon["plan_half_balance_ok"])
        self.assertTrue(recon["plan_wall_totals_balanced"])
        self.assertTrue(recon["ledger_covers_all_positions"])
        self.assertEqual((recon["receipt_rows"], recon["distinct_cut_positions"]), (32, 32))
        self.assertTrue(recon["actual_segment_rule_ok"])
        self.assertEqual(recon["reversed_positions"], [1])
        self.assertFalse(recon["actual_wall_totals_balanced"])

    def test_duplicate_knife_and_receipt_content_conflict_are_rejected(self):
        self.register(1, "left", "RCV-0001")
        with self.assertRaises(BusinessError) as duplicate:
            self.register(1, "left", "RCV-NEW-REF")
        self.assertEqual(duplicate.exception.code, "already_cut")
        with self.assertRaises(BusinessError) as conflict:
            self.register(1, "right", "RCV-0001")
        self.assertEqual(conflict.exception.code, "receipt_conflict")
        # 被拒写入没有增加任何记录。
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) AS n FROM wall_cut_receipts").fetchone()["n"], 1)

    def test_input_and_reference_validation(self):
        with self.assertRaises(BusinessError) as bad_side:
            wall_mat.register_cut(self.conn, {
                "wall_id": self.WID, "position_no": 2,
                "actual_wide_side": "top", "receipt_ref": "RCV-X"}, "operator")
        self.assertEqual(bad_side.exception.status, 400)
        with self.assertRaises(BusinessError) as missing_ref:
            wall_mat.register_cut(self.conn, {
                "wall_id": self.WID, "position_no": 2,
                "actual_wide_side": "right"}, "operator")
        self.assertEqual(missing_ref.exception.status, 400)
        with self.assertRaises(BusinessError) as no_plan:
            wall_mat.register_cut(self.conn, {
                "wall_id": "ghost-wall", "position_no": 1,
                "actual_wide_side": "right", "receipt_ref": "RCV-G"}, "operator")
        self.assertEqual(no_plan.exception.code, "plan_not_found")
        with self.assertRaises(BusinessError) as out_of_range:
            wall_mat.register_cut(self.conn, {
                "wall_id": self.WID, "position_no": 33,
                "actual_wide_side": "right", "receipt_ref": "RCV-P33"}, "operator")
        self.assertEqual(out_of_range.exception.status, 400)


class WallInterfaceDispatchTests(unittest.TestCase):
    """经调度入口（CLI/HTTP 共用）验证幂等键、角色、别名与 40ms 一趟。"""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="wall-dispatch-")
        self.path = Path(self.directory.name) / "wall.sqlite3"
        dispatch.invoke("wall-mat-plan", {"wall_id": "wall-api"}, "operator", self.path)

    def tearDown(self):
        self.directory.cleanup()

    def test_batch_interface_returns_32_orders_in_one_pass_under_40ms(self):
        for _ in range(3):
            dispatch.invoke("inspect-wall-mat", {"wall_id": "wall-api"}, "viewer", self.path)
        samples_ms = []
        result = None
        for _ in range(9):
            started = time.perf_counter()
            result = dispatch.invoke("inspect-wall-mat", {"wall_id": "wall-api"},
                                     "viewer", self.path)
            samples_ms.append((time.perf_counter() - started) * 1000)
        self.assertEqual(len(result["lines"]), 32)
        self.assertEqual(result["flip_count"], 8)
        self.assertLess(statistics.median(samples_ms), 40.0, samples_ms)
        self.assertLess(min(samples_ms), 40.0, samples_ms)

    def test_dispatch_idempotency_key_retry_counts_once(self):
        body = {"wall_id": "wall-api", "position_no": 1,
                "actual_wide_side": "left", "receipt_ref": "RCV-HTTP-KEY-1"}
        first = dispatch.invoke("wall-cut-receipt", body, "operator", self.path,
                                request_key="wall-receipt-key-1")
        second = dispatch.invoke("wall-cut-receipt", body, "operator", self.path,
                                 request_key="wall-receipt-key-1")
        self.assertEqual(first["receipt_ref"], second["receipt_ref"])
        # 调度层重放的是首次结果；台账里仍只有一行。
        with storage.transaction(self.path, write=False) as conn:
            count = conn.execute("SELECT COUNT(*) AS n FROM wall_cut_receipts").fetchone()["n"]
        self.assertEqual(count, 1)
        handover = dispatch.invoke("wall-cut-handover", {"wall_id": "wall-api"},
                                   "operator", self.path)
        self.assertEqual(handover["cut_count"], 1)
        with self.assertRaises(BusinessError) as mismatch:
            dispatch.invoke("wall-cut-receipt", {**body, "actual_wide_side": "right"},
                            "operator", self.path, request_key="wall-receipt-key-1")
        self.assertEqual(mismatch.exception.status, 409)

    def test_viewer_is_read_only_and_aliases_resolve(self):
        with self.assertRaises(BusinessError) as forbidden:
            dispatch.invoke("wall-cut-receipt", {
                "wall_id": "wall-api", "position_no": 2,
                "actual_wide_side": "right", "receipt_ref": "RCV-V"},
                "viewer", self.path)
        self.assertEqual(forbidden.exception.status, 403)
        for command, body in (
            ("inspect-wall-layout", {"wall_id": "wall-api"}),
            ("inspect-wall-order", {"wall_id": "wall-api", "position_no": 7}),
            ("cut-handover", {"wall_id": "wall-api"}),
            ("list-wall-cuts", {"wall_id": "wall-api"}),
        ):
            outcome = dispatch.invoke(command, body, "viewer", self.path)
            self.assertIsNotNone(outcome)
        issued = dispatch.invoke("cut-record", {
            "wall_id": "wall-api", "position_no": 2,
            "actual_wide_side": "right", "receipt_ref": "RCV-ALIAS-2"},
            "operator", self.path)
        self.assertEqual(issued["cut_status"], "cut_as_ordered")

    def test_http_session_command_and_header_retry(self):
        old_env = os.environ.get("SERVICE_DATABASE")
        os.environ["SERVICE_DATABASE"] = str(self.path)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            def post(path, payload, token=None, key=None):
                headers = {"Content-Type": "application/json"}
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                if key:
                    headers["Idempotency-Key"] = key
                req = urlrequest.Request(base + path, json.dumps(payload).encode(),
                                        headers=headers, method="POST")
                with urlrequest.urlopen(req, timeout=10) as response:
                    return json.loads(response.read().decode())

            session = post("/session", {"role": "operator", "password": "operator-demo"})
            token = session["token"]
            viewer_session = post("/session", {"role": "viewer", "password": "viewer-demo"})
            viewer_token = viewer_session["token"]
            body = {"wall_id": "wall-api", "position_no": 3,
                    "actual_wide_side": "left", "receipt_ref": "RCV-HTTP-3"}
            first = post("/commands/wall-cut-receipt", body, token, "http-retry-key-3")
            second = post("/commands/wall-cut-receipt", body, token, "http-retry-key-3")
            self.assertEqual(first["receipt_ref"], "RCV-HTTP-3")
            self.assertEqual(second["receipt_ref"], "RCV-HTTP-3")
            # 不带幂等头、用同一回执号重试：领域幂等返回 replayed。
            retry = post("/commands/cut-record", body, token)
            self.assertTrue(retry["replayed"])
            handover = post("/commands/wall-cut-handover", {"wall_id": "wall-api"}, token)
            # 本测试使用独立临时库，只有 HTTP 登记的第 3 挂位一条实裁。
            self.assertEqual(handover["cut_count"], 1)
            self.assertEqual(handover["cut_positions"], [3])
            sheet = post("/commands/inspect-wall-mat", {"wall_id": "wall-api"}, viewer_token)
            self.assertEqual(len(sheet["lines"]), 32)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            if old_env is None:
                os.environ.pop("SERVICE_DATABASE", None)
            else:
                os.environ["SERVICE_DATABASE"] = old_env


class WallCliSmokeTests(unittest.TestCase):
    def test_wall_demo_cli_replays_and_prints_json(self):
        proc = subprocess.run(
            [sys.executable, "-m", "app", "wall-demo"], cwd=REPO,
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["plan_summary"]["flip_count"], 8)
        self.assertTrue(payload["handover"]["all_cut"])
        self.assertEqual(payload["handover"]["cut_count"], 32)
        self.assertTrue(payload["first_cut"]["reversed"])

    def test_cli_call_queries_seeded_wall_in_fresh_database(self):
        with tempfile.TemporaryDirectory(prefix="wall-cli-") as directory:
            db = str(Path(directory) / "cli.sqlite3")
            seed = subprocess.run(
                [sys.executable, "-m", "app", "--database", db, "seed"], cwd=REPO,
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(seed.returncode, 0, seed.stderr[-2000:])
            query = subprocess.run(
                [sys.executable, "-m", "app", "--database", db, "call",
                 "inspect-wall-position", "--role", "viewer",
                 "--body", json.dumps({"wall_id": WALL, "position_no": 1})],
                cwd=REPO, capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(query.returncode, 0, query.stderr[-2000:])
            row = json.loads(query.stdout)["line"]
            self.assertEqual((row["wide_side"], row["left_cut_mm"], row["right_cut_mm"]),
                             ("right", 1, 2))


if __name__ == "__main__":
    unittest.main()
