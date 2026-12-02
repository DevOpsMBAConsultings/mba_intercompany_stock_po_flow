from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    intercompany_so_from_po = fields.Boolean(
        related='company_id.intercompany_so_from_po',
        readonly=False,
    )
    intercompany_auto_confirm_so = fields.Boolean(
        related='company_id.intercompany_auto_confirm_so',
        readonly=False,
    )
    intercompany_warehouse_id = fields.Many2one(
        related='company_id.intercompany_warehouse_id',
        readonly=False,
    )
