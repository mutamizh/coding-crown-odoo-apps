/** Copyright 2026 Coding Crown
 *  License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0). */

import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { patch } from "@web/core/utils/patch";

patch(PosOrderline.prototype, {
    can_be_merged_with(orderline) {
        // Never merge a line sold from the shop with one sold from another warehouse.
        return (
            super.can_be_merged_with(...arguments) &&
            this.cc_source_warehouse_id?.id === orderline.cc_source_warehouse_id?.id
        );
    },
    getDisplayData() {
        return {
            ...super.getDisplayData(),
            ccSourceWarehouse: this.cc_source_warehouse_id?.name || "",
        };
    },
});
