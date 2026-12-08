from bi_autopilot.core.profiler import infer_domain, detect_date_column, profile_dataframe

def _find_col(df, terms):
    for col in df.columns:
        name = str(col).lower().replace("_", " ")
        if any(term in name for term in terms):
            return str(col)
    return None

def build_dashboard_plan(df, prompt, domain):
    cols = [str(c) for c in df.columns]
    profile = profile_dataframe(df)
    roles = profile["important_fields"]
    date_col = profile["date_column"]
    category = (roles["category/segment"] or
                _find_col(df, ["region", "territory", "product", "brand", "department", "category", "status", "type"]))
    identifier = (roles["identifier"] or [None])[0]
    numeric = [str(c) for c in df.select_dtypes(include="number").columns]
    sales = next((c for c in numeric if c in roles["sales/revenue"]), None)
    volume = next((c for c in numeric if c in roles["quantity/volume"]), None)
    cost = next((c for c in numeric if c in roles["cost/expense"]), None)
    profit = next((c for c in numeric if c in roles["profit/margin"]), None)
    primary_value = sales or profit or volume or (numeric[0] if numeric else None)
    pages = [{
        "name": "Executive Overview",
        "purpose": "Monitor the most important business KPIs, overall performance and key changes.",
        "visuals": [
            {"type": "KPI cards", "title": "Business KPIs", "fields": [x for x in [sales, profit, volume] if x] or ["Record count"]},
            {"type": "Bar chart", "title": f"Performance by {category}" if category and primary_value else f"Records by {category}" if category else "Record distribution", "fields": [x for x in [category, primary_value] if x]},
            {"type": "Line chart", "title": f"{primary_value} trend" if date_col and primary_value else "Trend over time", "fields": [x for x in [date_col, primary_value] if x]},
            {"type": "Detail table", "title": "Key business records", "fields": cols[:10]},
        ],
    }]
    if category:
        pages.append({"name": "Product & Segment Performance",
            "purpose": f"Compare performance, mix and contribution across {category}.",
            "visuals": [
                {"type": "Bar chart", "title": f"{primary_value or 'Records'} by {category}", "fields": [x for x in [category, primary_value] if x]},
                {"type": "Matrix", "title": f"{category} performance summary", "fields": [x for x in [category, sales, volume, profit, cost] if x]},
            ]})
    if date_col:
        pages.append({"name": "Time & Trend Analysis", "purpose": f"Track changes over time using {date_col}.",
            "visuals": [{"type": "Line chart", "title": f"{primary_value or 'Record count'} over time", "fields": [x for x in [date_col, primary_value] if x]},
                        {"type": "Slicer", "title": "Date filter", "fields": [date_col]}]})
    if any(x in domain.lower() for x in ["healthcare", "patient", "commercial"]):
        pages.append({"name": "Patient / Commercial Insights",
            "purpose": "Explore patient, product, territory or service-level outcomes using the fields available in this file.",
            "visuals": [{"type": "Bar chart", "title": "Outcome or status distribution", "fields": [x for x in [category, (roles["status/outcome"] or [None])[0]] if x]},
                        {"type": "Detail table", "title": "Operational drill-down", "fields": cols[:10]}]})
    measures = [{"name": "Total Rows", "expression": "Total Rows = COUNTROWS('Data')", "purpose": "Counts rows in the Data table."}]
    for col in [sales, profit, volume, cost]:
        if col:
            safe = str(col).replace("]", "]]")
            measures.append({"name": f"Total {col}", "expression": f"Total {col} = SUM('Data'[{safe}])", "purpose": f"Sum of {col}; validate the business definition."})
            measures.append({"name": f"Average {col}", "expression": f"Average {col} = AVERAGE('Data'[{safe}])", "purpose": f"Average {col} per row."})
    if identifier:
        safe = identifier.replace("]", "]]")
        measures.append({"name": "Distinct Records", "expression": f"Distinct Records = DISTINCTCOUNT('Data'[{safe}])", "purpose": f"Counts distinct {identifier} values."})
    if date_col:
        safe = date_col.replace("]", "]]")
        measures.append({"name": "Latest Date", "expression": f"Latest Date = MAX('Data'[{safe}])", "purpose": f"Latest date in {date_col}."})
    kpis = [{"name": "Total Records", "display_value": f"{len(df):,}", "description": "Rows in the uploaded dataset"},
            {"name": "Unique IDs", "display_value": f"{df[identifier].nunique(dropna=True):,}" if identifier else "Not detected", "description": identifier or "No clear identifier field detected"},
            {"name": "Missing Cells", "display_value": f"{profile['missing_cells']:,}", "description": "Completeness check"},
            {"name": "Duplicate Rows", "display_value": f"{profile['duplicate_rows']:,}", "description": "Exact duplicate rows"}]
    for col, label in [(sales, "Total Sales / Revenue"), (profit, "Total Profit"), (volume, "Total Volume")]:
        if col:
            kpis.insert(0, {"name": label, "display_value": f"{df[col].sum():,.2f}", "description": f"Based on {col}"})
    return {
        "title": f"{domain or infer_domain(df)} Dashboard", "domain": domain or infer_domain(df),
        "executive_summary": f"Dataset contains {len(df):,} rows and {len(cols)} columns. Important detected fields: " +
            ", ".join([f"{role}: {', '.join(vals)}" for role, vals in roles.items() if vals]) +
            ". Confirm KPI definitions, record grain and relationships before publishing.",
        "business_objective": prompt,
        "detected_fields": {"date": date_col, "category": category, "numeric": numeric, "identifier": identifier,
                            "sales": sales, "profit": profit, "volume": volume, "cost": cost},
        "kpis": kpis, "pages": pages, "measures": measures,
        "design_guidance": [
            "Use a star schema where possible: define fact tables, dimensions and one-to-many relationships.",
            "Create a dedicated Date table and mark it as the date table for time intelligence.",
            "Use slicers, drill-through and tooltips for product, territory, date and status analysis where applicable.",
            "Validate totals against source data and document KPI definitions with stakeholders.",
            "Optimize DAX and model cardinality; avoid unnecessary calculated columns and high-cardinality visuals.",
        ],
    }
