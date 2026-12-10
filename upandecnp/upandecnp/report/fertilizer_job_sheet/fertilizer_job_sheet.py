import frappe
from frappe.utils import flt
from upandecnp.upandecnp.utils.product_labels import label_products

MONTH_ORDER = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def execute(filters=None):
    filters = filters or {}
    programme_name = filters.get("fertilizer_programme")
    if not programme_name:
        frappe.throw("Please select a Fertilizer Programme")

    return label_products(get_columns(), get_data(filters))


def get_columns():
    return [
        {"label": "Section",       "fieldname": "section",              "fieldtype": "Link",  "options": "Section",    "width": 220},
        {"label": "Product",       "fieldname": "fertilizer_product",   "fieldtype": "Link",  "options": "Item",       "width": 100},
        {"label": "Month",         "fieldname": "application_month",    "fieldtype": "Data",  "width": 100},
        {"label": "Block",         "fieldname": "block",                "fieldtype": "Link",  "options": "Farm Block", "width": 120},
        {"label": "Ha",            "fieldname": "area_ha",              "fieldtype": "Float", "width": 70},
        {"label": "Rate (Kg/Ha)",  "fieldname": "application_rate_kg_ha","fieldtype": "Float", "width": 100},
        {"label": "Total Kg",      "fieldname": "total_kg_required",    "fieldtype": "Float", "width": 100},
        {"label": "Tree Count",    "fieldname": "tree_count",           "fieldtype": "Int",   "width": 90},
        {"label": "Dose/Tree (g)", "fieldname": "dose_per_tree_g",      "fieldtype": "Float", "width": 100},
        {"label": "Status",        "fieldname": "status",               "fieldtype": "Data",  "width": 90},
        # What the field recorded (submitted Fertilizer Applications), as on the paper sheet
        {"label": "Date Applied",  "fieldname": "application_date",     "fieldtype": "Date",  "width": 100},
        {"label": "Applied Kg",    "fieldname": "applied_kg",           "fieldtype": "Float", "width": 95},
        {"label": "Variance Kg",   "fieldname": "variance_kg",          "fieldtype": "Float", "width": 95},
        {"label": "Method",        "fieldname": "application_method",   "fieldtype": "Data",  "width": 100},
        {"label": "Weather",       "fieldname": "weather_conditions",   "fieldtype": "Data",  "width": 100},
        {"label": "Supervisor",    "fieldname": "supervisor_name",      "fieldtype": "Data",  "width": 140},
        {"label": "Applicators",   "fieldname": "applicators",          "fieldtype": "Data",  "width": 180},
        {"label": "Application",   "fieldname": "fertilizer_application", "fieldtype": "Data", "width": 110},
        {"label": "Job",           "fieldname": "name",                 "fieldtype": "Link",  "options": "Block Fertilizer Plan", "width": 220},
    ]


def get_data(filters):
    conditions = {"docstatus": 1, "fertilizer_programme": filters["fertilizer_programme"]}
    if filters.get("section"):
        conditions["section"] = filters["section"]
    if filters.get("fertilizer_product"):
        conditions["fertilizer_product"] = filters["fertilizer_product"]
    if filters.get("application_month"):
        conditions["application_month"] = filters["application_month"]
    if filters.get("status"):
        conditions["status"] = filters["status"]

    rows = frappe.get_all(
        "Block Fertilizer Plan",
        filters=conditions,
        fields=[
            "name", "section", "fertilizer_product", "application_month", "block",
            "application_rate_kg_ha", "total_kg_required", "tree_count",
            "dose_per_tree_g", "status",
        ],
    )

    for r in rows:
        r["_month_idx"] = MONTH_ORDER.index(r["application_month"]) if r["application_month"] in MONTH_ORDER else 99

    rows.sort(key=lambda r: (r["section"] or "", r["fertilizer_product"], r["_month_idx"], r["block"]))
    for r in rows:
        del r["_month_idx"]

    add_area(rows)
    add_applications(rows)
    return rows


def add_area(rows):
    areas = dict(frappe.get_all(
        "Farm Block", filters={"name": ["in", list({r["block"] for r in rows})]},
        fields=["name", "area_ha"], as_list=True)) if rows else {}
    for r in rows:
        r["area_ha"] = flt(areas.get(r["block"])) or None


def add_applications(rows):
    """Each job's submitted applications; a job applied in parts shows their sum."""
    if not rows:
        return
    apps = frappe.get_all(
        "Fertilizer Application",
        filters={"docstatus": 1, "block_fertilizer_plan": ["in", [r["name"] for r in rows]]},
        fields=["name", "block_fertilizer_plan", "application_date", "actual_quantity_applied_kg",
                "application_method", "weather_conditions", "supervisor_name"],
        order_by="application_date asc, creation asc",
    )
    people = {}
    for a in frappe.get_all("Fertilizer Application Applicator",
                            filters={"parent": ["in", [a.name for a in apps]],
                                     "parenttype": "Fertilizer Application"},
                            fields=["parent", "employee_name"], order_by="idx asc"):
        people.setdefault(a.parent, []).append(a.employee_name)
    by_plan = {}
    for a in apps:
        by_plan.setdefault(a.block_fertilizer_plan, []).append(a)

    def join(values):
        return ", ".join(dict.fromkeys(v for v in values if v))

    for r in rows:
        done = by_plan.get(r["name"])
        if not done:
            continue
        applied = sum(flt(a.actual_quantity_applied_kg) for a in done)
        r.update(
            application_date=done[-1].application_date,
            applied_kg=applied,
            variance_kg=flt(applied - flt(r["total_kg_required"]), 2),
            application_method=join(a.application_method for a in done),
            weather_conditions=join(a.weather_conditions for a in done),
            supervisor_name=join(a.supervisor_name for a in done),
            applicators=join(n for a in done for n in people.get(a.name, [])),
            fertilizer_application=join(a.name for a in done),
        )

