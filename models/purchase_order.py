from odoo import Command, _, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    intercompany_sale_id = fields.Many2one(
        comodel_name='sale.order',
        string='Inter-Company Sale Order',
        readonly=True,
        copy=False,
    )
    intercompany_source_sale_id = fields.Many2one(
        comodel_name='sale.order',
        string='Source Customer Sale Order',
        readonly=True,
        copy=False,
    )

    def button_confirm(self):
        res = super().button_confirm()
        self._create_intercompany_sale_orders()
        return res

    def _intercompany_create_bill(self):
        """Create in draft the vendor bill of an inter-company PO."""
        self.ensure_one()
        AccountMove = self.env['account.move']
        if not self.company_id.intercompany_generate_invoices:
            return AccountMove
        if 'intercompany_generate_bills_refund' in self.env['res.company']._fields:
            # Odoo Enterprise mirrors the bill from the supplier invoice; do not duplicate it.
            return AccountMove
        if self.state != 'purchase' or self.invoice_status != 'to invoice':
            return AccountMove
        known_bills = self.invoice_ids
        self.sudo().with_company(self.company_id).action_create_invoice()
        bills = self.invoice_ids - known_bills
        if bills:
            self.message_post(body=_(
                'Inter-company vendor bill %(bill)s created in draft.',
                bill=', '.join(bills.mapped('display_name')),
            ))
        return bills

    def _create_intercompany_sale_orders(self):
        """Create mirror Sale Orders in supplying companies when enabled."""
        confirmed_orders = self.filtered(
            lambda po: po.state in ('purchase', 'done') and not po.intercompany_sale_id
        )
        if not confirmed_orders:
            return

        helper = self.env['mba.intercompany.helper']
        SaleOrder = self.env['sale.order']
        for po in confirmed_orders:
            target_company = helper._mba_company_from_partner(po.partner_id)
            if not target_company or target_company == po.company_id:
                continue
            if not target_company.intercompany_so_from_po:
                continue

            po._intercompany_check_sale_currency(target_company)

            so_vals = po._prepare_intercompany_sale_order_vals(target_company)
            if not so_vals.get('order_line'):
                continue

            # Cross-company creation requires target company context and sudo write access.
            sale_order = SaleOrder.sudo().with_company(target_company).create(so_vals)
            po.sudo().write({'intercompany_sale_id': sale_order.id})

            po.message_post(
                body=_(
                    'Inter-company Sale Order %(so_name)s created in %(company)s.',
                    so_name=sale_order.name,
                    company=target_company.name,
                )
            )
            sale_order.message_post(
                body=_(
                    'Created automatically from inter-company Purchase Order %(po_name)s (%(company)s).',
                    po_name=po.name,
                    company=po.company_id.name,
                )
            )

            if target_company.intercompany_auto_confirm_so:
                sale_order.sudo().with_company(target_company).action_confirm()
                if target_company.intercompany_auto_validate_so_picking:
                    sale_order.sudo().with_company(target_company)._auto_validate_intercompany_pickings()

    def _intercompany_check_sale_currency(self, target_company):
        """Raise when the Sale Order currency cannot match the Purchase Order one."""
        self.ensure_one()
        company_partner = self.company_id.partner_id.with_company(target_company).sudo()
        pricelist = company_partner.property_product_pricelist
        if pricelist and pricelist.currency_id != self.currency_id:
            raise UserError(_(
                'Cannot create the inter-company Sale Order for %(po)s: the currency of the '
                'purchase order (%(po_currency)s) differs from the currency of the pricelist '
                'of %(partner)s in %(company)s (%(pricelist_currency)s).',
                po=self.name,
                po_currency=self.currency_id.name,
                partner=company_partner.display_name,
                company=target_company.name,
                pricelist_currency=pricelist.currency_id.name,
            ))

    def _prepare_intercompany_sale_order_vals(self, target_company):
        """Prepare values for the mirror Sale Order in target_company."""
        self.ensure_one()
        line_commands = [
            Command.create(line._prepare_intercompany_sale_line_vals(target_company))
            for line in self.order_line
            if not line.display_type and line.product_id
        ]
        vals = {
            'partner_id': self.company_id.partner_id.id,
            'company_id': target_company.id,
            'origin': self.name,
            'client_order_ref': self.name,
            'intercompany_purchase_id': self.id,
            'order_line': line_commands,
        }
        if target_company.intercompany_warehouse_id:
            vals['warehouse_id'] = target_company.intercompany_warehouse_id.id
        return vals


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    def _prepare_intercompany_sale_line_vals(self, target_company=None):
        """Prepare Sale Order line values from this Purchase Order line."""
        self.ensure_one()
        target_company = target_company or self.order_id.company_id
        vals = {
            'product_id': self.product_id.id,
            'name': self.name,
            'product_uom_qty': self.product_qty,
            'product_uom_id': self.product_uom_id.id,
            'price_unit': self.price_unit,
        }
        if self.discount:
            vals['discount'] = self.discount
        # Taxes are company dependent: only the ones usable in the target company travel.
        taxes = self.tax_ids.filtered(
            lambda tax: not tax.company_id or tax.company_id == target_company
        )
        if taxes:
            vals['tax_ids'] = [Command.set(taxes.ids)]
        analytic = self.env['mba.intercompany.helper']._mba_analytic_distribution(
            self.analytic_distribution,
            self.distribution_analytic_account_ids,
            self.product_id,
            self.order_id.company_id.partner_id,
            target_company,
        )
        if analytic:
            vals['analytic_distribution'] = analytic
        return vals
