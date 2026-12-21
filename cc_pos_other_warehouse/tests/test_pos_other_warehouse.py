# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged('post_install', '-at_install')
class TestPosOtherWarehouse(TestPoSCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.basic_config
        cls.shop_warehouse = cls.config.picking_type_id.warehouse_id
        cls.other_warehouse = cls.env['stock.warehouse'].create({
            'name': 'Second Warehouse',
            'code': 'WH2',
            'company_id': cls.company.id,
        })
        cls.config.cc_other_warehouse_ids = cls.other_warehouse
        cls.product_a = cls.create_product('Desk Lamp', cls.categ_basic, 10.0)
        cls.product_b = cls.create_product('Office Chair', cls.categ_basic, 50.0)
        for product, warehouse, qty in [
            (cls.product_a, cls.shop_warehouse, 5),
            (cls.product_a, cls.other_warehouse, 20),
            (cls.product_b, cls.shop_warehouse, 8),
        ]:
            cls.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': product.id,
                'location_id': warehouse.lot_stock_id.id,
                'inventory_quantity': qty,
            }).action_apply_inventory()

    def _qty(self, product, warehouse):
        return product.with_context(warehouse_id=warehouse.id).qty_available

    def _line(self, product, qty, warehouse=None, **kwargs):
        line = {'product': product, 'quantity': qty, **kwargs}
        if warehouse:
            line['cc_source_warehouse_id'] = warehouse.id
        return line

    def _sync_order(self, lines, **order_args):
        order_data = self.create_ui_order_data(lines, pos_order_ui_args=order_args)
        self.env['pos.order'].sync_from_ui([order_data])
        return self.env['pos.order'].search([('uuid', '=', order_data['uuid'])])

    def test_config_rejects_warehouse_of_other_company(self):
        other_company = self.env['res.company'].create({'name': 'Other Company'})
        foreign_warehouse = self.env['stock.warehouse'].search([('company_id', '=', other_company.id)], limit=1)
        with self.assertRaises(ValidationError):
            self.config.cc_other_warehouse_ids = foreign_warehouse

    def test_warehouse_stock_lists_shop_warehouse_first(self):
        stock = self.config.cc_get_warehouse_stock(self.product_a.id)
        self.assertEqual([wh['id'] for wh in stock], [self.shop_warehouse.id, self.other_warehouse.id])
        self.assertTrue(stock[0]['is_default'])
        self.assertFalse(stock[1]['is_default'])
        self.assertEqual(stock[0]['qty_available'], 5)
        self.assertEqual(stock[1]['qty_available'], 20)
        self.assertEqual(stock[1]['free_qty'], 20)
        self.assertEqual(self.config.cc_get_warehouse_stock(0), [])

    def test_pos_data_loads_sellable_warehouses(self):
        session = self.open_new_session()
        data = session.load_data(['pos.order', 'pos.order.line', 'stock.warehouse'])
        self.assertEqual(
            sorted(wh['id'] for wh in data['stock.warehouse']),
            sorted((self.shop_warehouse | self.other_warehouse).ids),
        )
        params = session.load_data_params()
        self.assertIn('cc_source_warehouse_id', params['pos.order.line']['fields'])
        self.assertEqual(params['pos.order.line']['relations']['cc_source_warehouse_id']['relation'], 'stock.warehouse')

    def test_real_time_picking_leaves_chosen_warehouse(self):
        self.open_new_session()
        order = self._sync_order([
            self._line(self.product_a, 3, self.other_warehouse),
            self._line(self.product_b, 2),
        ])
        line_a = order.lines.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(line_a.cc_source_warehouse_id, self.other_warehouse)
        self.assertEqual(len(order.picking_ids), 2)
        self.assertTrue(all(p.state == 'done' for p in order.picking_ids))
        other_picking = order.picking_ids.filtered(lambda p: p.location_id == self.other_warehouse.lot_stock_id)
        self.assertEqual(other_picking.picking_type_id, self.other_warehouse.pos_type_id)
        self.assertEqual(other_picking.move_ids.product_id, self.product_a)
        self.assertEqual(other_picking.pos_order_id, order)
        self.assertEqual(self._qty(self.product_a, self.other_warehouse), 17)
        self.assertEqual(self._qty(self.product_a, self.shop_warehouse), 5)
        self.assertEqual(self._qty(self.product_b, self.shop_warehouse), 6)

    def test_lines_without_source_warehouse_keep_standard_flow(self):
        self.open_new_session()
        order = self._sync_order([self._line(self.product_a, 1), self._line(self.product_b, 1)])
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(order.picking_ids.location_id, self.shop_warehouse.lot_stock_id)
        self.assertEqual(self._qty(self.product_a, self.shop_warehouse), 4)

    def test_source_warehouse_equal_to_shop_warehouse_is_ignored(self):
        self.open_new_session()
        order = self._sync_order([self._line(self.product_a, 1, self.shop_warehouse), self._line(self.product_b, 1)])
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(self._qty(self.product_a, self.shop_warehouse), 4)

    def test_session_closing_picking_leaves_chosen_warehouse(self):
        self.company.point_of_sale_update_stock_quantities = 'closing'
        session = self.open_new_session()
        self.assertTrue(session.update_stock_at_closing)
        order = self._sync_order([
            self._line(self.product_a, 4, self.other_warehouse),
            self._line(self.product_b, 1),
        ])
        self.assertFalse(order.picking_ids)
        session.post_closing_cash_details(order.amount_total)
        session.close_session_from_ui()
        self.assertEqual(session.state, 'closed')
        self.assertEqual(len(session.picking_ids), 2)
        self.assertEqual(self._qty(self.product_a, self.other_warehouse), 16)
        self.assertEqual(self._qty(self.product_a, self.shop_warehouse), 5)
        self.assertEqual(self._qty(self.product_b, self.shop_warehouse), 7)

    def test_refund_returns_goods_to_source_warehouse(self):
        self.open_new_session()
        order = self._sync_order([self._line(self.product_a, 3, self.other_warehouse)])
        line = order.lines
        self.assertEqual(self._qty(self.product_a, self.other_warehouse), 17)
        refund = self._sync_order([
            self._line(self.product_a, -3, refunded_orderline_id=line.id),
        ])
        self.assertEqual(refund.refunded_order_id, order)
        self.assertFalse(refund.lines.cc_source_warehouse_id)
        self.assertEqual(refund.lines._cc_get_source_warehouse(), self.other_warehouse)
        self.assertEqual(refund.picking_ids.location_dest_id, self.other_warehouse.lot_stock_id)
        self.assertEqual(self._qty(self.product_a, self.other_warehouse), 20)
        self.assertEqual(self._qty(self.product_a, self.shop_warehouse), 5)

    def test_ship_later_procures_from_source_warehouse(self):
        self.config.ship_later = True
        self.open_new_session()
        order = self._sync_order(
            [self._line(self.product_a, 2, self.other_warehouse)],
            partner_id=self.customer.id,
            shipping_date=fields.Date.to_string(fields.Date.today()),
        )
        self.assertEqual(len(order.picking_ids), 1)
        picking = order.picking_ids
        self.assertEqual(picking.picking_type_id.warehouse_id, self.other_warehouse)
        self.assertEqual(picking.location_id, self.other_warehouse.lot_stock_id)
        self.assertNotEqual(picking.state, 'done')

    def test_line_rejects_warehouse_of_other_company(self):
        other_company = self.env['res.company'].create({'name': 'Other Company'})
        foreign_warehouse = self.env['stock.warehouse'].search([('company_id', '=', other_company.id)], limit=1)
        self.open_new_session()
        with self.assertRaises(ValidationError):
            self._sync_order([self._line(self.product_a, 1, foreign_warehouse)])
