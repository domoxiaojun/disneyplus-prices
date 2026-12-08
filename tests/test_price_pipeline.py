import json
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path

from disney_price_change_detector import DisneyPriceChangeDetector
from disney_rate_converter import COUNTRY_INFO, extract_prices_and_currency, process_prices

ROOT = Path(__file__).resolve().parents[1]
RATES = {"CNY": 7, **{info["currency"]: 1 for info in COUNTRY_INFO.values()}, "AUD": 1.5, "TWD": 32}


def read(relative):
    return json.loads((ROOT / relative).read_text())


class DisneyPipelineTests(unittest.TestCase):
    def test_dollar_market_and_explicit_currency(self):
        fixtures = [("AU", "AUD"), ("NZ", "NZD"), ("CA", "CAD")]
        for market, expected in fixtures:
            with self.subTest(market=market):
                self.assertEqual(
                    extract_prices_and_currency("Monthly: $24.99 Select plan Yearly: $249.99", COUNTRY_INFO[market]),
                    ({"monthly": Decimal("24.99"), "annual": Decimal("249.99")}, expected),
                )
        self.assertEqual(extract_prices_and_currency("Monthly: USD $9.99", COUNTRY_INFO["AU"])[1], "USD")
        self.assertEqual(
            extract_prices_and_currency("NTD 285/month or NTD 2,790/year", COUNTRY_INFO["TW"]),
            ({"monthly": Decimal("285"), "annual": Decimal("2790")}, "TWD"),
        )

    def test_local_formats_and_no_mislabeled_annual(self):
        for market, text, expected in [
            ("PE", "Mensual: PEN 49,90 Anual: PEN 418,90", ("49.90", "418.90")),
            ("CL", "Mensual: CLP 8.490 Anual: CLP 91.390", ("8490", "91390")),
            ("MX", "Mensual: MXN 249 Anual: MXN 2,169", ("249", "2169")),
            ("JP", "1,670 JPY/month 16,700 JPY/year If you are billed through Apple, 16,800 JPY/year", ("1670", "16700")),
        ]:
            with self.subTest(market=market):
                prices, _ = extract_prices_and_currency(text, COUNTRY_INFO[market])
                self.assertEqual((prices["monthly"], prices["annual"]), tuple(map(Decimal, expected)))
        prices, _ = extract_prices_and_currency("Mensal: R$ 49,90 Anual: R$ 34 por mês**", COUNTRY_INFO["BR"])
        self.assertEqual(prices, {"monthly": Decimal("49.90")})

    def test_archived_feed_keeps_base_plan_and_prices(self):
        output = process_prices(read("archive/2026/12/disneyplus_prices_20261206_081534.json"), RATES)
        self.assertEqual(len(output) - 1, 81)
        plans = {row["plan_name"]: row for row in output["AU"]["plans"]}
        self.assertEqual(plans["Disney+ Premium"]["annual_price_original"], "AUD 249.99")
        self.assertEqual(plans["Disney+ Standard"]["annual_price_original"], "AUD 179.99")
        rates = {row["base_plan"]: row["monthly_price_original"]
                 for row in output["US"]["plans"] if row.get("base_plan")}
        self.assertEqual(len(rates), 6)
        self.assertEqual(rates["Disney+ Premium"], "USD 9.99")
        self.assertEqual(rates["Disney+ (With Ads)"], "USD 6.99")
        self.assertEqual(sum(bool(row.get("base_plan")) for row in output["CA"]["plans"]), 3)
        self.assertEqual(sum(bool(row.get("base_plan")) for row in output["AT"]["plans"]), 2)
        self.assertEqual(sum(bool(row.get("base_plan")) for row in output["KR"]["plans"]), 2)

    def test_exchange_movement_and_native_amount_separate(self):
        def quote(amount, cny):
            return {"TW": {"plans": [{"plan_name": "Disney+ Standard", "currency_code": "TWD",
                                      "monthly_price_original": f"TWD {amount}", "monthly_price_cny": cny}]}}
        detector = DisneyPriceChangeDetector()
        self.assertEqual(detector.compare_prices(quote(285, "CNY 57.55"), quote(285, "CNY 57.50"))[0]["type"], "fx_change")
        changes = detector.compare_prices(quote(285, None), quote(300, None))
        self.assertEqual((changes[0]["type"], changes[0]["change_amount"]), ("price_change", 15))
        self.assertIn("TWD 285 → TWD 300", detector.generate_changelog_content(changes, "test"))

    def test_reprocess_previous_raw_without_fake_repricing(self):
        dec = read("archive/2026/12/disneyplus_prices_20261206_081534.json")
        nov = read("archive/2026/11/disneyplus_prices_20261129_081606.json")
        old = process_prices(nov, RATES)
        current = process_prices(dec, RATES)
        changes = DisneyPriceChangeDetector().compare_prices(old, current, nov)
        self.assertEqual(Counter(row["type"] for row in changes), {"new_plan": 13})


if __name__ == "__main__":
    unittest.main()
