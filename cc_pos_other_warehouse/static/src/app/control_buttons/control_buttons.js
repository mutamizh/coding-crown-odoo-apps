/** Copyright 2026 Coding Crown
 *  License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0). */

import { _t } from "@web/core/l10n/translation";
import { formatFloat } from "@web/core/utils/numbers";
import { patch } from "@web/core/utils/patch";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { SelectionPopup } from "@point_of_sale/app/components/popups/selection_popup/selection_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(ControlButtons.prototype, {
    ccShowOtherWarehouseButton() {
        const line = this.currentOrder?.getSelectedOrderline();
        return Boolean(
            this.pos.config.cc_other_warehouse_ids?.length &&
                line &&
                line.product_id.is_storable &&
                !line.refunded_orderline_id
        );
    },
    async ccClickOtherWarehouse() {
        const line = this.currentOrder.getSelectedOrderline();
        const stock = await this.pos.data.call("pos.config", "cc_get_warehouse_stock", [
            this.pos.config.id,
            line.product_id.id,
        ]);
        const currentId = line.cc_source_warehouse_id?.id;
        const list = stock.map((wh) => ({
            id: wh.id,
            label: wh.is_default ? _t("%s (this shop)", wh.name) : wh.name,
            description: _t("On hand: %(on_hand)s %(uom)s · Available: %(free)s %(uom)s", {
                on_hand: formatFloat(wh.qty_available),
                free: formatFloat(wh.free_qty),
                uom: wh.uom,
            }),
            isSelected: currentId ? wh.id === currentId : wh.is_default,
            item: wh,
        }));
        const selected = await makeAwaitable(this.dialog, SelectionPopup, {
            title: _t("Sell %s from warehouse", line.getFullProductName()),
            list,
        });
        if (!selected) {
            return;
        }
        line.cc_source_warehouse_id = selected.is_default
            ? false
            : this.pos.models["stock.warehouse"].get(selected.id);
    },
});
