"""The bar chart the tank reports draw, on their own pages and on ERPNext's Stock dashboard."""

import re

BARS = 10


def vehicle_name(tank):
	"""The registration. A storage container has none, its name is in the label: "DXB-RAK-ST1 - Tank 1"."""
	registration = (tank.vehicle_registration or "").strip()
	return registration or re.sub(r" - Tank \d+$", "", tank.label or "").strip() or tank.name


def chart_label(vehicle, compartment_no=None):
	"""Short, as a report page cuts a label at about nine letters: "1 Sharjah 65035", compartment 2 ->
	"65035-2", and "DXB-RAK-ST1", compartment 1 -> "RAK-ST1-1"."""
	word = "-".join(vehicle.split()[-1].split("-")[-2:])
	return f"{word}-{compartment_no}" if compartment_no else word


def top_ten_chart(rows, series):
	"""The ten rows with the most litres over `series` ({fieldname: series name}), empty rows left out.
	Each row carries its chart_label."""
	rows = [row for row in rows if any(row[field] for field in series)]
	rows = sorted(rows, key=lambda row: sum(row[field] for field in series), reverse=True)[:BARS]
	return {
		"data": {
			# None, not []: the dashboard shows "No Data" only when there are no labels at all.
			"labels": [row["chart_label"] for row in rows] or None,
			"datasets": [
				{"name": name, "values": [round(row[field]) for row in rows]}
				for field, name in series.items()
			],
		},
		"type": "bar",
		# The dashboard's colours; a report page would pick its own.
		"colors": ["#449CF0", "#ECAD4B"],
		# Whole litres: the dashboard shows a Float with every decimal of the site's precision.
		"fieldtype": "Int",
	}
