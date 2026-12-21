# Copyright 2026 Coding Crown
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
from collections import defaultdict
from decimal import Decimal

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import formatLang

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.cc_tally_export.models.account_account import TALLY_GROUP_NAMES


@tagged('post_install', '-at_install')
class TestTallyExport(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.bank_account = cls.company_data['default_journal_bank'].default_account_id
        cls.cash_account = cls.company_data['default_journal_cash'].default_account_id
        cls.expense_account = cls.company_data['default_account_expense']
        cls.revenue_account = cls.company_data['default_account_revenue']
        cls.misc_journal = cls.company_data['default_journal_misc']

        # Before the exported period, in the previous fiscal year: an unpaid
        # invoice and an expense.
        cls.old_invoice = cls.init_invoice(
            'out_invoice', partner=cls.partner_a, invoice_date='2024-12-15',
            amounts=[400.0], taxes=[], post=True)
        cls.old_expense = cls._create_entry('2024-06-01', [
            (cls.expense_account, 70.0, 0.0),
            (cls.bank_account, 0.0, 70.0),
        ])

        # The exported period: January 2025.
        cls.invoice = cls.init_invoice(
            'out_invoice', partner=cls.partner_a, invoice_date='2025-01-05',
            amounts=[1000.0], taxes=cls.tax_sale_a, post=True)
        cls.receipt = cls._register_payment(cls.invoice, '2025-01-10')
        cls.bill = cls.init_invoice(
            'in_invoice', partner=cls.partner_b, invoice_date='2025-01-08',
            amounts=[500.0], taxes=cls.tax_purchase_a, post=True)
        cls.payment = cls._register_payment(cls.bill, '2025-01-12', amount=200.0)
        cls.refund = cls.init_invoice(
            'out_refund', partner=cls.partner_a, invoice_date='2025-01-15',
            amounts=[100.0], taxes=[], post=True)
        cls.journal_entry = cls._create_entry('2025-01-20', [
            (cls.expense_account, 300.0, 0.0),
            (cls.company_data['default_account_deferred_revenue'], 0.0, 300.0),
        ])
        cls.contra = cls._create_entry('2025-01-22', [
            (cls.cash_account, 50.0, 0.0),
            (cls.bank_account, 0.0, 50.0),
        ])

        # Not exported: a draft, an entry after the period, another company.
        cls.draft_invoice = cls.init_invoice(
            'out_invoice', partner=cls.partner_a, invoice_date='2025-01-25', amounts=[10.0], taxes=[])
        cls.later_invoice = cls.init_invoice(
            'out_invoice', partner=cls.partner_a, invoice_date='2025-02-05',
            amounts=[20.0], taxes=[], post=True)
        cls.company_data_2 = cls.setup_other_company()
        cls.other_company_invoice = cls.init_invoice(
            'out_invoice', partner=cls.partner_a, invoice_date='2025-01-05',
            amounts=[30.0], taxes=[], post=True, company=cls.company_data_2['company'])

        cls.exported_moves = (
            cls.invoice + cls.receipt.move_id + cls.bill + cls.payment.move_id
            + cls.refund + cls.journal_entry + cls.contra
        )

    @classmethod
    def _create_entry(cls, date, lines):
        move = cls.env['account.move'].create({
            'move_type': 'entry',
            'date': date,
            'journal_id': cls.misc_journal.id,
            'line_ids': [
                Command.create({'account_id': account.id, 'debit': debit, 'credit': credit, 'name': 'test'})
                for account, debit, credit in lines
            ],
        })
        move.action_post()
        return move

    @classmethod
    def _register_payment(cls, invoice, date, amount=None):
        vals = {'payment_date': date}
        if amount:
            vals['amount'] = amount
        return cls.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create(vals)._create_payments()

    def _export(self, **vals):
        wizard = self.env['cc.tally.export.wizard'].create({
            'company_id': self.company.id,
            'date_from': '2025-01-01',
            'date_to': '2025-01-31',
            **vals,
        })
        wizard.action_export()
        self.assertEqual(wizard.state, 'done')
        masters = etree.fromstring(base64.b64decode(wizard.masters_file))
        vouchers = etree.fromstring(base64.b64decode(wizard.vouchers_file))
        return wizard, masters, vouchers

    def _ledgers(self, masters):
        return {ledger.get('NAME'): ledger for ledger in masters.iter('LEDGER')}

    def _vouchers(self, vouchers):
        return {voucher.findtext('VOUCHERNUMBER'): voucher for voucher in vouchers.iter('VOUCHER')}

    def _account_ledger_name(self, account):
        return '%s %s' % (account.with_company(self.company).code, account.name)

    def _entries(self, voucher):
        """{ledger name: Decimal amount} of a voucher, summed per ledger."""
        amounts = defaultdict(Decimal)
        for entry in voucher.iter('ALLLEDGERENTRIES.LIST'):
            amounts[entry.findtext('LEDGERNAME')] += Decimal(entry.findtext('AMOUNT'))
        return amounts

    def test_envelope_structure(self):
        _wizard, masters, vouchers = self._export(tally_company_name='Demo Books')
        for root, report in ((masters, 'All Masters'), (vouchers, 'Vouchers')):
            self.assertEqual(root.tag, 'ENVELOPE')
            self.assertEqual(root.findtext('HEADER/TALLYREQUEST'), 'Import Data')
            self.assertEqual(root.findtext('BODY/IMPORTDATA/REQUESTDESC/REPORTNAME'), report)
            self.assertEqual(
                root.findtext('BODY/IMPORTDATA/REQUESTDESC/STATICVARIABLES/SVCURRENTCOMPANY'), 'Demo Books')
            messages = root.findall('BODY/IMPORTDATA/REQUESTDATA/TALLYMESSAGE')
            self.assertTrue(messages)
            for message in messages:
                self.assertEqual(len(message), 1, "One master or voucher per message")
        self.assertFalse(masters.findall('.//VOUCHER'))
        self.assertFalse(vouchers.findall('.//LEDGER'))
        for ledger in masters.iter('LEDGER'):
            self.assertEqual(ledger.get('ACTION'), 'Create')
            self.assertEqual(ledger.findtext('NAME.LIST/NAME'), ledger.get('NAME'))
            self.assertTrue(ledger.findtext('PARENT'))

    def test_scope(self):
        _wizard, _masters, vouchers = self._export()
        self.assertEqual(set(self._vouchers(vouchers)), set(self.exported_moves.mapped('name')))
        for voucher in vouchers.iter('VOUCHER'):
            self.assertTrue('20250101' <= voucher.findtext('DATE') <= '20250131')

    def test_vouchers_balanced(self):
        _wizard, _masters, vouchers = self._export()
        for voucher in vouchers.iter('VOUCHER'):
            number = voucher.findtext('VOUCHERNUMBER')
            entries = voucher.findall('ALLLEDGERENTRIES.LIST')
            self.assertGreaterEqual(len(entries), 2, number)
            total = Decimal(0)
            for entry in entries:
                amount = Decimal(entry.findtext('AMOUNT'))
                self.assertNotEqual(amount, 0, number)
                # Tally writes debits as negative, deemed-positive amounts.
                self.assertEqual(entry.findtext('ISDEEMEDPOSITIVE'), 'Yes' if amount < 0 else 'No', number)
                total += amount
                bills = entry.findall('BILLALLOCATIONS.LIST')
                if bills:
                    self.assertEqual(sum(Decimal(bill.findtext('AMOUNT')) for bill in bills), amount, number)
            self.assertEqual(total, 0, "Debits must equal credits in %s" % number)

    def test_totals_match_odoo(self):
        wizard, _masters, vouchers = self._export()
        xml_debits = sum(
            -Decimal(entry.findtext('AMOUNT'))
            for entry in vouchers.iter('ALLLEDGERENTRIES.LIST')
            if Decimal(entry.findtext('AMOUNT')) < 0
        )
        odoo_debits = sum(self.exported_moves.line_ids.mapped('debit'))
        self.assertEqual(xml_debits, Decimal(str(round(odoo_debits, 2))).quantize(Decimal('0.01')))
        self.assertIn(
            'Total debits = total credits = %s.' % formatLang(self.env, odoo_debits, currency_obj=self.company.currency_id),
            wizard.summary)

        # Per voucher, per ledger: the party and income amounts of the invoice.
        invoice = self._entries(self._vouchers(vouchers)[self.invoice.name])
        self.assertEqual(invoice[self.partner_a.name], -Decimal(str(self.invoice.amount_total)))
        self.assertEqual(invoice[self._account_ledger_name(self.revenue_account)], Decimal('1000.00'))

    def test_voucher_types(self):
        _wizard, _masters, vouchers = self._export()
        types = {
            number: (voucher.get('VCHTYPE'), voucher.findtext('VOUCHERTYPENAME'))
            for number, voucher in self._vouchers(vouchers).items()
        }
        expected = {
            self.invoice.name: 'Sales',
            self.receipt.move_id.name: 'Receipt',
            self.bill.name: 'Purchase',
            self.payment.move_id.name: 'Payment',
            self.refund.name: 'Credit Note',
            self.journal_entry.name: 'Journal',
            self.contra.name: 'Contra',
        }
        self.assertEqual(types, {number: (vtype, vtype) for number, vtype in expected.items()})

    def test_ledgers_and_groups_resolve(self):
        _wizard, masters, vouchers = self._export()
        ledgers = self._ledgers(masters)
        groups = {group.get('NAME'): group.findtext('PARENT') for group in masters.iter('GROUP')}
        reserved = set(TALLY_GROUP_NAMES.values())
        for name, parent in groups.items():
            self.assertIn(parent, reserved, name)
        for ledger in ledgers.values():
            self.assertIn(ledger.findtext('PARENT'), reserved | set(groups), ledger.get('NAME'))
        for voucher in vouchers.iter('VOUCHER'):
            for name in voucher.xpath('.//LEDGERNAME/text() | PARTYLEDGERNAME/text()'):
                self.assertIn(name, ledgers)
        names = [name.lower() for name in list(ledgers) + list(groups)]
        self.assertEqual(len(names), len(set(names)), "Tally names must be unique")

    def test_party_ledgers_and_bills(self):
        _wizard, masters, vouchers = self._export(use_account_groups=False)
        ledgers = self._ledgers(masters)
        customer = ledgers[self.partner_a.name]
        self.assertEqual(customer.findtext('PARENT'), 'Sundry Debtors')
        self.assertEqual(customer.findtext('ISBILLWISEON'), 'Yes')
        self.assertEqual(ledgers[self.partner_b.name].findtext('PARENT'), 'Sundry Creditors')

        by_number = self._vouchers(vouchers)
        invoice = by_number[self.invoice.name]
        self.assertEqual(invoice.findtext('PARTYLEDGERNAME'), self.partner_a.name)
        self.assertEqual(invoice.findtext('ALLLEDGERENTRIES.LIST/LEDGERNAME'), self.partner_a.name,
                         "The party comes first")
        self.assertEqual(
            invoice.xpath('.//BILLALLOCATIONS.LIST[BILLTYPE="New Ref"]/NAME/text()'), [self.invoice.name])

        receipt_bills = by_number[self.receipt.move_id.name].findall('.//BILLALLOCATIONS.LIST')
        self.assertEqual(
            [(b.findtext('NAME'), b.findtext('BILLTYPE'), b.findtext('AMOUNT')) for b in receipt_bills],
            [(self.invoice.name, 'Agst Ref', '%.2f' % self.invoice.amount_total)])

        payment_bills = by_number[self.payment.move_id.name].findall('.//BILLALLOCATIONS.LIST')
        self.assertEqual(
            [(b.findtext('NAME'), b.findtext('BILLTYPE'), b.findtext('AMOUNT')) for b in payment_bills],
            [(self.bill.name, 'Agst Ref', '-200.00')])

        # Receipts and payments carry a bank ledger, which Tally requires.
        for move in (self.receipt.move_id, self.payment.move_id):
            parents = {
                ledgers[name].findtext('PARENT') for name in self._entries(by_number[move.name])
            }
            self.assertIn('Bank Accounts', parents)

    def test_credit_note_settles_its_invoice(self):
        invoice = self.init_invoice(
            'out_invoice', partner=self.partner_a, invoice_date='2025-01-26', amounts=[60.0], taxes=[], post=True)
        credit_note = invoice._reverse_moves([{'date': '2025-01-27', 'invoice_date': '2025-01-27'}], cancel=True)
        self.assertEqual(invoice.payment_state, 'reversed')
        _wizard, _masters, vouchers = self._export()
        bills = self._vouchers(vouchers)[credit_note.name].findall('.//BILLALLOCATIONS.LIST')
        self.assertEqual(
            [(b.findtext('NAME'), b.findtext('BILLTYPE'), b.findtext('AMOUNT')) for b in bills],
            [(invoice.name, 'Agst Ref', '60.00')])
        # An unmatched credit note opens its own bill.
        bills = self._vouchers(vouchers)[self.refund.name].findall('.//BILLALLOCATIONS.LIST')
        self.assertEqual(
            [(b.findtext('NAME'), b.findtext('BILLTYPE')) for b in bills], [(self.refund.name, 'New Ref')])

    def test_bill_wise_off(self):
        _wizard, masters, vouchers = self._export(bill_wise=False)
        self.assertEqual(self._ledgers(masters)[self.partner_a.name].findtext('ISBILLWISEON'), 'No')
        self.assertFalse(vouchers.findall('.//BILLALLOCATIONS.LIST'))

    def test_payment_before_its_invoice_is_on_account(self):
        # Only the payment is in the export: its invoice is not a bill Tally knows.
        _wizard, _masters, vouchers = self._export(date_from='2025-01-10', date_to='2025-01-10')
        bills = self._vouchers(vouchers)[self.receipt.move_id.name].findall('.//BILLALLOCATIONS.LIST')
        self.assertEqual([b.findtext('BILLTYPE') for b in bills], ['On Account'])

    def test_opening_balances(self):
        _wizard, masters, _vouchers = self._export(use_account_groups=False)
        ledgers = self._ledgers(masters)
        openings = {
            name: Decimal(ledger.findtext('OPENINGBALANCE'))
            for name, ledger in ledgers.items() if ledger.find('OPENINGBALANCE') is not None
        }
        self.assertEqual(sum(openings.values()), 0, "Opening debits must equal opening credits")
        unaffected = self.env['account.account'].search([
            *self.env['account.account']._check_company_domain(self.company),
            ('account_type', '=', 'equity_unaffected'),
        ], limit=1)
        # The old invoice is a debit on the customer; its income and the old
        # expense belong to the previous fiscal year's result.
        self.assertEqual(openings, {
            self.partner_a.name: Decimal('-400.00'),
            self._account_ledger_name(self.bank_account): Decimal('70.00'),
            self._account_ledger_name(unaffected): Decimal('330.00'),
        })

        _wizard, masters, _vouchers = self._export(include_opening_balances=False)
        self.assertFalse(masters.findall('.//OPENINGBALANCE'))

    def test_tax_ledgers(self):
        cgst_group = self.env['account.tax.group'].create({'name': 'CGST', 'company_id': self.company.id})
        sgst_group = self.env['account.tax.group'].create({'name': 'SGST', 'company_id': self.company.id})
        cgst_account = self.copy_account(self.company_data['default_account_tax_sale'], {'name': 'Output CGST'})
        sgst_account = self.copy_account(self.company_data['default_account_tax_sale'], {'name': 'Output SGST'})
        taxes = self.env['account.tax']
        for name, group, account in (('CGST 9%', cgst_group, cgst_account), ('SGST 9%', sgst_group, sgst_account)):
            taxes |= self.env['account.tax'].create({
                'name': name,
                'amount': 9.0,
                'type_tax_use': 'sale',
                'tax_group_id': group.id,
                'company_id': self.company.id,
                'invoice_repartition_line_ids': [
                    Command.create({'repartition_type': 'base'}),
                    Command.create({'repartition_type': 'tax', 'account_id': account.id}),
                ],
                'refund_repartition_line_ids': [
                    Command.create({'repartition_type': 'base'}),
                    Command.create({'repartition_type': 'tax', 'account_id': account.id}),
                ],
            })
        gst_invoice = self.init_invoice(
            'out_invoice', partner=self.partner_a, invoice_date='2025-01-28',
            amounts=[1000.0], taxes=taxes, post=True)

        _wizard, masters, vouchers = self._export(use_account_groups=False)
        ledgers = self._ledgers(masters)
        for account, head in ((cgst_account, 'Central Tax'), (sgst_account, 'State Tax')):
            ledger = ledgers[self._account_ledger_name(account)]
            self.assertEqual(ledger.findtext('PARENT'), 'Duties & Taxes')
            self.assertEqual(ledger.findtext('TAXTYPE'), 'GST')
            self.assertEqual(ledger.findtext('GSTDUTYHEAD'), head)
            self.assertEqual(ledger.findtext('RATEOFTAXCALCULATION'), '9.00')
        entries = self._entries(self._vouchers(vouchers)[gst_invoice.name])
        self.assertEqual(entries[self._account_ledger_name(cgst_account)], Decimal('90.00'))
        self.assertEqual(entries[self._account_ledger_name(sgst_account)], Decimal('90.00'))
        self.assertEqual(entries[self.partner_a.name], Decimal('-1180.00'))

        # The default sale tax of the test chart is not a GST tax.
        default_tax_ledger = ledgers[self._account_ledger_name(self.company_data['default_account_tax_sale'])]
        self.assertEqual(default_tax_ledger.findtext('PARENT'), 'Duties & Taxes')
        self.assertEqual(default_tax_ledger.findtext('TAXTYPE'), 'Others')

    def test_tally_group_override_and_sub_groups(self):
        self.revenue_account.tally_group = 'direct_incomes'
        group = self.env['account.group'].create({
            'name': 'Operating Income',
            'code_prefix_start': self.revenue_account.with_company(self.company).code,
            'company_id': self.company.id,
        })
        _wizard, masters, _vouchers = self._export()
        groups = {g.get('NAME'): g.findtext('PARENT') for g in masters.iter('GROUP')}
        self.assertEqual(groups.get(group.name), 'Direct Incomes')
        ledger = self._ledgers(masters)[self._account_ledger_name(self.revenue_account)]
        self.assertEqual(ledger.findtext('PARENT'), group.name)

        _wizard, masters, _vouchers = self._export(use_account_groups=False)
        self.assertFalse(masters.findall('.//GROUP'))
        ledger = self._ledgers(masters)[self._account_ledger_name(self.revenue_account)]
        self.assertEqual(ledger.findtext('PARENT'), 'Direct Incomes')

    def test_unique_names_and_aliases(self):
        twin = self.env['res.partner'].create({'name': self.partner_a.name, 'ref': 'TWIN'})
        self.init_invoice(
            'out_invoice', partner=twin, invoice_date='2025-01-29', amounts=[5.0], taxes=[], post=True)
        _wizard, masters, _vouchers = self._export(code_in_ledger_name=False)
        ledgers = self._ledgers(masters)
        self.assertIn(self.partner_a.name, ledgers)
        self.assertIn('%s (TWIN)' % self.partner_a.name, ledgers)
        revenue = ledgers[self.revenue_account.name]
        self.assertEqual(
            revenue.xpath('NAME.LIST/NAME/text()'),
            [self.revenue_account.name, self.revenue_account.with_company(self.company).code])

    def test_journal_filter(self):
        sale_journal = self.company_data['default_journal_sale']
        _wizard, _masters, vouchers = self._export(journal_ids=[Command.set(sale_journal.ids)])
        self.assertEqual(set(self._vouchers(vouchers)), {self.invoice.name, self.refund.name})

    def test_all_partners(self):
        lonely = self.env['res.partner'].create({'name': 'Lonely Vendor', 'supplier_rank': 1})
        _wizard, masters, _vouchers = self._export()
        self.assertNotIn(lonely.name, self._ledgers(masters))
        _wizard, masters, _vouchers = self._export(all_partners=True)
        self.assertEqual(self._ledgers(masters)[lonely.name].findtext('PARENT'), 'Sundry Creditors')

    def test_invalid_dates(self):
        wizard = self.env['cc.tally.export.wizard'].create({
            'company_id': self.company.id,
            'date_from': fields.Date.to_date('2025-02-01'),
            'date_to': fields.Date.to_date('2025-01-01'),
        })
        with self.assertRaises(UserError):
            wizard.action_export()
