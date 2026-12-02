from odoo import Command, _, fields, models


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

    def _create_intercompany_sale_orders(self):
        """Create mirror Sale Orders in supplying companies when enabled."""
        confirmed_orders = self.filtered(
            lambda po: po.state in ('purchase', 'done') and not po.intercompany_sale_id
        )
        if not confirmed_orders:
            return

        partner_ids = confirmed_orders.mapped('partner_id').ids
        # Lookup companies with sudo so buyers without multi-company settings access still match.
        companies = self.env['res.company'].sudo().search([
            ('partner_id', 'in', partner_ids),
            ('intercompany_so_from_po', '=', True),
        ])
        company_by_partner = {company.partner_id.id: company for company in companies}
        if not company_by_partner:
            return

        SaleOrder = self.env['sale.order']
        for po in confirmed_orders:
            target_company = company_by_partner.get(po.partner_id.id)
            if not target_company or target_company == po.company_id:
                continue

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

    def _prepare_intercompany_sale_order_vals(self, target_company):
        """Prepare values for the mirror Sale Order in target_company."""
        self.ensure_one()
        line_commands = [
            Command.create(line._prepare_intercompany_sale_line_vals())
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

    def _prepare_intercompany_sale_line_vals(self):
        """Prepare Sale Order line values from this Purchase Order line."""
        self.ensure_one()
        return {
            'product_id': self.product_id.id,
            'name': self.name,
            'product_uom_qty': self.product_qty,
            'product_uom_id': self.product_uom_id.id,
            'price_unit': self.price_unit,
        }
