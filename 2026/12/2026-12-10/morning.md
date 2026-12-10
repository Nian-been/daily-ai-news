# 每日 AI 事件 · 2026-12-10

> 更新时间：2026-12-10 10:00（北京时间）｜收录范围：2026-12-09 ~ 2026-12-10｜摘要为自行整理，详情请以原文为准。

## 1. Anthropic 禁止用 Claude 破解广泛使用的加密

Anthropic 更新使用政策，禁止用 Claude 研究破解广泛使用的加密的新方法，也禁止求解其安全性所依赖的数学难题，相关防护已在 Claude Opus 5.5、Fable 5.2 与 Mythos 5.2 上生效。这一限制甚至覆盖其网络验证计划中的受审核安全研究人员，Anthropic 预计受影响的会话不到 Opus 总量的 0.006%。此举接续上周 Anthropic 与 OpenAI 联合披露模型发现互联网加密弱点一事，也引发学界对公开密码学研究受限的争议。

**来源**：[TechCrunch](https://techcrunch.com/2026/12/08/anthropic-bans-use-of-claude-to-research-vulnerabilities-in-widely-used-encryption/)

## 2. 谷歌 Gemini 智能体全球推广，推出“Minis”同事型助手

谷歌 12 月 9 日起向全球各规模企业推广 Gemini 智能体，将其嵌入 Gmail、Docs、Sheets 等 Workspace 应用，可跨 Slack 等第三方服务完成多步骤任务。同期推出的“Minis”是可处理重复性工作的定制化子智能体，其中团队 Minis 拥有独立的 Workspace 账号、邮箱与日历，像新同事一样被分配工作。企业管理员还可为智能体接入 Anthropic 的 Claude Opus 5.5 与 Sonnet 5.5，OpenAI 模型将于下周以预览形式加入。

**来源**：[Neowin](https://www.neowin.net/news/google-rolls-out-its-universal-gemini-agent-to-businesses-worldwide/)

## 3. 信通院“方升”12 月榜：Claude Fable 5.2 登顶，MiniMax M4 为前十唯一国产模型

中国信通院 12 月 9 日发布“方升”大模型基准 12 月结果，对 30 余个国内外模型与智能体开展 132 次系统评估，综合榜由 Anthropic 的 Claude Fable 5.2 居首，OpenAI 的 GPT-6.2 Astra 位列第二。稀宇科技 MiniMax M4 以 61.5 分排名第十，是前十中唯一的国产模型，也是国产第一。报告还指出，2026 年大模型综合能力提升超 30%，国产开源模型的词元吞吐速率较 2025 年提升约 116%。

**来源**：[快科技](https://news.mydrivers.com/1/1172/1172194.htm)

## 4. 英国 AISI：开源 Kimi K3.1 Pro 网络攻击能力追平半年前的闭源前沿

英国 AI 安全研究所 12 月 8 日公布新的网络攻击靶场结果，月之暗面开源权重模型 Kimi K3.1 Pro 在三个模拟企业网络靶场上的表现与 2026 年 6 月的闭源模型 Claude Mythos 5 相当。在“Doing Life”靶场中，Kimi 10 次尝试完成 3 次完整攻击，Mythos 5 为 2 次；最难的靶场两者均未攻破。AISI 指出，2026 年 6 月的前沿能力如今已可通过开源权重获得，单次成功攻击的平均 API 成本约为 42 美元。

**来源**：[UK AI Security Institute](https://www.aisi.gov.uk/blog/kimi-k3-1-pro-performs-comparably-to-claude-mythos-5-on-our-new-cyber-ranges)

## 5. OpenAI 协助发现 NemesIIS 严重漏洞，补丁发布后数小时即遭利用

Searchlight Cyber 研究员借助 OpenAI 的 Daybreak 模型发现 IIS 与 ASP.NET Framework 中的预认证远程代码执行漏洞 NemesIIS（CVE-2026-142748，CVSS 9.8），双方 12 月 2 日联合报告微软，微软于 12 月 8 日随补丁星期二发布修复。OpenAI 还用 Codex 追踪确认该漏洞波及 Exchange 与 SharePoint，并协助制定临时缓解措施。补丁发布后数小时内即出现野外利用报告，36 小时内已有 1400 多家机构受影响。

**来源**：[AI In Context](https://aiincontext.com/articles/openai-used-codex-to-verify-critical-nemesiis-bug-across-exchange-and-sharepoint)
