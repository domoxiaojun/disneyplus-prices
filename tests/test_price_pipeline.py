import json
import unittest
from collections import Counter
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from disney_price_change_detector import DisneyPriceChangeDetector
from disney_rate_converter import COUNTRY_INFO, extract_prices_and_currency, process_prices

ROOT = Path(__file__).resolve().parents[1]
RATES = {"CNY": 7, **{info["currency"]: 1 for info in COUNTRY_INFO.values()}, "AUD": 1.5, "TWD": 32}
DEC13_RAW = "archive/2026/12/disneyplus_prices_20261213_081802.json"
DEC13_PUBLISHED = "archive/2026/12/disneyplus_prices_processed_20261213_081802.json"
TOP_PLANS = "_top_10_cheapest_premium_plans"

# Amounts are an oracle for the archived page text, not live prices or defaults.
RECOVERED_PREMIUM = {
    "AE": ("AED", "49.99", "499.90"),
    "BH": ("USD", "12.99", "129.90"),
    "DZ": ("DZD", "999", "9990"),
    "EG": ("EGP", "170", "1700"),
    "ID": ("IDR", "119000", "799000"),
    "IL": ("ILS", "49.90", "499.00"),
    "IQ": ("IQD", "9999", "99990"),
    "JO": ("JOD", "4.990", "49.900"),
    "KW": ("USD", "12.99", "129.90"),
    "LB": ("USD", "7.99", "79.90"),
    "MA": ("MAD", "79", "790"),
    "MY": ("MYR", "49.90", "289.90"),
    "OM": ("USD", "12.99", "129.90"),
    "PH": ("PHP", "599", "4850"),
    "PS": ("USD", "6.99", "68.99"),
    "QA": ("QAR", "49.99", "499.90"),
    "SA": ("SAR", "49.99", "499.90"),
    "TH": ("THB", "289", "2290"),
    "TN": ("USD", "7.99", "79.90"),
    "ZA": ("ZAR", "179", "1590"),
}


