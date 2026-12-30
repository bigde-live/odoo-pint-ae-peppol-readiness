import json
import urllib.parse
import urllib.request

from odoo import api, fields, models, _
from .validators import UAE_EMIRATES, audit_partner_dict

EMIRATE_SELECTION = [(code, f"{code} — {meta[0]}") for code, meta in UAE_EMIRATES.items()]

READINESS_STATUS_SELECTION = [
    ("peppol_verified", "Peppol Verified"),
    ("ready_pint_ae", "Ready for PINT AE"),
    ("missing_tax_id", "Missing TRN / Tax ID"),
    ("invalid_address", "Invalid Address Structure"),
]


class ResPartner(models.Model):
    _inherit = "res.partner"

    pint_ae_emirate_code = fields.Selection(
        selection=EMIRATE_SELECTION,
        string="UAE Emirate (ISO 3166-2:AE)",
        help="Mandatory CountrySubentity (BT-54) for UAE PINT AE electronic invoices.",
    )
    peppol_endpoint_id = fields.Char(
        string="Peppol Electronic Address (BT-49)",
        help="ISO 6523 EAS:Identifier format, e.g. 0235:1004567890 (UAE PINT AE) or 0208:0403170701 (Belgium).",
    )
    peppol_verified = fields.Boolean(
        string="Peppol SMP Verified",
        default=False,
        help="Indicates the Peppol Electronic Address has been verified in the SMP directory.",
    )
    xrechnung_leitweg_id = fields.Char(
        string="XRechnung Leitweg-ID (BT-10)",
        help="German public-sector buyer routing reference (e.g., 991-12345-67).",
    )

    einvoice_standard = fields.Char(
        string="E-Invoice Standard",
        compute="_compute_einvoice_readiness",
        store=True,
    )
    einvoice_readiness_status = fields.Selection(
        selection=READINESS_STATUS_SELECTION,
        string="E-Invoicing Readiness",
        compute="_compute_einvoice_readiness",
        store=True,
        index=True,
    )
    einvoice_readiness_score = fields.Integer(
        string="Readiness Score (%)",
        compute="_compute_einvoice_readiness",
        store=True,
    )
    einvoice_readiness_issues = fields.Text(
        string="PINT AE / Peppol Diagnostics",
        compute="_compute_einvoice_readiness",
        store=True,
    )
    einvoice_autofix_available = fields.Boolean(
        string="Auto-Fix Available",
        compute="_compute_einvoice_readiness",
        store=True,
    )

    def _to_readiness_dict(self):
        self.ensure_one()
        return {
            "name": self.name or "",
            "country_code": self.country_id.code or "",
            "vat": self.vat or "",
            "street": self.street or "",
            "city": self.city or "",
            "zip": self.zip or "",
            "pint_ae_emirate_code": self.pint_ae_emirate_code or "",
            "state_name": self.state_id.name or "",
            "peppol_endpoint_id": self.peppol_endpoint_id or "",
            "peppol_verified": bool(self.peppol_verified),
            "phone": self.phone or "",
            "xrechnung_leitweg_id": self.xrechnung_leitweg_id or "",
        }

    @api.depends(
        "name",
        "country_id",
        "country_id.code",
        "vat",
        "street",
        "city",
        "zip",
        "state_id",
        "state_id.name",
        "pint_ae_emirate_code",
        "peppol_endpoint_id",
        "peppol_verified",
        "phone",
        "xrechnung_leitweg_id",
    )
    def _compute_einvoice_readiness(self):
        for partner in self:
            audit = audit_partner_dict(partner._to_readiness_dict())
            partner.einvoice_standard = audit["standard"]
            partner.einvoice_readiness_status = audit["status"]
            partner.einvoice_readiness_score = audit["score"]
            partner.einvoice_autofix_available = bool(audit["autofix"])
            if audit["issues"]:
                partner.einvoice_readiness_issues = "\n".join(
                    f"[{item['severity'].upper()} {item['bt']}] {item['message']}"
                    for item in audit["issues"]
                )
            else:
                partner.einvoice_readiness_issues = _("All mandatory PINT AE / EN 16931 fields validated.")

    def action_run_einvoice_autofix(self):
        """Normalize TRN/VAT spacing, UAE Emirate ISO code, Peppol EAS endpoint, zip, and E.164 phone."""
        fixed_count = 0
        for partner in self:
            audit = audit_partner_dict(partner._to_readiness_dict())
            patch = audit.get("autofix") or {}
            if patch:
                partner.write(patch)
                fixed_count += 1
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("PINT AE / Peppol Auto-Fix Complete"),
                "message": _("%s partner record(s) normalized successfully.") % fixed_count,
                "type": "success" if fixed_count else "info",
                "sticky": False,
            },
        }

    def action_mark_peppol_verified(self):
        for partner in self:
            partner.peppol_verified = True
        return True

    def action_check_peppol_directory(self):
        """Query the public Peppol Directory API to verify if the partner's endpoint is registered."""
        verified_count = 0
        for partner in self:
            endpoint = (partner.peppol_endpoint_id or "").strip()
            if not endpoint:
                continue
            query = urllib.parse.urlencode({"participant": endpoint})
            url = f"https://directory.peppol.eu/search/1.0/json?{query}"
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Odoo-PINT-AE-Readiness/1.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                matches = payload.get("matches") or []
                is_found = any(
                    (m.get("participantID") or {}).get("value", "").lower() == endpoint.lower()
                    or endpoint.lower() in str(m.get("participantID", "")).lower()
                    for m in matches
                ) or len(matches) > 0
                partner.peppol_verified = bool(is_found)
                if is_found:
                    verified_count += 1
            except Exception:
                partner.peppol_verified = False
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Peppol Directory Check Complete"),
                "message": _("%s partner(s) verified against directory.peppol.eu.") % verified_count,
                "type": "success" if verified_count else "warning",
                "sticky": False,
            },
        }
