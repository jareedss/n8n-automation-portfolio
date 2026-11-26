# n8n Automation Portfolio

Automation workflows built with **n8n**, **Python/JavaScript** and **LLM APIs**. Each project ships with documentation, error handling and setup instructions.

## Projects

| # | Project | What it does | Stack |
| --- | --- | --- | --- |
| 01 | [Daily Shop Digest](flows/01-daily-shop-digest) | Reads Etsy shop stats daily, stores the history in Google Sheets, compares with the previous day and sends an AI-written summary to Telegram | n8n · Etsy API · Claude API · Google Sheets · Telegram |
| 02 | [Inbound Message Triage](flows/02-inbound-message-triage) | Classifies contact-form messages (intent, urgency, sentiment) with an LLM, validates the output in code, logs every message, alerts on urgent or doubtful ones and drafts replies for human review. Includes a 24-case bilingual evaluation | n8n · Claude API · Google Sheets · Telegram |
| 00 | [Error Alert](flows/00-error-alert) | Reusable error workflow that notifies me on Telegram with the failing node and error message | n8n · Telegram |

More workflows will be added here.

## How the projects are built

- **Real problems:** flow 01 runs against my own Etsy shop. Flow 02 is a prototype for a fictional dental clinic and uses synthetic data only; its README says so.
- **The LLM writes, code decides:** metrics and routing are computed in code, and model output is validated before it is used.
- **Measured, not assumed:** classifiers are tested against a labelled set, and each README states the limitations of that test.
- **Reliable by design:** idempotent writes, retries, fallbacks and an error-alert workflow.
- **Secrets never in the repo:** credentials live in n8n and a git-ignored `.env`. Workflows are exported with placeholders by [`scripts/sanitize_workflow.py`](scripts/sanitize_workflow.py).
- **Documented:** each project has a README with a diagram, design decisions and setup steps.

## About me

Physics student at the Universidad de La Laguna, building an online business of digital products and automating it with n8n, Python and LLMs. Looking for a junior role in AI and automation.

- [LinkedIn](https://www.linkedin.com/in/jareedss)
- Email: [jaredss268@gmail.com](mailto:jaredss268@gmail.com)