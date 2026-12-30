from markupsafe import Markup, escape
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from .validators import audit_invoice_dict

MONITORED_COUNTRIES = {"AE", "SA", "DE", "BE", "PL", "SK"}


class AccountMove(models.Model):
    _inherit = "account.move"

    einvoice_preflight_status = fields.Selection(
        selection=[
            ("ready", "Ready for E-Invoicing"),
            ("warning", "Warnings Detected"),
            ("blocked", "Blocked — Missing Mandatory Fields"),
            ("not_applicable", "Not Applicable"),
        ],
        string="PINT AE / Peppol Pre-Flight",
        compute="_compute_einvoice_preflight",
    )
    einvoice_preflight_summary = fields.Text(
        string="Pre-Flight Validation Details",
        compute="_compute_einvoice_preflight",
    )
    einvoice_can_confirm = fields.Boolean(
        string="E-Invoice Pre-Flight Passed",
        compute="_compute_einvoice_preflight",
    )

    def _run_preflight_audit(self):
        self.ensure_one()
        if self.move_type not in ("out_invoice", "out_refund"):
            return None
        buyer = self.partner_id
        seller = self.company_id.partner_id
        buyer_cc = (buyer.country_id.code or "").upper()
        seller_cc = (seller.country_id.code or "").upper()
        if buyer_cc not in MONITORED_COUNTRIES and seller_cc not in MONITORED_COUNTRIES:
            return None

        return audit_invoice_dict(
            {
                "buyer": buyer._to_readiness_dict(),
                "seller": seller._to_readiness_dict(),
                "currency_code": self.currency_id.name or "",
                "line_count": len(self.invoice_line_ids),
            }
        )

    @api.depends(
        "move_type",
        "partner_id",
        "partner_id.einvoice_readiness_status",
        "partner_id.einvoice_readiness_issues",
        "company_id.partner_id.einvoice_readiness_status",
        "currency_id",
        "invoice_line_ids",
    )
    def _compute_einvoice_preflight(self):
        for move in self:
            audit = move._run_preflight_audit()
            if audit is None:
                move.einvoice_preflight_status = "not_applicable"
                move.einvoice_preflight_summary = ""
                move.einvoice_can_confirm = True
                continue

            if not audit["can_confirm"]:
                move.einvoice_preflight_status = "blocked"
                move.einvoice_can_confirm = False
                move.einvoice_preflight_summary = "\n".join(audit["blocking_errors"])
            elif audit["warnings"]:
                move.einvoice_preflight_status = "warning"
                move.einvoice_can_confirm = True
                move.einvoice_preflight_summary = "\n".join(audit["warnings"])
            else:
                move.einvoice_preflight_status = "ready"
                move.einvoice_can_confirm = True
                move.einvoice_preflight_summary = _(
                    "All mandatory %s fields verified on buyer and seller."
                ) % audit["standard"]

    def action_post(self):
        """Preventive gatekeeper: blocks invoice confirmation if mandatory PINT AE / EN 16931 fields are missing."""
        for move in self:
            enforcement = move.company_id.einvoice_readiness_enforcement or "block"
            if enforcement == "off":
                continue
            audit = move._run_preflight_audit()
            if audit and not audit["can_confirm"]:
                error_lines = "\n".join(f"• {msg}" for msg in audit["blocking_errors"])
                if enforcement == "block":
                    raise UserError(
                        _(
                            "Cannot confirm invoice %s — %s Pre-Flight Validation Failed!\n\n"
                            "Fix the following mandatory fields before posting to avoid Accredited Service Provider / Peppol rejection:\n%s\n\n"
                            "Tip: Open the customer card and click 'Auto-Fix E-Invoicing Data' or use the Bulk Cleanup Wizard."
                        )
                        % (move.name or _("Draft"), audit["standard"], error_lines)
                    )
                if enforcement == "warn":
                    errors_html = Markup("<br/>").join(escape(msg) for msg in audit["blocking_errors"])
                    move.message_post(
                        body=Markup(
                            "<strong>PINT AE / Peppol Pre-Flight Warning (%s):</strong><br/>%s"
                        )
                        % (escape(audit["standard"]), errors_html)
                    )
        return super().action_post()

    def action_autofix_partner_from_invoice(self):
        self.ensure_one()
        if self.partner_id:
            return self.partner_id.action_run_einvoice_autofix()
        return False
