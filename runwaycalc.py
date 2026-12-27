#!/usr/bin/env python
"""runwaycalc: 创业公司现金跑道 / 盈亏平衡 / 情景敏感性的确定性离线算术。

给定起始现金、月收入、月增长率、月支出与可选融资：
  - 逐月模拟现金，算可用跑道月数（分数月，按当月内线性耗尽）与现金转负月份；
  - 算月收入 >= 月支出 的盈亏平衡月份、到盈亏平衡前最大累计缺口与额外所需现金；
  - 给出一组预设情景（增长降/收入降/支出升/组合下行/无融资）的敏感性表。

纯标准库、不联网、不调用模型。是给定假设下的算术，不是预测或财务建议。
"""

from __future__ import annotations

import argparse
import json
import math
import sys

__version__ = "0.1.0"
DEFAULT_MONTHS = 120
ASSUMPTIONS = [
    "收入按月复合增长：month_m 收入 = revenue × (1 + growth_pct/100)^(m-1)，增长率恒定到预测期末",
    "支出恒定（不随增长/通胀自动上升）；收入与支出都发生在每月内，现金在月末结算",
    "融资额在期初一次性加入可用现金（不计估值、稀释、利息、里程碑与后续轮次）",
    "跑道月数在现金转负的当月内线性插值（分数月）；未在预测期内转负则记 null 并给 horizon_months",
    "不建模税费、应收/应付账期、资本开支、汇兑、季节性、客户流失明细、信用额度、利息与融资条款",
    "这是给定输入的确定性算术，不是财务、税务、投资或融资建议；真实决策请用银行/会计口径并做多情景压力测试",
]


class InputError(ValueError):
    pass


def _check_inputs(cash, revenue, growth_pct, expenses, financing, months):
    for name, value in (
        ("cash", cash),
        ("revenue", revenue),
        ("expenses", expenses),
        ("financing", financing),
        ("growth-pct", growth_pct),
    ):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise InputError(f"{name} 必须是有限数字")
    if cash < 0:
        raise InputError("cash 不能为负")
    if revenue < 0:
        raise InputError("revenue 不能为负")
    if expenses < 0:
        raise InputError("expenses 不能为负")
    if financing < 0:
        raise InputError("financing 不能为负")
    if growth_pct <= -100.0:
        raise InputError("growth-pct 必须大于 -100（-100 表示收入归零）")
    if (
        isinstance(months, bool)
        or not isinstance(months, int)
        or months < 1
        or months > 1200
    ):
        raise InputError("months 必须是 1..1200 的整数")


