import pandas as pd
from bi_autopilot.agents.orchestrator import AutoPilotAgent

def test_local_dax_help_works_without_api(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    df = pd.DataFrame({"Visit_ID":["V1","V2"],"Billing_Amount":[100,200]})
    answer = AutoPilotAgent().answer_question(df, "How to create DAX?")
    assert "Modeling" in answer
    assert "Billing_Amount" in answer


def test_ai_plan_field_normalizer_handles_list_category():
    import pandas as pd
    from bi_autopilot.agents.orchestrator import AutoPilotAgent

    df = pd.DataFrame({
        "Region": ["West", "East"],
        "Revenue": [100, 200],
        "OrderDate": ["2026-01-01", "2026-01-02"],
    })
    plan = {
        "detected_fields": {
            "category": ["Region", "Territory"],
            "date": ["OrderDate"],
            "numeric": ["Revenue"],
        },
        "pages": [{"visuals": [{"fields": ["Region", "Revenue", "NotAColumn"]}]}],
    }
    normalized = AutoPilotAgent._normalize_plan_fields(plan, df)
    assert normalized["detected_fields"]["category"] == "Region"
    assert normalized["detected_fields"]["date"] == "OrderDate"
    assert normalized["detected_fields"]["numeric"] == ["Revenue"]
    assert normalized["pages"][0]["visuals"][0]["fields"] == ["Region", "Revenue"]


def test_ai_plan_field_normalizer_handles_missing_or_wrong_types():
    import pandas as pd
    from bi_autopilot.agents.orchestrator import AutoPilotAgent

    df = pd.DataFrame({"Product": ["A", "B"], "Sales": [10, 20]})
    plan = {"detected_fields": {"category": {"bad": "shape"}, "numeric": "Sales"}}
    normalized = AutoPilotAgent._normalize_plan_fields(plan, df)
    assert normalized["detected_fields"]["category"] is None
    assert normalized["detected_fields"]["numeric"] == ["Sales"]
