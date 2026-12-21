# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    cc_source_warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Source Warehouse',
        index='btree_not_null',
        readonly=True,
        help='Set when the cashier sold this line from another warehouse: the '
             'goods are delivered from this warehouse instead of the shop warehouse.',
    )

    @api.model
    def _load_pos_data_fields(self, config_id):
        return super()._load_pos_data_fields(config_id) + ['cc_source_warehouse_id']

    @api.constrains('cc_source_warehouse_id')
    def _check_cc_source_warehouse_company(self):
        for line in self:
            if line.cc_source_warehouse_id and line.cc_source_warehouse_id.company_id != line.order_id.company_id:
                raise ValidationError(_(
                    'Line "%s" cannot be delivered from a warehouse of another company.',
                    line.full_product_name or line.product_id.display_name,
                ))

    def _cc_get_source_warehouse(self):
        """Warehouse the goods of this line leave from (or return to).

        A refund line follows the line it refunds, so returned goods go back to
        the warehouse they were delivered from.
        """
        self.ensure_one()
        return self.cc_source_warehouse_id or self.refunded_orderline_id.cc_source_warehouse_id

    def _prepare_procurement_values(self, group_id=False):
        values = super()._prepare_procurement_values(group_id=group_id)
        warehouse = self._cc_get_source_warehouse()
        if warehouse and warehouse != values.get('warehouse_id'):
            values['warehouse_id'] = warehouse
            # A route forced on the POS config belongs to the shop warehouse.
            values['route_ids'] = self.env['stock.route']
        return values