def simulate(
    cash: float,
    revenue: float,
    growth_pct: float,
    expenses: float,
    financing: float = 0.0,
    months: int = DEFAULT_MONTHS,
) -> dict:
    """逐月模拟，返回跑道/盈亏平衡/缺口等核心指标（未做展示舍入）。"""
    _check_inputs(cash, revenue, growth_pct, expenses, financing, months)
    g = growth_pct / 100.0
    initial_cash = cash + financing
    balance = initial_cash
    first_net_burn = expenses - revenue
    breakeven_month = None
    runway_months = None
    cash_negative_month = None
    cash_at_horizon = None
    max_deficit_before_breakeven = 0.0
    cumulative_deficit = 0.0
    for m in range(1, months + 1):
        rev_m = revenue * ((1.0 + g) ** (m - 1))
        net_burn = expenses - rev_m
        if breakeven_month is None and rev_m >= expenses - 1e-12:
            breakeven_month = m
        if breakeven_month is None:
            cumulative_deficit += max(0.0, net_burn)
            max_deficit_before_breakeven = max(
                max_deficit_before_breakeven, cumulative_deficit
            )
        after = balance - net_burn
        if after < 0 and runway_months is None:
            # 在当月内线性耗尽：月初 balance，当月净消耗 max(net_burn, ...) 为正
            frac = (balance / net_burn) if net_burn > 0 else 0.0
            frac = min(1.0, max(0.0, frac))
            runway_months = (m - 1) + frac
            cash_negative_month = m
            balance = after
            # 继续跑完剩余月份只为记录期末现金（若已经为负则继续按公式消耗）
        else:
            balance = after
        if m == months:
            cash_at_horizon = balance
    static_runway = (initial_cash / first_net_burn) if first_net_burn > 0 else None
    extra_needed = None
    if breakeven_month is not None:
        extra_needed = max(0.0, max_deficit_before_breakeven - initial_cash)
    return {
        "initial_cash": initial_cash,
        "cash": cash,
        "financing": financing,
        "revenue": revenue,
        "growth_pct": growth_pct,
        "expenses": expenses,
        "months_horizon": months,
        "first_month_net_burn": first_net_burn,
        "monthly_net_burn_at_month_1": first_net_burn,
        "static_runway_months": static_runway,
        "runway_months": runway_months,
        "runway_within_horizon": runway_months is not None,
        "cash_negative_month": cash_negative_month,
        "breakeven_month": breakeven_month,
        "reached_breakeven_within_horizon": breakeven_month is not None,
        "max_cumulative_deficit_before_breakeven": max_deficit_before_breakeven
        if breakeven_month is not None
        else None,
        "additional_cash_needed_to_reach_breakeven": extra_needed,
        "cash_at_horizon": cash_at_horizon,
    }


def scenarios(
    cash: float,
    revenue: float,
    growth_pct: float,
    expenses: float,
    financing: float = 0.0,
    months: int = DEFAULT_MONTHS,
    shock_growth_pp: float = 5.0,
    shock_revenue_pct: float = 10.0,
    shock_expenses_pct: float = 10.0,
) -> list[dict]:
    """围绕基准生成一组透明的情景模拟（不预测概率）。"""
    for name, val in (
        ("shock-growth-pp", shock_growth_pp),
        ("shock-revenue-pct", shock_revenue_pct),
        ("shock-expenses-pct", shock_expenses_pct),
    ):
        if not math.isfinite(val) or val < 0:
            raise InputError(f"{name} 必须是非负有限数")
    if growth_pct - shock_growth_pp <= -100.0:
        raise InputError("growth-pct - shock-growth-pp 必须大于 -100")
    cases = [("base", cash, revenue, growth_pct, expenses, financing)]
    cases.append(
        (
            f"growth_down_{shock_growth_pp:g}pp",
            cash,
            revenue,
            growth_pct - shock_growth_pp,
            expenses,
            financing,
        )
    )
    cases.append(
        (
            f"revenue_down_{shock_revenue_pct:g}pct",
            cash,
            revenue * (1.0 - shock_revenue_pct / 100.0),
            growth_pct,
            expenses,
            financing,
        )
    )
    cases.append(
        (
            f"expenses_up_{shock_expenses_pct:g}pct",
            cash,
            revenue,
            growth_pct,
            expenses * (1.0 + shock_expenses_pct / 100.0),
            financing,
        )
    )
    cases.append(
        (
            "downside_combo",
            cash,
            revenue * (1.0 - shock_revenue_pct / 100.0),
            growth_pct - shock_growth_pp,
            expenses * (1.0 + shock_expenses_pct / 100.0),
            financing,
        )
    )
    if financing > 0:
        cases.append(("no_financing", cash, revenue, growth_pct, expenses, 0.0))
    out = []
    for name, c, r, g, e, f in cases:
        res = simulate(c, r, g, e, f, months)
        out.append(
            {
                "name": name,
                "cash": c,
                "revenue": r,
                "growth_pct": g,
                "expenses": e,
                "financing": f,
                "runway_months": res["runway_months"],
                "breakeven_month": res["breakeven_month"],
                "first_month_net_burn": res["first_month_net_burn"],
                "additional_cash_needed_to_reach_breakeven": res[
                    "additional_cash_needed_to_reach_breakeven"
                ],
                "runway_within_horizon": res["runway_within_horizon"],
            }
        )
    return out


