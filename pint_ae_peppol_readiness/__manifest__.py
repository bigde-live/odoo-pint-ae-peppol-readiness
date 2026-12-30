{
    "name": "UAE PINT AE & Peppol CRM Data Readiness",
    "version": "19.0.1.1.0",
    "category": "Accounting/Localizations/EDI",
    "summary": "Preventive PINT AE & Peppol pre-confirm invoice gatekeeper, 6-country tax checksum validator (UAE, KSA, DE, BE, PL, SK), portfolio readiness dashboard & bulk cleanup wizard for Odoo 18/19/20.",
    "description": """
UAE PINT AE & Peppol CRM Data Readiness Suite for Odoo 18, 19 & 20
==================================================================
Eliminate 90% of Accredited Service Provider (ASP) and Peppol Access Point invoice rejections
across UAE PINT AE Phase 1 (>=50M AED revenue — January 1, 2027) and Phase 2 SMEs (<50M AED —
ASP appointment by March 31, 2027 & Go-Live July 1, 2027; 5,000 AED/month administrative fine).

Key Features:
- Preventive pre-confirm validation gate on account.move (blocks or warns before Confirm Invoice)
- Mathematical Tax ID & TRN verification for UAE (15-digit TRN 100xxxxxxxxxxxx), Saudi Arabia (ZATCA),
  Germany (USt-IdNr ISO 7064 Mod 11,10 + Leitweg-ID), Belgium (Mod 97), Poland (NIP Mod 11), and Slovakia (Mod 11)
- UAE ISO 3166-2:AE Emirate code normalization (AE-AZ, AE-AJ, AE-DU, AE-FU, AE-RK, AE-SH, AE-UQ)
- Peppol EAS Endpoint validation & auto-derivation (0235, 0204, 0208, 9930, 9945, 9950)
- Customer Portfolio Health Dashboard (% ready before March 31, 2027) & 1-click Bulk Cleanup Wizard
    """,
    "author": "Bigde Compliance Labs",
    "website": "https://bigde.live",
    "live_test_url": "https://bigde.live/guides/uae-pint-ae-peppol-ksef-einvoice-validator",
    "support": "support@bigde.live",
    "license": "OPL-1",
    "price": 89.0,
    "currency": "EUR",
    "depends": ["base", "account", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "views/res_partner_views.xml",
        "views/account_move_views.xml",
        "views/readiness_dashboard_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "images": [
        "static/description/banner.png",
        "static/description/screenshot_1.png",
        "static/description/screenshot_2.png",
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
}
