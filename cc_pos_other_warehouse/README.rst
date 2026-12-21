======================================
POS: Sell Stock from Another Warehouse
======================================

|license| |author|

.. |license| image:: https://img.shields.io/badge/licence-LGPL--3-blue.png
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3
.. |author| image:: https://img.shields.io/badge/author-Coding%20Crown-0b4fb8.png
    :target: https://www.codingcrown.com
    :alt: Author: Coding Crown

Lets the cashier see the stock of other warehouses of the same company from the
Point of Sale and sell from them. The order line is then delivered from the chosen
warehouse instead of the shop warehouse.

**Table of contents**

.. contents::
   :local:

Features
========

* Per Point of Sale list of warehouses the cashier may sell from.
* **Other Warehouse** action in the POS: on-hand and available quantity of the
  selected product in each allowed warehouse; picking one sets the line's
  source warehouse.
* The order line shows "From <warehouse>" on screen and on the receipt. Lines from
  different warehouses are never merged.
* One transfer per warehouse, created with that warehouse's Point of Sale
  operation type, both for real-time stock updates and at session closing.
* Refunds return the goods to the warehouse they were delivered from.
* "Ship Later" orders are procured from the chosen warehouse.
* The order form shows a **Source Warehouse** column on the lines.

Configuration
=============

#. Enable *Inventory > Configuration > Settings > Storage Locations* and create
   the extra warehouses.
#. Open *Point of Sale > Configuration > Settings*, select the shop and, in the
   *Inventory* section, fill in **Sell from Other Warehouses**. Only warehouses of
   the shop's company are accepted.

The shop warehouse is the warehouse of the shop's *Operation Type*.

Usage
=====

#. In the POS, add a storable product to the order.
#. Open the actions menu (⋮) and click **Other Warehouse**.
#. Pick the warehouse to sell from. Pick the shop warehouse again to undo.
#. Take the payment as usual.

Known limitations
=================

* The sale is not blocked when the chosen warehouse has no free stock, as in the
  standard POS.
* A refund of goods not delivered yet (for example a "Ship Later" order) follows
  the standard flow, which cancels or reduces the pending delivery.

Technical notes
===============

* ``pos.config.cc_other_warehouse_ids``: warehouses the POS may sell from.
* ``pos.order.line.cc_source_warehouse_id``: warehouse the line is delivered from.
* ``stock.picking._create_picking_from_pos_order_lines`` groups the lines by
  source warehouse and calls the standard method once per warehouse.
* ``pos.order.line._prepare_procurement_values`` sets the warehouse for
  "Ship Later" orders.
* ``stock.warehouse`` is loaded in the POS (only the allowed warehouses).

Tests: ``odoo-bin -d <db> -i cc_pos_other_warehouse --test-enable
--test-tags /cc_pos_other_warehouse --stop-after-init``. The UI tour needs
Chrome and the ``websocket-client`` Python package.

Credits
=======

Author: `Coding Crown <https://www.codingcrown.com>`_

Support: muthu@codingcrown.com
