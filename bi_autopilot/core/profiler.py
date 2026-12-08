import pandas as pd

def _column_role(name):
    n = str(name).lower().replace("_", " ").replace("-", " ")
    rules = [
        ("date", ["date", "time", "month", "year", "quarter", "created", "timestamp"]),
        ("identifier", [" id", "id ", "code", "number", "no.", "invoice", "patient", "customer", "employee", "order"]),
        ("sales/revenue", ["sales", "revenue", "amount", "net", "gross", "turnover", "billing", "invoice value"]),
        ("quantity/volume", ["quantity", "qty", "units", "volume", "count", "visits", "orders", "patients"]),
        ("cost/expense", ["cost", "expense", "spend", "budget", "price", "discount"]),
        ("profit/margin", ["profit", "margin", "ebit", "earning"]),
        ("status/outcome", ["status", "result", "outcome", "stage", "flag"]),
        ("category/segment", ["category", "product", "brand", "department", "region", "city", "state", "channel", "specialty", "therapy", "segment", "gender", "type"]),
    ]
    for role, terms in rules:
        if any(term in n for term in terms):
            return role
    return "other"

def infer_domain(df):
    text = " ".join(str(c).lower() for c in df.columns)
    rules = [
        (["patient", "diagnosis", "doctor", "hospital", "medicine", "drug", "therapy", "prescription", "visit", "admission"], "Healthcare & Patient Analytics"),
        (["sales", "revenue", "product", "customer", "territory", "units", "orders", "brand"], "Sales & Commercial Analytics"),
        (["attendance", "student", "batch", "course", "enrollment"], "Education"),
        (["employee", "department", "salary", "hire", "attrition"], "Human Resources"),
        (["transaction", "expense", "budget", "profit", "invoice"], "Finance"),
    ]
    scores = [(sum(word in text for word in keywords), domain) for keywords, domain in rules]
    score, domain = max(scores, default=(0, "General"))
    return domain if score >= 2 else "General"

def detect_date_column(df):
    for col in df.columns:
        name = str(col).lower()
        if any(token in name for token in ("date", "time", "month", "year", "created", "timestamp")):
            parsed = pd.to_datetime(df[col], errors="coerce")
            if parsed.notna().sum() > 0:
                return str(col)
    # Try non-obvious object columns only when most values parse as dates.
    for col in df.select_dtypes(include=["object"]).columns:
        parsed = pd.to_datetime(df[col], errors="coerce")
        if len(df) and parsed.notna().mean() >= 0.85:
            return str(col)
    return None

def profile_dataframe(df):
    columns, important = [], {"date": [], "identifier": [], "sales/revenue": [], "quantity/volume": [],
                              "cost/expense": [], "profit/margin": [], "status/outcome": [], "category/segment": []}
    for col in df.columns:
        series = df[col]
        role = _column_role(col)
        if role in important:
            important[role].append(str(col))
        sample = " | ".join(str(x)[:60] for x in series.dropna().head(3).tolist())
        columns.append({
            "Column": str(col), "Detected type": str(series.dtype), "Business role": role.title(),
            "Non-null": int(series.notna().sum()), "Missing": int(series.isna().sum()),
            "Unique": int(series.nunique(dropna=True)), "Sample values": sample,
        })
    observations = []
    if df.empty:
        observations.append("Dataset contains no data rows.")
    duplicate_count = int(df.duplicated().sum())
    if duplicate_count:
        observations.append(f"{duplicate_count:,} exact duplicate rows found. Review business keys before removing.")
    missing_count = int(df.isna().sum().sum())
    if missing_count:
        observations.append(f"{missing_count:,} missing cells found across the dataset.")
    date_col = detect_date_column(df)
    if date_col:
        parsed = pd.to_datetime(df[date_col], errors="coerce").dropna()
        if not parsed.empty:
            observations.append(f"Date coverage in {date_col}: {parsed.min().date()} to {parsed.max().date()}.")
    for col in df.select_dtypes(include="number").columns:
        vals = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(vals):
            observations.append(f"{col}: total {vals.sum():,.2f} · average {vals.mean():,.2f} · range {vals.min():,.2f}–{vals.max():,.2f}.")
    if not observations:
        observations.append("No obvious structural issues detected. Validate business rules before publishing.")
    return {
        "row_count": int(len(df)), "column_count": int(len(df.columns)),
        "duplicate_rows": duplicate_count, "missing_cells": missing_count,
        "columns": columns, "observations": observations, "important_fields": important,
        "date_column": date_col, "inferred_domain": infer_domain(df),
    }
