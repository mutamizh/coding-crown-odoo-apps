=============================
Tally Export (TallyPrime XML)
=============================

|license| |author|

.. |license| image:: https://img.shields.io/badge/licence-LGPL--3-blue.png
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3
.. |author| image:: https://img.shields.io/badge/author-Coding%20Crown-0b4fb8.png
    :target: https://www.codingcrown.com
    :alt: Author: Coding Crown

Exports the chart of accounts, the customers and vendors, and the posted journal
entries of a company for a date range into two XML files that TallyPrime imports:
a masters file (groups and ledgers) and a transactions file (vouchers).

**Table of contents**

.. contents::
   :local:

Features
========

* Accounts become ledgers under a Tally group chosen from the account type
  (receivable to Sundry Debtors, payable to Sundry Creditors, tax accounts to
  Duties & Taxes, income to Sales Accounts, and so on). The **Tally Group** field
  on the account overrides it.
* Odoo account groups become Tally sub-groups (optional).
* Receivable and payable items go to one party ledger per customer or vendor,
  with address, state, country, PIN code, email, phone, GSTIN and GST
  registration type.
* Each ledger gets its opening balance on the start date. Income and expense of
  earlier fiscal years go to the unaffected earnings account, as in Odoo's
  reports.
* Tax ledgers get ``TAXTYPE`` GST and the duty head (Central, State, Integrated
  or Cess, read from the tax group or tax name) and, when all taxes on the
  account share one, the rate. Other tax accounts get ``TAXTYPE`` Others.
* Posted entries become vouchers with every journal item, in company currency:

  ==========================================  ================
  Odoo entry                                  Tally voucher
  ==========================================  ================
  Customer invoice / sales receipt            Sales
  Customer credit note                        Credit Note
  Vendor bill / purchase receipt              Purchase
  Vendor credit note                          Debit Note
  Entry with only cash/bank ledgers           Contra
  Other entry, net debit on cash/bank         Receipt
  Other entry, net credit on cash/bank        Payment
  Anything else                               Journal
  ==========================================  ================

  "Cash/bank" means ledgers under Bank Accounts, Bank OD A/c or Cash-in-Hand.
  The outstanding receipt and payment accounts of Odoo payments are exported as
  bank ledgers, since Tally has no clearing accounts.
* Bill-wise details (optional): invoices and credit notes open a bill named after
  the entry (New Ref). The part of an item matched with an invoice exported
  earlier settles that bill (Agst Ref). The rest is On Account.
* Several items on the same ledger and side are summed into one ledger entry.
  The party comes first.

Usage
=====

#. Go to *Invoicing (or Accounting) > Reporting > Export to TallyPrime*.
#. Choose the company, the period and, if needed, the journals. Type the
   TallyPrime company name if more than one company is open in TallyPrime.
#. Click **Export** and download both files.
#. In TallyPrime, open the company, import the masters file with
   *Import > Masters*, then the transactions file with *Import > Transactions*.

Before the first import, set the Tally company's *Books beginning from* date on
or before the start date, and set the numbering of the imported voucher types to
*Manual* or *Automatic (Manual Override)* to keep Odoo's entry numbers.

Known limitations
=================

* Amounts are in company currency; foreign currency amounts are not exported.
* Accounting vouchers only: no stock items, quantities or HSN codes, so Tally's
  GST returns are not filled from these vouchers.
* Party opening balances are one amount, without the list of open bills.
* Ledgers and vouchers are created, never altered: importing the same period
  twice duplicates the vouchers.
* Branches of the selected company are exported into the same Tally company.
* The files follow TallyPrime's XML import format (``ENVELOPE`` /
  ``TALLYMESSAGE``), but this module's tests check the XML, not an import into
  TallyPrime. Try the first import into a copy of your Tally company.

Technical notes
===============

* ``cc.tally.export.wizard``: the export wizard. ``_prepare_export_data`` builds
  plain dicts (groups, ledgers, vouchers); ``_render_masters`` and
  ``_render_vouchers`` write the XML with lxml.
* ``account.account.tally_group``: optional Tally group override.
* Tally amounts are negative on the debit side (``ISDEEMEDPOSITIVE`` Yes) and
  positive on the credit side; each voucher and each opening balance list sums
  to zero.

Tests: ``odoo-bin -d <db> -i cc_tally_export --test-enable
--test-tags /cc_tally_export --stop-after-init``.

Credits
=======

Author: `Coding Crown <https://www.codingcrown.com>`_

Support: muthu@codingcrown.com
