#!/usr/bin/env python3
"""每日 AI 新闻影子流水线（阶段 1）。

只生成预览 morning.md 与 report.json，绝不写正式新闻路径、绝不提交。
生产发布工作流不在本阶段创建；未来生产写入只允许使用 GITHUB_TOKEN，
且必须先通过 validate_write_paths() 的路径白名单校验。

仅使用 Python 标准库。真实密钥只从环境变量读取：
  DEEPSEEK_API_KEY / TAVILY_API_KEY（影子测试可用 fixture 模式，无需密钥）
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEIJING = dt.timezone(dt.timedelta(hours=8), name="Asia/Shanghai")

# ---- 成本参数（DeepSeek V4 Pro 高峰价，2026-12-11 查询）----
PRICE_INPUT_PER_M = 1.32   # USD / 1M input tokens
PRICE_OUTPUT_PER_M = 3.96  # USD / 1M output tokens
PRICE_SEARCH_EACH = 0.008  # Tavily basic 1 credit，按按量价估算
MONTHLY_BUDGET_USD = 5.0

ALLOWED_WRITE_RE = re.compile(
    r"^(\d{4}/\d{2}/\d{4}-\d{2}-\d{2}/morning\.md|README\.md)$"
)
MORNING_RE = re.compile(r"^## (\d+)\. (.+)$", re.M)
SOURCE_RE = re.compile(r"^\*\*来源\*\*：\[(.+)\]\((https?://[^)]+)\)$", re.M)


class PipelineError(RuntimeError):
    pass


class BudgetExceeded(PipelineError):
    pass


# ---------------------------------------------------------------- 日期规则
def _seed_int(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16)


def skip_day_for_week(iso_year: int, iso_week: int) -> dt.date:
    """每周随机跳过 1 天：用 ISO 周种子确定性计算，可复现、无需状态文件。

    注意：与 Muse 版的随机跳过日机制不同，同一周可能落在不同日期；
    影子对比期需在对比表中注明，正式切换后以本规则为准。
    """
    monday = dt.date.fromisocalendar(iso_year, iso_week, 1)
    offset = _seed_int(f"daily-ai-news-skip:{iso_year}-W{iso_week:02d}") % 7
    return monday + dt.timedelta(days=offset)


def is_skip_day(day: dt.date) -> bool:
    iso = day.isocalendar()
    return day == skip_day_for_week(iso[0], iso[1])


def item_count_for_date(day: dt.date) -> int:
    """随机 1-6 条：用日期种子确定性计算，重跑不漂移。"""
    return _seed_int(f"daily-ai-news-count:{day.isoformat()}") % 6 + 1


def morning_relpath(day: dt.date) -> str:
    return f"{day:%Y/%m}/{day.isoformat()}/morning.md"


def missing_dates(root: Path, today: dt.date, lookback: int = 7,
                  not_before: dt.date | None = None) -> list[dt.date]:
    """最近 lookback 天（含今天）内、非跳过日且 morning.md 缺失的日期，升序。

    not_before 用于正式切换日：切换前 Muse 版的跳过日落点与本规则不同，
    不得把切换前的跳过日误判为缺失而补传。
    """
    out = []
    for delta in range(lookback - 1, -1, -1):
        day = today - dt.timedelta(days=delta)
        if not_before is not None and day < not_before:
            continue
        if is_skip_day(day):
            continue
        if not (root / morning_relpath(day)).exists():
            out.append(day)
    return out


# ---------------------------------------------------------------- 路径白名单
def validate_write_paths(paths: list[str], deletions: list[str] | None = None) -> None:
    """未来生产写入的硬校验：只允许日期 morning.md 与 README.md，禁止任何删除。"""
    if deletions:
        raise PipelineError(f"禁止删除文件: {deletions}")
    for p in paths:
        if p.startswith("/") or ".." in Path(p).parts or "\\" in p:
            raise PipelineError(f"非法路径: {p}")
        if not ALLOWED_WRITE_RE.match(p):
            raise PipelineError(f"路径不在白名单内: {p}")


# ---------------------------------------------------------------- 预算与账本
@dataclass
class Budget:
    max_searches: int = 10
    max_input_tokens: int = 60_000
    max_output_tokens: int = 8_000
    max_cost_usd: float = 0.15
    monthly_budget_usd: float = MONTHLY_BUDGET_USD
    searches: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def estimated_cost_usd(self) -> float:
        return (
            self.searches * PRICE_SEARCH_EACH
            + self.input_tokens / 1_000_000 * PRICE_INPUT_PER_M
            + self.output_tokens / 1_000_000 * PRICE_OUTPUT_PER_M
        )

    def check(self) -> None:
        if self.searches > self.max_searches:
            raise BudgetExceeded(f"搜索次数超限: {self.searches}>{self.max_searches}")
        if self.input_tokens > self.max_input_tokens:
            raise BudgetExceeded(
                f"输入 token 超限: {self.input_tokens}>{self.max_input_tokens}")
        if self.output_tokens > self.max_output_tokens:
            raise BudgetExceeded(
                f"输出 token 超限: {self.output_tokens}>{self.max_output_tokens}")
        cost = self.estimated_cost_usd()
        if cost > self.max_cost_usd:
            raise BudgetExceeded(f"单次估算费用超限: ${cost:.4f}>${self.max_cost_usd}")

    def add_search(self) -> None:
        self.searches += 1
        self.check()

    def add_usage(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += int(input_tokens)
        self.output_tokens += int(output_tokens)
        self.check()


def read_ledger(path: Path) -> dict:
    if not path.exists():
        return {"months": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise PipelineError(f"预算账本损坏，拒绝继续: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("months"), dict):
        raise PipelineError("预算账本格式错误，拒绝继续")
    return data


def require_ledger_for_live(path: Path | None, day: dt.date,
                            monthly_budget_usd: float = MONTHLY_BUDGET_USD,
                            init: bool = False) -> dict:
    """真实 API 调用前的预算门禁（fail-closed）。

    账本缺失、损坏或本月累计已达上限时拒绝调用；只有显式 init
    （首次 live 前经人工确认）才允许创建空账本。Actions cache 丢失
    导致账本缺失时同样停止，避免月累计被重置后继续花钱。
    """
    if path is None:
        raise PipelineError("live 模式必须提供 --ledger 预算账本，拒绝调用真实 API")
    if not path.exists():
        if not init:
            raise PipelineError(
                "预算账本不存在（可能 cache 已丢失），拒绝调用真实 API；"
                "首次 live 请人工确认后用 --init-ledger 初始化")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"months": {}}, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    ledger = read_ledger(path)  # 损坏/格式错误在此抛错
    total = ledger_month_total(ledger, f"{day:%Y-%m}")
    if total >= monthly_budget_usd:
        raise BudgetExceeded(
            f"月预算已达上限: {day:%Y-%m} 累计 ${total:.4f} >= ${monthly_budget_usd}")
    return ledger


def ledger_month_total(ledger: dict, month: str) -> float:
    return float(ledger.get("months", {}).get(month, {}).get("cost_usd", 0.0))


def record_ledger(path: Path, day: dt.date, cost_usd: float,
                  monthly_budget_usd: float = MONTHLY_BUDGET_USD) -> dict:
    """把本次费用记入月账本；若将超过月预算则拒绝（超额停止）。"""
    ledger = read_ledger(path)
    month = f"{day:%Y-%m}"
    new_total = ledger_month_total(ledger, month) + cost_usd
    if new_total > monthly_budget_usd:
        raise BudgetExceeded(
            f"月预算超限: {month} 累计 ${new_total:.4f} > ${monthly_budget_usd}")
    entry = ledger["months"].setdefault(month, {"cost_usd": 0.0, "runs": 0})
    entry["cost_usd"] = round(new_total, 6)
    entry["runs"] = int(entry.get("runs", 0)) + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    tmp.replace(path)
    return ledger


# ---------------------------------------------------------------- 历史与去重
def normalize_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url.strip())
    query = [
        (k, v) for k, v in urllib.parse.parse_qsl(parts.query)
        if not k.lower().startswith(("utm_", "spm", "from", "ref"))
    ]
    return urllib.parse.urlunsplit((
        parts.scheme.lower(), parts.netloc.lower(),
        parts.path.rstrip("/") or "/",
        urllib.parse.urlencode(query), "",
    ))


def normalize_title(title: str) -> str:
    return re.sub(r"[\s\W_]+", "", title.lower(), flags=re.UNICODE)


def parse_morning(text: str) -> list[dict]:
    """解析 morning.md，返回 [{title, source_name, source_url}]；格式不符抛错。"""
    lines = text.splitlines()
    if not lines or not re.match(r"^# 每日 AI 事件 · \d{4}-\d{2}-\d{2}$", lines[0]):
        raise PipelineError("morning.md 标题行格式错误")
    if len(lines) < 3 or not lines[2].startswith("> 更新时间："):
        raise PipelineError("morning.md 更新时间行格式错误")
    if not text.endswith("\n"):
        raise PipelineError("morning.md 必须以换行结尾")
    titles = MORNING_RE.findall(text)
    sources = SOURCE_RE.findall(text)
    if not titles or len(titles) != len(sources):
        raise PipelineError("morning.md 条目标题与来源数量不一致")
    items = []
    for idx, ((num, title), (name, url)) in enumerate(zip(titles, sources), 1):
        if int(num) != idx:
            raise PipelineError("morning.md 条目编号不连续")
        items.append({"title": title.strip(), "source_name": name.strip(),
                      "source_url": url.strip()})
    return items


def collect_history(root: Path, before: dt.date, days: int = 14) -> dict:
    titles, urls = set(), set()
    for delta in range(1, days + 1):
        day = before - dt.timedelta(days=delta)
        path = root / morning_relpath(day)
        if not path.exists():
            continue
        for item in parse_morning(path.read_text(encoding="utf-8")):
            titles.add(normalize_title(item["title"]))
            urls.add(normalize_url(item["source_url"]))
    return {"titles": titles, "urls": urls}


def dedupe_candidates(candidates: list[dict], history: dict,
                      domain_blocklist: list[str] | None = None) -> list[dict]:
    blocklist = [d.lower() for d in (domain_blocklist or [])]
    seen_titles, seen_urls, out = set(), set(), []
    for c in candidates:
        url = (c.get("url") or "").strip()
        title = (c.get("title") or "").strip()
        if not url.startswith(("http://", "https://")) or not title:
            continue
        host = urllib.parse.urlsplit(url).netloc.lower()
        if any(host == d or host.endswith("." + d) for d in blocklist):
            continue
        nt, nu = normalize_title(title), normalize_url(url)
        if nt in seen_titles or nu in seen_urls:
            continue
        if nt in history["titles"] or nu in history["urls"]:
            continue
        seen_titles.add(nt)
        seen_urls.add(nu)
        out.append(c)
    return out


# ---------------------------------------------------------------- 外部 API
def retry_call(fn, attempts: int = 3, base_delay: float = 1.0, sleep=time.sleep):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except (urllib.error.URLError, TimeoutError, PipelineError) as exc:
            last = exc
            if isinstance(exc, BudgetExceeded):
                raise
            if i < attempts - 1:
                sleep(base_delay * (2 ** i))
    raise PipelineError(f"重试 {attempts} 次仍失败: {last}") from last


def _post_json(url: str, payload: dict, api_key: str, timeout: int = 60) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def tavily_search(query: str, day: dt.date, api_key: str, budget: Budget,
                  max_results: int = 10) -> list[dict]:
    budget.add_search()
    payload = {
        "query": query,
        "topic": "news",
        "search_depth": "basic",
        "max_results": max_results,
        "start_date": (day - dt.timedelta(days=1)).isoformat(),
        "end_date": day.isoformat(),
        "include_raw_content": False,
    }
    data = retry_call(lambda: _post_json(
        "https://api.tavily.com/search", payload, api_key))
    out = []
    for r in data.get("results", []):
        out.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "source_name": urllib.parse.urlsplit(r.get("url", "")).netloc,
            "published_date": r.get("published_date", ""),
            "content": (r.get("content") or "")[:2000],
        })
    return out


def deepseek_chat(messages: list[dict], api_key: str, budget: Budget,
                  model: str = "deepseek-v4-pro") -> str:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
    }
    data = retry_call(lambda: _post_json(
        "https://api.deepseek.com/chat/completions", payload, api_key))
    usage = data.get("usage") or {}
    budget.add_usage(usage.get("prompt_tokens", 0),
                     usage.get("completion_tokens", 0))
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise PipelineError(f"模型响应格式异常: {exc}") from exc


# ---------------------------------------------------------------- 生成与校验
def count_sentences(text: str) -> int:
    parts = [p for p in re.split(r"[。！？!?]+", text.strip()) if p.strip()]
    return len(parts)


def validate_model_items(data, candidates: list[dict],
                         expected_count: int) -> list[dict]:
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError as exc:
            raise PipelineError(f"模型输出不是合法 JSON: {exc}") from exc
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise PipelineError("模型输出缺少 items 数组")
    if len(items) != expected_count:
        raise PipelineError(f"条数不合规: {len(items)} != {expected_count}")
    candidate_urls = {(c.get("url") or "").strip() for c in candidates}
    seen = set()
    for item in items:
        for key in ("title", "summary", "source_name", "source_url"):
            if not str(item.get(key, "")).strip():
                raise PipelineError(f"模型条目缺少字段 {key}")
        url = str(item["source_url"]).strip()
        if url not in candidate_urls:
            raise PipelineError(f"来源链接不在候选集内（疑似编造）: {url}")
        if url in seen:
            raise PipelineError(f"来源链接重复: {url}")
        seen.add(url)
        n = count_sentences(str(item["summary"]))
        if not 2 <= n <= 3:
            raise PipelineError(f"摘要句数不合规（{n} 句）: {item['title']}")
    return items


def render_morning(day: dt.date, items: list[dict],
                   update_time: str | None = None) -> str:
    if update_time is None:
        update_time = dt.datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M")
    start = day - dt.timedelta(days=1)
    lines = [
        f"# 每日 AI 事件 · {day.isoformat()}",
        "",
        f"> 更新时间：{update_time}（北京时间）｜收录范围：{start.isoformat()} ~ "
        f"{day.isoformat()}｜摘要为自行整理，详情请以原文为准。",
        "",
    ]
    for i, item in enumerate(items, 1):
        lines += [
            f"## {i}. {item['title'].strip()}",
            "",
            item["summary"].strip(),
            "",
            f"**来源**：[{item['source_name'].strip()}]"
            f"({item['source_url'].strip()})",
            "",
        ]
    return "\n".join(lines).rstrip("\n") + "\n"


def build_messages(prompt_template: str, day: dt.date, count: int,
                   candidates: list[dict], history_titles: list[str]) -> list[dict]:
    system = prompt_template.replace("{count}", str(count)).replace(
        "{date}", day.isoformat())
    user = json.dumps({
        "date": day.isoformat(),
        "required_count": count,
        "history_titles_recent_14d": history_titles,
        "candidates": candidates,
    }, ensure_ascii=False)
    return [{"role": "system", "content": system},
            {"role": "user", "content": user}]


# ---------------------------------------------------------------- 主流程（影子）
@dataclass
class RunResult:
    status: str
    day: dt.date
    items: list[dict] = field(default_factory=list)
    report: dict = field(default_factory=dict)


def run_shadow(day: dt.date, root: Path, output_dir: Path,
               candidates: list[dict], model_fn,
               budget: Budget | None = None,
               prompt_template: str = "",
               history: dict | None = None,
               ledger_path: Path | None = None,
               update_time: str | None = None,
               ignore_skip_day: bool = False) -> RunResult:
    """影子运行：只写 output_dir 下的预览与报告，绝不写正式路径。

    model_fn(messages) -> str（模型 JSON 文本）。校验失败重试一次，
    仍失败则整次抛错、不产出预览文件。
    """
    budget = budget or Budget()
    output_dir = output_dir.resolve()
    if output_dir == root.resolve() or str(output_dir).startswith(
            str((root / f"{day:%Y}").resolve())):
        raise PipelineError("影子输出目录不得位于正式新闻路径内")
    history = history if history is not None else collect_history(root, day)
    count = item_count_for_date(day)

    if is_skip_day(day) and not ignore_skip_day:
        report = {"date": day.isoformat(), "status": "skip_day",
                  "skip_day": True, "items": 0}
        _write_report(output_dir, report)
        return RunResult("skip_day", day, [], report)

    existing = root / morning_relpath(day)
    deduped = dedupe_candidates(candidates, history)
    if len(deduped) < count:
        raise PipelineError(
            f"去重后候选不足: {len(deduped)} < 需要 {count} 条")
    messages = build_messages(prompt_template, day, count, deduped,
                              sorted(history["titles"])[:200])
    items, last_error = None, None
    for _ in range(2):  # 首次 + 校验失败重试一次
        raw = model_fn(messages)
        try:
            items = validate_model_items(raw, deduped, count)
            break
        except PipelineError as exc:
            last_error = exc
            messages = messages + [{
                "role": "user",
                "content": f"上次输出校验失败：{exc}。请修正后重新输出合法 JSON。",
            }]
    if items is None:
        raise PipelineError(f"模型输出校验失败（重试后仍失败）: {last_error}")

    budget.check()
    cost = budget.estimated_cost_usd()
    if ledger_path is not None:
        record_ledger(ledger_path, day, cost, budget.monthly_budget_usd)

    intended = [morning_relpath(day), "README.md"]
    validate_write_paths(intended)  # 影子期只校验、不真正写入
    text = render_morning(day, items, update_time=update_time)
    parse_morning(text)  # 自检格式
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_path = output_dir / "morning.preview.md"
    preview_path.write_text(text, encoding="utf-8")
    report = {
        "date": day.isoformat(),
        "status": "shadow_ok",
        "skip_day": False,
        "existing_formal_file": existing.exists(),
        "required_count": count,
        "items": len(items),
        "candidates_before_dedupe": len(candidates),
        "candidates_after_dedupe": len(deduped),
        "searches": budget.searches,
        "input_tokens": budget.input_tokens,
        "output_tokens": budget.output_tokens,
        "estimated_cost_usd": round(cost, 6),
        "monthly_budget_usd": budget.monthly_budget_usd,
        "monthly_budget_share_note": (
            f"本次估算 ${cost:.4f}，约占月预算 ${budget.monthly_budget_usd} "
            f"的 {cost / budget.monthly_budget_usd * 100:.2f}%；"
            "月累计由账本（Actions cache）记录，超额即停止。"),
        "intended_production_paths": intended,
        "wrote_formal_files": False,
    }
    _write_report(output_dir, report)
    return RunResult("shadow_ok", day, items, report)


def _write_report(output_dir: Path, report: dict) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")


def load_config() -> dict:
    path = ROOT / "config" / "sources.json"
    return json.loads(path.read_text(encoding="utf-8"))


def fixture_model_response(candidates: list[dict], count: int) -> str:
    """按 required_count 从候选生成准确数量的 fixture 模拟模型输出。

    只用于 fixture 模式；产出仍走与正式模式相同的数量校验、去重与
    文件格式验证。候选不足时明确抛错，不降低校验标准。
    """
    if len(candidates) < count:
        raise PipelineError(
            f"fixture 候选不足: {len(candidates)} < 需要 {count} 条")
    items = []
    for cand in candidates[:count]:
        title = cand["title"].replace("（测试数据）", "").strip()
        items.append({
            "title": title,
            "summary": (f"{title}，相关细节已在测试候选原文中给出。"
                        "该条为 fixture 模拟摘要，用于验证数量、去重与格式校验。"),
            "source_name": cand["source_name"],
            "source_url": cand["url"],
        })
    return json.dumps({"items": items}, ensure_ascii=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="每日 AI 新闻影子流水线")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD，默认北京时间今天")
    parser.add_argument("--root", default=str(ROOT),
                        help="仓库根目录（读历史/查缺失用，只读）")
    parser.add_argument("--output-dir", default=str(ROOT / "preview"))
    parser.add_argument("--fixture-dir", default=None,
                        help="fixture 目录（含 candidates.json/model_response.json），无密钥测试")
    parser.add_argument("--ledger", default=None, help="预算账本 JSON 路径")
    parser.add_argument("--init-ledger", action="store_true",
                        help="首次 live 前人工确认后初始化空预算账本")
    parser.add_argument("--ignore-skip-day", action="store_true",
                        help="影子对比时与 Muse 有效日期对齐，忽略本规则跳过日")
    parser.add_argument("--not-before", default=None,
                        help="补传扫描起始日（正式切换日），之前的日期不补传")
    args = parser.parse_args(argv)

    day = (dt.date.fromisoformat(args.date) if args.date
           else dt.datetime.now(BEIJING).date())
    root, output_dir = Path(args.root), Path(args.output_dir)
    prompt_template = (ROOT / "config" / "prompt.md").read_text(encoding="utf-8")
    budget = Budget()
    history = collect_history(root, day)

    print(f"日期 {day} 跳过日={is_skip_day(day)} 需要条数={item_count_for_date(day)}")
    print(f"最近 7 天缺失非跳过日期: "
          f"{[d.isoformat() for d in missing_dates(root, day, not_before=dt.date.fromisoformat(args.not_before) if args.not_before else None)]}")

    if args.fixture_dir:
        fixture = Path(args.fixture_dir)
        candidates = json.loads(
            (fixture / "candidates.json").read_text(encoding="utf-8"))
        deduped_fixture = dedupe_candidates(candidates, history)
        mock = fixture_model_response(
            deduped_fixture, item_count_for_date(day))
        model_fn = lambda messages: mock  # noqa: E731 - fixture 模式
    else:
        tavily_key = os.environ.get("TAVILY_API_KEY", "")
        deepseek_key = os.environ.get("DEEPSEEK_API_KEY", "")
        if not tavily_key or not deepseek_key:
            print("缺少 TAVILY_API_KEY / DEEPSEEK_API_KEY；"
                  "影子测试请用 --fixture-dir，或在仓库 Secrets 中配置后重试。",
                  file=sys.stderr)
            return 2
        try:
            require_ledger_for_live(
                Path(args.ledger) if args.ledger else None, day,
                init=args.init_ledger)
        except (PipelineError, BudgetExceeded) as exc:
            print(f"预算门禁未通过，未调用真实 API: {exc}", file=sys.stderr)
            return 1
        config = load_config()
        candidates = []
        for query in config["queries"]:
            candidates += tavily_search(query, day, tavily_key, budget,
                                        max_results=config.get("max_results_per_query", 10))
        candidates = dedupe_candidates(
            candidates, history, config.get("domain_blocklist", []))
        model_fn = lambda messages: deepseek_chat(  # noqa: E731
            messages, deepseek_key, budget,
            model=os.environ.get("LLM_MODEL", "deepseek-v4-pro"))

    try:
        result = run_shadow(
            day, root, output_dir, candidates, model_fn, budget=budget,
            prompt_template=prompt_template, history=history,
            ledger_path=Path(args.ledger) if args.ledger else None,
            ignore_skip_day=args.ignore_skip_day)
    except (PipelineError, BudgetExceeded) as exc:
        print(f"影子运行失败，未产出正式文件: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result.report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
