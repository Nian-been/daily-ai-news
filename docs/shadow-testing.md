# 影子测试说明（阶段 1）

## 为什么影子期不能用 schedule

GitHub Actions 的 `schedule` 触发只在默认分支（main）上运行。阶段 1 的代码只在迁移分支上，且不得修改 main 中的正式新闻数据，因此影子工作流 `.github/workflows/daily-ai-news-shadow.yml` 故意不含 `schedule`，正式发布工作流本阶段不创建。

影子触发方式只有两种：

1. 同仓库迁移分支向 main 发起的 `pull_request`（只运行测试与 fixture 生成，不合并即不影响 main）。
2. 手动 `workflow_dispatch`，可选 `fixture`（无密钥测试数据）或 `live`（调用真实 API，需先配置 Secrets）模式，可指定日期。**限制**：`workflow_dispatch` 只有在工作流文件进入默认分支后才能从 GitHub 界面/API 正常触发；影子期文件只在迁移分支上，实际触发靠 `pull_request`，不要为此提前修改 main。不使用 `pull_request_target`。

## 影子产物与安全边界

- 工作流权限只有 `permissions: contents: read`，没有任何写权限，无法提交或推送。
- 产物只能是 Actions Artifacts：`preview/morning.preview.md` 与 `preview/report.json`，保留 14 天，正好覆盖 14 天影子对比期。
- 代码层再加一道：影子运行只写输出目录，正式路径只做白名单校验（`validate_write_paths`：仅 `YYYY/MM/YYYY-MM-DD/morning.md` 与 `README.md`，禁止删除），绝不真正写入。
- 未来生产写入只用 `GITHUB_TOKEN`（只限本仓库、本次运行），不使用 PAT；提交作者为 `github-actions[bot]`。
- 现有 Muse 定时任务在影子期照常运行，不停用、不修改；正式新闻仍以 Muse 版为准。

## 需要配置的 Secrets（用户本人在仓库设置页填入）

仓库 Settings → Secrets and variables → Actions → New repository secret：

| 名称 | 用途 | 何时需要 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek V4 Pro 模型调用 | live 影子 / 正式运行 |
| `TAVILY_API_KEY` | Tavily 新闻搜索 | live 影子 / 正式运行 |

可选变量：`LLM_MODEL`（默认 `deepseek-v4-pro`）。密钥不经聊天传递，不写进代码与日志。fork 的 PR 拿不到 Secrets，会自动走 fixture 模式。

## 预算监控（月上限 5 美元）

- 单次硬上限：搜索 ≤10 次、输入 ≤60,000 token、输出 ≤8,000 token、估算费用 ≤0.15 美元；任一超限立即停止且不产出预览文件。
- 估算单价：DeepSeek V4 Pro 高峰输入 $1.32/M、输出 $3.96/M；Tavily basic 按 $0.008/次估算（免费额度内实际为 0，估算偏保守）。
- 月累计账本 `.budget/ledger.json` 通过 Actions cache 跨运行保存（恢复用前缀匹配、保存用带 run_id 的新 key，因为 cache 条目不可变）；账本损坏或月累计将超过 5 美元时拒绝继续。
- 每次运行的 `report.json` 记录搜索次数、token、估算费用及其占月预算比例。
- 已知限制：cache 可能被 GitHub 清理（长期未访问或超容量），账本丢失会导致月累计从 0 重新计，因此 cache 账本不能视为绝对可靠的硬上限。
- 真实 API 测试前门禁（已实现 fail-closed）：live 模式必须提供账本且账本存在、可读、格式正确、本月累计未达 5 美元，否则在调用任何真实 API 前停止；首次 live 需人工确认后用 `--init-ledger` 初始化。cache 丢失导致账本缺失时同样停止，不自动重置。
- 持久化与告警（live 前必须完成）：DeepSeek 采用预付费且不自动充值、充值额不超过月预算，Tavily 用免费额度或后台用量告警；两家后台都设置消费/用量告警。更持久的账本方案（预览分支状态文件或上一运行 artifact 回读）在 live 影子开始前评估确定，未确定前不跑 live。

