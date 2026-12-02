from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    intercompany_so_from_po = fields.Boolean(
        string='Auto-create Sale Order from Inter-Company PO',
        default=False,
        help='When enabled, confirming a Purchase Order addressed to this company '
             'automatically creates a mirror Sale Order in this company.',
    )
    intercompany_auto_confirm_so = fields.Boolean(
        string='Auto-confirm Inter-Company Sale Order',
        default=False,
        help='Automatically confirm the generated Sale Order to create its delivery picking.',
    )
    intercompany_warehouse_id = fields.Many2one(
        comodel_name='stock.warehouse',
        string='Default Inter-Company Warehouse',
        check_company=True,
        help='Optional warehouse to assign on auto-created inter-company Sale Orders. '
             'Leave empty to use the company default warehouse.',
    )
