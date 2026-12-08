import re
import pandas as pd
from bi_autopilot.core.profiler import detect_date_column

def dax_col(column):
    return "[" + str(column).replace("]", "]]") + "]"

def dax_table(table="Data"):
    return "'" + str(table).replace("'", "''") + "'"

def build_dax_pack(df, plan=None, table_name="Data"):
    table = dax_table(table_name)
    lines = [
        "-- AI-Powered BI Assistant | Suggested DAX measures",
        "-- Review table name, row grain and business definitions before use.",
        "",
        f"Total Rows = COUNTROWS({table})",
        "",
        f"Distinct Records = DISTINCTCOUNT({table}[{_pick_id(df)}])" if _pick_id(df) else
        f"Distinct Records = COUNTROWS({table})",
    ]
    numeric = list(df.select_dtypes(include="number").columns)
    for col in numeric[:3]:
        safe = dax_col(col)
        measure = re.sub(r"[^A-Za-z0-9_ ]", "", str(col)).strip() or "Numeric Value"
        lines += ["", f"Total {measure} = SUM({table}{safe})",
                  f"Average {measure} = AVERAGE({table}{safe})"]
    date_col = detect_date_column(df)
    if date_col:
        lines += ["", f"Latest Date = MAX({table}{dax_col(date_col)})"]
    if plan:
        existing = {line.strip().split(" = ")[0].lower() for line in lines if " = " in line}
        for measure in plan.get("measures", []):
            expr = str(measure.get("expression", "")).strip()
            if expr and expr.split(" = ")[0].lower() not in existing:
                lines += ["", "-- " + str(measure.get("purpose", "AI-suggested measure")),
                          expr]
    return "\n".join(lines).rstrip() + "\n"

def _pick_id(df):
    for col in df.columns:
        name = str(col).lower().replace("_", " ")
        if any(x in name for x in ("id", "number", "code")):
            return str(col)
    return None

def explain_dax_basics():
    return (
        "**DAX (Data Analysis Expressions)** is the formula language used in Power BI to create "
        "measures, calculated columns and calculated tables.\n\n"
        "**How to create a measure in Power BI Desktop:**\n"
        "1. Open your report and select the table in the Fields/Data pane.\n"
        "2. Select **Modeling → New measure**.\n"
        "3. Type a DAX formula in the formula bar.\n"
        "4. Press Enter, then format the measure (percentage, currency, whole number, etc.).\n\n"
        "**Example:**\n"
        "```dax\nTotal Rows = COUNTROWS('Data')\n```\n"
        "Replace `'Data'` with your actual table name. Measures recalculate according to filters and slicers."
    )
