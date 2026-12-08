import pandas as pd
from bi_autopilot.core.profiler import profile_dataframe, infer_domain, detect_date_column

def test_profile_counts():
    df = pd.DataFrame({"student_id":[1,2,2],"status":["Present","Absent","Absent"]})
    p = profile_dataframe(df)
    assert p["row_count"] == 3
    assert p["duplicate_rows"] == 1
    assert p["column_count"] == 2

def test_domain_detection():
    df = pd.DataFrame({"Student ID":[1],"Batch":["A"],"Attendance":["Present"]})
    assert infer_domain(df) == "Education"

def test_date_detection():
    df = pd.DataFrame({"visit_time":["2026-01-01","2026-01-02"]})
    assert detect_date_column(df) == "visit_time"
