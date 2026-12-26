---
slug: assets-and-preventive-maintenance
title: Track assets and preventive maintenance
category: 311 & Code Enforcement
audience: staff
type: howto
sort_order: 540
routes: [complaints-manage/assets]
---

Keep an inventory of city equipment and create maintenance work orders when they fall due.

## Who can do this

Staff with the **Manage 311 Work Orders & Assets** permission. Deleting an asset also takes the **Permanently Delete Complaints, Work Orders & Assets** permission.

## Before you start

Have each asset's name, location and how often it needs service.

## Steps

1. Open [**Assets & Preventive Maintenance**](/app/complaints-manage/assets).
2. Select **+ Add Asset**, fill in **Asset Name**, category, location, status and condition, and set **PM Interval (Days, 0 = none)** and **Last Maintained**. Select **Add Asset**.
3. To change one, select **Edit**, then **Save Asset**.
4. Check **PM Due Only** to see what is due.
5. Select **Generate Due PM Work Orders** to create orders for everything due. The number on the button counts what is due and has no unfinished order.
6. For a one-off job, select **+ Work Order** on the asset.

## What happens next

- The next maintenance date is worked out from the interval.
- Retired assets, and assets that already have an unfinished order, are left out when orders are generated.
- Completing the order on [**Work Orders**](/app/complaints-manage/work_orders) updates the maintenance dates.

## How to undo it

Edit the asset, or set its status to **Retired** to stop maintenance. Delete unwanted generated orders one at a time on the work orders page. **Delete** is in the row's ⋯ menu, and deleting an asset cannot be undone.

## If something goes wrong

- "Asset tag '…' already exists": use another tag, or leave **Asset Tag** blank to get one.
- "Last Maintained cannot be a date in the future" or "Installed Date cannot be a date in the future": enter the day it was done.
- Nothing is generated: nothing is due, or each due asset already has an open order.
- The **Work Orders** column is missing: the work orders feature is off.

## Related

- [Manage work orders](manage-work-orders.md)
- [Set up 311 and code enforcement](set-up-311-and-code-preferences.md)
