# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
{
    'name': 'POS: Sell Stock from Another Warehouse',
    'version': '19.0.1.0.0',
    'summary': 'See stock in other warehouses from the Point of Sale and sell it '
               'from there: the delivery leaves the chosen warehouse.',
    'category': 'Sales/Point of Sale',
    'author': 'Coding Crown',
    'website': 'https://www.codingcrown.com',
    'support': 'muthu@codingcrown.com',
    'license': 'LGPL-3',
    'depends': ['point_of_sale'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/pos_order_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'cc_pos_other_warehouse/static/src/**/*',
        ],
        'web.assets_tests': [
            'cc_pos_other_warehouse/static/tests/tours/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'price': 0.0,
}
