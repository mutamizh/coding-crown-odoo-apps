# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models

# Predefined groups of a new TallyPrime company. The XML gets the names from
# this list, never from a translation, so keep them exactly as Tally spells them.
TALLY_GROUPS = [
    ('bank_accounts', 'Bank Accounts'),
    ('bank_od', 'Bank OD A/c'),
    ('branch_divisions', 'Branch / Divisions'),
    ('capital_account', 'Capital Account'),
    ('cash_in_hand', 'Cash-in-Hand'),
    ('current_assets', 'Current Assets'),
    ('current_liabilities', 'Current Liabilities'),
    ('deposits_asset', 'Deposits (Asset)'),
    ('direct_expenses', 'Direct Expenses'),
    ('direct_incomes', 'Direct Incomes'),
    ('duties_taxes', 'Duties & Taxes'),
    ('fixed_assets', 'Fixed Assets'),
    ('indirect_expenses', 'Indirect Expenses'),
    ('indirect_incomes', 'Indirect Incomes'),
    ('investments', 'Investments'),
    ('loans_advances_asset', 'Loans & Advances (Asset)'),
    ('loans_liability', 'Loans (Liability)'),
    ('misc_expenses_asset', 'Misc. Expenses (ASSET)'),
    ('provisions', 'Provisions'),
    ('purchase_accounts', 'Purchase Accounts'),
    ('reserves_surplus', 'Reserves & Surplus'),
    ('sales_accounts', 'Sales Accounts'),
    ('secured_loans', 'Secured Loans'),
    ('stock_in_hand', 'Stock-in-Hand'),
    ('sundry_creditors', 'Sundry Creditors'),
    ('sundry_debtors', 'Sundry Debtors'),
    ('suspense', 'Suspense A/c'),
    ('unsecured_loans', 'Unsecured Loans'),
]
TALLY_GROUP_NAMES = dict(TALLY_GROUPS)

# Groups whose ledgers TallyPrime treats as cash or bank in Payment, Receipt
# and Contra vouchers.
TALLY_CASH_BANK_GROUPS = {'bank_accounts', 'bank_od', 'cash_in_hand'}

# Default Tally group for each Odoo account type.
ACCOUNT_TYPE_TALLY_GROUP = {
    'asset_receivable': 'sundry_debtors',
    'asset_cash': 'bank_accounts',
    'asset_current': 'current_assets',
    'asset_non_current': 'loans_advances_asset',
    'asset_prepayments': 'loans_advances_asset',
    'asset_fixed': 'fixed_assets',
    'liability_payable': 'sundry_creditors',
    'liability_credit_card': 'bank_od',
    'liability_current': 'current_liabilities',
    'liability_non_current': 'loans_liability',
    'equity': 'capital_account',
    'equity_unaffected': 'reserves_surplus',
    'income': 'sales_accounts',
    'income_other': 'indirect_incomes',
    'expense': 'indirect_expenses',
    'expense_depreciation': 'indirect_expenses',
    'expense_direct_cost': 'purchase_accounts',
    'off_balance': 'suspense',
}


class AccountAccount(models.Model):
    _inherit = 'account.account'

    tally_group = fields.Selection(
        TALLY_GROUPS,
        string='Tally Group',
        help="TallyPrime group this account is exported under. Leave empty to "
             "pick it from the account type (receivable accounts go to Sundry "
             "Debtors, tax accounts to Duties & Taxes, and so on).",
    )
