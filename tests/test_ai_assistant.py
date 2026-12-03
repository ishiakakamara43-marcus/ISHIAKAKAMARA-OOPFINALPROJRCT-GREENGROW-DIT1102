"""The AI assistant must only ever run safe, read-only queries and must answer from query results."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ai_assistant import (  # noqa: E402
    AIConfig, AssistantError, AssistantService, format_result, validate_sql)


class ValidateSqlTests(unittest.TestCase):
    def test_accepts_selects(self):
        for sql in ("SELECT COUNT(*) FROM tasks;",
                    "select c.name, sum(h.quantity_kg*h.price_per_kg) from harvests h join crops c on c.id=h.crop_id group by 1",
                    "WITH t AS (SELECT * FROM tasks) SELECT * FROM t",
                    "SELECT * FROM workers WHERE full_name ILIKE '%update%'",
                    "SELECT 1 -- harmless comment"):
            validate_sql(sql)

    def test_rejects_writes_and_admin(self):
        for sql in ("DELETE FROM tasks", "UPDATE workers SET daily_wage=0", "INSERT INTO tasks(title) VALUES ('x')",
                    "DROP TABLE crops", "SELECT 1; DROP TABLE crops", "SELECT * INTO copy FROM tasks",
                    "WITH d AS (DELETE FROM tasks RETURNING *) SELECT * FROM d", "SELECT pg_sleep(5)",
                    "SELECT * FROM tasks FOR UPDATE", "SET ROLE postgres", "COPY tasks TO '/tmp/x'",
                    "SELECT pg_read_file('/etc/passwd')", "EXPLAIN SELECT 1", ""):
            with self.assertRaises(AssistantError, msg=sql):
                validate_sql(sql)

    def test_rejects_private_tables_and_obfuscation(self):
        for sql in ("SELECT * FROM users", "SELECT password_hash FROM users", "SELECT * FROM audit_log",
                    "SELECT * FROM message_queue", "SELECT * FROM app_settings", 'SELECT * FROM "users"',
                    "SELECT * FROM information_schema.tables", "SELECT * FROM public.users /* x */",
                    "SELECT $$x$$"):
            with self.assertRaises(AssistantError, msg=sql):
                validate_sql(sql)


class ServiceTests(unittest.TestCase):
    def _service(self, replies, runner):
        it = iter(replies)
        seen = []
        svc = AssistantService(None, "Farm", "$", "Ann", "Admin", config=AIConfig("key", "m"),
                               transport=lambda cfg, payload: (seen.append(payload), next(it))[1], runner=runner)
        return svc, seen

    def test_answer_uses_query_result(self):
        calls = []

        def runner(cfg, sql):
            calls.append(sql)
            return {"columns": ["total"], "rows": [{"total": 1234.5}], "row_count": 1, "truncated": False}

        svc, seen = self._service([
            {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "t1", "name": "query_database",
                                                      "input": {"sql": "SELECT 1"}}]},
            {"stop_reason": "end_turn", "content": [{"type": "text", "text": "Revenue is $1,234.50."}]}], runner)
        self.assertEqual(svc.ask("revenue?"), "Revenue is $1,234.50.")
        self.assertEqual(calls, ["SELECT 1"])
        tool_msg = seen[1]["messages"][-1]["content"][0]
        self.assertEqual(tool_msg["tool_use_id"], "t1")
        self.assertIn("1234.5", tool_msg["content"])

    def test_refused_query_is_reported_back_not_run(self):
        def runner(cfg, sql):
            validate_sql(sql)
            raise AssertionError("must not run")

        svc, seen = self._service([
            {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "t1", "name": "query_database",
                                                      "input": {"sql": "DELETE FROM tasks"}}]},
            {"stop_reason": "end_turn", "content": [{"type": "text", "text": "I can only read data."}]}], runner)
        self.assertEqual(svc.ask("delete tasks"), "I can only read data.")
        self.assertTrue(seen[1]["messages"][-1]["content"][0]["is_error"])

    def test_missing_key_gives_setup_message(self):
        svc = AssistantService(None, config=AIConfig("", "m"))
        with self.assertRaises(AssistantError):
            svc.ask("hi")

    def test_large_results_are_trimmed(self):
        rows = [{"n": "x" * 200} for _ in range(500)]
        out = format_result({"columns": ["n"], "rows": rows, "row_count": 500, "truncated": False})
        self.assertLess(len(out), 25000)
        self.assertIn('"truncated": true', out)


if __name__ == "__main__":
    unittest.main()
