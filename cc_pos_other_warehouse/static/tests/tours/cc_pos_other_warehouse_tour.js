/** Copyright 2026 Coding Crown
 *  License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0). */

import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("cc_pos_other_warehouse_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.clickDisplayedProduct("Standing Desk"),
            ProductScreen.clickControlButton("Other Warehouse"),
            {
                content: "the shop warehouse is listed first and selected",
                trigger: ".selection-item.selected:contains('(this shop')",
            },
            {
                content: "the other warehouse shows its stock",
                trigger: ".selection-item:contains('Second Warehouse'):contains('On hand: 7.00')",
            },
            {
                content: "sell the line from the other warehouse",
                trigger: ".selection-item:contains('Second Warehouse')",
                run: "click",
            },
            {
                content: "the order line shows where it ships from",
                trigger: ".orderline.selected .cc-source-warehouse:contains('From Second Warehouse')",
            },
            // Adding the same product again must not merge into the other-warehouse line.
            ProductScreen.clickDisplayedProduct("Standing Desk"),
            {
                content: "a new line from the shop warehouse was created",
                trigger: ".orderline.selected:not(:has(.cc-source-warehouse))",
            },
            {
                content: "two order lines",
                trigger: ".order-container:has(.orderline:nth-child(2)):not(:has(.orderline:nth-child(3)))",
            },
            ProductScreen.clickPayButton(),
            PaymentScreen.clickPaymentMethod("Bank"),
            PaymentScreen.clickValidate(),
            ReceiptScreen.isShown(),
        ].flat(),
});
