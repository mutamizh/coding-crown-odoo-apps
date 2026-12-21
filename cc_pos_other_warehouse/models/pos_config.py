# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = 'pos.config'

    cc_other_warehouse_ids = fields.Many2many(
        'stock.warehouse',
        'cc_pos_config_other_warehouse_rel',
        'config_id',
        'warehouse_id',
        string='Sell from Other Warehouses',
        domain="[('company_id', '=', company_id)]",
        help='Warehouses of the same company whose stock the cashier can see and '
             'sell from this Point of Sale. The delivery of such a line leaves '
             'the chosen warehouse instead of the shop warehouse.',
    )

    @api.constrains('cc_other_warehouse_ids', 'company_id')
    def _check_cc_other_warehouse_company(self):
        for config in self:
            if config.cc_other_warehouse_ids.filtered(lambda w: w.company_id != config.company_id):
                raise ValidationError(_(
                    'Point of Sale "%s" can only sell from warehouses of its own company.',
                    config.name,
                ))

    def _cc_get_default_warehouse(self):
        self.ensure_one()
        return self.picking_type_id.warehouse_id

    def _cc_get_sellable_warehouses(self):
        """Shop warehouse first, then the other warehouses allowed on this config."""
        self.ensure_one()
        default = self._cc_get_default_warehouse()
        return default | (self.cc_other_warehouse_ids - default)

    def cc_get_warehouse_stock(self, product_id):
        """Return the stock of a product in every warehouse this POS can sell from.

        Called by the POS frontend when the cashier opens the warehouse selector.
        """
        self.ensure_one()
        product = self.env['product.product'].browse(product_id).exists()
        if not product:
            return []
        default = self._cc_get_default_warehouse()
        result = []
        for warehouse in self._cc_get_sellable_warehouses():
            product_in_wh = product.with_context(warehouse_id=warehouse.id)
            result.append({
                'id': warehouse.id,
                'name': warehouse.name,
                'code': warehouse.code,
                'is_default': warehouse == default,
                'qty_available': product_in_wh.qty_available,
                'free_qty': product_in_wh.free_qty,
                'uom': product.uom_id.name,
            })
        return result
