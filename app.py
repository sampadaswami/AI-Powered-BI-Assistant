import os
from pathlib import Path
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

from bi_autopilot.core.profiler import profile_dataframe, infer_domain
from bi_autopilot.core.dax import build_dax_pack
from bi_autopilot.agents.orchestrator import AutoPilotAgent

load_dotenv()
st.set_page_config(
    page_title="AI-Powered BI Assistant",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
:root { color-scheme: light; }
.block-container { padding-top: 1.25rem; padding-bottom: 3rem; max-width: 1540px; }
[data-testid="stSidebar"] { border-right: 1px solid #e8edf4; }
.hero { padding: 1.65rem 1.9rem; border-radius: 18px; color: #fff;
        background: linear-gradient(115deg,#101d33 0%,#1d3b63 60%,#315d91 100%);
        margin-bottom: 1.2rem; box-shadow: 0 10px 28px rgba(17,36,63,.12); }
.hero-kicker { color:#b8d3f4; font-size:.69rem; font-weight:700; letter-spacing:.16em; text-transform:uppercase; }
.hero h1 { margin:.28rem 0 .25rem; font-size:2.15rem; letter-spacing:-.045em; }
.hero p { color:#dce8f7; margin:0; font-size:1.02rem; }
.section-note { color:#718096; font-size:.88rem; }
div[data-testid="stMetric"] { background:#fff; border:1px solid #e7ecf3; padding:14px 16px; border-radius:13px; box-shadow:0 2px 7px rgba(15,35,60,.025); }
div[data-testid="stMetricLabel"] p { color:#64748b; font-weight:600; }
div[data-testid="stMetricValue"] { color:#14243b; }
.stButton button[kind="primary"], .stDownloadButton button[kind="primary"] { border-radius:10px; font-weight:650; }
div[data-testid="stExpander"] { border:1px solid #e7ecf3; border-radius:12px; }
div[data-testid="stDataFrame"] { border:1px solid #e7ecf3; border-radius:10px; overflow:hidden; }
div[data-testid="stChatMessage"] { border:1px solid #edf0f5; border-radius:12px; }
</style>
<div class="hero">
  <div class="hero-kicker">Intelligent business intelligence workspace</div>
  <h1>AI-Powered BI Assistant</h1>
  <p>From Raw Data to Intelligent Decisions.</p>
</div>
""", unsafe_allow_html=True)

for key, default in [
    ("df", None), ("source_name", None), ("plan", None),
    ("messages", []), ("last_objective", None)
]:
    if key not in st.session_state:
        st.session_state[key] = default


def load_dataframe(uploaded_file):
    if uploaded_file.name.lower().endswith(".csv"):
        try:
            return pd.read_csv(uploaded_file)
        except UnicodeDecodeError:
            uploaded_file.seek(0)
            return pd.read_csv(uploaded_file, encoding="latin-1")
    return pd.read_excel(uploaded_file)


def render_preview(df, plan):
    fields = (plan or {}).get("detected_fields", {})
    if not isinstance(fields, dict):
        fields = {}

    # AI-generated plans can return a list where a single column name is expected.
    # Resolve every field against the real DataFrame columns before using it.
    def first_existing_column(value):
        if isinstance(value, (list, tuple, set)):
            candidates = value
        elif value is None:
            candidates = []
        else:
            candidates = [value]
        for candidate in candidates:
            candidate = str(candidate)
            if candidate in df.columns:
                return candidate
        return None

    category = first_existing_column(fields.get("category"))
    date_col = first_existing_column(fields.get("date"))
    numeric_value = fields.get("numeric") or []
    if not isinstance(numeric_value, (list, tuple, set)):
        numeric_value = [numeric_value]
    numeric_columns = [str(col) for col in df.select_dtypes(include="number").columns]
    value_col = next((str(col) for col in numeric_value if str(col) in numeric_columns), None)
    if value_col is None and numeric_columns:
        value_col = numeric_columns[0]
    left, right = st.columns([1.4, 1])
    with left:
        if category and category in df.columns:
            counts = df[category].fillna("Unknown").astype(str).value_counts().head(12).rename_axis(category).reset_index(name="Records")
            st.plotly_chart(px.bar(counts, x=category, y="Records", title=f"Records by {category}",
                                   template="plotly_white", color_discrete_sequence=["#4169E1"]), use_container_width=True)
        elif value_col:
            st.plotly_chart(px.histogram(df, x=value_col, title=f"Distribution of {value_col}",
                                         template="plotly_white", color_discrete_sequence=["#4169E1"]), use_container_width=True)
        else:
            st.info("No suitable category or numeric column was detected for this preview.")
    with right:
        if date_col and date_col in df.columns and value_col:
            temp = df[[date_col, value_col]].copy()
            temp[date_col] = pd.to_datetime(temp[date_col], errors="coerce")
            temp[value_col] = pd.to_numeric(temp[value_col], errors="coerce")
            temp = temp.dropna()
            if not temp.empty:
                temp = temp.set_index(date_col).resample("MS")[value_col].sum().reset_index()
                st.plotly_chart(px.line(temp, x=date_col, y=value_col, markers=True,
                                        title=f"Monthly {value_col} trend", template="plotly_white",
                                        color_discrete_sequence=["#16A085"]), use_container_width=True)
            else:
                st.info("The detected date field has no parseable dates for a trend preview.")
        elif value_col:
            st.plotly_chart(px.box(df, y=value_col, title=f"{value_col} overview", template="plotly_white",
                                   color_discrete_sequence=["#16A085"]), use_container_width=True)
        else:
            st.info("No numeric field was detected for a trend preview.")


with st.sidebar:
    st.markdown("## AI-Powered BI Assistant")
    st.caption("Power BI development workspace")
    page = st.radio(
        "WORKSPACE",
        ["Dashboard Studio", "AI Assistant", "Data Quality", "Power BI Export", "About"],
        label_visibility="collapsed",
    )

if page == "Dashboard Studio":
    st.subheader("Dashboard Studio")
    st.markdown('<p class="section-note">Upload a dataset, describe the business outcome, and generate a dashboard blueprint.</p>', unsafe_allow_html=True)
    upload_col, objective_col = st.columns([1.08, 1], gap="large")
    with upload_col:
        st.markdown("#### 01 · Data source")
        uploaded = st.file_uploader(
            "Drag and drop your Excel or CSV file here",
            type=["csv", "xlsx"],
            key="main_upload",
            help="Supported formats: .csv and .xlsx",
        )
        if uploaded is not None and uploaded.name != st.session_state.source_name:
            try:
                df = load_dataframe(uploaded)
                if df.empty:
                    st.error("The uploaded file contains no data rows.")
                elif len(df.columns) == 0:
                    st.error("No columns were found in the uploaded file.")
                else:
                    st.session_state.df = df
                    st.session_state.source_name = uploaded.name
                    st.session_state.plan = None
                    st.session_state.messages = []
                    st.success(f"Loaded {uploaded.name} · {len(df):,} rows · {len(df.columns)} columns")
            except Exception as exc:
                st.error(f"Unable to read the file: {exc}")
        if st.session_state.df is not None:
            df = st.session_state.df
            m1, m2, m3 = st.columns(3)
            m1.metric("Rows", f"{len(df):,}")
            m2.metric("Columns", len(df.columns))
            m3.metric("Duplicate rows", int(df.duplicated().sum()))
            with st.expander("Preview uploaded data", expanded=False):
                st.dataframe(df.head(20), use_container_width=True, hide_index=True)
            profile = profile_dataframe(df)
            st.markdown("#### Important fields detected")
            important_rows = [
                {"Business role": role.title(), "Detected columns": ", ".join(values)}
                for role, values in profile["important_fields"].items() if values
            ]
            if important_rows:
                st.dataframe(pd.DataFrame(important_rows), use_container_width=True, hide_index=True)
            else:
                st.info("No common business roles detected from column names. Review the full field profile below.")
            with st.expander("Full field identification", expanded=False):
                st.dataframe(pd.DataFrame(profile["columns"]), use_container_width=True, hide_index=True)
            with st.expander("Key data observations", expanded=True):
                st.caption(f"Detected domain: {profile['inferred_domain']}")
                unclassified_fields = [row["Column"] for row in profile["columns"] if row["Business role"] == "Other"]
                if unclassified_fields:
                    st.warning("Fields requiring manual business mapping: " + ", ".join(unclassified_fields))
                for observation in profile["observations"][:8]:
                    st.markdown(f"- {observation}")
    with objective_col:
        st.markdown("#### 02 · Business requirement")
        objective = st.text_area(
            "What should this dashboard help you understand?",
            value="Create an executive overview with key KPIs, trends, segment comparisons and a detailed records table.",
            height=135,
        )
        detected = infer_domain(st.session_state.df) if st.session_state.df is not None else "General"
        domain_options = ["Auto-detect", "Sales & Commercial Analytics", "Healthcare & Patient Analytics", "Pharmaceutical Analytics", "Education", "Human Resources", "Finance", "General"]
        domain = st.selectbox("Business domain", domain_options, index=0)
        if st.session_state.df is not None:
            st.caption(f"Detected domain: **{detected}** · You can override this selection.")
        if st.button(
            "Generate dashboard blueprint",
            type="primary",
            use_container_width=True,
            disabled=st.session_state.df is None,
        ):
            chosen_domain = detected if domain == "Auto-detect" else domain
            with st.spinner("Profiling data and designing your dashboard..."):
                if st.session_state.get("ai_connection_verified") and st.session_state.get("ai_api_key"):
                    planner_agent = AutoPilotAgent(
                        provider=st.session_state.get("key_provider", "ChatGPT"),
                        api_key=st.session_state.ai_api_key,
                        model_name=st.session_state.get("ai_model_name"),
                    )
                    st.session_state.plan = planner_agent.create_plan(st.session_state.df, objective, chosen_domain)
                    if planner_agent.last_error:
                        st.warning(f"AI planning request failed; a local dashboard blueprint was generated instead. Details: {planner_agent.last_error[:500]}")
                    else:
                        st.info("Dashboard blueprint generated using your connected AI provider.")
                else:
                    st.session_state.plan = AutoPilotAgent().create_plan(st.session_state.df, objective, chosen_domain)
                    st.caption("Generated with the built-in local planner. Connect an AI provider in the AI Assistant tab for AI-assisted planning.")
                st.session_state.last_objective = objective
            st.success("Dashboard blueprint generated. Review the assumptions before using it.")

    if st.session_state.df is not None and st.session_state.plan is not None:
        plan = st.session_state.plan
        st.divider()
        st.markdown("### Dashboard preview")
        st.markdown(f"**{plan.get('title', 'Dashboard')}** · {plan.get('domain', 'General')}")
        st.write(plan.get("executive_summary", ""))
        kpis = plan.get("kpis", [])
        if kpis:
            metric_cols = st.columns(min(4, len(kpis)))
            for i, kpi in enumerate(kpis[:4]):
                metric_cols[i].metric(kpi.get("name", "KPI"), kpi.get("display_value", "Review"), kpi.get("description", ""))
        render_preview(st.session_state.df, plan)
        tabs = st.tabs(["Report pages", "DAX measures", "Design recommendations"])
        with tabs[0]:
            for pg in plan.get("pages", []):
                with st.expander(pg.get("name", "Report page"), expanded=True):
                    st.caption(pg.get("purpose", ""))
                    for visual in pg.get("visuals", []):
                        visual_fields = visual.get("fields", [])
                        if isinstance(visual_fields, str):
                            visual_fields = [visual_fields]
                        if not isinstance(visual_fields, (list, tuple)):
                            visual_fields = []
                        fields = ", ".join(str(item) for item in visual_fields) or "Select fields"
                        st.markdown(f"- **{visual.get('title', 'Visual')}** · {visual.get('type', 'Chart')} · `{fields}`")
        with tabs[1]:
            for measure in plan.get("measures", []):
                st.markdown(f"**{measure.get('name', 'Measure')}**")
                st.code(measure.get("expression", ""), language="dax")
                st.caption(measure.get("purpose", ""))
        with tabs[2]:
            for item in plan.get("design_guidance", []):
                st.markdown(f"- {item}")


elif page == "AI Assistant":
    st.subheader("AI Assistant")
    st.markdown(
        '<p class="section-note">Connect an AI model, then ask questions about your dataset, DAX measures, Power Query or report design.</p>',
        unsafe_allow_html=True,
    )

    # API key is held only in this active Streamlit session.
    if "ai_api_key" not in st.session_state:
        st.session_state.ai_api_key = ""
    if "ai_connection_verified" not in st.session_state:
        st.session_state.ai_connection_verified = False
    if "local_assistant_enabled" not in st.session_state:
        st.session_state.local_assistant_enabled = False

    with st.container(border=True):
        st.markdown("#### 01 · Connect your AI model")
        st.caption("Choose your provider and enter its API key. The key is held in the active Streamlit session and is not saved to project files.")
        provider = st.selectbox("Select AI provider", ["ChatGPT", "Gemini", "Claude"],
                                index=["ChatGPT", "Gemini", "Claude"].index(st.session_state.get("ai_provider", "ChatGPT")))
        previous_provider = st.session_state.get("key_provider")
        if previous_provider and previous_provider != provider:
            st.session_state.ai_api_key = ""
            st.session_state.ai_connection_verified = False
            st.session_state.messages = []
        st.session_state.ai_provider = provider
        key_env = {"ChatGPT": "OPENAI_API_KEY", "Gemini": "GEMINI_API_KEY", "Claude": "ANTHROPIC_API_KEY"}[provider]
        default_models = {
            "ChatGPT": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            "Gemini": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "Claude": os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
        }
        if previous_provider and previous_provider != provider:
            st.session_state.ai_model_name = default_models[provider]
        configured_key = os.getenv(key_env, "")
        try:
            configured_key = configured_key or str(st.secrets.get(key_env, ""))
        except Exception:
            pass
        with st.form("ai_connection_form", clear_on_submit=False):
            model_name = st.text_input(
                "Model name",
                value=st.session_state.get("ai_model_name", default_models[provider]),
                placeholder=default_models[provider],
                help="The exact model ID sent to the provider. The default is prefilled; change it only if your API account supports another model.",
            ).strip()
            entered_key = st.text_input(
                f"{provider} API key",
                value=st.session_state.get("ai_api_key", "") if st.session_state.get("ai_provider") == provider else "",
                type="password", placeholder=f"Paste your {provider} API key",
                help=f"Your {provider} key is used only for requests made in this app session.",
            )
            connect_clicked = st.form_submit_button("Connect and verify AI model", type="primary", use_container_width=True)
        if connect_clicked:
            candidate = entered_key.strip() or configured_key.strip()
            if not model_name:
                st.error("Enter a model name.")
                st.session_state.ai_connection_verified = False
            elif not candidate:
                st.error(f"Enter a {provider} API key or configure {key_env} in your deployment secrets.")
                st.session_state.ai_connection_verified = False
            else:
                with st.spinner(f"Verifying {provider} connection using {model_name}..."):
                    test_agent = AutoPilotAgent(provider=provider, api_key=candidate, model_name=model_name)
                    ok, detail = test_agent.test_connection()
                if ok:
                    st.session_state.ai_api_key = candidate
                    st.session_state.ai_provider = provider
                    st.session_state.key_provider = provider
                    st.session_state.ai_model_name = model_name
                    st.session_state.ai_connection_verified = True
                    st.session_state.local_assistant_enabled = False
                    st.success(f"{provider} connected successfully.")
                else:
                    st.session_state.ai_connection_verified = False
                    st.error(f"Connection could not be verified: {detail}")
        if st.session_state.ai_connection_verified:
            st.success(f"{st.session_state.ai_provider} · {st.session_state.get('ai_model_name', 'configured model')} is connected for this session.")
            if st.button("Disconnect AI model", key="disconnect_ai"):
                st.session_state.ai_api_key = ""
                st.session_state.ai_connection_verified = False
                st.session_state.messages = []
                st.rerun()
        else:
            st.caption("You can use Local Assistant without an API key. It includes built-in Power BI and data-analysis guidance.")
            if st.button("Continue with local assistant", use_container_width=True):
                st.session_state.local_assistant_enabled = True
                st.session_state.ai_api_key = ""
                st.session_state.ai_connection_verified = False
                st.rerun()

    if not st.session_state.ai_connection_verified and not st.session_state.local_assistant_enabled:
        st.info("Connect your selected AI model above, or choose Continue with local assistant to begin.")
    else:
        mode_label = f"Connected {st.session_state.get('key_provider', 'AI')} model" if st.session_state.ai_connection_verified else "Local assistant"
        st.caption(f"Assistant mode: {mode_label}")
        st.caption("Try: Explain star schema · Create a DAX measure · Write SQL for sales · Suggest patient KPIs · Explain Power Query ETL · How to publish a report?")
        if st.session_state.df is None:
            st.info("No dataset is loaded. You can still ask general Power BI, DAX, SQL, modelling, ETL and reporting questions. Upload a dataset in Dashboard Studio for dataset-specific answers.")
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
        question = st.chat_input("Ask a question about DAX, data or dashboard design...")
        if question:
            st.session_state.messages.append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("Preparing your answer..."):
                    api_key = st.session_state.ai_api_key if st.session_state.ai_connection_verified else None
                    provider_name = st.session_state.get("ai_provider", "ChatGPT")
                    answer = AutoPilotAgent(
                        provider=provider_name,
                        api_key=api_key,
                        model_name=st.session_state.get("ai_model_name"),
                    ).answer_question(
                        st.session_state.df, question, st.session_state.plan
                    )
                st.markdown(answer)
            st.session_state.messages.append({"role": "assistant", "content": answer})

elif page == "Data Quality":
    st.subheader("Data Quality")
    st.markdown('<p class="section-note">Inspect completeness, duplicates, column types and potential data-quality risks.</p>', unsafe_allow_html=True)
    if st.session_state.df is None:
        st.info("Upload a dataset in Dashboard Studio first.")
    else:
        profile = profile_dataframe(st.session_state.df)
        a, b, c, d = st.columns(4)
        a.metric("Rows", f"{profile['row_count']:,}")
        b.metric("Columns", profile["column_count"])
        c.metric("Duplicate rows", profile["duplicate_rows"])
        d.metric("Missing cells", profile["missing_cells"])
        st.markdown("### Column-level profile")
        column_profile = pd.DataFrame(profile["columns"])
        st.dataframe(column_profile, use_container_width=True, hide_index=True)
        unclassified = column_profile.loc[column_profile["Business role"] == "Other", "Column"].tolist()
        if unclassified:
            st.warning(
                "Some fields could not be confidently assigned a business role. "
                "Please review these columns and map them to the correct business meaning: "
                + ", ".join(f"`{name}`" for name in unclassified)
            )
        else:
            st.success("All columns were assigned a recognized business-role pattern. Confirm the mapping with your business definitions.")
        st.markdown("### Data-quality observations")
        for item in profile["observations"]:
            st.markdown(f"- {item}")

elif page == "Power BI Export":
    st.subheader("Power BI Export")
    st.markdown('<p class="section-note">Download the suggested DAX measures for your reviewed dashboard plan.</p>', unsafe_allow_html=True)
    if st.session_state.df is None:
        st.info("Upload a dataset in Dashboard Studio first.")
    elif st.session_state.plan is None:
        st.warning("Generate a dashboard blueprint before exporting DAX.")
    else:
        dax_text = build_dax_pack(st.session_state.df, st.session_state.plan)
        st.markdown("#### Suggested DAX measures")
        st.code(dax_text, language="dax")
        safe_name = Path(st.session_state.source_name or "dataset").stem.replace(" ", "_")
        st.download_button(
            "Download suggested DAX (.dax)",
            data=dax_text.encode("utf-8"),
            file_name=f"{safe_name}_suggested_measures.dax",
            mime="text/plain",
            type="primary",
            use_container_width=True,
        )
        st.caption("DAX is generated as a starting point. Confirm table names, column semantics, row grain and business definitions in Power BI Desktop before using it.")
        st.divider()
        st.markdown("#### Native Power BI file")
        st.button("Download Power BI file (.pbix) · Coming soon", disabled=True, use_container_width=True)
        st.caption("Native PBIX export is not available in this build. It will be enabled after local Power BI Desktop authoring and report validation are integrated.")


else:
    st.subheader("About")
    st.markdown("""
### AI-Powered BI Assistant
**From Raw Data to Intelligent Decisions.**

A portfolio project that demonstrates a practical Power BI development workflow: understanding source data, identifying business fields, planning KPIs and reports, checking data quality, and preparing DAX for Power BI Desktop.

**Key capabilities**
- Automated dataset profiling and business-field identification
- Dashboard and KPI planning for sales, commercial, healthcare and patient analytics
- AI or local assistance for DAX, SQL, Power Query, data modelling and reporting
- Data-quality checks and downloadable DAX measures

**Developer:** Sampada Swami

**Important:** This application creates a dashboard blueprint and DAX starter measures. Validate all business definitions and DAX in Power BI Desktop. Native `.pbix` generation is not yet supported.
""")