def _fmt_money(x: float, currency: str = "$") -> str:
    sign = "-" if x < 0 else ""
    return f"{sign}{currency}{abs(x):,.0f}"


def _fmt_months(x) -> str:
    return "预测期内不会转负" if x is None else f"{x:.2f} 个月"


def plan(
    cash,
    revenue,
    growth_pct,
    expenses,
    financing=0.0,
    months=DEFAULT_MONTHS,
    shock_growth_pp=5.0,
    shock_revenue_pct=10.0,
    shock_expenses_pct=10.0,
    currency="$",
) -> dict:
    base = simulate(cash, revenue, growth_pct, expenses, financing, months)
    scen = scenarios(
        cash,
        revenue,
        growth_pct,
        expenses,
        financing,
        months,
        shock_growth_pp,
        shock_revenue_pct,
        shock_expenses_pct,
    )

    # 展示用舍入（保持 JSON 干净可读）；内部计算不提前舍入
    def rounded(d):
        out = dict(d)
        for k in (
            "initial_cash",
            "cash",
            "financing",
            "revenue",
            "expenses",
            "first_month_net_burn",
            "monthly_net_burn_at_month_1",
            "static_runway_months",
            "runway_months",
            "max_cumulative_deficit_before_breakeven",
            "additional_cash_needed_to_reach_breakeven",
            "cash_at_horizon",
        ):
            if out.get(k) is not None:
                out[k] = round(out[k], 2)
        return out

    rs = []
    for s in scen:
        t = dict(s)
        for k in (
            "runway_months",
            "first_month_net_burn",
            "additional_cash_needed_to_reach_breakeven",
        ):
            if t.get(k) is not None:
                t[k] = round(t[k], 2)
        rs.append(t)
    return {
        "tool": "runwaycalc",
        "version": __version__,
        "currency": currency,
        "inputs": {
            "cash": cash,
            "revenue": revenue,
            "growth_pct": growth_pct,
            "expenses": expenses,
            "financing": financing,
            "months": months,
            "shock_growth_pp": shock_growth_pp,
            "shock_revenue_pct": shock_revenue_pct,
            "shock_expenses_pct": shock_expenses_pct,
        },
        "base": rounded(base),
        "scenarios": rs,
        "assumptions": ASSUMPTIONS,
        "disclaimer": "确定性算术与透明情景，不是财务、税务、投资或融资建议；不构成预测或保证。",
    }


