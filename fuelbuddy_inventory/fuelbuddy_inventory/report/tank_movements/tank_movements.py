# Copyright (c) 2026, FuelBuddy and contributors
# For license information, please see license.txt

"""Every tank over a period, in litres: its opening balance, what moved it, and its closing balance.

A tank's first reading counts in Opening, even with movements dated before it, unless it is below the
book: then, like every later count, it shows in Count Difference (negative = fuel missing)."""

import datetime
from decimal import Decimal

import frappe
from frappe.utils import cstr, flt, formatdate, get_first_day, getdate, today

from fuelbuddy_inventory import ledger
from fuelbuddy_inventory.charts import chart_label, top_ten_chart, vehicle_name

FIGURES = {
	"opening": "Opening (L)",
	"received": "Received (L)",
	"delivered": "Delivered (L)",
	"transfer_in": "Transfer In (L)",
	"transfer_out": "Transfer Out (L)",
	"stock_entries": "Stock Entries (L)",
	"count_difference": "Count Difference (L)",
	"closing": "Closing (L)",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	to_date = getdate(filters.to_date or today())
	from_date = getdate(filters.from_date or get_first_day(to_date))
	if from_date > to_date:
		frappe.throw(f"From Date ({from_date}) is after To Date ({to_date}).")
	# A call without a date (the report page sends both): say which period this is.
	message = None
	if not (filters.from_date and filters.to_date):
		message = f"{formatdate(from_date)} to {formatdate(to_date)}"
	start = datetime.datetime.combine(from_date, datetime.time.min)
	end = datetime.datetime.combine(to_date, datetime.time.max)
	by_vehicle = filters.group_by == "Vehicle"
	rows = _tank_rows(_tanks(filters), start, end)
	if by_vehicle:
		rows = _vehicle_rows(rows)
	for row in rows:
		row.update({figure: flt(row[figure]) for figure in FIGURES})
	chart = top_ten_chart(rows, {"received": "Received", "delivered": "Delivered"})
	return columns(by_vehicle), rows, message, chart


def _tanks(filters):
	# get_list, not get_all: tanks the user may not see must not count in the chart or a vehicle's row.
	tanks = frappe.get_list(
		ledger.FUEL_TANK,
		filters={"name": filters.fuel_tank} if filters.fuel_tank else {},
		fields=["name", "label", "vehicle_registration", "compartment_no", "disabled"],
		order_by="vehicle_registration, label",
	)
	vehicle = cstr(filters.vehicle_registration).strip().lower()
	return [tank for tank in tanks if vehicle in vehicle_name(tank).lower()]


def _tank_rows(tanks, start, end):
	"""A row per enabled tank, and per disabled one that held or moved fuel, so the totals cover it all."""
	if not tanks:
		return []
	names = [tank.name for tank in tanks]
	opening = ledger.balances_as_of(start - datetime.timedelta(microseconds=1), names)
	closing = ledger.balances_as_of(end, names)
	moved = _movements(names, start, end)
	rows = []
	for tank in tanks:
		if tank.disabled and not (tank.name in moved or opening[tank.name] or closing[tank.name]):
			continue
		vehicle = vehicle_name(tank)
		row = {
			"fuel_tank": tank.name,
			"label": tank.label,
			"vehicle_registration": vehicle,
			"chart_label": chart_label(vehicle, tank.compartment_no),
			**dict.fromkeys(FIGURES, Decimal(0)),
			**moved.get(tank.name, {}),
			"closing": closing[tank.name],
		}
		row["opening"] += opening[tank.name]
		rows.append(row)
	return rows


def _movements(tanks, start, end):
	"""{tank: {figure: litres}} of the active ledger rows of the period; "opening" is a first reading."""
	moved = {}
	# The first reading by "limit 1": a "not exists" reads every row of the tank.
	for group in frappe.db.sql(
		f"""select l.fuel_tank, l.voucher_type, l.is_anchor, sum(l.qty) as qty,
			l.is_anchor = 1 and l.qty > 0 and l.name = (
				select e.name from {ledger.TABLE} e
				where e.fuel_tank = l.fuel_tank and e.is_cancelled = 0 and e.is_anchor = 1
				order by e.posting_datetime, e.creation, e.name limit 1
			) as is_first
		from {ledger.TABLE} l
		where l.fuel_tank in %(tanks)s and l.is_cancelled = 0
			and l.posting_datetime between %(start)s and %(end)s
		group by l.fuel_tank, l.voucher_type, l.is_anchor, is_first, l.qty > 0""",
		{"tanks": tuple(tanks), "start": start, "end": end},
		as_dict=True,
	):
		figure, sign = _figure(group)
		figures = moved.setdefault(group.fuel_tank, {})
		figures[figure] = figures.get(figure, Decimal(0)) + sign * ledger.to_decimal(group.qty)
	return moved


def _figure(group):
	"""The column a group of ledger rows counts in, and its sign there."""
	if group.is_anchor:
		return ("opening" if group.is_first else "count_difference"), 1
	if group.voucher_type == "Purchase Receipt":
		return "received", 1
	if group.voucher_type == "Delivery Note":
		return "delivered", -1
	if group.voucher_type == "Tank Transfer":
		return ("transfer_in", 1) if group.qty > 0 else ("transfer_out", -1)
	return "stock_entries", 1


def _vehicle_rows(rows):
	vehicles = {}
	for row in rows:
		vehicle = row["vehicle_registration"]
		total = vehicles.setdefault(
			vehicle,
			{
				"vehicle_registration": vehicle,
				"chart_label": chart_label(vehicle),
				**dict.fromkeys(FIGURES, Decimal(0)),
			},
		)
		for figure in FIGURES:
			total[figure] += row[figure]
	return list(vehicles.values())


def columns(by_vehicle):
	result = [{"fieldname": "vehicle_registration", "label": "Vehicle", "fieldtype": "Data", "width": 160}]
	if not by_vehicle:
		result = [
			{
				"fieldname": "fuel_tank",
				"label": "Fuel Tank",
				"fieldtype": "Link",
				"options": "Fuel Tank",
				"width": 120,
			},
			{"fieldname": "label", "label": "Label", "fieldtype": "Data", "width": 200},
			*result,
		]
	return result + [
		{
			"fieldname": figure,
			"label": label,
			"fieldtype": "Float",
			"precision": 3,
			"width": 160 if figure == "count_difference" else 140,
		}
		for figure, label in FIGURES.items()
	]
