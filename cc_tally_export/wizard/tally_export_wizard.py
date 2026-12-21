# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
from collections import defaultdict

from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_repr, formatLang, html2plaintext

from odoo.addons.cc_tally_export.models.account_account import (
    ACCOUNT_TYPE_TALLY_GROUP,
    TALLY_CASH_BANK_GROUPS,
    TALLY_GROUP_NAMES,
)

PARTY_ACCOUNT_TYPES = ('asset_receivable', 'liability_payable')

VOUCHER_TYPE_BY_MOVE_TYPE = {
    'out_invoice': 'Sales',
    'out_receipt': 'Sales',
    'out_refund': 'Credit Note',
    'in_invoice': 'Purchase',
    'in_receipt': 'Purchase',
    'in_refund': 'Debit Note',
}

# Matched against the tax group name (then the tax name), in this order, so
# that "IGST" is not mistaken for another head.
GST_DUTY_HEADS = [
    ('IGST', 'Integrated Tax'),
    ('CGST', 'Central Tax'),
    ('UTGST', 'State Tax'),
    ('SGST', 'State Tax'),
    ('CESS', 'Cess'),
]

# Ledgers every new TallyPrime company already has.
TALLY_DEFAULT_LEDGERS = ('Cash', 'Profit & Loss A/c')


def _gst_duty_head(label):
    label = (label or '').upper()
    for keyword, head in GST_DUTY_HEADS:
        if keyword in label:
            return head
    return None


def _sub(parent, tag, text=None, **attrs):
    element = etree.SubElement(parent, tag, attrs)
    if text is not None:
        element.text = text
    return element


def _yes_no(value):
    return 'Yes' if value else 'No'