def read(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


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
        raw = read("archive/2026/12/disneyplus_prices_20261206_081534.json")
        output = process_prices(raw, RATES)
        self.assertEqual(output.keys() - {TOP_PLANS}, raw.keys())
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

    def test_reuse_raw_keeps_the_published_markets_and_restores_the_other_twenty(self):
        raw = read(DEC13_RAW)
        output = process_prices(raw, RATES)
        published = read(DEC13_PUBLISHED)
        historical_markets = published.keys() - {TOP_PLANS}
        output_markets = output.keys() - {TOP_PLANS}
        self.assertEqual(len(raw), 101)
        self.assertEqual(len(historical_markets), 81)
        self.assertEqual(output_markets, raw.keys())
        self.assertEqual(output_markets - historical_markets, RECOVERED_PREMIUM.keys())
        self.assertTrue(historical_markets <= output_markets)

        def native_rows(market):
            keys = ("plan_name", "plan_type", "base_plan", "currency_code",
                    "monthly_price_original", "annual_price_original")
            return Counter(tuple(plan.get(key) for key in keys) for plan in market["plans"])

        for code in historical_markets:
            with self.subTest(published_market=code):
                self.assertEqual(native_rows(output[code]), native_rows(published[code]))
        for code, (currency, monthly, annual) in RECOVERED_PREMIUM.items():
            with self.subTest(restored_market=code):
                plans = output[code]["plans"]
                premium = [plan for plan in plans if plan["plan_name"] == "Disney+ Premium"]
                self.assertEqual(len(premium), 1)
                row = premium[0]
                self.assertEqual(row["plan_type"], "standalone")
                self.assertEqual(row["currency_code"], currency)
                self.assertEqual(row["monthly_price_original"], f"{currency} {monthly}")
                self.assertEqual(row["annual_price_original"], f"{currency} {annual}")
                self.assertGreater(Decimal(row["monthly_price_cny"].split()[1]), 0)
                self.assertGreater(Decimal(row["annual_price_cny"].split()[1]), 0)

        for code, name, monthly, annual in (
            ("ID", "Disney+ Standard with Ads", "IDR 59000", None),
            ("PH", "Disney+ Standard with Ads", "PHP 199", None),
            ("TH", "Disney+ Standard with Ads", "THB 149", None),
            ("MY", "Disney+ Standard", "MYR 29.90", "MYR 214.90"),
            ("ZA", "Disney+ Basic", "ZAR 49", None),
        ):
            with self.subTest(market=code):
                row = next(plan for plan in output[code]["plans"] if plan["plan_name"] == name)
                self.assertEqual(row["monthly_price_original"], monthly)
                self.assertEqual(row["annual_price_original"], annual)
                if annual is None:
                    self.assertIsNone(row["annual_price_cny"])

    def test_market_local_aliases_and_unsupported_billing_period(self):
        cases = (
            ("ZA", "Monthly: R179", {"monthly": Decimal("179")}, "ZAR"),
            ("ZA", "Monthly: USD $9.99", {"monthly": Decimal("9.99")}, "USD"),
            ("IL", "Monthly payment plan: ₪49.90", {"monthly": Decimal("49.90")}, "ILS"),
            ("US", "Monthly: R179", {}, None),
            ("US", "USD $5.99/week", {}, None),
            ("US", "USD $5.99", {"monthly": Decimal("5.99")}, "USD"),
        )
        for code, text, prices, currency in cases:
            with self.subTest(market=code, text=text):
                self.assertEqual(extract_prices_and_currency(text, COUNTRY_INFO[code]), (prices, currency))

    def test_conversion_warns_about_unmapped_markets_and_preserves_unconverted_quotes(self):
        raw = {
            "XX": [{"plan": "Disney+ Premium", "price": "Monthly: USD 9.99"}],
            "US": [{"plan": "Disney+ Premium", "price": "USD 1.99/week"}],
            "ZA": [{"plan": "Disney+ Premium", "price": "Monthly: R179"}],
        }
        with self.assertLogs("disney_rate_converter", "WARNING") as logs:
            output = process_prices(raw, {"USD": 1, "CNY": 7})
        self.assertEqual(output.keys() - {TOP_PLANS}, {"ZA"})
        self.assertIn("缺少报价市场配置，未处理：XX", logs.output[0])
        self.assertIn("未解析到有效的月付或年付报价：US", logs.output[1])
        self.assertIn("缺少汇率，仍保留原币报价：ZAR", logs.output[2])
        self.assertEqual(output["ZA"]["plans"][0]["monthly_price_original"], "ZAR 179")
        self.assertIsNone(output["ZA"]["plans"][0]["monthly_price_cny"])

    def test_recovered_markets_are_not_product_launches_or_false_repricing(self):
        raw = read(DEC13_RAW)
        published = read(DEC13_PUBLISHED)
        detector = DisneyPriceChangeDetector()
        changes = detector.compare_prices(published, process_prices(raw, RATES), raw)
        self.assertTrue(all(row["type"] == "fx_change" for row in changes))
        self.assertTrue(all(row["country"] not in RECOVERED_PREMIUM for row in changes))

        edited = deepcopy(raw)
        premium = next(row for row in edited["ID"] if row["plan"] == "Disney+ Premium")
        premium["price"] = "Monthly: Rp 120.000 Select plan Annual: Rp 799.000 Select plan"
        changes = detector.compare_prices(published, process_prices(edited, RATES), raw)
        recovered = [row for row in changes if row["country"] in RECOVERED_PREMIUM]
        self.assertEqual(len(recovered), 1)
        row = recovered[0]
        self.assertEqual((row["country"], row["type"], row["old_price_original"], row["price_original"]),
                         ("ID", "price_change", "IDR 119000", "IDR 120000"))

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
        self.assertEqual(Counter(row["type"] for row in changes), {"new_plan": 16})
        recovered = [row for row in changes if row["country"] in RECOVERED_PREMIUM]
        self.assertEqual(
            {(row["country"], row["plan"], row["type"]) for row in recovered},
            {(code, "Disney+ Standard with Ads（月付）", "new_plan") for code in ("ID", "PH", "TH")},
        )


if __name__ == "__main__":
    unittest.main()
