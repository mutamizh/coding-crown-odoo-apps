# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).
{
    'name': 'Tally Export (TallyPrime XML)',
    'version': '19.0.1.0.0',
    'summary': 'Export ledgers, groups, parties and posted journal entries '
               'to XML files that TallyPrime imports.',
    'category': 'Accounting/Accounting',
    'author': 'Coding Crown',
    'website': 'https://www.codingcrown.com',
    'support': 'muthu@codingcrown.com',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'views/account_account_views.xml',
        'wizard/tally_export_wizard_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'price': 0.0,
}
