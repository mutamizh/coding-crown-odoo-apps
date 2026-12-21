# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install')
class TestPosOtherWarehouseUi(TestPointOfSaleHttpCommon):

    def test_sell_from_other_warehouse_in_pos(self):
        config = self.main_pos_config
        shop_warehouse = config.picking_type_id.warehouse_id
        other_warehouse = self.env['stock.warehouse'].create({
            'name': 'Second Warehouse',
            'code': 'WH2',
            'company_id': config.company_id.id,
        })
        config.cc_other_warehouse_ids = other_warehouse
        product = self.env['product.product'].create({
            'name': 'Standing Desk',
            'is_storable': True,
            'available_in_pos': True,
            'list_price': 300.0,
            'taxes_id': False,
        })
        for warehouse, qty in [(shop_warehouse, 2), (other_warehouse, 7)]:
            self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': product.id,
                'location_id': warehouse.lot_stock_id.id,
                'inventory_quantity': qty,
            }).action_apply_inventory()

        self.start_pos_tour('cc_pos_other_warehouse_tour')

        order = self.env['pos.order'].search([('config_id', '=', config.id)], order='id desc', limit=1)
        self.assertEqual(len(order.lines), 2)
        self.assertEqual(order.lines.cc_source_warehouse_id, other_warehouse)
        self.assertEqual(
            order.picking_ids.mapped('location_id'),
            shop_warehouse.lot_stock_id | other_warehouse.lot_stock_id,
        )
        self.assertEqual(product.with_context(warehouse_id=other_warehouse.id).qty_available, 6)
        self.assertEqual(product.with_context(warehouse_id=shop_warehouse.id).qty_available, 1)
