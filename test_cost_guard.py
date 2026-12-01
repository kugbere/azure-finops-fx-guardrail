import json
import unittest
from cost_guard import (
    calculate_monthly_cost,
    evaluate_budget,
    select_vm_hourly_price,
)


class TestCostGuard(unittest.TestCase):
    def test_select_vm_hourly_price_linux_and_windows(self):
        sample_items = [
            {
                "skuName": "B2s Spot",
                "meterName": "B2s Spot",
                "productName": "Virtual Machines BS Series",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.009,
            },
            {
                "skuName": "B2s Low Priority",
                "meterName": "B2s Low Priority",
                "productName": "Virtual Machines BS Series",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.010,
            },
            {
                "skuName": "B2s",
                "meterName": "B2s",
                "productName": "Virtual Machines BS Series",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.0416,
            },
            {
                "skuName": "B2s",
                "meterName": "B2s",
                "productName": "Virtual Machines BS Series Windows",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.0596,
            },
        ]
        self.assertEqual(select_vm_hourly_price(sample_items, "Linux"), 0.0416)
        self.assertEqual(select_vm_hourly_price(sample_items, "Windows"), 0.0596)

    def test_select_vm_hourly_price_raises_when_no_match(self):
        with self.assertRaises(ValueError):
            select_vm_hourly_price([], "Linux")

    def test_calculate_monthly_cost(self):
        self.assertEqual(calculate_monthly_cost(0.0416, 2), 60.74)
        with self.assertRaises(ValueError):
            calculate_monthly_cost(-0.05, 1)

    def test_evaluate_budget_passes_when_within_limits(self):
        result = evaluate_budget(
            total_usd=150.0,
            total_ngn=240000.0,
            budget_usd=200.0,
            budget_ngn=320000.0,
        )
        self.assertTrue(result["passed"])
        self.assertFalse(result["usd_breached"])
        self.assertFalse(result["ngn_breached"])
        self.assertEqual(result["usd_utilization_pct"], 75.0)
        self.assertEqual(result["ngn_utilization_pct"], 75.0)

    def test_evaluate_budget_blocks_on_ngn_fx_breach(self):
        # Simulates USD staying within budget while FX depreciation pushes NGN over cap
        result = evaluate_budget(
            total_usd=190.0,
            total_ngn=342000.0,
            budget_usd=200.0,
            budget_ngn=320000.0,
        )
        self.assertFalse(result["passed"])
        self.assertFalse(result["usd_breached"])
        self.assertTrue(result["ngn_breached"])

    def test_infrastructure_config_is_valid(self):
        with open("infrastructure.json", "r", encoding="utf-8") as f:
            config = json.load(f)

        self.assertGreater(config["monthly_budget_usd"], 0)
        self.assertGreater(config["monthly_budget_ngn"], 0)
        self.assertGreater(len(config["resources"]), 0)

        for res in config["resources"]:
            for field in ("name", "sku", "region", "os", "quantity"):
                self.assertIn(field, res)
            self.assertGreater(res["quantity"], 0)


if __name__ == "__main__":
    unittest.main()
