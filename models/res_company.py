from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # --- Buyer side (Company selling to end customer and buying from supplying company) ---
    intercompany_po_from_so = fields.Boolean(
        string='Auto-create Purchase Order from Sale Order',
        default=False,
        help='When confirming a Sale Order with insufficient stock for products supplied '
             'by another company, automatically create a Purchase Order to that company.',
    )
    intercompany_auto_confirm_po = fields.Boolean(
        string='Auto-confirm generated Inter-Company PO',
        default=False,
        help='Automatically confirm the Purchase Order created from a Sale Order.',
    )
    intercompany_auto_validate_in = fields.Boolean(
        string='Auto-validate Receipt when supplier ships',
        default=False,
        help='Automatically validate the incoming receipt in this company when the '
             'supplying company validates its inter-company delivery.',
    )
    intercompany_auto_validate_out = fields.Boolean(
        string='Auto-validate Customer Delivery after receipt',
        default=False,
        help='Automatically validate the customer delivery picking once stock is received '
             'from the supplying company.',
    )

    # --- Supplier side (Company holding stock and shipping to buying company) ---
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
    intercompany_auto_validate_so_picking = fields.Boolean(
        string='Auto-validate Delivery if stock is available',
        default=False,
        help='Automatically validate the generated delivery picking when full stock is '
             'available. If stock is missing, leaves it waiting without error.',
    )
    intercompany_warehouse_id = fields.Many2one(
        comodel_name='stock.warehouse',
        string='Default Inter-Company Warehouse',
        check_company=True,
        help='Optional warehouse to assign on auto-created inter-company Sale Orders. '
             'Leave empty to use the company default warehouse.',
    )

    intercompany_generate_invoices = fields.Boolean(
        string='Generate Inter-Company Invoices',
        default=False,
        help='Create in draft the customer invoice of the generated inter-company Sale Order '
             'and the vendor bill of the source Purchase Order. When the Odoo Enterprise '
             'module "account_inter_company_rules" is installed, the bill is created by that '
             'module instead. Nothing is ever posted automatically.',
    )
