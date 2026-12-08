import pandas as pd
from bi_autopilot.core.planner import build_dashboard_plan
from bi_autopilot.core.dax import build_dax_pack

def test_plan_uses_dataset_fields():
    df = pd.DataFrame({"Order Date":["2026-01-01"],"Region":["West"],"Sales":[120]})
    plan = build_dashboard_plan(df,"Show sales trends","Sales & Retail")
    assert plan["pages"]
    assert any("Sales" in m["expression"] for m in plan["measures"])

def test_dax_pack_is_dataset_aware():
    df = pd.DataFrame({"Visit_ID":["V1","V2"],"Billing_Amount":[100,200]})
    dax = build_dax_pack(df)
    assert "Billing_Amount" in dax
    assert "Distinct Records" in dax
