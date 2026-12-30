from odoo import api, fields, models, _
from .validators import compute_portfolio_kpis


class PintAeReadinessDashboard(models.TransientModel):
    _name = "pint.ae.readiness.dashboard"
    _description = "UAE PINT AE & Peppol Customer Portfolio Health Dashboard"

    total_partners = fields.Integer(string="Total B2B Customers", readonly=True)
    ready_partners = fields.Integer(string="Ready for PINT AE / Peppol", readonly=True)
    peppol_verified_partners = fields.Integer(string="Peppol Verified", readonly=True)
    missing_tax_partners = fields.Integer(string="Missing TRN / Tax ID", readonly=True)
    invalid_address_partners = fields.Integer(string="Invalid Address Structure", readonly=True)
    autofixable_partners = fields.Integer(string="Auto-Fixable Customers", readonly=True)
    readiness_percentage = fields.Float(string="Portfolio Readiness (%)", readonly=True)
    days_to_uae_deadline = fields.Integer(string="Days Until March 31, 2027 UAE Deadline", readonly=True)
    uae_monthly_fine_risk_aed = fields.Integer(string="UAE Monthly Penalty Risk (AED)", readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        partners = self.env["res.partner"].search([("is_company", "=", True), ("active", "=", True)])
        kpis = compute_portfolio_kpis([p._to_readiness_dict() for p in partners])
        res.update(kpis)
        return res

    def action_open_non_ready_partners(self):
        return {
            "name": _("Non-Ready Customers (PINT AE / Peppol)"),
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "view_mode": "list,form",
            "domain": [
                ("is_company", "=", True),
                ("einvoice_readiness_status", "in", ("missing_tax_id", "invalid_address")),
            ],
        }

    def action_open_bulk_cleanup_wizard(self):
        return {
            "name": _("PINT AE & Peppol Bulk Cleanup Wizard"),
            "type": "ir.actions.act_window",
            "res_model": "pint.ae.bulk.cleanup.wizard",
            "view_mode": "form",
            "target": "new",
        }


class PintAeBulkCleanupWizard(models.TransientModel):
    _name = "pint.ae.bulk.cleanup.wizard"
    _description = "Assisted Bulk Cleanup Wizard for PINT AE & Peppol Partners"

    partner_ids = fields.Many2many(
        comodel_name="res.partner",
        string="Customers with Auto-Fixable Issues",
        default=lambda self: self.env["res.partner"].search(
            [("is_company", "=", True), ("einvoice_autofix_available", "=", True)]
        ),
    )
    partner_count = fields.Integer(
        string="Selected Customers",
        compute="_compute_partner_count",
    )
    normalize_vat_spacing = fields.Boolean(string="Normalize TRN / VAT Spacing & Prefixes", default=True)
    normalize_uae_emirates = fields.Boolean(string="Map UAE Emirates to ISO 3166-2:AE (AE-DU, AE-AZ...)", default=True)
    derive_peppol_endpoints = fields.Boolean(string="Auto-Derive Missing Peppol EAS Endpoints (0235, 0208, 9930...)", default=True)
    normalize_phones = fields.Boolean(string="Normalize Contact Phones to E.164", default=True)

    @api.depends("partner_ids")
    def _compute_partner_count(self):
        for wiz in self:
            wiz.partner_count = len(wiz.partner_ids)

    def action_apply_bulk_cleanup(self):
        self.ensure_one()
        updated_count = 0
        for partner in self.partner_ids:
            from .validators import audit_partner_dict

            audit = audit_partner_dict(partner._to_readiness_dict())
            raw_patch = audit.get("autofix") or {}
            filtered_patch = {}
            if self.normalize_vat_spacing and "vat" in raw_patch:
                filtered_patch["vat"] = raw_patch["vat"]
            if self.normalize_uae_emirates and "pint_ae_emirate_code" in raw_patch:
                filtered_patch["pint_ae_emirate_code"] = raw_patch["pint_ae_emirate_code"]
            if self.derive_peppol_endpoints and "peppol_endpoint_id" in raw_patch:
                filtered_patch["peppol_endpoint_id"] = raw_patch["peppol_endpoint_id"]
            if self.normalize_phones and "phone" in raw_patch:
                filtered_patch["phone"] = raw_patch["phone"]
            if "zip" in raw_patch:
                filtered_patch["zip"] = raw_patch["zip"]

            if filtered_patch:
                partner.write(filtered_patch)
                updated_count += 1

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Bulk E-Invoicing Cleanup Complete"),
                "message": _("Normalized %s customer master records for UAE PINT AE / Peppol.") % updated_count,
                "type": "success",
                "sticky": False,
            },
        }
