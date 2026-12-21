# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    @api.model
    def _create_picking_from_pos_order_lines(self, location_dest_id, lines, picking_type, partner=False):
        """Deliver the lines sold from another warehouse from that warehouse.

        Lines are grouped by source warehouse and each group gets its own
        picking, created with that warehouse's POS operation type so the stock
        leaves (or, for refunds, returns to) the right stock location.
        """
        default_warehouse = picking_type.warehouse_id
        lines_by_warehouse = {}
        for line in lines:
            warehouse = line._cc_get_source_warehouse()
            if not warehouse or warehouse == default_warehouse or not self._cc_can_split_line(line):
                continue
            lines_by_warehouse.setdefault(warehouse, self.env['pos.order.line'])
            lines_by_warehouse[warehouse] |= line

        other_lines = self.env['pos.order.line'].concat(*lines_by_warehouse.values())
        pickings = super()._create_picking_from_pos_order_lines(
            location_dest_id, lines - other_lines, picking_type, partner)
        for warehouse, warehouse_lines in lines_by_warehouse.items():
            warehouse_type = warehouse.pos_type_id or warehouse.out_type_id
            pickings |= super()._create_picking_from_pos_order_lines(
                location_dest_id, warehouse_lines, warehouse_type, partner)
        return pickings

    @api.model
    def _cc_can_split_line(self, line):
        """Refunds of goods not delivered yet stay in one group.

        For those, the standard flow cancels or reduces the pending delivery
        of the refunded order (whatever its warehouse) instead of creating a
        return, and it needs to see every refund line at once to do that.
        """
        if line.qty >= 0:
            return True
        refunded_order = line.refunded_orderline_id.order_id
        return not refunded_order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
