from collections import defaultdict

from odoo import Command, _, fields, models
from odoo.exceptions import UserError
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
        helper = self.env['mba.intercompany.helper']
        PurchaseOrder = self.env['purchase.order']
        for so in orders_to_process:
            lines_by_vendor = defaultdict(list)
            unassigned_products = so.order_line.browse()

            for product, lines in so._intercompany_lines_by_product().items():
                remaining = so._intercompany_product_deficiency(product, lines)
                if float_compare(
                    remaining, 0.0, precision_rounding=product.uom_id.rounding or 0.01
                ) <= 0:
                    continue
                seller = so._intercompany_find_seller(product, helper)
                if not seller:
                    unassigned_products |= product
                    continue
                for line in lines:
                    line_rounding = line.product_uom_id.rounding or 0.01
                    remaining_line_uom = product.uom_id._compute_quantity(
                        remaining, line.product_uom_id
                    )
                    if float_compare(
                        remaining_line_uom, 0.0, precision_rounding=line_rounding
                    ) <= 0:
                        break
                    qty = min(line.product_uom_qty, remaining_line_uom)
                    if float_compare(qty, 0.0, precision_rounding=line_rounding) <= 0:
                        continue
                    lines_by_vendor[seller.partner_id].append((line, seller, qty))
                    remaining -= line.product_uom_id._compute_quantity(qty, product.uom_id)

            if unassigned_products:
                so.message_post(body=_(
                    'No inter-company Purchase Order created for %(products)s: they have no '
                    'vendor belonging to another company of this database.',
                    products=', '.join(unassigned_products.mapped('display_name')),
                ))

            for vendor_partner, items in lines_by_vendor.items():
                so._intercompany_check_purchase_currency(vendor_partner)
                po_vals = {
                    'partner_id': vendor_partner.id,
                    'company_id': so.company_id.id,
                    'origin': so.name,
                    'intercompany_source_sale_id': so.id,
                    'currency_id': so.currency_id.id,
                    'order_line': [
                        Command.create(so._prepare_intercompany_purchase_line_vals(
                            line, seller, qty
                        ))
                        for line, seller, qty in items
                    ],
                }
                incoming_type = so.warehouse_id.in_type_id
                if incoming_type and incoming_type.company_id == so.company_id:
                    po_vals['picking_type_id'] = incoming_type.id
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

    def _intercompany_lines_by_product(self):
        """Group the storable lines of the order by product, keeping order."""
        self.ensure_one()
        lines_by_product = defaultdict(lambda: self.order_line.browse())
        for line in self.order_line:
            if line.display_type or not line.product_id or not line.product_id.is_storable:
                continue
            lines_by_product[line.product_id] |= line
        return lines_by_product

    def _intercompany_product_deficiency(self, product, lines):
        """Return the quantity missing in stock, computed once per product."""
        self.ensure_one()
        rounding = product.uom_id.rounding or 0.01
        virtual_avail = product.with_company(self.company_id).with_context(
            warehouse_id=self.warehouse_id.id
        ).virtual_available
        if float_compare(virtual_avail, 0.0, precision_rounding=rounding) >= 0:
            return 0.0
        demand = sum(
            line.product_uom_id._compute_quantity(line.product_uom_qty, product.uom_id)
            for line in lines
        )
        return min(demand, -virtual_avail)

    def _intercompany_find_seller(self, product, helper):
        """Return the first vendor of product belonging to another company."""
        self.ensure_one()
        for seller in product.seller_ids:
            if seller.company_id and seller.company_id != self.company_id:
                continue
            vendor_company = helper._mba_company_from_partner(seller.partner_id)
            if vendor_company and vendor_company != self.company_id:
                return seller
        return self.env['product.supplierinfo']

    def _intercompany_check_purchase_currency(self, vendor_partner):
        """Raise when the Purchase Order currency cannot match the Sale Order one."""
        self.ensure_one()
        supplier_currency = vendor_partner.with_company(
            self.company_id
        ).sudo().property_purchase_currency_id
        if supplier_currency and supplier_currency != self.currency_id:
            raise UserError(_(
                'Cannot create the inter-company Purchase Order for %(so)s: the currency of '
                'the sale order (%(so_currency)s) differs from the supplier currency of '
                '%(partner)s (%(supplier_currency)s).',
                so=self.name,
                so_currency=self.currency_id.name,
                partner=vendor_partner.display_name,
                supplier_currency=supplier_currency.name,
            ))

    def _prepare_intercompany_purchase_line_vals(self, line, seller, qty):
        """Prepare Purchase Order line values from a Sale Order line."""
        self.ensure_one()
        vals = {
            'product_id': line.product_id.id,
            'name': line.name,
            'product_qty': qty,
            'product_uom_id': line.product_uom_id.id,
            'price_unit': seller.price or line.product_id.standard_price,
        }
        if line.discount:
            vals['discount'] = line.discount
        # Taxes are company dependent: only the ones usable in the buyer company travel.
        taxes = line.tax_ids.filtered(
            lambda tax: not tax.company_id or tax.company_id == self.company_id
        )
        if taxes:
            vals['tax_ids'] = [Command.set(taxes.ids)]
        analytic = self.env['mba.intercompany.helper']._mba_analytic_distribution(
            line.analytic_distribution,
            line.distribution_analytic_account_ids,
            line.product_id,
            seller.partner_id,
            self.company_id,
        )
        if analytic:
            vals['analytic_distribution'] = analytic
        return vals

    def _intercompany_create_invoice(self):
        """Create in draft the customer invoice of a delivered inter-company SO."""
        self.ensure_one()
        AccountMove = self.env['account.move']
        if not self.company_id.intercompany_generate_invoices:
            return AccountMove
        if self.state != 'sale' or self.invoice_status != 'to invoice':
            return AccountMove
        invoice = self.sudo().with_company(self.company_id)._create_invoices()
        if invoice:
            self.message_post(body=_(
                'Inter-company invoice %(invoice)s created in draft.',
                invoice=', '.join(invoice.mapped('display_name')),
            ))
        return invoice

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
