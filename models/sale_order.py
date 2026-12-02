from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    intercompany_purchase_id = fields.Many2one(
        comodel_name='purchase.order',
        string='Inter-Company Purchase Order',
        readonly=True,
        copy=False,
    )