class TallyExportWizard(models.TransientModel):
    _name = 'cc.tally.export.wizard'
    _description = 'Export to TallyPrime'

    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        help="Company to export. Its branches are included.")
    date_from = fields.Date(string='From', required=True, default=lambda self: self._default_date_from())
    date_to = fields.Date(string='To', required=True, default=fields.Date.context_today)
    journal_ids = fields.Many2many(
        'account.journal', string='Journals',
        domain="[('company_id', 'child_of', company_id)]",
        help="Only export entries of these journals. Leave empty for all journals.")
    tally_company_name = fields.Char(
        string='Tally Company',
        help="Name of the target company in TallyPrime. Leave empty to import "
             "into the company currently loaded in TallyPrime.")
    include_opening_balances = fields.Boolean(
        string='Opening Balances', default=True,
        help="Set each ledger's opening balance to its balance on the day "
             "before the start date.")
    use_account_groups = fields.Boolean(
        string='Account Groups as Sub-groups', default=True,
        help="Create a Tally sub-group for each Odoo account group, under the "
             "account's Tally group.")
    code_in_ledger_name = fields.Boolean(
        string='Code in Ledger Name', default=True,
        help="Prefix account ledger names with the account code. When off, "
             "the code is exported as a ledger alias instead.")
    bill_wise = fields.Boolean(
        string='Bill-wise Details', default=True,
        help="Turn on bill-wise details for party ledgers and add bill "
             "allocations to vouchers: invoices and credit notes create a new "
             "reference, the part matched with an earlier exported invoice "
             "settles it, anything else is on account.")
    all_partners = fields.Boolean(
        string='All Customers and Vendors',
        help="Also export customers and vendors without journal items in the "
             "period.")

    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft')
    masters_file = fields.Binary(string='Masters', readonly=True, attachment=False)
    masters_filename = fields.Char()
    vouchers_file = fields.Binary(string='Transactions', readonly=True, attachment=False)
    vouchers_filename = fields.Char()
    summary = fields.Text(readonly=True)

    @api.model
    def _default_date_from(self):
        today = fields.Date.context_today(self)
        return self.env.company.compute_fiscalyear_dates(today)['date_from']

    # -------------------------------------------------------------------------
    # Action
    # -------------------------------------------------------------------------

    def action_export(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("The start date must be on or before the end date."))
        companies = self.env['res.company'].search([('id', 'child_of', self.company_id.id)])
        allowed = [self.company_id.id] + (companies - self.company_id).ids
        wizard = self.with_context(allowed_company_ids=allowed)
        data = wizard._prepare_export_data(companies)

        suffix = '%s_%s_%s' % (
            self.company_id.name.replace(' ', '_'),
            self.date_from.strftime('%Y%m%d'),
            self.date_to.strftime('%Y%m%d'),
        )
        self.write({
            'state': 'done',
            'masters_file': base64.b64encode(self._render_masters(data)),
            'masters_filename': 'tally_masters_%s.xml' % suffix,
            'vouchers_file': base64.b64encode(self._render_vouchers(data)),
            'vouchers_filename': 'tally_transactions_%s.xml' % suffix,
            'summary': self._format_summary(data),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _("Export to TallyPrime"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    # -------------------------------------------------------------------------
    # Data collection
    # -------------------------------------------------------------------------

    def _get_move_domain(self, companies):
        domain = [
            ('company_id', 'in', companies.ids),
            ('state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ]
        if self.journal_ids:
            domain.append(('journal_id', 'in', self.journal_ids.ids))
        return domain

    def _ledger_key(self, account, partner):
        """Receivable and payable items go to one ledger per commercial
        partner, the way Tally keeps parties; everything else goes to the
        account's ledger."""
        if partner and account.account_type in PARTY_ACCOUNT_TYPES:
            return ('partner', partner.commercial_partner_id.id)
        return ('account', account.id)

    def _get_tax_accounts(self):
        """Map each account used by a tax to the taxes posting on it."""
        Tax = self.env['account.tax'].with_context(active_test=False)
        taxes = Tax.search(Tax._check_company_domain(self.company_id))
        taxes_by_account = defaultdict(lambda: self.env['account.tax'])
        for tax in taxes:
            for line in tax.invoice_repartition_line_ids | tax.refund_repartition_line_ids:
                if line.account_id:
                    taxes_by_account[line.account_id.id] |= tax
        return taxes_by_account

    def _get_bank_like_accounts(self, companies):
        """Accounts that behave as cash or bank: the outstanding receipt and
        payment accounts of payments and journals. Tally has no clearing
        accounts, so they become bank ledgers."""
        journals = self.env['account.journal'].search([
            ('company_id', 'in', companies.ids),
            ('type', 'in', ('bank', 'cash', 'credit')),
        ])
        accounts = (
            journals.inbound_payment_method_line_ids.payment_account_id
            | journals.outbound_payment_method_line_ids.payment_account_id
        )
        groups = self.env['account.payment']._read_group(
            [('company_id', 'in', companies.ids), ('outstanding_account_id', '!=', False)],
            ['outstanding_account_id'],
        )
        for (account,) in groups:
            accounts |= account
        accounts = accounts.filtered(lambda a: a.account_type in ('asset_cash', 'asset_current'))
        cash_accounts = journals.filtered(lambda j: j.type == 'cash').default_account_id
        return set(accounts.ids), set(cash_accounts.ids)

    def _account_tally_group(self, account, ctx):
        if account.tally_group:
            return account.tally_group
        if account.account_type == 'asset_cash' and account.id in ctx['cash_account_ids']:
            return 'cash_in_hand'
        if account.id in ctx['bank_like_ids']:
            return 'bank_accounts'
        if account.id in ctx['taxes_by_account'] and account.account_type in ('asset_current', 'liability_current'):
            return 'duties_taxes'
        return ACCOUNT_TYPE_TALLY_GROUP.get(account.account_type, 'suspense')

    def _compute_opening_balances(self, companies, ctx):
        """Balance of every ledger on the day before the start date. Income
        and expense items of earlier fiscal years are carried to the
        unaffected earnings account, as Odoo's own reports do."""
        opening = defaultdict(float)
        if not self.include_opening_balances:
            return opening
        company = self.company_id
        fy_start = company.compute_fiscalyear_dates(self.date_from)['date_from']
        Account = self.env['account.account']
        unaffected = Account.search([
            *Account._check_company_domain(company),
            ('account_type', '=', 'equity_unaffected'),
        ], limit=1)
        MoveLine = self.env['account.move.line']
        base = [('company_id', 'in', companies.ids), ('parent_state', '=', 'posted')]
        groupby = ['account_id', 'partner_id']
        before_fy = MoveLine._read_group(base + [('date', '<', fy_start)], groupby, ['balance:sum'])
        in_fy = MoveLine._read_group(
            base + [('date', '>=', fy_start), ('date', '<', self.date_from)], groupby, ['balance:sum'])
        for account, partner, balance in before_fy:
            if not account.include_initial_balance and unaffected:
                key = ('account', unaffected.id)
            else:
                key = self._ledger_key(account, partner)
            opening[key] += balance
            self._note_party_usage(key, account, ctx)
        for account, partner, balance in in_fy:
            key = self._ledger_key(account, partner)
            opening[key] += balance
            self._note_party_usage(key, account, ctx)
        return opening

    def _note_party_usage(self, key, account, ctx):
        if key[0] == 'partner':
            ctx['party_usage'][key[1]][account.account_type] += 1

    def _line_bills(self, line, ctx):
        """Bill allocations of one receivable/payable item, in Tally sign.

        The part matched with an invoice exported before this entry settles
        that bill; the rest opens a new bill for invoices and credit notes,
        and is on account for anything else."""
        currency = ctx['currency']
        move = line.move_id
        sign = -1 if line.balance > 0 else 1
        remaining = abs(line.balance)
        bills = []
        for partial in (line.matched_debit_ids | line.matched_credit_ids).sorted('id'):
            counterpart = partial.debit_move_id if partial.credit_move_id == line else partial.credit_move_id
            invoice = counterpart.move_id
            # Only settle bills Tally already has when this voucher is imported.
            if (
                not invoice.is_invoice(include_receipts=True)
                or ctx['move_order'].get(invoice.id, float('inf')) >= ctx['move_order'][move.id]
            ):
                continue
            amount = currency.round(min(partial.amount, remaining))
            if currency.is_zero(amount):
                continue
            bills.append((invoice.name, 'Agst Ref', sign * amount))
            remaining = currency.round(remaining - amount)
        if not currency.is_zero(remaining):
            if move.is_invoice(include_receipts=True):
                bills.append((move.name, 'New Ref', sign * remaining))
            else:
                bills.append((False, 'On Account', sign * remaining))
        return bills

    def _prepare_voucher(self, move, ctx):
        currency = ctx['currency']
        entries = {}
        for line in move.line_ids.sorted('id'):
            if currency.is_zero(line.balance):
                continue
            key = self._ledger_key(line.account_id, line.partner_id)
            ctx['used_accounts'].add(line.account_id.id)
            self._note_party_usage(key, line.account_id, ctx)
            entry = entries.setdefault((key, line.balance > 0), {
                'key': key,
                'amount': 0.0,
                'bills': {},
            })
            entry['amount'] += -line.balance
            if key[0] == 'partner' and self.bill_wise:
                for name, bill_type, amount in self._line_bills(line, ctx):
                    bill_key = (name, bill_type)
                    entry['bills'][bill_key] = entry['bills'].get(bill_key, 0.0) + amount
        if not entries:
            return None

        entries = list(entries.values())
        for entry in entries:
            entry['amount'] = currency.round(entry['amount'])
            entry['bills'] = [
                (name, bill_type, currency.round(amount))
                for (name, bill_type), amount in entry['bills'].items()
                if not currency.is_zero(amount)
            ]
        if not currency.is_zero(sum(entry['amount'] for entry in entries)):
            raise UserError(_("Journal entry %s is not balanced in company currency.", move.name))
        # Party first, as in Tally's own vouchers.
        entries.sort(key=lambda entry: entry['key'][0] != 'partner')

        party_keys = [entry['key'] for entry in entries if entry['key'][0] == 'partner']
        narration = html2plaintext(move.narration) if move.narration else ''
        return {
            'move': move,
            'voucher_type': self._voucher_type(move, entries, ctx),
            'party_key': party_keys[0] if party_keys else None,
            'narration': narration.strip() or move.ref or '',
            'entries': entries,
        }

    def _voucher_type(self, move, entries, ctx):
        if move.move_type in VOUCHER_TYPE_BY_MOVE_TYPE:
            return VOUCHER_TYPE_BY_MOVE_TYPE[move.move_type]
        cash_amounts = [
            entry['amount'] for entry in entries
            if entry['key'][0] == 'account'
            and ctx['account_groups'][entry['key'][1]] in TALLY_CASH_BANK_GROUPS
        ]
        if cash_amounts and len(cash_amounts) == len(entries):
            return 'Contra'
        net = ctx['currency'].round(sum(cash_amounts))
        # Tally amounts are negative on the debit side: money coming in.
        if net < 0:
            return 'Receipt'
        if net > 0:
            return 'Payment'
        return 'Journal'

    def _prepare_export_data(self, companies):
        company = self.company_id
        Account = self.env['account.account'].with_company(company)
        bank_like_ids, cash_account_ids = self._get_bank_like_accounts(companies)
        moves = self.env['account.move'].search(self._get_move_domain(companies), order='date, id')
        ctx = {
            'currency': company.currency_id,
            'taxes_by_account': self._get_tax_accounts(),
            'bank_like_ids': bank_like_ids,
            'cash_account_ids': cash_account_ids,
            'party_usage': defaultdict(lambda: defaultdict(int)),
            'used_accounts': set(),
            'move_order': {move.id: index for index, move in enumerate(moves)},
        }
        all_accounts = Account.with_context(active_test=False).search(Account._check_company_domain(company))
        ctx['account_groups'] = {account.id: self._account_tally_group(account, ctx) for account in all_accounts}

        opening = self._compute_opening_balances(companies, ctx)
        vouchers = []
        skipped = 0
        for move in moves:
            voucher = self._prepare_voucher(move, ctx)
            if voucher:
                vouchers.append(voucher)
            else:
                skipped += 1

        # Accounts: every active one, plus inactive ones that carry amounts.
        used_ids = ctx['used_accounts'] | {key[1] for key, bal in opening.items() if key[0] == 'account'}
        accounts = all_accounts.filtered(lambda a: a.active or a.id in used_ids).with_company(company)
        accounts = accounts.sorted(lambda a: (a.code or '', a.id))

        Partner = self.env['res.partner'].with_context(active_test=False)
        partner_ids = set(ctx['party_usage'])
        if self.all_partners:
            extra = Partner.search([
                *Partner._check_company_domain(company),
                ('parent_id', '=', False),
                '|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0),
            ])
            partner_ids |= set(extra.ids)
        partners = Partner.browse(sorted(partner_ids)).sorted(lambda p: ((p.name or '').lower(), p.id))

        taken = {name.lower() for name in TALLY_GROUP_NAMES.values()}
        taken |= {name.lower() for name in TALLY_DEFAULT_LEDGERS}
        groups, group_names = self._prepare_groups(accounts, ctx, taken)
        ledger_names = {}
        ledgers = []
        for account in accounts:
            key = ('account', account.id)
            ledger = self._prepare_account_ledger(account, ctx, group_names, taken)
            ledger['opening'] = ctx['currency'].round(-opening.get(key, 0.0))
            ledger_names[key] = ledger['name']
            ledgers.append(ledger)
        for partner in partners:
            key = ('partner', partner.id)
            ledger = self._prepare_partner_ledger(partner, ctx, taken)
            ledger['opening'] = ctx['currency'].round(-opening.get(key, 0.0))
            ledger_names[key] = ledger['name']
            ledgers.append(ledger)

        return {
            'groups': groups,
            'ledgers': ledgers,
            'ledger_names': ledger_names,
            'vouchers': vouchers,
            'skipped': skipped,
            'currency': ctx['currency'],
        }

    def _unique_name(self, name, suffix, taken):
        name = (name or '').strip() or suffix
        candidate = name
        counter = 1
        while candidate.lower() in taken:
            candidate = '%s (%s)' % (name, suffix) if counter == 1 else '%s (%s %s)' % (name, suffix, counter)
            counter += 1
        taken.add(candidate.lower())
        return candidate

    def _prepare_groups(self, accounts, ctx, taken):
        """One Tally sub-group per (Odoo account group, Tally group) pair."""
        groups = []
        group_names = {}
        if not self.use_account_groups:
            return groups, group_names
        for account in accounts:
            group = account.group_id
            if not group:
                continue
            tally_group = ctx['account_groups'][account.id]
            key = (group.id, tally_group)
            if key in group_names:
                continue
            parent = TALLY_GROUP_NAMES[tally_group]
            name = self._unique_name(group.name, parent, taken)
            group_names[key] = name
            groups.append({'name': name, 'parent': parent})
        return groups, group_names

    def _prepare_account_ledger(self, account, ctx, group_names, taken):
        tally_group = ctx['account_groups'][account.id]
        parent = group_names.get((account.group_id.id, tally_group)) or TALLY_GROUP_NAMES[tally_group]
        if self.code_in_ledger_name and account.code:
            name = self._unique_name('%s %s' % (account.code, account.name), str(account.id), taken)
            aliases = []
        else:
            name = self._unique_name(account.name, account.code or str(account.id), taken)
            aliases = [account.code] if account.code and account.code.lower() not in taken else []
            taken.update(alias.lower() for alias in aliases)
        ledger = {
            'name': name,
            'aliases': aliases,
            'parent': parent,
            'is_party': False,
            'bill_wise': False,
        }
        taxes = ctx['taxes_by_account'].get(account.id)
        if tally_group == 'duties_taxes' and taxes:
            ledger.update(self._prepare_tax_details(taxes))
        return ledger

    def _prepare_tax_details(self, taxes):
        heads = {_gst_duty_head(tax.tax_group_id.name) or _gst_duty_head(tax.name) for tax in taxes}
        rates = {abs(tax.amount) for tax in taxes if tax.amount_type == 'percent'}
        details = {}
        if len(heads) == 1 and None not in heads:
            details['tax_type'] = 'GST'
            details['gst_duty_head'] = heads.pop()
        else:
            details['tax_type'] = 'Others'
        if len(rates) == 1:
            details['tax_rate'] = rates.pop()
        return details

    def _prepare_partner_ledger(self, partner, ctx, taken):
        usage = ctx['party_usage'].get(partner.id)
        if usage:
            is_creditor = usage['liability_payable'] > usage['asset_receivable']
        else:
            is_creditor = partner.supplier_rank > partner.customer_rank
        india = partner.country_id.code == 'IN'
        return {
            'name': self._unique_name(partner.name, partner.ref or str(partner.id), taken),
            'aliases': [],
            'parent': TALLY_GROUP_NAMES['sundry_creditors' if is_creditor else 'sundry_debtors'],
            'is_party': True,
            'bill_wise': self.bill_wise,
            'address': [part for part in (partner.street, partner.street2, partner.city) if part],
            'state': partner.state_id.name or '',
            'country': partner.country_id.name or '',
            'zip': partner.zip or '',
            'email': partner.email or '',
            'phone': partner.phone or '',
            'gstin': partner.vat if india and partner.vat else '',
            'gst_registration': ('Regular' if partner.vat else 'Unregistered') if india else '',
        }

    # -------------------------------------------------------------------------
    # Rendering
    # -------------------------------------------------------------------------

    def _amount(self, value, currency):
        return float_repr(currency.round(value), currency.decimal_places)

    def _new_envelope(self, report_name):
        envelope = etree.Element('ENVELOPE')
        header = _sub(envelope, 'HEADER')
        _sub(header, 'TALLYREQUEST', 'Import Data')
        import_data = _sub(_sub(envelope, 'BODY'), 'IMPORTDATA')
        request_desc = _sub(import_data, 'REQUESTDESC')
        _sub(request_desc, 'REPORTNAME', report_name)
        if self.tally_company_name:
            static_vars = _sub(request_desc, 'STATICVARIABLES')
            _sub(static_vars, 'SVCURRENTCOMPANY', self.tally_company_name)
        return envelope, _sub(import_data, 'REQUESTDATA')

    def _new_message(self, request_data):
        return etree.SubElement(request_data, 'TALLYMESSAGE', nsmap={'UDF': 'TallyUDF'})

    def _tostring(self, envelope):
        return etree.tostring(envelope, xml_declaration=True, encoding='UTF-8', pretty_print=True)

    def _render_masters(self, data):
        currency = data['currency']
        envelope, request_data = self._new_envelope('All Masters')
        for group in data['groups']:
            element = _sub(self._new_message(request_data), 'GROUP', NAME=group['name'], ACTION='Create')
            _sub(_sub(element, 'NAME.LIST', TYPE='String'), 'NAME', group['name'])
            _sub(element, 'PARENT', group['parent'])
            _sub(element, 'ISSUBLEDGER', 'No')
            _sub(element, 'ISBILLWISEON', 'No')
            _sub(element, 'AFFECTSGROSSPROFIT', 'No')
        for ledger in data['ledgers']:
            element = _sub(self._new_message(request_data), 'LEDGER', NAME=ledger['name'], ACTION='Create')
            name_list = _sub(element, 'NAME.LIST', TYPE='String')
            for name in [ledger['name'], *ledger['aliases']]:
                _sub(name_list, 'NAME', name)
            _sub(element, 'PARENT', ledger['parent'])
            _sub(element, 'ISBILLWISEON', _yes_no(ledger['bill_wise']))
            _sub(element, 'AFFECTSSTOCK', 'No')
            if not currency.is_zero(ledger['opening']):
                _sub(element, 'OPENINGBALANCE', self._amount(ledger['opening'], currency))
            if ledger.get('tax_type'):
                _sub(element, 'TAXTYPE', ledger['tax_type'])
                if ledger.get('gst_duty_head'):
                    _sub(element, 'GSTDUTYHEAD', ledger['gst_duty_head'])
                if 'tax_rate' in ledger:
                    _sub(element, 'RATEOFTAXCALCULATION', float_repr(ledger['tax_rate'], 2))
            if ledger['is_party']:
                _sub(element, 'MAILINGNAME', ledger['name'])
                if ledger['address']:
                    address_list = _sub(element, 'ADDRESS.LIST', TYPE='String')
                    for line in ledger['address']:
                        _sub(address_list, 'ADDRESS', line)
                for tag, key in (
                    ('LEDSTATENAME', 'state'),
                    ('COUNTRYNAME', 'country'),
                    ('PINCODE', 'zip'),
                    ('EMAIL', 'email'),
                    ('LEDGERPHONE', 'phone'),
                    ('GSTREGISTRATIONTYPE', 'gst_registration'),
                    ('PARTYGSTIN', 'gstin'),
                ):
                    if ledger[key]:
                        _sub(element, tag, ledger[key])
        return self._tostring(envelope)

    def _render_vouchers(self, data):
        currency = data['currency']
        names = data['ledger_names']
        envelope, request_data = self._new_envelope('Vouchers')
        for voucher in data['vouchers']:
            move = voucher['move']
            element = _sub(
                self._new_message(request_data), 'VOUCHER',
                VCHTYPE=voucher['voucher_type'], ACTION='Create', OBJVIEW='Accounting Voucher View',
            )
            date = move.date.strftime('%Y%m%d')
            _sub(element, 'DATE', date)
            _sub(element, 'EFFECTIVEDATE', date)
            _sub(element, 'VOUCHERTYPENAME', voucher['voucher_type'])
            _sub(element, 'VOUCHERNUMBER', move.name)
            if move.ref:
                _sub(element, 'REFERENCE', move.ref)
            if voucher['party_key']:
                _sub(element, 'PARTYLEDGERNAME', names[voucher['party_key']])
            if voucher['narration']:
                _sub(element, 'NARRATION', voucher['narration'])
            _sub(element, 'PERSISTEDVIEW', 'Accounting Voucher View')
            _sub(element, 'ISINVOICE', 'No')
            for entry in voucher['entries']:
                entry_element = _sub(element, 'ALLLEDGERENTRIES.LIST')
                _sub(entry_element, 'LEDGERNAME', names[entry['key']])
                _sub(entry_element, 'ISDEEMEDPOSITIVE', _yes_no(entry['amount'] < 0))
                _sub(entry_element, 'ISPARTYLEDGER', _yes_no(entry['key'][0] == 'partner'))
                _sub(entry_element, 'AMOUNT', self._amount(entry['amount'], currency))
                for name, bill_type, amount in entry['bills']:
                    bill_element = _sub(entry_element, 'BILLALLOCATIONS.LIST')
                    if name:
                        _sub(bill_element, 'NAME', name)
                    _sub(bill_element, 'BILLTYPE', bill_type)
                    _sub(bill_element, 'AMOUNT', self._amount(amount, currency))
        return self._tostring(envelope)

    def _format_summary(self, data):
        currency = data['currency']
        total_debit = sum(
            -entry['amount']
            for voucher in data['vouchers']
            for entry in voucher['entries']
            if entry['amount'] < 0
        )
        by_type = defaultdict(int)
        for voucher in data['vouchers']:
            by_type[voucher['voucher_type']] += 1
        lines = [
            _("%(groups)s groups, %(ledgers)s ledgers (%(parties)s parties).",
              groups=len(data['groups']),
              ledgers=len(data['ledgers']),
              parties=len([ledger for ledger in data['ledgers'] if ledger['is_party']])),
            _("%(count)s vouchers: %(types)s.",
              count=len(data['vouchers']),
              types=', '.join('%s %s' % (count, name) for name, count in sorted(by_type.items())) or '-'),
            _("Total debits = total credits = %(amount)s.",
              amount=formatLang(self.env, total_debit, currency_obj=currency)),
        ]
        if data['skipped']:
            lines.append(_("%s entries with only zero amounts were skipped.", data['skipped']))
        return '\n'.join(lines)