def format_report(r: dict) -> str:
    cur = r["currency"]
    b = r["base"]
    lines = [
        "runwaycalc · 创业公司现金跑道与盈亏平衡（确定性算术，非财务建议）",
        f"起始: 现金 {_fmt_money(b['cash'], cur)} + 融资 {_fmt_money(b['financing'], cur)} = 可用 {_fmt_money(b['initial_cash'], cur)}",
        f"月收入 {_fmt_money(b['revenue'], cur)}（月增长 {b['growth_pct']:g}%）| 月支出 {_fmt_money(b['expenses'], cur)} | 预测期 {b['months_horizon']} 个月",
        f"第 1 个月经营净消耗: {_fmt_money(b['first_month_net_burn'], cur)}（负数表示当月盈利）",
    ]
    if b["breakeven_month"] is not None:
        rev_be = b["revenue"] * (
            (1 + b["growth_pct"] / 100.0) ** (b["breakeven_month"] - 1)
        )
        lines.append(
            f"盈亏平衡月: 第 {b['breakeven_month']} 个月（当月收入约 {_fmt_money(rev_be, cur)} ≥ 支出 {_fmt_money(b['expenses'], cur)}）"
        )
        extra = b["additional_cash_needed_to_reach_breakeven"]
        lines.append(
            f"到盈亏平衡前最大累计缺口 {_fmt_money(b['max_cumulative_deficit_before_breakeven'], cur)}；在给定起点现金下还需额外现金 {_fmt_money(extra, cur)}"
        )
    else:
        lines.append(
            f"盈亏平衡月: 预测期 {b['months_horizon']} 个月内未达到（收入未追上月支出）"
        )
    lines.append(
        f"可用跑道: {_fmt_months(b['runway_months'])}"
        + (
            f"（第 {b['cash_negative_month']} 个月末现金转负）"
            if b["cash_negative_month"]
            else "（预测期内现金不转负）"
        )
    )
    lines.append(
        f"不考虑增长的静态跑道（可用现金 ÷ 第 1 月净消耗）: "
        + (
            f"{b['static_runway_months']:.2f} 个月"
            if b["static_runway_months"] is not None
            else "不适用（第 1 月已不烧钱）"
        )
    )
    lines.append("")
    lines.append("情景敏感性（透明假设，不是概率预测）:")
    lines.append(
        f"{'情景':<26} {'跑道(月)':>12} {'盈亏平衡月':>10} {'第1月净消耗':>14}"
    )
    for s in r["scenarios"]:
        rw = "超出预测期" if s["runway_months"] is None else f"{s['runway_months']:.2f}"
        be = "未达到" if s["breakeven_month"] is None else f"第{s['breakeven_month']}月"
        lines.append(
            f"{s['name']:<26} {rw:>12} {be:>10} {_fmt_money(s['first_month_net_burn'], cur):>14}"
        )
    lines.append("")
    lines.append(
        "边界: " + ASSUMPTIONS[1] + "；" + ASSUMPTIONS[3] + "；" + ASSUMPTIONS[4] + "。"
    )
    lines.append(r["disclaimer"])
    return "\n".join(lines)


def build_parser():
    p = argparse.ArgumentParser(
        prog="runwaycalc",
        description="创业公司现金跑道/盈亏平衡/情景敏感性确定性计算器（离线、零依赖、非财务建议）。",
    )
    p.add_argument("--cash", type=float, required=True, help="当前账面现金（非负）")
    p.add_argument("--revenue", type=float, required=True, help="当前月收入（非负）")
    p.add_argument(
        "--growth-pct",
        "--growth",
        dest="growth_pct",
        type=float,
        default=0.0,
        help="月收入环比增长率百分数（如 8 表示每月 +8%%；默认 0）",
    )
    p.add_argument(
        "--expenses", type=float, required=True, help="当前月支出/月烧钱总额（非负）"
    )
    p.add_argument(
        "--financing", type=float, default=0.0, help="期初一次性到账的融资额（默认 0）"
    )
    p.add_argument(
        "--months",
        type=int,
        default=DEFAULT_MONTHS,
        help=f"预测期月数（默认 {DEFAULT_MONTHS}，范围 1..1200）",
    )
    p.add_argument(
        "--shock-growth-pp",
        type=float,
        default=5.0,
        help="情景：增长率下调的百分点（默认 5）",
    )
    p.add_argument(
        "--shock-revenue-pct",
        type=float,
        default=10.0,
        help="情景：起始收入下调百分数（默认 10）",
    )
    p.add_argument(
        "--shock-expenses-pct",
        type=float,
        default=10.0,
        help="情景：月支出上调百分数（默认 10）",
    )
    p.add_argument("--currency", default="$", help="仅用于显示（默认 $）")
    p.add_argument("--json", action="store_true", help="输出机读 JSON")
    p.add_argument("--version", action="version", version=f"runwaycalc {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    try:
        result = plan(
            args.cash,
            args.revenue,
            args.growth_pct,
            args.expenses,
            args.financing,
            args.months,
            args.shock_growth_pp,
            args.shock_revenue_pct,
            args.shock_expenses_pct,
            args.currency,
        )
    except InputError as e:
        print(f"runwaycalc: 输入错误: {e}", file=sys.stderr)
        return 2
    print(
        json.dumps(result, ensure_ascii=False, indent=2)
        if args.json
        else format_report(result)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
