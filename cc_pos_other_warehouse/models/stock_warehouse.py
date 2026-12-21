# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, models


class StockWarehouse(models.Model):
    _name = 'stock.warehouse'
    _inherit = ['stock.warehouse', 'pos.load.mixin']

    @api.model
    def _load_pos_data_domain(self, data):
        config = self.env['pos.config'].browse(data['pos.config']['data'][0]['id'])
        return [('id', 'in', config._cc_get_sellable_warehouses().ids)]

    @api.model
    def _load_pos_data_fields(self, config_id):
        return ['id', 'name', 'code']
