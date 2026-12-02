from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestIntercompanyStockPoFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env['res.company'].create({'name': 'Company A (Buyer)'})
        cls.company_b = cls.env['res.company'].create({'name': 'Company B (Supplier)'})
        cls.customer = cls.env['res.partner'].create({
            'name': 'End Customer',
            'company_id': cls.company_a.id,
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Shared Solar Inverter',
            'type': 'consu',
            'is_storable': True,
            'company_id': False,
            'seller_ids': [
                Command.create({
                    'partner_id': cls.company_b.partner_id.id,
                    'price': 500.0,
                    'company_id': cls.company_a.id,
                }),
            ],
        })

    def _create_po_to_company_b(self):
        return self.env['purchase.order'].with_company(self.company_a).create({
            'partner_id': self.company_b.partner_id.id,
            'company_id': self.company_a.id,
            'order_line': [
                Command.create({
                    'product_id': self.product.id,
                    'name': self.product.name,
                    'product_qty': 3.0,
                    'product_uom_id': self.product.uom_id.id,
                    'price_unit': 500.0,
                }),
            ],
        })

    def _create_customer_so_in_company_a(self, qty=2.0):
        return self.env['sale.order'].with_company(self.company_a).create({
            'partner_id': self.customer.id,
            'company_id': self.company_a.id,
            'order_line': [
                Command.create({
                    'product_id': self.product.id,
                    'name': self.product.name,
                    'product_uom_qty': qty,
                    'product_uom_id': self.product.uom_id.id,
                    'price_unit': 800.0,
                }),
            ],
        })

    def _set_company_b_stock(self, qty):
        wh_b = self.env['stock.warehouse'].search([('company_id', '=', self.company_b.id)], limit=1)
        self.env['stock.quant'].with_company(self.company_b)._update_available_quantity(
            self.product, wh_b.lot_stock_id, qty
        )

    def test_01_disabled_by_default_does_not_create_so(self):
        self.company_b.intercompany_so_from_po = False
        po = self._create_po_to_company_b()
        po.button_confirm()
        self.assertFalse(po.intercompany_sale_id)

    def test_02_enabled_creates_and_auto_confirms_so(self):
        self.company_b.write({
            'intercompany_so_from_po': True,
            'intercompany_auto_confirm_so': True,
        })
        po = self._create_po_to_company_b()
        po.button_confirm()

        so = po.intercompany_sale_id
        self.assertTrue(so)
        self.assertEqual(so.company_id, self.company_b)
        self.assertEqual(so.partner_id, self.company_a.partner_id)
        self.assertEqual(so.intercompany_purchase_id, po)
        self.assertEqual(so.state, 'sale')
        self.assertEqual(so.order_line.product_uom_qty, 3.0)
        self.assertTrue(so.picking_ids)

        po._create_intercompany_sale_orders()
        self.assertEqual(po.intercompany_sale_id, so)

    def test_03_full_end_to_end_with_stock_in_supplier(self):
        self._set_company_b_stock(10.0)
        self.company_a.write({
            'intercompany_po_from_so': True,
            'intercompany_auto_confirm_po': True,
            'intercompany_auto_validate_in': True,
            'intercompany_auto_validate_out': False,
        })
        self.company_b.write({
            'intercompany_so_from_po': True,
            'intercompany_auto_confirm_so': True,
            'intercompany_auto_validate_so_picking': True,
        })

        customer_so = self._create_customer_so_in_company_a(qty=2.0)
        customer_so.action_confirm()

        po = customer_so.intercompany_generated_po_ids
        self.assertEqual(len(po), 1)
        self.assertEqual(po.state, 'purchase')

        supplier_so = po.intercompany_sale_id
        self.assertTrue(supplier_so)
        self.assertEqual(supplier_so.state, 'sale')
        self.assertEqual(supplier_so.picking_ids.mapped('state'), ['done'])
        self.assertEqual(po.picking_ids.mapped('state'), ['done'])
        self.assertEqual(customer_so.picking_ids.mapped('state'), ['assigned'])

    def test_04_full_end_to_end_without_stock_does_not_break(self):
        self.company_a.write({
            'intercompany_po_from_so': True,
            'intercompany_auto_confirm_po': True,
            'intercompany_auto_validate_in': True,
        })
        self.company_b.write({
            'intercompany_so_from_po': True,
            'intercompany_auto_confirm_so': True,
            'intercompany_auto_validate_so_picking': True,
        })

        customer_so = self._create_customer_so_in_company_a(qty=2.0)
        customer_so.action_confirm()

        po = customer_so.intercompany_generated_po_ids
        supplier_so = po.intercompany_sale_id
        self.assertTrue(supplier_so)
        self.assertIn(supplier_so.picking_ids.state, ('confirmed', 'waiting'))
        self.assertNotEqual(po.picking_ids.state, 'done')
