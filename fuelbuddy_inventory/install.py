"""Install, migrate and uninstall steps. All are idempotent.

``after_install`` and ``after_migrate`` both create the custom fields (a patch would not do on a
new install: ``bench install-app`` marks a new app's patches as applied without running them).

The app's cards and charts sit on ERPNext's own Stock dashboard and Stock workspace. Their rows are
written straight to the tables: save() would put a new ``modified`` on either page, and Frappe would then
skip ERPNext's next version of it. On the dashboard, save() also refuses a standard record (in developer
mode it rewrites ERPNext's files instead).
"""

import json

import frappe

from fuelbuddy_inventory import custom_fields, flags

TLE = "Tank Ledger Entry"
# IDEV-3685: erp-functions posts a GRN's meter difference under these types (name -> purpose).
STOCK_ENTRY_TYPES = {"Receipt Gain": "Material Receipt", "Receipt Loss": "Material Issue"}

# The name of both ERPNext's dashboard and its workspace.
STOCK = "Stock"
CARDS = ("Fuel in Tanks (L)", "Unposted Deliveries (L)", "Active Fuel Tanks", "Tanks Out of Range")
CHARTS = ("Fuel by Tank", "Received and Delivered by Tank This Month")


def after_install():
	_setup()


def after_migrate():
	_setup()
	add_to_stock_pages()


def _setup():
	custom_fields.ensure_all()
	flags.ensure_issue_type()
	ensure_stock_entry_types()


def ensure_stock_entry_types():
	for name, purpose in STOCK_ENTRY_TYPES.items():
		current = frappe.db.get_value("Stock Entry Type", name, "purpose")
		if current is None:
			doc = frappe.new_doc("Stock Entry Type")
			doc.name = name  # autoname Prompt keeps it
			doc.purpose = purpose  # the doctype default is Material Issue, and the field is set_only_once
			doc.insert()
		elif current != purpose:
			frappe.throw(
				f"Stock Entry Type {name} has purpose {current}, not {purpose}: a GRN's meter difference would post "
				"the wrong way. Its purpose cannot be edited in the form: delete the type, or correct its purpose "
				"from the System Console, then migrate again.",
				title="Stock Entry Type mismatch",
			)


def add_to_stock_pages():
	if frappe.db.exists("Dashboard", STOCK):
		dashboard = frappe.get_doc("Dashboard", STOCK)
		_add_rows(dashboard, "cards", "card", CARDS)
		_add_rows(dashboard, "charts", "chart", CHARTS, width="Full")
		dashboard.clear_cache()
	if frappe.db.exists("Workspace", STOCK):
		workspace = frappe.get_doc("Workspace", STOCK)
		_add_rows(workspace, "number_cards", "number_card_name", CARDS)
		_add_rows(workspace, "charts", "chart_name", CHARTS)
		_add_blocks(workspace)
		workspace.clear_cache()


def _add_rows(doc, table, link_field, names, **values):
	present = {row.get(link_field) for row in doc.get(table)}
	for name in names:
		if name not in present:
			# A workspace block finds its row by label.
			doc.append(table, {link_field: name, "label": name, **values}).db_insert()


def _add_blocks(workspace):
	"""Show the rows on the page, after its last card or chart (v15 and v16 lay the page out differently)."""
	blocks = json.loads(workspace.content or "[]")
	present = {_block_name(block) for block in blocks}
	missing = [
		{"id": frappe.generate_hash(length=10), "type": kind, "data": {f"{kind}_name": name, "col": col}}
		for kind, names, col in (("number_card", CARDS, 3), ("chart", CHARTS, 12))
		for name in names
		if name not in present
	]
	if missing:
		shown = [place for place, block in enumerate(blocks, 1) if _block_name(block)]
		place = shown[-1] if shown else len(blocks)
		_set_blocks([*blocks[:place], *missing, *blocks[place:]])


def _block_name(block):
	"""The card or chart a workspace block shows; None for any other block."""
	if block.get("type") in ("number_card", "chart"):
		return block["data"].get(f"{block['type']}_name")


def _set_blocks(blocks):
	content = json.dumps(blocks, separators=(",", ":"))
	frappe.db.set_value("Workspace", STOCK, "content", content, update_modified=False)


def _remove_from_pages():
	"""Uninstall deletes every card and chart of our module, copies people made too. A row left behind, on
	any dashboard, would break that dashboard."""
	cards = frappe.get_all("Number Card", {"module": custom_fields.MODULE}, pluck="name")
	charts = frappe.get_all("Dashboard Chart", {"module": custom_fields.MODULE}, pluck="name")
	for doctype, link_field, names in (
		("Number Card Link", "card", cards),
		("Dashboard Chart Link", "chart", charts),
		("Workspace Number Card", "number_card_name", cards),
		("Workspace Chart", "chart_name", charts),
	):
		frappe.db.delete(doctype, {link_field: ["in", names]})
		# A card or chart of ours that was deleted by force is not in names. On ERPNext's own pages its rows go by name.
		frappe.db.delete(doctype, {"parent": STOCK, link_field: ["in", (*CARDS, *CHARTS)]})
	content = frappe.db.get_value("Workspace", STOCK, "content")
	if content:
		_set_blocks([block for block in json.loads(content) if _block_name(block) not in (*CARDS, *CHARTS)])


def before_uninstall():
	"""Refuse while the tank ledger holds rows: uninstalling would drop the only record of where the
	fuel sits, and the custom fields every posted document names a tank in."""
	if frappe.db.table_exists(TLE) and frappe.db.count(TLE):
		frappe.throw(
			f"fuelbuddy_inventory cannot be uninstalled: {TLE} holds {frappe.db.count(TLE)} rows. "
			"The tank ledger is the record of where the fuel sits.",
			title="Uninstall refused",
		)
	_remove_from_pages()
