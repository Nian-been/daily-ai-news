#!/usr/bin/env python3
"""news_pipeline 单元测试（标准库 unittest，无需密钥、无网络）。"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import news_pipeline as np  # noqa: E402

DEV_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = DEV_ROOT / "tests" / "fixtures"
HISTORY_ROOT = Path.home() / "workspace" / "daily-ai-news"
PREVIEW_DATE = dt.date(2026, 12, 12)  # 种子条数 3，非跳过日


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class TestDateRules(unittest.TestCase):
    def test_skip_day_one_per_week_and_deterministic(self):
        for week in range(1, 53):
            day = np.skip_day_for_week(2026, week)
            self.assertEqual(day.isocalendar()[1], week)
            self.assertEqual(day, np.skip_day_for_week(2026, week))
            self.assertTrue(np.is_skip_day(day))

    def test_item_count_range_and_deterministic(self):
        counts = set()
        for offset in range(60):
            day = dt.date(2026, 12, 1) + dt.timedelta(days=offset)
            n = np.item_count_for_date(day)
            self.assertTrue(1 <= n <= 6)
            self.assertEqual(n, np.item_count_for_date(day))
            counts.add(n)
        self.assertGreater(len(counts), 1)

    def test_preview_date_fixture_alignment(self):
        self.assertFalse(np.is_skip_day(PREVIEW_DATE))
        self.assertEqual(np.item_count_for_date(PREVIEW_DATE), 3)

    def test_missing_dates_excludes_skip_and_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            today = dt.date(2026, 12, 12)
            existing = root / np.morning_relpath(dt.date(2026, 12, 11))
            existing.parent.mkdir(parents=True)
            existing.write_text("x", encoding="utf-8")
            missing = np.missing_dates(root, today, lookback=7)
            self.assertNotIn(dt.date(2026, 12, 11), missing)
            self.assertIn(today, missing)
            for day in missing:
                self.assertFalse(np.is_skip_day(day))
            self.assertEqual(missing, sorted(missing))
            # 切换日起始参数：之前的日期不补传（避免误补 Muse 版跳过日）
            missing2 = np.missing_dates(root, today, lookback=7,
                                        not_before=dt.date(2026, 12, 12))
            self.assertEqual(missing2, [today])


class TestWhitelist(unittest.TestCase):
    def test_allows_morning_and_readme(self):
        np.validate_write_paths(
            ["2026/12/2026-12-12/morning.md", "README.md"])

    def test_rejects_other_paths(self):
        for bad in ["scripts/news_pipeline.py", ".github/workflows/x.yml",
                    "2026/12/2026-12-12/other.md", "../README.md",
                    "/README.md", "README.md.bak"]:
            with self.assertRaises(np.PipelineError, msg=bad):
                np.validate_write_paths([bad])

    def test_rejects_deletions(self):
        with self.assertRaises(np.PipelineError):
            np.validate_write_paths(["README.md"],
                                    deletions=["2026/12/2026-12-11/morning.md"])


class TestBudgetAndLedger(unittest.TestCase):
    def test_estimate_and_single_run_cap(self):
        budget = np.Budget()
        budget.add_search()
        budget.add_usage(40_000, 4_000)
        expected = 0.008 + 40_000 / 1e6 * 1.32 + 4_000 / 1e6 * 3.96
        self.assertAlmostEqual(budget.estimated_cost_usd(), expected)
        self.assertLess(budget.estimated_cost_usd(), 0.15)

    def test_search_cap(self):
        budget = np.Budget(max_searches=2)
        budget.add_search()
        budget.add_search()
        with self.assertRaises(np.BudgetExceeded):
            budget.add_search()

    def test_token_and_cost_caps(self):
        with self.assertRaises(np.BudgetExceeded):
            np.Budget().add_usage(60_001, 0)
        with self.assertRaises(np.BudgetExceeded):
            np.Budget(max_cost_usd=0.01).add_usage(40_000, 4_000)

    def test_ledger_monthly_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            np.record_ledger(path, dt.date(2026, 12, 12), 4.90)
            ledger = np.read_ledger(path)
            self.assertAlmostEqual(
                np.ledger_month_total(ledger, "2026-12"), 4.90)
            with self.assertRaises(np.BudgetExceeded):
                np.record_ledger(path, dt.date(2026, 12, 13), 0.20)
            # 新月份独立计账
            np.record_ledger(path, dt.date(2027, 1, 1), 0.20)

    def test_corrupt_ledger_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            path.write_text("not json", encoding="utf-8")
            with self.assertRaises(np.PipelineError):
                np.read_ledger(path)


class TestDedupeAndValidation(unittest.TestCase):
    def test_dedupe_url_params_and_history(self):
        candidates = load_fixture("candidates.json")
        history = {"titles": set(), "urls": set()}
        deduped = np.dedupe_candidates(candidates, history)
        # 9 条中 1 条同链接带 utm 参数，应去重为 8
        self.assertEqual(len(deduped), 8)  # 9 条候选 - 1 条重复链接
        history["urls"].add(np.normalize_url(candidates[0]["url"]))
        self.assertEqual(
            len(np.dedupe_candidates(candidates, history)), 7)  # 再排除 1 条历史链接

    def test_validate_ok(self):
        items = np.validate_model_items(
            load_fixture("model_response.json"),
            load_fixture("candidates.json"), expected_count=3)
        self.assertEqual(len(items), 3)

    def test_validate_rejects_fabricated_link(self):
        data = load_fixture("model_response.json")
        data["items"][0]["source_url"] = "https://example.com/news/invented"
        with self.assertRaises(np.PipelineError):
            np.validate_model_items(data, load_fixture("candidates.json"), 3)

    def test_validate_rejects_count_and_sentence(self):
        data = load_fixture("model_response.json")
        with self.assertRaises(np.PipelineError):
            np.validate_model_items(data, load_fixture("candidates.json"), 5)
        data["items"][0]["summary"] = "只有一句。"
        with self.assertRaises(np.PipelineError):
            np.validate_model_items(data, load_fixture("candidates.json"), 3)


class TestRenderAndHistory(unittest.TestCase):
    def test_render_format_roundtrip(self):
        items = load_fixture("model_response.json")["items"]
        text = np.render_morning(PREVIEW_DATE, items,
                                 update_time="2026-12-12 10:00")
        self.assertTrue(text.startswith("# 每日 AI 事件 · 2026-12-12\n"))
        self.assertIn("收录范围：2026-12-11 ~ 2026-12-12", text)
        parsed = np.parse_morning(text)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["source_url"],
                         "https://example.com/news/model-release")

    @unittest.skipUnless(HISTORY_ROOT.exists(), "本地无历史样本")
    def test_historical_samples_parse(self):
        for date in ["2026-12-06", "2026-12-07", "2026-12-08",
                     "2026-12-10", "2026-12-11"]:
            path = HISTORY_ROOT / "2026" / "12" / date / "morning.md"
            items = np.parse_morning(path.read_text(encoding="utf-8"))
            self.assertTrue(1 <= len(items) <= 6, date)
            for item in items:
                self.assertTrue(item["source_url"].startswith("http"))


class TestShadowRun(unittest.TestCase):
    def test_fixture_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, out = Path(tmp) / "repo", Path(tmp) / "preview"
            root.mkdir()
            mock = (FIXTURES / "model_response.json").read_text(
                encoding="utf-8")
            result = np.run_shadow(
                PREVIEW_DATE, root, out, load_fixture("candidates.json"),
                model_fn=lambda messages: mock,
                prompt_template="选 {count} 条 {date}",
                history={"titles": set(), "urls": set()},
                ledger_path=Path(tmp) / "ledger.json",
                update_time="2026-12-12 10:00")
            self.assertEqual(result.status, "shadow_ok")
            self.assertEqual(len(result.items), 3)
            preview = (out / "morning.preview.md").read_text(encoding="utf-8")
            self.assertEqual(len(np.parse_morning(preview)), 3)
            report = json.loads((out / "report.json").read_text("utf-8"))
            self.assertFalse(report["wrote_formal_files"])
            self.assertEqual(report["intended_production_paths"],
                             ["2026/12/2026-12-12/morning.md", "README.md"])
            # 正式路径未被创建
            self.assertFalse((root / "2026").exists())

    def test_validation_failure_retries_once_then_fails(self):
        calls = []

        def bad_model(messages):
            calls.append(1)
            return '{"items": []}'

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(np.PipelineError):
                np.run_shadow(
                    PREVIEW_DATE, Path(tmp), Path(tmp) / "preview",
                    load_fixture("candidates.json"), model_fn=bad_model,
                    history={"titles": set(), "urls": set()})
            self.assertEqual(len(calls), 2)
            self.assertFalse(
                (Path(tmp) / "preview" / "morning.preview.md").exists())

    def test_retry_call_backoff(self):
        attempts = []

        def flaky():
            attempts.append(1)
            if len(attempts) < 3:
                raise TimeoutError("boom")
            return "ok"

        self.assertEqual(
            np.retry_call(flaky, sleep=lambda s: None), "ok")
        self.assertEqual(len(attempts), 3)


class TestFixtureCounts(unittest.TestCase):
    def _run_fixture(self, day):
        candidates = load_fixture("candidates.json")
        deduped = np.dedupe_candidates(
            candidates, {"titles": set(), "urls": set()})
        mock = np.fixture_model_response(
            deduped, np.item_count_for_date(day))
        with tempfile.TemporaryDirectory() as tmp:
            result = np.run_shadow(
                day, Path(tmp), Path(tmp) / "preview", candidates,
                model_fn=lambda messages: mock,
                history={"titles": set(), "urls": set()},
                ignore_skip_day=True)
            preview = (Path(tmp) / "preview" / "morning.preview.md").read_text("utf-8")
            report = json.loads(
                (Path(tmp) / "preview" / "report.json").read_text("utf-8"))
        return result, preview, report

    def test_fixture_candidates_at_least_six_effective(self):
        deduped = np.dedupe_candidates(
            load_fixture("candidates.json"), {"titles": set(), "urls": set()})
        self.assertGreaterEqual(len(deduped), 6)

    def test_required_counts_1_to_6(self):
        # 找种子条数分别为 1..6 的日期，逐一验证 fixture 精确产出
        found = {}
        day = dt.date(2026, 1, 1)
        while len(found) < 6:
            found.setdefault(np.item_count_for_date(day), day)
            day += dt.timedelta(days=1)
        for count in range(1, 7):
            result, preview, report = self._run_fixture(found[count])
            self.assertEqual(report["required_count"], count)
            self.assertEqual(report["items"], count)
            self.assertEqual(preview.count("\n## "), count)
            np.parse_morning(preview)

    def test_repro_2026_12_11_four_items(self):
        day = dt.date(2026, 12, 11)
        self.assertEqual(np.item_count_for_date(day), 4)
        result, preview, report = self._run_fixture(day)
        self.assertEqual(report["items"], 4)
        self.assertEqual(preview.count("\n## "), 4)

    def test_missing_dates_last_7_days_fixture(self):
        today = dt.date(2026, 12, 11)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 只放今天的文件，其余非跳过日都应被识别为缺失
            today_file = root / np.morning_relpath(today)
            today_file.parent.mkdir(parents=True)
            today_file.write_text("x", encoding="utf-8")
            missing = np.missing_dates(root, today)
            self.assertNotIn(today, missing)
            self.assertTrue(missing)
            for day in missing:
                self.assertFalse(np.is_skip_day(day))
                result, preview, report = self._run_fixture(day)
                self.assertEqual(
                    report["items"], np.item_count_for_date(day))


class TestLiveBudgetGate(unittest.TestCase):
    def test_missing_ledger_refuses_live(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(np.PipelineError):
                np.require_ledger_for_live(
                    Path(tmp) / "ledger.json", dt.date(2026, 12, 12))
            with self.assertRaises(np.PipelineError):
                np.require_ledger_for_live(None, dt.date(2026, 12, 12))

    def test_init_then_readable_and_corrupt_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            np.require_ledger_for_live(path, dt.date(2026, 12, 12), init=True)
            np.require_ledger_for_live(path, dt.date(2026, 12, 12))
            path.write_text("not json", encoding="utf-8")
            with self.assertRaises(np.PipelineError):
                np.require_ledger_for_live(path, dt.date(2026, 12, 12))


if __name__ == "__main__":
    unittest.main()
