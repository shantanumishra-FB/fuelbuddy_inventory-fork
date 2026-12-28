# Copyright (c) 2026, FuelBuddy and contributors
# For license information, please see license.txt

"""Every tank at a chosen date and time, with its capacity, fill level, and the litres on Delivery
Notes not submitted yet."""

import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime

from fuelbuddy_inventory import ledger
from fuelbuddy_inventory.charts import chart_label, top_ten_chart, vehicle_name
from fuelbuddy_inventory.settings import get_settings, is_configured


def execute(filters=None):
	filters = frappe._dict(filters or {})
	as_of = get_datetime(filters.as_of) if filters.as_of else now_datetime()
	tank_filters = {}
	if not cint(filters.include_disabled):
		tank_filters["disabled"] = 0
	if filters.vehicle_type:
		tank_filters["vehicle_type"] = filters.vehicle_type
	# get_list, not get_all: the chart must leave out tanks the user may not see.
	tanks = frappe.get_list(
		ledger.FUEL_TANK,
		filters=tank_filters,
		fields=[
			"name",
			"label",
			"vehicle_registration",
			"vehicle_type",
			"compartment_no",
			"capacity_litres",
			"disabled",
		],
		order_by="vehicle_registration, label",
	)
	names = [tank.name for tank in tanks]
	balances = ledger.balances_as_of(as_of, names) if names else {}
	unposted = _unposted_litres(names, as_of) if names else {}
	data = []
	for tank in tanks:
		balance = flt(balances.get(tank.name, 0))
		capacity = flt(tank.capacity_litres)
		litres = flt(balance, 3)
		data.append(
			{
				"fuel_tank": tank.name,
				"label": tank.label,
				"vehicle_registration": tank.vehicle_registration,
				"vehicle_type": tank.vehicle_type,
				"capacity_litres": capacity,
				"balance": balance,
				"fill_percent": flt(balance / capacity * 100, 1) if capacity else None,
				"disabled": tank.disabled,
				"unposted_litres": flt(unposted.get(tank.name)),
				"out_of_range": cint(litres < 0 or (capacity > 0 and litres > capacity)),
				"chart_label": chart_label(vehicle_name(tank), tank.compartment_no),
			}
		)
	return columns(), data, None, top_ten_chart(data, {"balance": "Balance"})


def _unposted_litres(tanks, as_of):
	"""{tank: litres} of fuel on draft Delivery Notes dated from tracking start to `as_of`, returns net."""
	settings = get_settings()
	if not is_configured(settings):
		return {}
	# status as well as docstatus: only status has an index.
	return dict(
		frappe.db.sql(
			"""select p.fuel_tank, sum(i.stock_qty) from `tabDelivery Note` p
			join `tabDelivery Note Item` i on i.parent = p.name and i.parenttype = 'Delivery Note'
			where p.docstatus = 0 and p.status = 'Draft' and p.fuel_tank in %(tanks)s and i.item_code = %(item)s
				and timestamp(p.posting_date, ifnull(p.posting_time, '00:00:00')) between %(start)s and %(as_of)s
			group by p.fuel_tank""",
			{
				"tanks": tuple(tanks),
				"item": settings.fuel_item,
				"start": settings.tracking_start,
				"as_of": as_of,
			},
		)
	)


def columns():
	return [
		{
			"fieldname": "fuel_tank",
			"label": "Fuel Tank",
			"fieldtype": "Link",
			"options": "Fuel Tank",
			"width": 90,
		},
		{"fieldname": "label", "label": "Label", "fieldtype": "Data", "width": 195},
		{"fieldname": "vehicle_registration", "label": "Vehicle", "fieldtype": "Data", "width": 120},
		{"fieldname": "vehicle_type", "label": "Vehicle Type", "fieldtype": "Data", "width": 100},
		{
			"fieldname": "capacity_litres",
			"label": "Capacity (L)",
			"fieldtype": "Float",
			"precision": 3,
			"width": 120,
		},
		{"fieldname": "balance", "label": "Balance (L)", "fieldtype": "Float", "precision": 3, "width": 105},
		{"fieldname": "fill_percent", "label": "Fill %", "fieldtype": "Percent", "precision": 1, "width": 80},
		{"fieldname": "disabled", "label": "Disabled", "fieldtype": "Check", "width": 80},
		{
			"fieldname": "unposted_litres",
			"label": "Unposted Deliveries (L)",
			"fieldtype": "Float",
			"precision": 3,
			"width": 185,
		},
		# Int, not Check: a number card formats its sum by this fieldtype, and a Check shows a tick box.
		{"fieldname": "out_of_range", "label": "Out of Range", "fieldtype": "Int", "width": 115},
	]
