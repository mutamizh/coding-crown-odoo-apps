/** Copyright 2026 Coding Crown
 *  License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0). */

import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";
import { patch } from "@web/core/utils/patch";

patch(Orderline, {
    props: {
        ...Orderline.props,
        line: {
            ...Orderline.props.line,
            shape: {
                ...Orderline.props.line.shape,
                ccSourceWarehouse: { type: String, optional: true },
            },
        },
    },
});
