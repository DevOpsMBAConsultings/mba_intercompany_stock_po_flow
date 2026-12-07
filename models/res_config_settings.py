from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    intercompany_po_from_so = fields.Boolean(
        related='company_id.intercompany_po_from_so',
        readonly=False,
    )
    intercompany_auto_confirm_po = fields.Boolean(
        related='company_id.intercompany_auto_confirm_po',
        readonly=False,
    )
    intercompany_auto_validate_in = fields.Boolean(
        related='company_id.intercompany_auto_validate_in',
        readonly=False,
    )
    intercompany_auto_validate_out = fields.Boolean(
        related='company_id.intercompany_auto_validate_out',
        readonly=False,
    )

    intercompany_so_from_po = fields.Boolean(
        related='company_id.intercompany_so_from_po',
        readonly=False,
    )
    intercompany_auto_confirm_so = fields.Boolean(
        related='company_id.intercompany_auto_confirm_so',
        readonly=False,
    )
    intercompany_auto_validate_so_picking = fields.Boolean(
        related='company_id.intercompany_auto_validate_so_picking',
        readonly=False,
    )
    intercompany_warehouse_id = fields.Many2one(
        related='company_id.intercompany_warehouse_id',
        readonly=False,
    )
    intercompany_generate_invoices = fields.Boolean(
        related='company_id.intercompany_generate_invoices',
        readonly=False,
    )
