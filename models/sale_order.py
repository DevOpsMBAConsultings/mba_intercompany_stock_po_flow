from collections import defaultdict

from odoo import Command, _, fields, models
from odoo.tools import float_compare


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    intercompany_purchase_id = fields.Many2one(
        comodel_name='purchase.order',
        string='Inter-Company Purchase Order',
        readonly=True,
        copy=False,
    )
    intercompany_generated_po_ids = fields.One2many(
        comodel_name='purchase.order',
        inverse_name='intercompany_source_sale_id',
        string='Generated Inter-Company POs',
        readonly=True,
        copy=False,
    )

    def action_confirm(self):
        res = super().action_confirm()
        self._create_intercompany_purchase_orders()
        return res

    def _create_intercompany_purchase_orders(self):
        """Create POs to supplying companies for storable lines lacking stock."""
        orders_to_process = self.filtered(
            lambda so: (
                so.state == 'sale'
                and so.company_id.intercompany_po_from_so
                and not so.intercompany_purchase_id
                and not so.intercompany_generated_po_ids
            )
        )
        if not orders_to_process:
            return

        # Lookup all company partners once to detect inter-company vendors.
        all_companies = self.env['res.company'].sudo().search([])
        company_by_partner = {c.partner_id.id: c for c in all_companies if c.partner_id}

        PurchaseOrder = self.env['purchase.order']
        for so in orders_to_process:
            lines_by_vendor = defaultdict(list)
            for line in so.order_line:
                if line.display_type or not line.product_id or not line.product_id.is_storable:
                    continue

                # Check forecasted deficit in the order's warehouse after SO confirmation.
                product_ctx = line.product_id.with_company(so.company_id).with_context(
                    warehouse_id=so.warehouse_id.id
                )
                rounding = line.product_uom_id.rounding or 0.01
                virtual_avail = product_ctx.virtual_available
                if float_compare(virtual_avail, 0.0, precision_rounding=rounding) >= 0:
                    continue

                deficit_qty = min(line.product_uom_qty, -virtual_avail)
                seller = line.product_id.seller_ids.filtered(
                    lambda s: (not s.company_id or s.company_id == so.company_id)
                    and s.partner_id.id in company_by_partner
                    and company_by_partner[s.partner_id.id] != so.company_id
                )[:1]
                if not seller:
                    continue

                lines_by_vendor[seller.partner_id].append((line, seller, deficit_qty))

            for vendor_partner, items in lines_by_vendor.items():
                po_vals = {
                    'partner_id': vendor_partner.id,
                    'company_id': so.company_id.id,
                    'origin': so.name,
                    'intercompany_source_sale_id': so.id,
                    'order_line': [
                        Command.create({
                            'product_id': line.product_id.id,
                            'name': line.name,
                            'product_qty': qty,
                            'product_uom_id': line.product_uom_id.id,
                            'price_unit': seller.price or line.product_id.standard_price,
                        })
                        for line, seller, qty in items
                    ],
                }
                po = PurchaseOrder.with_company(so.company_id).create(po_vals)
                so.message_post(
                    body=_(
                        'Inter-company Purchase Order %(po_name)s created for %(vendor)s.',
                        po_name=po.name,
                        vendor=vendor_partner.name,
                    )
                )
                if so.company_id.intercompany_auto_confirm_po:
                    po.with_company(so.company_id).button_confirm()

    def _auto_validate_intercompany_pickings(self):
        """Auto-validate outgoing pickings when stock is fully available; otherwise leave waiting."""
        for so in self:
            outgoing_pickings = so.picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')
            )
            for picking in outgoing_pickings:
                picking.action_assign()
                if picking.state == 'assigned' and all(
                    float_compare(
                        m.quantity,
                        m.product_uom_qty,
                        precision_rounding=m.product_uom.rounding or 0.01,
                    ) >= 0
                    for m in picking.move_ids
                    if m.state not in ('done', 'cancel')
                ):
                    picking._intercompany_auto_validate()
                else:
                    msg = _(
                        'Auto-validation skipped for %(pick)s: insufficient stock in %(wh)s. '
                        'Left waiting without blocking.',
                        pick=picking.name,
                        wh=picking.picking_type_id.warehouse_id.name,
                    )
                    picking.message_post(body=msg)
                    so.message_post(body=msg)