## 跳过日与条数的确定性规则

- 跳过日：以 ISO 周为种子哈希出周一至周日中的一天，每周恰好 1 天，可复现、无需状态文件。注意与 Muse 版随机跳过日的落点可能不同，对比表需注明。
- 条数：以日期为种子哈希出 1–6 条，重跑不漂移。
- 补传：每次扫描最近 7 天非跳过且文件缺失的日期；已存在则幂等跳过。影子期只在报告中列出缺失日期，不真正补写正式文件。正式切换时必须传 `--not-before <切换日>`，避免把切换前 Muse 版的跳过日（落点与本规则不同，如 2026-W50 Muse 版跳过 12-09、本规则为 12-13）误判为缺失而补传。

## 14 天影子对比验收表

每天记录一行，Muse 版为基准：

| 日期 | Muse 条数 | Actions 条数 | 链接全可打开 | 与历史重复 | 格式一致 | 事实错误 | 重要新闻覆盖 | 中文可读性 | 估算费用 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 例：2026-12-12 |  |  | 是/否 | 0 | 是/否 | 0 | 相当/偏弱/偏强 | 通过/待改 | $ |  |

验收门槛：链接有效率 100%、重复 0、格式逐项一致、事实错误 0、条数合规、覆盖不明显弱于 Muse 版、中文摘要经用户确认、月费用估算在 5 美元内。全部通过后才进入切换阶段；切换需另行确认（合并工作流到 main、启用正式 schedule、观察 3 天后停用 Muse 任务）。

## 阶段 1 验收清单

- [ ] 全部单元测试通过（`python3 -m unittest discover -s tests -v`）
- [ ] fixture 模式生成预览 morning.md，格式与历史样本一致
- [ ] 工作流无 `schedule`、权限仅 `contents: read`、无提交/推送步骤
- [ ] 路径白名单拒绝白名单外路径与删除（有测试覆盖）
- [ ] 预算超限（单次/月累计）能停止且不产出（有测试覆盖）
- [ ] 模型编造链接、条数/句数不合规会被校验拒绝（有测试覆盖）
- [ ] 未修改 main、未修改现有 Muse 定时任务、未使用 PAT/浏览器绕过
- [ ] 用户已配置或明确暂缓配置两个 Secrets（live 影子前必须）

## RSS 暂未加入的影响与补齐计划

当前候选池只靠 Tavily 新闻搜索，未加入 RSS。影响：可能漏掉中文媒体首发、实验室官方博客等尚未被搜索索引及时收录的内容，覆盖率可能弱于 Muse 版的新闻搜索。补齐计划：在 live 影子对比开始前，逐一验证候选 RSS feed 真实可达、更新频率与字段完整性后才写入 `config/sources.json`，不编造 feed 地址；若验证后仍决定不加，需在对比报告中明确记录覆盖率差异。

## 14 天对比的日期对齐

对比期以 Muse 版的有效运行日期为基准：Muse 跳过日不计入对比样本；Actions 影子在 Muse 有效日期上运行，若该日恰为 Actions 规则跳过日，用 `--ignore-skip-day` 强制生成预览以便同日对比，并在对比表注明。正式切换后才启用 Actions 自身的跳过日规则，并传 `--not-before <切换日>` 避免误补。

## 已知警告记录

- Node.js 20 弃用警告（checkout@v4 / setup-python@v5 / cache@v4 / upload-artifact@v4 运行时）：暂记录，正式切换前与 action SHA 固定一并统一处理，不为此单独升级无关依赖。
- 2026-12-11 首次 PR fixture 运行失败复盘：当天 required_count=4 而旧 fixture 固定输出 3 条，数量校验正确拦截。修复为 fixture 按 required_count 动态生成、候选扩充至 9 条（去重后 8 条有效）；同次 cache 保存异常是因为生成在记账前失败、`.budget/ledger.json` 不存在，工作流已改为账本文件存在时才保存。
