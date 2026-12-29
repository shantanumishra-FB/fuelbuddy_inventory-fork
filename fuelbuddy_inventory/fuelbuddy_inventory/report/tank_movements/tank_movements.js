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
	onload(report) {
		for (const name of ["from_date", "to_date"]) {
			const date = report.get_filter(name, false);
			if (!date) continue; // the filter dialog of a card or chart can lack the dates
			// Outside a form a date box does not know its own date, so Frappe takes every fill for a change: the table loads
			// again, and a chart's filter dialog hangs the tab. This tells it, while the box shows that date in full.
			date.get_model_value = () => {
				if (date.value && date.$input.val() === date.format_for_input(date.value)) return date.value;
			};
			if (!report.page) continue; // in a dialog a date may stay empty
			// Frappe ignores an emptied date, so the table still shows that period: the request and the link keep it, and the
			// box gets it back when it is left. Not while the mouse is in the date picker (inFocus): a new date is on its way.
			date.get_value = () => date.value || date.last_value;
			date.$input.on("blur", () => {
				if (!date.$input.val() && !date.datepicker.inFocus) date.set_input(date.get_value());
			}).trigger("blur"); // a link can carry an empty or impossible date
		}
		// The box holds no tank until its label arrives: without waiting, a copied link shows every tank.
		const tank = report.get_filter("fuel_tank");
		return tank.value && tank.set_link_title(tank.value);
	},
	// Room for the names under the bars, as on the dashboard: Frappe replaces the axisOptions the server sends.
	after_datatable_render() {
		const { chart, chart_options } = frappe.query_report;
		// No bars this time: chart is still the previous one.
		if (!chart_options) return;
		chart.config.seriesLabelSpaceRatio = 1.1;
		chart.draw(true);
	},
};
