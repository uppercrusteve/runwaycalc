import contextlib
import io
import json
import unittest

import runwaycalc as rw


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = rw.main(argv)
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 2
    return code, out.getvalue(), err.getvalue()


class RunwayCalcTest(unittest.TestCase):
    def test_zero_revenue_constant_burn(self):
        r = rw.simulate(120000, 0, 0, 10000)
        self.assertEqual(r["first_month_net_burn"], 10000)
        self.assertEqual(r["runway_months"], 12.0)
        self.assertEqual(r["cash_negative_month"], 13)
        self.assertTrue(r["runway_within_horizon"])
        self.assertIsNone(r["breakeven_month"])
        self.assertEqual(r["static_runway_months"], 12.0)
        self.assertIsNone(r["additional_cash_needed_to_reach_breakeven"])
        self.assertLess(r["cash_at_horizon"], 0)

    def test_fractional_runway_and_exact_boundary(self):
        frac = rw.simulate(100000, 0, 0, 30000)
        self.assertAlmostEqual(frac["runway_months"], 3.0 + 10000 / 30000, places=9)
        self.assertEqual(frac["cash_negative_month"], 4)
        exact = rw.simulate(50000, 0, 0, 10000)
        self.assertEqual(exact["runway_months"], 5.0)
        self.assertEqual(
            exact["cash_negative_month"], 6
        )  # 第 5 月末刚好为 0，第 6 月末转负
        one = rw.simulate(10000, 0, 0, 30000, months=1)
        self.assertAlmostEqual(one["runway_months"], 1 / 3, places=9)
        self.assertEqual(one["cash_negative_month"], 1)
        self.assertEqual(one["months_horizon"], 1)

    def test_growth_case_runway_breakeven_and_gap(self):
        r = rw.simulate(100000, 20000, 5, 50000)
        self.assertAlmostEqual(r["first_month_net_burn"], 30000)
        self.assertAlmostEqual(r["static_runway_months"], 100000 / 30000, places=9)
        self.assertAlmostEqual(r["runway_months"], 3.4860787782847567, places=6)
        self.assertEqual(r["cash_negative_month"], 4)
        self.assertEqual(r["breakeven_month"], 20)
        self.assertAlmostEqual(
            r["max_cumulative_deficit_before_breakeven"], 339219.922, places=2
        )
        self.assertAlmostEqual(
            r["additional_cash_needed_to_reach_breakeven"], 239219.922, places=2
        )
        self.assertTrue(r["reached_breakeven_within_horizon"])

    def test_breakeven_within_existing_cash_no_extra_needed(self):
        r = rw.plan(250000, 30000, 8, 42000)["base"]
        self.assertIsNone(r["runway_months"])
        self.assertFalse(r["runway_within_horizon"])
        self.assertEqual(r["breakeven_month"], 6)
        self.assertAlmostEqual(
            r["max_cumulative_deficit_before_breakeven"], 34001.97, places=2
        )
        self.assertEqual(r["additional_cash_needed_to_reach_breakeven"], 0.0)
        self.assertAlmostEqual(r["static_runway_months"], 20.83, places=2)

    def test_low_cash_needs_extra_money_to_reach_breakeven(self):
        r = rw.plan(10000, 30000, 8, 42000)["base"]
        self.assertEqual(r["breakeven_month"], 6)
        self.assertAlmostEqual(r["runway_months"], 0.83, places=2)
        self.assertEqual(r["cash_negative_month"], 1)
        self.assertAlmostEqual(
            r["max_cumulative_deficit_before_breakeven"], 34001.97, places=2
        )
        self.assertAlmostEqual(
            r["additional_cash_needed_to_reach_breakeven"], 24001.97, places=2
        )

    def test_financing_extends_runway_and_no_financing_scenario(self):
        r = rw.plan(100000, 10000, 10, 30000, 200000, months=60)
        b = r["base"]
        self.assertEqual(b["initial_cash"], 300000)
        self.assertEqual(b["financing"], 200000)
        self.assertIsNone(b["runway_months"])  # 融资后撑到盈亏平衡月 13 且现金不再转负
        self.assertEqual(b["breakeven_month"], 13)
        scen = {s["name"]: s for s in r["scenarios"]}
        self.assertIn("no_financing", scen)
        nf = scen["no_financing"]
        self.assertEqual(nf["financing"], 0.0)
        self.assertAlmostEqual(nf["runway_months"], 5.8, places=2)
        self.assertEqual(nf["breakeven_month"], 13)
        self.assertAlmostEqual(
            nf["additional_cash_needed_to_reach_breakeven"], 46157.16, places=2
        )
        self.assertNotIn(
            "no_financing",
            {s["name"] for s in rw.plan(250000, 30000, 8, 42000)["scenarios"]},
        )

    def test_profitable_from_month_one(self):
        r = rw.plan(50000, 60000, 5, 50000)
        b = r["base"]
        self.assertEqual(b["breakeven_month"], 1)
        self.assertEqual(b["first_month_net_burn"], -10000)
        self.assertIsNone(b["runway_months"])
        self.assertIsNone(b["static_runway_months"])
        self.assertEqual(b["additional_cash_needed_to_reach_breakeven"], 0.0)
        scen = {s["name"]: s for s in r["scenarios"]}
        self.assertAlmostEqual(scen["downside_combo"]["runway_months"], 50.0, places=2)
        self.assertIsNone(scen["downside_combo"]["breakeven_month"])
        self.assertEqual(scen["revenue_down_10pct"]["breakeven_month"], 1)

    def test_flat_revenue_equals_expenses(self):
        r = rw.simulate(50000, 10000, 0, 10000)
        self.assertEqual(r["breakeven_month"], 1)
        self.assertEqual(r["first_month_net_burn"], 0)
        self.assertIsNone(r["runway_months"])
        self.assertIsNone(r["static_runway_months"])
        self.assertEqual(r["cash_at_horizon"], 50000)

    def test_beyond_horizon(self):
        r = rw.simulate(10000000, 1000, 1, 2000, months=24)
        self.assertIsNone(r["runway_months"])
        self.assertIsNone(r["breakeven_month"])
        self.assertFalse(r["runway_within_horizon"])
        self.assertEqual(r["static_runway_months"], 10000)
        self.assertEqual(r["months_horizon"], 24)
        self.assertGreater(r["cash_at_horizon"], 0)
        self.assertAlmostEqual(r["cash_at_horizon"], 9978973.46, places=2)

    def test_breakeven_month_uses_compounded_revenue(self):
        # 10000*1.1^3=13310 < 14000；10000*1.1^4=14641 >= 14000 -> 第 5 个月
        r = rw.simulate(1000000, 10000, 10, 14000, months=24)
        self.assertEqual(r["breakeven_month"], 5)
        self.assertIsNone(r["runway_months"])
        # 若现金很小，仍能算盈亏平衡月与额外所需现金
        r2 = rw.simulate(1000, 10000, 10, 14000, months=24)
        self.assertEqual(r2["breakeven_month"], 5)
        self.assertLess(r2["runway_months"], 1.0)
        self.assertGreater(r2["additional_cash_needed_to_reach_breakeven"], 0)

    def test_scenarios_values_and_names(self):
        r = rw.plan(100000, 20000, 5, 50000, months=24)
        names = [s["name"] for s in r["scenarios"]]
        self.assertEqual(
            names,
            [
                "base",
                "growth_down_5pp",
                "revenue_down_10pct",
                "expenses_up_10pct",
                "downside_combo",
            ],
        )
        sc = {s["name"]: s for s in r["scenarios"]}
        self.assertEqual(sc["base"]["runway_months"], 3.49)
        self.assertEqual(sc["base"]["breakeven_month"], 20)
        self.assertEqual(sc["growth_down_5pp"]["runway_months"], 3.33)
        self.assertIsNone(sc["growth_down_5pp"]["breakeven_month"])
        self.assertEqual(sc["revenue_down_10pct"]["runway_months"], 3.23)
        self.assertEqual(sc["revenue_down_10pct"]["breakeven_month"], 22)
        self.assertEqual(sc["expenses_up_10pct"]["runway_months"], 2.94)
        self.assertEqual(sc["expenses_up_10pct"]["breakeven_month"], 22)
        self.assertEqual(sc["downside_combo"]["runway_months"], 2.70)
        self.assertIsNone(sc["downside_combo"]["breakeven_month"])
        self.assertEqual(sc["downside_combo"]["first_month_net_burn"], 37000.0)

    def test_custom_shocks_and_shock_validation(self):
        r = rw.plan(
            100000,
            20000,
            10,
            50000,
            months=24,
            shock_growth_pp=2,
            shock_revenue_pct=20,
            shock_expenses_pct=25,
        )
        names = [s["name"] for s in r["scenarios"]]
        self.assertIn("growth_down_2pp", names)
        self.assertIn("revenue_down_20pct", names)
        self.assertIn("expenses_up_25pct", names)
        sc = {s["name"]: s for s in r["scenarios"]}
        self.assertEqual(sc["growth_down_2pp"]["growth_pct"], 8)
        self.assertEqual(sc["revenue_down_20pct"]["revenue"], 16000)
        self.assertEqual(sc["expenses_up_25pct"]["expenses"], 62500)
        for bad in (
            {"shock_growth_pp": -1},
            {"shock_revenue_pct": -0.1},
            {"shock_expenses_pct": float("nan")},
        ):
            with self.assertRaises(rw.InputError, msg=bad):
                rw.scenarios(100000, 20000, 10, 50000, **bad)
        with self.assertRaises(rw.InputError):
            rw.scenarios(
                100000, 20000, 5, 50000, shock_growth_pp=105
            )  # 5 - 105 <= -100
        ok = rw.scenarios(
            100000, 20000, 5, 50000, shock_growth_pp=5, shock_revenue_pct=100
        )
        self.assertEqual(
            {s["name"] for s in ok} >= {"growth_down_5pp", "revenue_down_100pct"}, True
        )

    def test_input_validation(self):
        cases = [
            dict(cash=-1, revenue=100, growth_pct=5, expenses=50),
            dict(cash=100, revenue=-1, growth_pct=5, expenses=50),
            dict(cash=100, revenue=100, growth_pct=5, expenses=-1),
            dict(cash=100, revenue=100, growth_pct=-100, expenses=50),
            dict(cash=100, revenue=100, growth_pct=5, expenses=50, financing=-1),
            dict(cash=float("nan"), revenue=1, growth_pct=0, expenses=1),
            dict(cash=100, revenue=float("inf"), growth_pct=0, expenses=1),
            dict(cash=100, revenue=1, growth_pct=0, expenses=1, months=0),
            dict(cash=100, revenue=1, growth_pct=0, expenses=1, months=1201),
            dict(cash=100, revenue=1, growth_pct=0, expenses=1, months=1.5),
            dict(cash=100, revenue=1, growth_pct=0, expenses=1, months=True),
        ]
        for kwargs in cases:
            with self.assertRaises(rw.InputError, msg=kwargs):
                rw.simulate(**kwargs)

    def test_plan_structure_rounding_and_determinism(self):
        r = rw.plan(100000, 20000, 5, 50000, months=24)
        self.assertEqual(r["tool"], "runwaycalc")
        self.assertEqual(r["version"], "0.1.0")
        self.assertEqual(len(r["assumptions"]), 6)
        self.assertIn("不是财务", r["disclaimer"])
        for key in (
            "initial_cash",
            "runway_months",
            "breakeven_month",
            "static_runway_months",
            "first_month_net_burn",
            "max_cumulative_deficit_before_breakeven",
            "additional_cash_needed_to_reach_breakeven",
            "cash_at_horizon",
        ):
            self.assertIn(key, r["base"])
        self.assertEqual(r["base"]["runway_months"], 3.49)
        for s in r["scenarios"]:
            self.assertEqual(round(s["runway_months"] or 0, 2), s["runway_months"] or 0)
        self.assertEqual(
            json.dumps(r, sort_keys=True),
            json.dumps(rw.plan(100000, 20000, 5, 50000, months=24), sort_keys=True),
        )

    def test_cli_json_human_currency_and_growth_alias(self):
        argv = [
            "--cash",
            "100000",
            "--revenue",
            "20000",
            "--growth",
            "5",
            "--expenses",
            "50000",
            "--months",
            "24",
        ]
        code, out, err = run_cli(argv + ["--json"])
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["inputs"]["growth_pct"], 5.0)
        self.assertEqual(data["base"]["runway_months"], 3.49)
        self.assertEqual(data["base"]["breakeven_month"], 20)
        self.assertEqual(len(data["scenarios"]), 5)
        code2, out2, _ = run_cli(
            [
                "--cash",
                "100000",
                "--revenue",
                "20000",
                "--growth-pct",
                "5",
                "--expenses",
                "50000",
                "--months",
                "24",
                "--currency",
                "€",
            ]
        )
        self.assertEqual(code2, 0)
        self.assertIn("€", out2)
        self.assertIn("情景敏感性", out2)
        self.assertIn("非财务建议", out2)
        self.assertEqual(
            data["base"]["runway_months"],
            json.loads(run_cli(argv + ["--json"])[1])["base"]["runway_months"],
        )

    def test_cli_invalid_inputs_return_2(self):
        cases = [
            ["--cash", "-1", "--revenue", "100", "--expenses", "50"],
            ["--cash", "100", "--revenue", "-1", "--expenses", "50"],
            ["--cash", "100", "--revenue", "100", "--expenses", "-1"],
            [
                "--cash",
                "100",
                "--revenue",
                "100",
                "--growth-pct",
                "-100",
                "--expenses",
                "50",
            ],
            [
                "--cash",
                "100",
                "--revenue",
                "100",
                "--growth-pct",
                "0",
                "--expenses",
                "50",
                "--months",
                "0",
            ],
            [
                "--cash",
                "100",
                "--revenue",
                "100",
                "--growth-pct",
                "0",
                "--expenses",
                "50",
                "--shock-growth-pp",
                "-1",
            ],
            [
                "--cash",
                "100",
                "--revenue",
                "100",
                "--growth-pct",
                "5",
                "--expenses",
                "50",
                "--shock-growth-pp",
                "105",
            ],
        ]
        for argv in cases:
            code, out, err = run_cli(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("输入错误", err)
            self.assertEqual(out, "")
        for argv in ([], ["--cash", "100"], ["--revenue", "1", "--expenses", "1"]):
            code, _, _ = run_cli(argv)
            self.assertEqual(code, 2, argv)

    def test_format_report_branches(self):
        no_growth = rw.plan(120000, 0, 0, 10000)
        txt = rw.format_report(no_growth)
        self.assertIn("12.00 个月", txt)
        self.assertIn("第 13 个月末现金转负", txt)
        self.assertIn("个月内未达到", txt)
        example = rw.format_report(rw.plan(250000, 30000, 8, 42000))
        self.assertIn("第 6 个月", example)
        self.assertIn("预测期内现金不转负", example)
        self.assertIn("还需额外现金 $0", example)
        low = rw.format_report(rw.plan(10000, 30000, 8, 42000))
        self.assertIn("还需额外现金 $24,002", low)
        profit = rw.format_report(rw.plan(50000, 60000, 5, 50000))
        self.assertIn("第 1 个月", profit)
        self.assertIn("不适用", profit)

    def test_version_and_help_exit_zero(self):
        code, out, _ = run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertIn("runwaycalc 0.1.0", out)
        code, out, _ = run_cli(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("--growth-pct", out)
        self.assertIn("--financing", out)


if __name__ == "__main__":
    unittest.main()
