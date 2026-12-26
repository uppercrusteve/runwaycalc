# runwaycalc [![CI](https://github.com/uppercrusteve/runwaycalc/actions/workflows/ci.yml/badge.svg)](https://github.com/uppercrusteve/runwaycalc/actions/workflows/ci.yml)

离线、确定性的创业公司现金跑道计算器：给定现金、月收入、月增长率、月支出与可选融资，算可用跑道月数、盈亏平衡月份、到盈亏平衡前的资金缺口，以及一组透明的下行情景敏感性——纯标准库、不联网、不调用模型、不是财务建议。

> **TL;DR (English):** runwaycalc is a zero-dependency, offline Python CLI for startup cash runway arithmetic. Given starting cash, monthly revenue, a constant monthly growth rate, monthly expenses and optional upfront financing, it simulates month by month to report fractional runway months (or null if cash never turns negative within the horizon), the first break-even month (revenue ≥ expenses), the maximum cumulative funding gap before break-even and extra cash needed, plus deterministic downside sensitivities (lower growth, lower revenue, higher expenses, combined downside, no financing). It is arithmetic under explicit assumptions — not a forecast, valuation, or financial/tax/investment advice.

## 做什么

- **现金跑道**：从 `期初可用现金 = cash + financing` 出发，逐月计算 `月收入_m = revenue × (1 + growth_pct/100)^(m-1)`、`当月经营净消耗 = expenses - 月收入_m`、`月末现金 = 月初现金 - 当月经营净消耗`。
  - 首次出现月末现金 < 0 时，在当月内按线性插值算**分数跑道月数**：`(m-1) + 月初现金 / 当月净消耗`；同时报告 `cash_negative_month`（第几个月末转负）。
  - 若在预测期 `--months`（默认 120）内现金不转负，则 `runway_months = null`（报告会写明"预测期内现金不转负"）；不把"融资后能活"误报成一个有限跑道。
  - 额外给出**不考虑增长的静态跑道** `期初可用现金 ÷ 第 1 月净消耗`（若第 1 月不烧钱则为 null）作对照。
- **盈亏平衡月**：第一个满足 `月收入_m ≥ 月支出` 的月份（若第 1 月已满足则为 1；预测期内未达到则为 null）。到盈亏平衡前的**最大累计缺口**按每月正净消耗累加；`additional_cash_needed_to_reach_breakeven = max(0, 最大累计缺口 - 期初可用现金)`，告诉你按当前起点还需额外多少钱才能撑到盈亏平衡。
- **情景敏感性**（默认参数可调 `--shock-growth-pp` / `--shock-revenue-pct` / `--shock-expenses-pct`）：
  - `base`：基准；
  - `growth_down_5pp`：月增长率下调 5 个百分点；
  - `revenue_down_10pct`：起始月收入下调 10%；
  - `expenses_up_10pct`：月支出上调 10%；
  - `downside_combo`：以上三项同时发生；
  - 若 `financing > 0` 再加 `no_financing`：去掉融资后的对照。
  每个情景输出跑道月数、盈亏平衡月、第 1 月净消耗与额外所需现金。情景是固定的透明算术，不是概率分布或预测。
- 中文人类可读报告或 `--json` 机读结果；同一输入输出确定一致；`--currency` 只控制显示符号（默认 `$`）。

## 怎么跑

```bash
# 1) 跑道示例：现金 $100,000、月收入 $0、月支出 $10,000，无增长 → 10.00 个月（第 11 个月末转负）
python runwaycalc.py --cash 100000 --revenue 0 --growth-pct 0 --expenses 10000 --months 24

# 2) 增长与盈亏平衡：现金 $250,000、月收入 $30,000、月增长 8%、月支出 $42,000
python runwaycalc.py --cash 250000 --revenue 30000 --growth-pct 8 --expenses 42000
# -> 第 6 个月达到盈亏平衡（收入约 $44,080 >= 支出 $42,000）；到盈亏平衡前最大累计缺口约 $34,002，起点现金足够，跑道不转负

# 3) 资金不足：现金 $10,000 时同一组参数 → 跑道 0.83 个月，还需额外现金约 $24,002 才能撑到第 6 个月盈亏平衡
python runwaycalc.py --cash 10000 --revenue 30000 --growth-pct 8 --expenses 42000 --months 24

# 4) 有融资与下行情景：期初融资 $200,000，对比无融资情景；输出 JSON
python runwaycalc.py --cash 100000 --revenue 10000 --growth-pct 10 --expenses 30000 --financing 200000 --months 60 --json

# 5) 自定义冲击：增长率下调 5 个百分点、收入下调 20%、支出上调 25%
python runwaycalc.py --cash 100000 --revenue 20000 --growth-pct 5 --expenses 50000 --months 24 --shock-growth-pp 5 --shock-revenue-pct 20 --shock-expenses-pct 25
```

零第三方依赖，Python 3.9+（只用标准库 `math`/`argparse`/`json`/`sys`）。`--growth-pct` 与 `--growth` 等价（每月百分数，如 8=+8%/月，允许负增长但必须 > -100）。退出码：`0` 计算完成；`2` 输入/参数错误。`--json` 输出包含 `inputs`、`base`（`runway_months`/`cash_negative_month`/`breakeven_month`/`max_cumulative_deficit_before_breakeven`/`additional_cash_needed_to_reach_breakeven`/`cash_at_horizon` 等）、`scenarios`、`assumptions`、`disclaimer`。

```bash
python -m unittest discover -s . -t .     # 18 个 unittest
```

## CI

