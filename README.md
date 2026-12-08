# AI-Powered BI Assistant

**From Raw Data to Intelligent Decisions.**

A Streamlit portfolio application demonstrating a practical Power BI development workflow: data profiling, business-field identification, dashboard/KPI planning, data-quality checks, AI/local Power BI guidance, and DAX starter export.

## Features
- Upload CSV and Excel datasets.
- Identify likely date, identifier, revenue, quantity, cost, profit, status and segment fields.
- Generate dashboard page, KPI, visual and DAX recommendations.
- Ask questions using ChatGPT, Gemini or Claude with your own API key.
- Use the built-in Local Assistant without an API key for common Power BI, DAX, SQL, Power Query/ETL, modelling, sales and healthcare analytics questions.
- Review data-quality observations and download suggested DAX.
- PBIX download is shown as coming soon; native PBIX generation is not implemented.

## Run locally
```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

## AI provider setup
In the AI Assistant tab, choose ChatGPT, Gemini or Claude. The **Model name** field appears before the API key field and is prefilled with a default model ID. Confirm or edit it, enter the matching API key, and select **Connect and verify AI model**.

Default model IDs:
- ChatGPT: `gpt-4.1-mini`
- Gemini: `gemini-3.5-flash-lite` (uses the Gemini Interactions API at `v1beta`)
- Claude: `claude-haiku-5-5`

Environment variable names:
- ChatGPT: `OPENAI_API_KEY` and optional `OPENAI_MODEL`
- Gemini: `GEMINI_API_KEY` and optional `GEMINI_MODEL`
- Claude: `ANTHROPIC_API_KEY` and optional `CLAUDE_MODEL`

The model name entered in the app takes priority over the environment default for that session. Gemini calls use the official Interactions endpoint with the API key sent in the `x-goog-api-key` header.

You can alternatively add the relevant key to a local `.env` file (copy `.env.example` to `.env`). Never commit `.env` or publish API keys. Local Assistant works without an API key.

## Deploy on Streamlit Community Cloud
1. Push this project to a GitHub repository.
2. Open Streamlit Community Cloud and create a new app from that repository.
3. Set the main file path to `app.py`.
4. Deploy. Streamlit installs packages from `requirements.txt`.
5. For server-side keys, open the app's **Settings → Secrets** and add only the provider key you need, for example:
   ```toml
   OPENAI_API_KEY = "your-key"
   GEMINI_API_KEY = "your-key"
   ANTHROPIC_API_KEY = "your-key"
   ```
6. Reboot the app after changing secrets.

Users may also enter their own key in the AI Assistant tab. Keys entered in the UI are kept in the active Streamlit session and are not written to the repository. For a public deployment, consider authentication, usage limits, privacy notices and provider billing controls before sharing the app.

## Important validation notes
- AI-generated plans and DAX are suggestions, not certified business logic. Validate the dataset grain, relationships, filters, KPI definitions and DAX results in Power BI Desktop.
- Healthcare/patient datasets may contain sensitive information. Use synthetic or approved de-identified data, apply access controls and follow your organization's privacy policies.
- The application currently generates a dashboard blueprint and `.dax` export, not a native `.pbix` file.


## AI connection troubleshooting
The connection check now sends a tiny text-generation request to the selected provider's actual chat endpoint. A successful connection therefore verifies more than just whether the API key can list models. If a later chat request fails, the app shows the provider's error diagnostic instead of hiding the cause. Common causes include an invalid/retired model ID, insufficient API credits, a restricted API key, provider rate limits, or network/firewall restrictions. You can override model IDs using `OPENAI_MODEL`, `GEMINI_MODEL`, or `CLAUDE_MODEL` in `.env` or Streamlit secrets.

The Dashboard Studio preview validates AI-returned column references against the uploaded dataset. If a provider returns a list or an unknown field where one column is expected, the app selects a valid detected column or safely omits that visual field.


## Before making the app public
- Keep API keys in Streamlit **Settings → Secrets** or local `.env`; never hard-code them or commit `.env`.
- Add usage limits and authentication if the app is shared publicly. Users entering their own API keys can incur provider charges.
- Use synthetic/de-identified healthcare data. Do not upload patient-identifiable information unless your organization has approved the hosting and processing arrangement.
- Check the provider's model availability, rate limits and billing for the API project attached to the key. A successful connection test confirms one short text-generation request, not unlimited quota.
- Add a `packages.txt` only if you introduce operating-system dependencies. This project currently uses Python packages listed in `requirements.txt`.
- For reliable deployment, pin tested dependency versions after validating the app in your target Streamlit Cloud environment.
