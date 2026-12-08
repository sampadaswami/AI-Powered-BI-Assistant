import json
import os
from bi_autopilot.core.planner import build_dashboard_plan
from bi_autopilot.core.profiler import profile_dataframe, infer_domain, detect_date_column
from bi_autopilot.core.dax import build_dax_pack, explain_dax_basics

class AutoPilotAgent:
    """Multi-provider AI assistant with a Power BI-focused local knowledge fallback."""
    def __init__(self, provider="ChatGPT", api_key=None, model_name=None):
        self.provider = provider
        self.api_key = (api_key or "").strip()
        self.client = None
        self.model = None
        self.last_error = None
        if not self.api_key:
            return
        try:
            if provider == "ChatGPT":
                from openai import OpenAI
                self.client = OpenAI(api_key=self.api_key)
                self.model = model_name or os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
            elif provider == "Gemini":
                # Gemini text requests use the Interactions API on v1beta via stdlib HTTPS.
                self.model = model_name or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
            elif provider == "Claude":
                import anthropic
                self.client = anthropic.Anthropic(api_key=self.api_key)
                self.model = model_name or os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")
        except Exception:
            self.client = None

    def _gemini_interaction(self, prompt):
        """Call Gemini's Interactions API on v1beta using the standard API-key header."""
        import urllib.request
        import urllib.error

        url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        payload = json.dumps({"model": self.model, "input": prompt}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.dumps(json.loads(body), ensure_ascii=False)
            except Exception:
                detail = body
            raise RuntimeError(f"Gemini Interactions API HTTP {exc.code}: {detail[:700]}") from exc

        # The API may expose a convenience output_text or structured model_output steps.
        output_text = data.get("output_text")
        if output_text:
            return output_text
        collected = []
        for step in data.get("steps", []) or []:
            if step.get("type") != "model_output":
                continue
            for item in step.get("content", []) or []:
                if item.get("type") == "text" and item.get("text"):
                    collected.append(item["text"])
        if collected:
            return "\n".join(collected)
        raise RuntimeError("Gemini Interactions API returned no text output. Check the selected model and API response.")

    def _safe_error(self, exc):
        message = f"{type(exc).__name__}: {exc}"
        if self.api_key:
            message = message.replace(self.api_key, "[API KEY HIDDEN]")
        return message[:900]

    def test_connection(self):
        """Verify the same text-generation endpoint that the chat uses."""
        if not self.client and not (self.provider == "Gemini" and self.api_key):
            return False, (
                f"{self.provider} SDK could not be initialized. Install the requirements and "
                "check that the selected provider's SDK is available."
            )
        try:
            if self.provider == "ChatGPT":
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": "Reply with OK."}],
                    max_tokens=8,
                )
                if not response.choices:
                    raise RuntimeError("The API returned no completion choices.")
            elif self.provider == "Gemini":
                response_text = self._gemini_interaction("Reply with OK.")
                if not response_text:
                    raise RuntimeError("The API returned an empty response.")
            elif self.provider == "Claude":
                response = self.client.messages.create(
                    model=self.model, max_tokens=8,
                    messages=[{"role": "user", "content": "Reply with OK."}],
                )
                if not getattr(response, "content", None):
                    raise RuntimeError("The API returned an empty response.")
            else:
                return False, f"Unsupported provider: {self.provider}"
            self.last_error = None
            return True, f"{self.provider} text-generation endpoint is working (model: {self.model})."
        except Exception as exc:
            self.last_error = self._safe_error(exc)
            return False, self.last_error[:900]

    def _ask(self, system, user):
        if not self.client and not (self.provider == "Gemini" and self.api_key):
            self.last_error = "No initialized AI client. Check provider selection, SDK installation and API key."
            return None
        try:
            self.last_error = None
            prompt = system + "\n\nContext and user request:\n" + user
            if self.provider == "ChatGPT":
                response = self.client.chat.completions.create(
                    model=self.model, temperature=0.2,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                )
                return response.choices[0].message.content
            if self.provider == "Gemini":
                return self._gemini_interaction(prompt)
            if self.provider == "Claude":
                response = self.client.messages.create(model=self.model, max_tokens=1400, temperature=0.2,
                    system=system, messages=[{"role": "user", "content": user}])
                return "\n".join(block.text for block in response.content if getattr(block, "text", None))
        except Exception as exc:
            self.last_error = self._safe_error(exc)
            return None
        self.last_error = f"No response was returned by {self.provider}."
        return None

    @staticmethod
    def _normalize_plan_fields(plan, df):
        """Normalize AI-returned field references to actual dataset column names."""
        if not isinstance(plan, dict):
            return plan
        fields = plan.get("detected_fields")
        if not isinstance(fields, dict):
            fields = {}
            plan["detected_fields"] = fields

        def as_candidates(value):
            if isinstance(value, (list, tuple, set)):
                return [str(item) for item in value]
            return [] if value is None else [str(value)]

        valid_columns = {str(column) for column in df.columns}
        for key in ("category", "date", "identifier", "sales", "profit", "volume", "cost"):
            fields[key] = next(
                (item for item in as_candidates(fields.get(key)) if item in valid_columns), None
            )
        numeric_columns = {str(column) for column in df.select_dtypes(include="number").columns}
        fields["numeric"] = [
            item for item in as_candidates(fields.get("numeric")) if item in numeric_columns
        ] or list(numeric_columns)

        for page in plan.get("pages", []):
            if not isinstance(page, dict):
                continue
            for visual in page.get("visuals", []):
                if not isinstance(visual, dict):
                    continue
                visual_fields = visual.get("fields", [])
                if isinstance(visual_fields, str):
                    visual_fields = [visual_fields]
                if not isinstance(visual_fields, (list, tuple)):
                    visual_fields = []
                visual["fields"] = [str(item) for item in visual_fields if str(item) in valid_columns]
        return plan

    def create_plan(self, df, prompt, domain="General"):
        fallback = build_dashboard_plan(df, prompt, domain or infer_domain(df))
        context = {"profile": profile_dataframe(df), "request": prompt, "domain": domain, "fallback_plan": fallback}
        result = self._ask(
            "You are a senior Power BI developer and healthcare/commercial analytics consultant. "
            "Return valid JSON only. Use only supplied columns; do not invent fields or metrics. "
            "Preserve keys title,domain,executive_summary,business_objective,detected_fields,kpis,pages,measures,design_guidance. "
            "Use table name Data in DAX. Prioritize sales, product, patient, operational and business KPIs when supported by the data.",
            json.dumps(context, default=str),
        )
        if result:
            try:
                parsed = json.loads(result)
                if isinstance(parsed, dict) and parsed.get("pages") and parsed.get("measures"):
                    for key, value in fallback.items():
                        parsed.setdefault(key, value)
                    return self._normalize_plan_fields(parsed, df)
            except (ValueError, TypeError) as exc:
                self.last_error = f"AI returned an invalid dashboard-plan response: {type(exc).__name__}: {exc}"
        elif self.client and not self.last_error:
            self.last_error = f"{self.provider} returned an empty dashboard-plan response."
        return fallback

    def _local_answer(self, df, question, plan=None):
        q = question.lower()
        if df is None:
            if any(k in q for k in ["dax", "measure", "calculated column", "time intelligence"]):
                return ("**DAX guidance**\n\nDAX (Data Analysis Expressions) is used in Power BI for measures, calculated columns and calculated tables. "
                        "Create measures from Modeling → New measure. Example:\n\n```dax\nTotal Sales = SUM(Sales[SalesAmount])\n```\n"
                        "Replace the table and column names with your actual model fields. Use measures for dynamic aggregations and validate filter context.")
            if any(k in q for k in ["sql", "select", "join", "database"]):
                return ("**SQL guidance**\n\nSQL retrieves and transforms relational data. Example:\n\n```sql\nSELECT product, SUM(sales_amount) AS total_sales\n"
                        "FROM sales\nGROUP BY product\nORDER BY total_sales DESC;\n```\nValidate join keys and row counts to avoid duplicated totals.")
            if any(k in q for k in ["power query", "etl", "clean", "transform"]):
                return ("**Power Query / ETL workflow**\n\n1. Connect to approved sources.\n2. Set data types and locale.\n"
                        "3. Remove or flag errors and duplicates using business keys.\n4. Handle nulls according to business rules.\n"
                        "5. Merge or append only after checking keys and grain.\n6. Validate row counts and totals, then Close & Apply.")
            if any(k in q for k in ["star schema", "model", "relationship", "modelling", "modeling"]):
                return ("**Power BI data modelling**\n\nUse a star schema: fact tables contain events/transactions at a defined grain; "
                        "dimension tables describe Date, Product, Customer/Patient, Territory or Provider. Prefer one-to-many relationships "
                        "from dimensions to facts, single-direction filtering, unique dimension keys and a dedicated Date table.")
            if any(k in q for k in ["patient", "healthcare", "pharma", "sales", "commercial", "kpi"]):
                return ("**Business and healthcare analytics**\n\nUseful KPI examples, where supported by approved data: sales revenue, units sold, "
                        "product/brand contribution, territory performance, distinct patient count, visits, admissions, appointment completion, "
                        "and data completeness. Define each KPI with stakeholders and protect patient-identifiable information.")
            if any(k in q for k in ["publish", "refresh", "workspace", "power bi service"]):
                return ("**Power BI Service checklist**\n\n1. Publish the validated report to the correct workspace.\n"
                        "2. Configure data credentials and gateway if required.\n3. Set and test scheduled refresh.\n"
                        "4. Apply workspace roles and report permissions.\n5. Test row-level security.\n6. Document ownership and refresh support.")
            return ("I’m the built-in Power BI local assistant. I can help with DAX, SQL, Power Query/ETL, star schema and relationships, "
                    "sales and patient analytics, KPI design, data quality, report performance, Power BI Service, refresh and access control. "
                    "Ask a specific question or upload a dataset in Dashboard Studio for data-specific analysis.")
        columns = [str(c) for c in df.columns]
        numeric = [str(c) for c in df.select_dtypes(include="number").columns]
        date_col = detect_date_column(df)
        profile = profile_dataframe(df)
        dax_pack = build_dax_pack(df, plan)
        if any(k in q for k in ["what is dax", "how to create dax", "create dax", "dax formula", "new measure"]):
            return explain_dax_basics() + "\n\n**Measures suggested for this dataset:**\n```dax\n" + dax_pack + "```"
        if "power query" in q or "m code" in q or "clean data" in q or "data cleaning" in q or "etl" in q:
            return ("**Power Query / ETL workflow**\n\n1. Connect to the source (Excel, CSV, SQL or approved system).\n"
                "2. Set correct data types and locale for dates/currency.\n3. Remove or flag errors and duplicates using a business key.\n"
                "4. Handle nulls deliberately; do not replace missing values blindly.\n5. Standardize product, territory, patient status and category labels.\n"
                "6. Merge or append sources only after confirming keys and row grain.\n7. Validate row counts and totals, then Close & Apply.\n\n"
                "**Fields detected:** " + ", ".join(columns))
        if any(k in q for k in ["column", "field", "dataset schema", "data types"]):
            lines = [f"- **{x['Column']}** — {x['Detected type']}; role: {x['Business role']}; "
                     f"{x['Unique']} unique; {x['Missing']} missing; samples: {x['Sample values']}" for x in profile["columns"]]
            return "**Dataset field dictionary**\n\n" + "\n".join(lines)
        if "sql" in q or "query" in q and "power query" not in q:
            return ("**SQL analysis starter**\n\nUse SELECT to retrieve required fields, WHERE to filter, GROUP BY to aggregate, "
                "JOIN to combine tables and HAVING to filter aggregated results. Example:\n\n"
                "```sql\nSELECT product, SUM(sales) AS total_sales\nFROM sales_table\nGROUP BY product\nORDER BY total_sales DESC;\n```\n"
                "Replace table/column names with the actual names in your database. Validate joins to avoid duplicated totals.")
        if any(k in q for k in ["star schema", "data model", "relationship", "modeling", "modelling"]):
            return ("**Power BI data modelling guidance**\n\n- Identify the grain of each fact table (one row per order line, patient visit, prescription, etc.).\n"
                "- Build a star schema with fact tables in the centre and dimensions such as Date, Product, Customer/Patient, Territory and Provider around them.\n"
                "- Prefer one-to-many, single-direction relationships from dimensions to facts.\n"
                "- Use surrogate keys where appropriate and resolve duplicate dimension keys.\n"
                "- Create and mark a dedicated Date table; use it for time intelligence.\n"
                "- Avoid many-to-many relationships unless the business case requires a bridge table.\n\n"
                f"Current dataset fields: {', '.join(columns)}")
        if "publish" in q or "power bi service" in q or "refresh" in q or "workspace" in q:
            return ("**Power BI Service publishing checklist**\n\n1. Publish the validated PBIX from Power BI Desktop to the correct workspace.\n"
                "2. Configure credentials and gateway for on-premises sources if required.\n"
                "3. Configure scheduled refresh and verify refresh history.\n"
                "4. Assign workspace roles and report/app permissions using least privilege.\n"
                "5. Test RLS as representative users before sharing.\n"
                "6. Document the dataset owner, refresh schedule and support contact.")
        if any(k in q for k in ["performance", "optimize", "slow", "optimization"]):
            return ("**Power BI performance checklist**\n\n- Use a star schema and remove unused columns/rows.\n"
                "- Prefer measures over calculated columns when suitable.\n- Reduce high-cardinality fields and unnecessary bi-directional relationships.\n"
                "- Use Performance Analyzer to identify slow visuals.\n- Optimize DAX iterators and filter context; avoid expensive row-by-row logic when simpler aggregations work.\n"
                "- Check Power Query folding for large sources and use incremental refresh when justified.")
        if any(k in q for k in ["patient", "pharma", "pharmaceutical", "healthcare", "medical"]):
            return ("**Healthcare / pharmaceutical analytics guidance**\n\nPotential measures, only where matching fields exist:\n"
                "- Patient volume: distinct patient count, new vs returning patients.\n- Service delivery: visits, admissions, appointment completion and wait time.\n"
                "- Commercial: sales/revenue, units, product/brand performance and territory contribution.\n"
                "- Quality: missing clinical fields, duplicate patient/visit identifiers and status/outcome completeness.\n"
                "- Trend: monthly patient, prescription, product or sales movement.\n\n"
                "Protect patient-identifiable and clinical data. Apply access controls, aggregation and organizational privacy rules. "
                "Do not interpret clinical outcomes as medical advice.")
        if "measure" in q or "dax" in q or "formula" in q:
            return ("**Suggested DAX measures based on detected columns**\n\n"
                "In Power BI Desktop choose Modeling → New measure, then paste and validate:\n\n```dax\n" + dax_pack + "```\n"
                "The sample table name is 'Data'. Replace it with your model table name and confirm each metric's business meaning.")
        if any(k in q for k in ["dashboard", "visual", "chart", "report", "recommend", "kpi"]):
            p = plan or build_dashboard_plan(df, question, infer_domain(df))
            out = ["**Dashboard recommendations based on the uploaded data:**", p.get("executive_summary", "")]
            for pg in p.get("pages", []):
                out.append(f"\n**{pg.get('name')}** — {pg.get('purpose','')}")
                for v in pg.get("visuals", []):
                    out.append(f"- {v.get('title')} ({v.get('type')}); fields: {', '.join(v.get('fields', [])) or 'choose a suitable field'}")
            return "\n".join(out)
        if any(k in q for k in ["explain", "help", "how do", "what is", "calculate"]):
            return ("I can help with Power BI, DAX, SQL, data modelling, Power Query/ETL, dashboard design, "
                "KPI definitions, healthcare/patient analytics, sales/commercial analytics, publishing and performance.\n\n"
                f"**Dataset:** {len(df):,} rows × {len(columns)} columns. **Detected domain:** {profile['inferred_domain']}.\n"
                "**Detected fields:** " + ", ".join(columns) +
                "\n\nAsk a specific question, e.g. 'Create DAX for total sales', 'Explain star schema', "
                "'Suggest patient analytics KPIs', or 'How do I publish and schedule refresh?'.")
        return (f"**Dataset summary:** {len(df):,} rows × {len(columns)} columns. Domain: {profile['inferred_domain']}.\n\n"
            "**Available fields:** " + ", ".join(columns) +
            "\n\nI can answer Power BI development questions on DAX, SQL, modelling, ETL, KPI design, "
            "sales analytics, patient analytics, performance and Power BI Service.")

    def answer_question(self, df, question, plan=None):
        local = self._local_answer(df, question, plan)
        context = {"question": question, "profile": profile_dataframe(df) if df is not None else None,
                   "dashboard_plan": plan, "local_reference_answer": local}
        result = self._ask(
            "You are an experienced Power BI developer and data analyst, with a focus on healthcare, pharmaceutical "
            "and commercial analytics. Answer clearly and practically. Use only actual dataset columns. "
            "For DAX, state assumptions and use table name Data unless told otherwise. Explain SQL, star schema, "
            "Power Query ETL, validation, performance, RLS, refresh and publishing when asked. Never claim to execute Power BI actions.",
            json.dumps(context, default=str),
        )
        if result and result.strip():
            return result
        suffix = "\n\n_Local assistant mode is active. This answer uses built-in Power BI guidance and the uploaded dataset profile._"
        if self.client:
            reason = self.last_error or "No response was returned."
            suffix = (
                "\n\n**AI provider request failed.** The built-in local answer is shown instead. "
                f"\n\n**Provider diagnostic:** `{reason[:700]}` "
                "\n\nCheck the model name, API billing/credits, account permissions, network access and provider rate limits."
            )
        return local + suffix