GitHub Actions 在 `push`、`pull_request`、`workflow_dispatch` 时用 Python 3.10、3.12、3.13 跑同一套 18 个 unittest；权限最小 `permissions: contents: read`，`timeout-minutes: 10`，并按 concurrency 取消同一 ref 的旧运行（`.github/workflows/ci.yml`）。上面的 badge 即该工作流状态。

## 公式与示例（可手算复核）

- `月收入_m = revenue × (1 + growth_pct/100)^(m-1)`；`当月净消耗_m = expenses - 月收入_m`；`月末现金_m = 月初现金_m - 当月净消耗_m`。
- `盈亏平衡月 = min{m : 月收入_m ≥ expenses}`；到该月之前（不含该月）的正净消耗之和为最大累计缺口。
- 若 `月末现金_m < 0` 首次出现：`runway_months = (m-1) + 月初现金_m / 当月净消耗_m`（`当月净消耗_m > 0`）。
- 默认示例：`cash=100000, revenue=20000, growth=5%, expenses=50000` → 第 1 月净消耗 30,000，静态跑道 3.33 月；考虑增长后跑道约 3.49 月，第 4 个月末转负；第 20 个月收入追上支出；到盈亏平衡前最大累计缺口约 339,219.92，按起点现金还需额外约 239,219.92。
- `downside_combo` 默认：增长 `growth_pct - shock_growth_pp`、起始收入 `revenue × (1 - shock_revenue_pct/100)`、支出 `expenses × (1 + shock_expenses_pct/100)`。

## 诚实边界

- **只是给定假设下的确定性算术，不是预测或财务建议**：月增长率恒定、月支出恒定、融资期初一次性到账；不建模税费、社保/工资增长、支付/平台手续费、应收/应付账期、库存/资本开支、汇兑、季节性、客户流失明细、定价变化、信用额度/贷款利息、融资条款/估值/稀释、里程碑与后续轮次。真实经营的现金流通常更不规则。
- **舍入与边界**：报告与 JSON 展示四舍五入到 2 位；内部用浮点计算，临界值可能因小数精度差 0.01；敏感断言请以原始公式或更高精度复算。跑道是现金首次转负月份内的线性插值，不是"还能发几个月工资"的会计口径。
- **预测期 `--months` 之外不推断**：未在预测期内转负时 `runway_months=null`，不代表永远安全；`cash_at_horizon` 只是把恒定假设外推到期末的机械结果（可能非常大或已为负），不是估值或预测。盈亏平衡月若未在预测期内达到则为 null；若增长率为负，可能只短暂达到盈亏平衡后再次恶化，本工具只报告首次达到月，不评估可持续性。
- **融资仅一次加入现金**：`financing` 只加到期初可用现金，不计算稀释、到期/回购条款或融资后的估值；`no_financing` 情景只是去掉这笔钱的对照。
- **情景敏感性不是概率/压力测试全部**：五个（或六个）离散情景是透明假设示例，不是蒙特卡洛、置信区间或最坏情况保证；真实决策请结合会计/税务顾问、银行现金流表、多种独立模型与安全边际。
- **不构成财务、税务、投资、法律或融资建议**，也不保证你提供的数据真实完整；请自行核验输入并承担决策风险。

## 上游

- 问题域来自 2026-12-27 nightshift 雷达（`radar/2026-12-27/raw.json` 219 条、`scored.json` 219 条，A/B/C = 7/105/107；gate `gate-pass cpu=48% avail=5534MB`）中的 `Jakeschincariol/founder-skill`（GitHub API 元数据 MIT，雷达时 7,165 stars / 查询 7,166 stars，创建于 2026-10-07，11 个面向创业者的 Claude skills，描述 "Eleven free Claude skills that test a business before you launch it..."）。其 README 介绍 `founder-cfo` 用 `unit_economics.py` 做单位经济、贡献毛利、日盈亏平衡、第一年逐月现金流、所需现金、回本与 what-ifs。
- 本仓仅借鉴「创业决策要先把现金流算清楚、并把假设摊开」这一问题域；没有读取或复制 `unit_economics.py`、任何 `SKILL.md`、示例 JSON、商业规则或基准数据。`runwaycalc` 是独立编写的纯标准库离线 CLI，专注**月收入增长下的现金跑道**、盈亏平衡与资金缺口、以及透明的下行情景敏感性，不提供提示词、不调用模型、不做调查/营销/定价建议。详见 `upstream.md`。

## 许可

MIT，见 `LICENSE`。代码、测试与文档为本仓原创。

## 原创

- 零依赖纯标准库实现：逐月复利收入模拟、现金转负月份内线性插值的分数跑道、静态跑道对照、首次盈亏平衡月、到盈亏平衡最大累计缺口与额外所需现金、五个/六个透明情景敏感性。
- 独立设计的 CLI 与 JSON 契约：`--cash --revenue --growth-pct/--growth --expenses --financing --months --shock-growth-pp --shock-revenue-pct --shock-expenses-pct --currency --json`；有限数/NaN/Inf/负数/边界/范围校验，统一 `InputError` 与退出码 2；中文可读报告与确定性 JSON。
- 全部 18 个 unittest 自写：零收入定常消耗、分数跑道与恰好为 0 边界、增长案例（跑道 3.49、第 20 月盈亏平衡、最大缺口/额外现金）、已有现金足够 vs 资金不足、融资与无融资情景、第 1 月即盈利、收入等于支出、超出预测期、复利盈亏平衡月、默认与自定义情景、冲击参数校验、输入校验、JSON 结构与确定性、CLI 人类/JSON/货币/`--growth` 别名、非法输入退出码 2、报告分支、`--version/--help`。
