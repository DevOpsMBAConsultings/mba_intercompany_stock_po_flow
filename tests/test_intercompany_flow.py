from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestIntercompanyStockPoFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env['res.company'].create({'name': 'Company A (Buyer)'})
        cls.company_b = cls.env['res.company'].create({'name': 'Company B (Supplier)'})
        cls.product = cls.env['product.product'].create({
            'name': 'Shared Solar Inverter',
            'type': 'consu',
            'is_storable': True,
            'company_id': False,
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
        self.assertTrue(so, 'Mirror Sale Order should be created in Company B')
        self.assertEqual(so.company_id, self.company_b)
        self.assertEqual(so.partner_id, self.company_a.partner_id)
        self.assertEqual(so.intercompany_purchase_id, po)
        self.assertEqual(so.state, 'sale')
        self.assertEqual(len(so.order_line), 1)
        self.assertEqual(so.order_line.product_uom_qty, 3.0)
        self.assertTrue(so.picking_ids, 'Confirming SO should generate delivery picking')

        # Idempotency check: re-running must not create a second SO
        po._create_intercompany_sale_orders()
        self.assertEqual(po.intercompany_sale_id, so)
