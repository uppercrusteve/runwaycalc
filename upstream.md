# upstream — runwaycalc

## 借鉴了谁

- 主上游：`Jakeschincariol/founder-skill`（GitHub: https://github.com/Jakeschincariol/founder-skill ，MIT，雷达采集时 7,165 stars、查询时 7,166 stars；创建于 `2026-10-07T01:07:13Z`，pushedAt `2026-10-07T01:07:17Z`；Python，11 个面向创业者的 Claude skills）。其 `founder-cfo` 用 `unit_economics.py` 做单位经济/贡献毛利/盈亏平衡/第一年逐月现金流/所需现金/回本/what-ifs。
- 选题信号：2026-12-27 `radar/2026-12-27/raw.json` 由 `search:"SKILL.md" in:readme stars:>30` 收录；`scored.json` 为 B 档 45.1（mit、permissive；7165★）。当日 A 档仍以大型 skill 合集为主；创业公司创始人对「现金还能撑几个月、何时盈亏平衡、下行情景下差多少钱」有直接且金额明确的高意图需求。已发布 43 个夜景仓库里没有创业现金流/跑道算术工具（pricelift 是订阅定价 A/B NRPU 检验，slocredit 是 SRE 错误预算，主题不同）。
- 另一位 lead 安排的 `cmdrisk`、`gedcomcheck` 与本候选互不重叠。

## 借鉴了什么

- 只借鉴问题域：创业决策先把现金流/单位经济算清楚、明确假设与 what-if 情景（上游 README 提到 `founder-cfo` 的 break-even、cash needed、year 1 month by month、what-ifs）。
- 模型与公式为本仓独立设计：月收入按月复合增长 `revenue × (1+g)^(m-1)`、支出恒定、期初一次性融资；逐月现金模拟、现金转负月内线性插值的分数跑道、静态跑道对照、首次盈亏平衡月、到盈亏平衡最大累计缺口与额外现金、五个/六个透明情景敏感性。均为公开的基础财务算术，不含上游专有算法或基准。
- 只阅读了上游公开 README 与 GitHub API 元数据确认问题域、MIT 许可与 stars；**没有读取或复制 `skills/founder-cfo/unit_economics.py`、任何 `SKILL.md` 正文、示例 JSON、评分规则、模板或品牌素材**。

## 许可

- 上游 `Jakeschincariol/founder-skill`：MIT（GitHub API `license.spdx_id = MIT`）。
- 本仓 `runwaycalc`：MIT，见 `LICENSE`，版权人 `runwaycalc contributors`。
- 仅用 Python 标准库（`math`、`argparse`、`json`、`sys`）；无第三方依赖、无网络、无模型调用、无 vendor 代码。

## 我们加了什么 / 原创边界

- 独立离线 CLI（不是 Claude 插件/skill）：一条命令输出中文报告或 `--json`，包含起始可用现金、月收入/增长/支出、第 1 月净消耗、盈亏平衡月及其当月收入、最大累计缺口、额外所需现金、分数跑道与转负月份、静态跑道对照、情景敏感性表、假设列表与免责声明。
- 可调参数：`--financing`、`--months`（1..1200）、`--growth-pct/--growth`、三个冲击参数 `--shock-growth-pp/--shock-revenue-pct/--shock-expenses-pct`、`--currency`、`--json`。
- 边界与校验：所有输入必须有限且符合区间；拒绝负现金/收入/支出/融资、增长率 ≤ -100、预测期越界/非整数、负冲击、冲击后增长 ≤ -100；错误统一 `InputError` 退出码 2；输出确定性可复算。
- 18 个 unittest 覆盖：零收入定常消耗、分数跑道/恰好为 0、增长案例、已有现金足够/不足、融资/无融资对照、第 1 月盈利、收支相等、超出预测期、复利盈亏平衡月、默认/自定义情景、冲击/输入校验、JSON 结构/确定性、CLI 输出/别名/非法参数退出码 2、报告分支与 `--version/--help`。
- 诚实边界写入 README/输出：不是预测或财务建议；不建模税费/手续费/账期/资本开支/流失明细/利息/融资条款；固定假设外推、情景不是概率保证；临界值有浮点舍入。
