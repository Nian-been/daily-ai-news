#!/usr/bin/env python3
"""根据所有 morning.md 重建首页 README。勿手改 README。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def count_items(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    return len(re.findall(r"^## \d+\. ", text, flags=re.M))

def main():
    files = sorted(ROOT.glob("20*/[0-9][0-9]/20*-??-??/morning.md"))
    # 按月分组
    by_month = {}
    for f in files:
        # 路径: YYYY/MM/YYYY-MM-DD/morning.md
        date = f.parent.name  # YYYY-MM-DD
        month = date[:7]  # YYYY-MM
        by_month.setdefault(month, []).append((date, f))
    lines = []
    lines.append("# 每日 AI 事件")
    lines.append("")
    lines.append("每天收录当天最热的 AI 新闻摘要，附原始来源链接，摘要为自行整理，详情请以原文为准。")
    lines.append("")
    lines.append("仓库：https://github.com/Nian-been/daily-ai-news")
    lines.append("")
    for month in sorted(by_month, reverse=True):
        lines.append(f"<details open>")
        lines.append(f"<summary>{month}</summary>")
        lines.append("")
        lines.append("| 日期 | 当日新闻 |")
        lines.append("| --- | ---: |")
        for date, f in sorted(by_month[month], reverse=True):
            n = count_items(f)
            rel = f.relative_to(ROOT).as_posix()
            lines.append(f"| [{date}]({rel}) | {n} 条 |")
        lines.append("")
        lines.append("</details>")
        lines.append("")
    (ROOT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"README rebuilt: {len(files)} days")

if __name__ == "__main__":
    main()
