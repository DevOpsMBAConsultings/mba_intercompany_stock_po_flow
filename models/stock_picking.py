from odoo import _, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _intercompany_auto_validate(self):
        """Mark moves as picked/done quantities and validate without backorder wizard."""
        for picking in self.filtered(lambda p: p.state not in ('done', 'cancel')):
            for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                move.quantity = move.product_uom_qty
                move.picked = True
            picking.with_context(skip_backorder=True, cancel_backorder=True).button_validate()

    def _action_done(self):
        res = super()._action_done()
        self._trigger_intercompany_receipt_validation()
        self._trigger_intercompany_invoicing()
        return res

    def _trigger_intercompany_invoicing(self):
        """Create the inter-company invoice and bill when the supplier ships."""
        for picking in self:
            if picking.picking_type_id.code != 'outgoing' or picking.state != 'done':
                continue
            sale_order = picking.sale_id
            if not sale_order:
                continue
            purchase_order = sale_order.sudo().intercompany_purchase_id
            if not purchase_order:
                continue
            sale_order._intercompany_create_invoice()
            purchase_order.sudo().with_company(
                purchase_order.company_id
            )._intercompany_create_bill()

    def _trigger_intercompany_receipt_validation(self):
        """When supplier validates inter-company delivery, auto-validate buyer receipt if enabled."""
        if self.env.context.get('skip_intercompany_receipt_sync'):
            return

        for picking in self:
            if picking.picking_type_code != 'outgoing' or picking.state != 'done':
                continue
            po = picking.sale_id.sudo().intercompany_purchase_id
            if not po:
                continue

            buyer_company = po.company_id
            if not buyer_company.intercompany_auto_validate_in:
                continue

            # Switch to buyer company with sudo to validate its incoming receipt.
            buyer_po = po.sudo().with_company(buyer_company)
            incoming_pickings = buyer_po.picking_ids.filtered(
                lambda p: p.picking_type_code == 'incoming' and p.state not in ('done', 'cancel')
            )
            if not incoming_pickings:
                continue

            incoming_pickings.with_context(skip_intercompany_receipt_sync=True)._intercompany_auto_validate()
            buyer_po.message_post(
                body=_(
                    'Receipt(s) %(picks)s auto-validated after supplier delivery %(src)s.',
                    picks=', '.join(incoming_pickings.mapped('name')),
                    src=picking.name,
                )
            )

            source_so = buyer_po.intercompany_source_sale_id
            if source_so:
                customer_pickings = source_so.picking_ids.filtered(
                    lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')
                )
                customer_pickings.action_assign()
                if buyer_company.intercompany_auto_validate_out:
                    ready_pickings = customer_pickings.filtered(lambda p: p.state == 'assigned')
                    if ready_pickings:
                        ready_pickings.with_context(skip_intercompany_receipt_sync=True)._intercompany_auto_validate()
