import ast
import csv
import datetime as dt
import pathlib
import sys
import unittest
import xml.etree.ElementTree as ET

MODULE_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(MODULE_ROOT / "models") not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT / "models"))

import validators  # noqa: E402


class TestPintAePeppolValidators(unittest.TestCase):
    def test_uae_trn_and_emirate(self):
        res = validators.validate_uae_trn("100 2345 6789 0003")
        self.assertTrue(res["valid"])
        self.assertEqual(res["normalized"], "100234567890003")
        self.assertEqual(res["suggested_peppol"], "0235:1002345678")

        self.assertFalse(validators.validate_uae_trn("100000000000000")["valid"])
        self.assertFalse(validators.validate_uae_trn("999234567890003")["valid"])
        self.assertEqual(validators.normalize_uae_emirate("Dubai"), "AE-DU")
        self.assertEqual(validators.normalize_uae_emirate("", "Abu Dhabi"), "AE-AZ")
        self.assertEqual(validators.normalize_uae_emirate("RAK"), "AE-RK")

    def test_saudi_germany_belgium_poland_slovakia(self):
        self.assertTrue(validators.validate_saudi_vat("310122393500003")["valid"])
        self.assertFalse(validators.validate_saudi_vat("310122393500001")["valid"])

        self.assertTrue(validators.validate_german_vat("DE136695976")["valid"])
        self.assertFalse(validators.validate_german_vat("DE136695979")["valid"])
        self.assertTrue(validators.validate_german_leitweg_id("04011000-1234512345-06"))
        self.assertFalse(validators.validate_german_leitweg_id("04011000-1234512345-99"))

        self.assertTrue(validators.validate_belgian_vat("BE0403170701")["valid"])
        self.assertFalse(validators.validate_belgian_vat("BE0403170702")["valid"])

        self.assertTrue(validators.validate_polish_nip("526-104-08-28")["valid"])
        self.assertFalse(validators.validate_polish_nip("5261040829")["valid"])

        self.assertTrue(validators.validate_slovak_vat("SK2022749619")["valid"])
        self.assertFalse(validators.validate_slovak_vat("SK2022749618")["valid"])

    def test_preconfirm_invoice_gate_blocks_missing_trn_and_emirate(self):
        seller_ok = {
            "name": "Al Noor Digital Cloud LLC",
            "country_code": "AE",
            "vat": "100498271600003",
            "street": "Downtown Boulevard Plaza",
            "city": "Dubai",
            "pint_ae_emirate_code": "AE-DU",
            "peppol_endpoint_id": "0235:1004982716",
            "peppol_verified": True,
        }
        buyer_broken = {
            "name": "Sharjah Precision FZE",
            "country_code": "AE",
            "vat": "",
            "street": "SAIF Zone P8",
            "city": "Sharjah",
            "pint_ae_emirate_code": "",
            "peppol_endpoint_id": "",
        }
        blocked = validators.audit_invoice_dict(
            {"seller": seller_ok, "buyer": buyer_broken, "currency_code": "AED", "line_count": 2}
        )
        self.assertFalse(blocked["can_confirm"])
        self.assertTrue(any("BT-48" in msg for msg in blocked["blocking_errors"]))

        buyer_ready = {
            "name": "Emirates Horizon Logistics LLC",
            "country_code": "AE",
            "vat": "100234567890003",
            "street": "DIFC Gate Village 4",
            "city": "Dubai",
            "pint_ae_emirate_code": "AE-DU",
            "peppol_endpoint_id": "0235:1002345678",
            "peppol_verified": True,
        }
        passed = validators.audit_invoice_dict(
            {"seller": seller_ok, "buyer": buyer_ready, "currency_code": "AED", "line_count": 1}
        )
        self.assertTrue(passed["can_confirm"])
        self.assertEqual(passed["buyer_status"], "peppol_verified")

    def test_portfolio_kpis_and_autofix(self):
        partners = [
            {
                "name": "Abu Dhabi Energy PJSC",
                "country_code": "AE",
                "vat": "100 5829 1042 0003",
                "street": "Corniche West",
                "city": "Abu Dhabi",
                "pint_ae_emirate_code": "",
                "phone": "050 882 1934",
            },
            {
                "name": "Broken Dubai Co",
                "country_code": "AE",
                "vat": "",
                "street": "",
                "city": "Dubai",
            },
        ]
        audit0 = validators.audit_partner_dict(partners[0])
        self.assertEqual(audit0["autofix"]["vat"], "100582910420003")
        self.assertEqual(audit0["autofix"]["pint_ae_emirate_code"], "AE-AZ")
        self.assertEqual(audit0["autofix"]["peppol_endpoint_id"], "0235:1005829104")
        self.assertEqual(audit0["autofix"]["phone"], "+971508821934")

        kpis = validators.compute_portfolio_kpis(partners, reference_date=dt.date(2026, 12, 5))
        self.assertEqual(kpis["days_to_uae_deadline"], 116)
        self.assertEqual(kpis["uae_monthly_fine_risk_aed"], 5000)
        self.assertEqual(kpis["missing_tax_partners"], 1)

    def test_odoo_manifest_xml_and_security_csv_integrity(self):
        manifest_text = (MODULE_ROOT / "__manifest__.py").read_text(encoding="utf-8")
        manifest = ast.literal_eval(manifest_text)
        self.assertEqual(manifest["price"], 89.0)
        self.assertEqual(manifest["currency"], "EUR")
        self.assertEqual(manifest["license"], "OPL-1")

        for rel_path in manifest["data"]:
            full = MODULE_ROOT / rel_path
            self.assertTrue(full.exists(), f"Missing manifest data file: {rel_path}")
            if full.suffix == ".xml":
                root = ET.parse(full).getroot()
                self.assertEqual(root.tag, "odoo")
            elif full.suffix == ".csv":
                with full.open("r", encoding="utf-8") as fh:
                    rows = list(csv.DictReader(fh))
                self.assertGreaterEqual(len(rows), 4)


if __name__ == "__main__":
    unittest.main()
