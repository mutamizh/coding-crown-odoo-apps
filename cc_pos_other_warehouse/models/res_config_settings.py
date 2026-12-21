# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_cc_other_warehouse_ids = fields.Many2many(
        related='pos_config_id.cc_other_warehouse_ids', readonly=False,
    )
