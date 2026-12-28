// Copyright (c) 2026, FuelBuddy and contributors
// For license information, please see license.txt

frappe.query_reports["Tank Movements"] = {
	filters: [
		// Not month_start(): it follows the browser's clock, get_today() the user's time zone.
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.get_today().slice(0, 8) + "01" },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Tank\nVehicle", default: "Tank" },
		{ fieldname: "vehicle_registration", label: __("Vehicle"), fieldtype: "Data" },
		{ fieldname: "fuel_tank", label: __("Fuel Tank"), fieldtype: "Link", options: "Fuel Tank" },
	],
	// The box holds no tank until its label arrives: without waiting, a copied link shows every tank.
	onload(report) {
		const tank = report.get_filter("fuel_tank");
		return tank.value && tank.set_link_title(tank.value);
	},
};
