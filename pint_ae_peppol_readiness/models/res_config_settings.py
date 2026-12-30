from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    einvoice_readiness_enforcement = fields.Selection(
        selection=[
            ("block", "Block Invoice Confirmation on Missing PINT AE / Peppol Fields (Recommended)"),
            ("warn", "Allow Confirmation & Log Chatter Warning"),
            ("off", "Disabled"),
        ],
        string="PINT AE / Peppol Pre-Confirm Gate",
        default="block",
        required=True,
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    einvoice_readiness_enforcement = fields.Selection(
        related="company_id.einvoice_readiness_enforcement",
        readonly=False,
    )
