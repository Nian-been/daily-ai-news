# 每日 AI 事件 · 2026-12-11

> 更新时间：2026-12-11 10:00（北京时间）｜收录范围：2026-12-10 ~ 2026-12-11｜摘要为自行整理，详情请以原文为准。

## 1. OpenAI 今日关停 GPT-5 与 o3 等六个 API 模型

OpenAI 自 12 月 11 日起停止通过其 API 接受 gpt-5、gpt-5-mini、gpt-5-nano、gpt-5-pro、o3 与 o3-pro 六个模型的请求，带日期的快照版本与基于它们的微调版本也随之退役，公司早在 6 月 11 日就已发出通知。官方指定的替代模型分别为 gpt-6.2-sol、gpt-6.1-terra 与 gpt-6-luna，两个 pro 版本则改为在 Responses API 中以 reasoning.mode 设为 pro 的方式调用。仍在代码中写死旧模型 ID 的应用当天起会直接报错，需要完成迁移与参数调整。

**来源**：[TechBag](https://www.thetechbag.com/blog/openai-retires-gpt-5-o3-api-11-december-gpt-4o-14-january)

## 2. Midjourney 发布 V9 并设为默认，输入提示词即可实时预览

Midjourney 12 月 10 日发布新一代图像模型 V9，并将其设为网站与 Discord 的默认模型，用户仍可随时切回 V8.2。网页端新增边输入提示词边生成预览的功能，模型可处理最长达上一代四倍的提示词，图内文字与简单示意图的渲染也有所改善。新版本还带来替代旧 2K 的 4K 放大器，以及面向复杂提示词的“思考模式”，曾订阅但当前无付费计划的用户可获赠 25 张免费图。

**来源**：[AlexTech.ai](https://www.alextech.ai/en/news/midjourney-v9-becomes-the-default-previews-appear-as-you-type/)

## 3. 谷歌 DeepMind 推出 AlphaFold Kinome，预测细胞信号传导

谷歌 DeepMind 12 月 10 日推出 AI 模型 AlphaFold Kinome，用于预测激酶如何修饰蛋白质、细胞如何处理信号，被视为向构建虚拟细胞迈出的一步。该模型可对全长蛋白质进行 3D 建模，表现优于多肽实验室测试，并将激酶搜索范围缩小近 3 倍。DeepMind 还将联合 EMBL-EBI 在 AlphaFold 数据库发布 6 个物种的预测数据，并推出面向 Antigravity 的新工具，帮助 AI 智能体把细胞信号传导与其他生物数据关联起来。

**来源**：[TradingView](https://cn.tradingview.com/news/panews:817aec3e7e3f9:0/)

## 4. 阿里巴巴成立企业 AI 事业部，整合千问办公、钉钉等团队

阿里巴巴 12 月 9 日宣布在 ATH 事业群下成立企业 AI 事业部，整合千问办公、钉钉、Qoder、瓴羊团队及其负责的企业级软件产品，面向 AI 时代打造统一解决方案，服务企业客户的 AI 业务升级。新事业部由陈宇森整体统筹，丁宇、朋新宇向其汇报，其中丁宇负责千问办公和 Qoder 的产研工作，朋新宇则组建新的技术服务团队。此前千问办公主打企业办公智能体，Qoder 侧重 AI 编程，瓴羊聚焦企业数据智能。

**来源**：[IT之家](https://www.ithome.com/1/039/100.htm)

## 5. AI 搜索公司 Exa 完成 5 亿美元 D 轮融资，估值 70 亿美元

为 AI 应用提供搜索工具的 Exa Labs 完成 5 亿美元融资，估值达 70 亿美元，本轮由 Menlo Ventures 领投，TCV、Tiger Global、Evantic Capital 与 Sapphire Ventures 跟投，距其 5 月的 2.5 亿美元融资仅约七个月。Exa 的旗舰产品是面向 AI 模型的搜索 API，并已把业务从网页内容扩展到专有数据与精选数据集。公司表示将用新资金继续扩充数据集目录，重点包括卫星图像与海洋观测等数据。

**来源**：[SiliconANGLE](https://siliconangle.com/2026/12/09/exa-raises-500m-more-to-help-ai-applications-search-the-web/)
