# 02 · Inbound Message Triage

LLM-assisted triage for a clinic contact form, built with n8n. The model classifies each message and drafts a reply; code validates the output and decides the routing; a person reviews every draft. Nothing is ever sent to the patient automatically.

**Status:** working prototype on synthetic data (a fictional "Demo Dental Clinic"). There is no real clinic, patient or message behind it, and it is run in test mode rather than deployed. Built and tested on self-hosted n8n 2.48.4 (Docker) with `claude-haiku-5-5`.

![Telegram alert for an urgent message](docs/telegram-alert.png)

## The problem

A small clinic receives contact-form messages: appointment requests, price questions, complaints, emergencies and spam. Someone reads each one, judges how urgent it is and writes a reply from scratch.

| | Assumed current process | With this workflow |
|---|---|---|
| Sorting | A person reads every message | Each message is logged with language, intent, urgency and sentiment |
| Urgent cases | Found when someone reaches that message | Telegram alert when the form is submitted |
| Replies | Written from scratch | A draft in the sender's language, ready for review and never sent |
| Doubtful cases | Handled like any other | Flagged for manual review (low confidence, invalid output, API error) |
| Spam | Read, then discarded | Labelled `spam_other`, no draft |

The "assumed current process" column describes a typical small-clinic setup. I did not observe it anywhere.

## What enters, who decides, what leaves

| Stage | What happens |
|---|---|
| **In** | Name, email and free-text message from a public form. Treated as untrusted input. |
| **AI decides** | Language, intent, urgency, sentiment, a confidence score, a one-line summary and a draft reply. |
| **Code decides** | Whether the output is valid, which status the message gets, and whether an alert is sent. |
| **A person reviews** | Every draft (nothing is sent), every message flagged `manual_review`, and every urgent alert. |
| **Out** | One row per message in Google Sheets, plus a Telegram alert for urgent or doubtful messages. Never a message to the patient. |

## How it works

### `02-inbound-triage`: form to log and alert

```mermaid
flowchart LR
  A["Contact form<br/>(n8n Form Trigger)"] --> B["Prepare input"]
  B --> C[["Classify message<br/>(sub-workflow)"]]
  C --> D["Log to Sheets<br/>(inbox_log)"]
  C --> E{"Urgent or<br/>needs review?"}
  E -- yes --> F["Format alert"] --> G["Telegram alert"]
  E -- no --> H["No alert"]
```

### `02-classify-message`: the classifier (shared sub-workflow)

```mermaid
flowchart TD
  T1["Executed by another workflow"] --> R["Build request<br/>(system prompt + message)"]
  T2["Manual trigger<br/>(5 test messages)"] --> R
  R --> Q{"Message empty or<br/>under 10 characters?"}
  Q -- yes --> X["Empty result<br/>status: rejected_empty"]
  Q -- no --> L["Claude API<br/>3 tries, continue on error"]
  L --> V["Validate and format"]
  V --> M["Collect results"]
  X --> M
```

The live flow and the evaluation call the same sub-workflow, so the numbers below describe the classifier that actually runs.

### Output schema

The model must return one JSON object:

| Field | Values |
|---|---|
| `language` | `es`, `en` |
| `intent` | `book_appointment`, `reschedule_cancel`, `pricing_insurance`, `treatment_question`, `complaint`, `spam_other` |
| `urgency` | `high`, `medium`, `low` |
| `sentiment` | `positive`, `neutral`, `negative` |
| `confidence` | number from 0 to 1 |
| `summary` | one sentence in English, at most 20 words |
| `draft_reply` | in the sender's language, at most 90 words, empty for spam |

### Routing rules (decided in code, not by the model)

| Case | `status` | Telegram alert |
|---|---|---|
| Valid output, confidence of 0.7 or more | `pending_review` | Only if urgency is `high` |
| Confidence below 0.7 | `manual_review` (`low_confidence`) | Yes |
| Invalid JSON, invalid values, truncated or empty response, API error | `manual_review` | Yes |
| Message empty or under 10 characters | `rejected_empty` | No, and no API call is made |

## Design decisions

- **The model classifies and drafts; code routes.** The alert rule is `urgency == high OR status == manual_review` in an `If` node, so it can be read and tested without trusting the model.
- **Output is validated before it is used.** The parser reads the `text` blocks by type, strips code fences, checks every field against its allowed values and the confidence range, and sends anything else to manual review with an `error_note`.
- **Human in the loop.** Drafts use placeholders such as `[CLINIC_PHONE]` and `[PRICE]` instead of invented data. The prompt forbids diagnoses, medical advice, confirming bookings and promising same-day care. Urgent drafts tell the person to call the clinic and to contact emergency services if symptoms are severe.
- **Prompt injection is treated as a normal case.** The message is wrapped in `<message>` tags and the prompt says to treat it as data. One of the evaluation cases (E24) and one of the test messages try to override the rules; both were classified as `spam_other`.
- **Failures are handled inside the flow.** The Claude call retries 3 times and then continues, so an API error becomes a `manual_review` row instead of a stopped workflow. The separate error-alert workflow in this repo only fires for automatic executions, so it would not catch failures in a manual demo run.
- **Telegram messages are sent as HTML with escaped text.** The first version used Markdown and Telegram read the underscores in values such as `book_appointment` as italics.

### Problems found while testing

- **Thinking blocks and token limits.** For some messages the model returns a `thinking` block before the text, and that reasoning counts against `max_tokens`. The first version read `content[0]` and used a limit of 700, so a valid urgent message was sent to manual review with an empty response. The fix reads blocks by type, raises the limit to 2000 and reports `llm_truncated_max_tokens` when a response is cut off. The validator did its job in the meantime: it sent the unusable response to a human instead of guessing.
- **No `temperature` control.** This model rejects the `temperature` parameter, so outputs can vary between runs. The evaluation was run twice for that reason (see below).
- **n8n 2.x publishing.** Saving a workflow does not update the version that other workflows call. The classifier sub-workflow has to be saved and published again after every change.

## Evaluation

`02-eval` reads a labelled set from Google Sheets, sends **only the message text** to the same classifier, joins the output to the labels by case ID and writes per-case results and a summary row.

**Dataset:** 24 synthetic messages (12 Spanish, 12 English), 4 for each of the 6 intents plus a few deliberately ambiguous cases, with 5 high-urgency cases. The labels were first drafted with an LLM and then reviewed by me; I changed one (E13). Files: [`data/eval_set.csv`](data/eval_set.csv) and [`data/eval_results.csv`](data/eval_results.csv).

| Metric | Run 1 | Run 2 |
|---|---|---|
| Intent accuracy | 23/24 (95.8%) | 23/24 (95.8%) |
| Urgency accuracy | 24/24 (100%) | 24/24 (100%) |
| High-urgency recall | 5/5 | 5/5 |
| Cases sent to manual review | 2/24 | 2/24 |

![Evaluation summary](docs/eval-summary.png)

**What the two runs show**

- Both runs missed one intent. In run 2 it was E16 (bleeding gums, "what should I do?"): the model chose `book_appointment` and I labelled `treatment_question`. Urgency was still `high`, so the alert would have fired. The boundary between a question about symptoms and a request to be seen is where the labels and the model disagree most. The per-case rows of both runs are in `data/eval_results.csv`.
- The labels were stable, but the confidence score was not. E20 scored 0.65 in run 1 (manual review) and 0.85 in run 2. In run 2 the borderline cases were E03 and E24. Both runs sent 2 of 24 cases to manual review, but not the same two.
- No urgent case was silently dropped: E03 and E20 are urgent and landed in manual review in one run each, and manual review also triggers the Telegram alert.

**How the metrics are counted.** Accuracy uses the model's prediction even when low confidence routes the case to manual review. Manual-review rate is reported separately. An API error would count as a miss; none occurred.

### Limitations of this evaluation

- **Small sample.** With 5 high-urgency cases, a recall of 5/5 is statistically compatible with a true recall as low as roughly 48% (95% confidence interval). It says the approach works on this set, not that it is reliable.
- **Labels are not independent.** They were drafted by a model from the same family as the classifier, and I changed only 1 of 24, so agreement is probably higher than it would be with independently written labels.
- **Synthetic messages.** They are tidier than what real patients write.
- **Only classification was measured.** The quality of the draft replies was not evaluated.
- **No tuning on this set.** The prompt was not changed after seeing the results, but with only two runs and 24 cases the results are a first measurement, not a benchmark.

## Illustrative business case

This is a model with stated assumptions, not a measurement. Replace the inputs with the clinic's own numbers.

| Assumption (not measured) | Value |
|---|---|
| Messages per working day | 30 |
| Working days per month | 21 |
| Minutes to read, classify and draft a reply by hand | 4 |
| Minutes to review an AI draft and send it | 1.5 |
| Share of messages that still need full manual handling | 10% |

| | Minutes per day |
|---|---|
| Manual process: 30 × 4 | 120 |
| With triage: 27 × 1.5 + 3 × 4 | 52.5 |
| Saved | 67.5 (about 56%), roughly 24 hours per month |

The 10% share is rounded up from the 8.3% manual-review rate in the evaluation, which comes from too few synthetic messages to rely on.

**KPIs to track in a real deployment**

- Recall on urgent messages, from a weekly audit of a random sample checked by a person.
- Share of messages sent to manual review.
- Time from submission to first human response for urgent messages.
- Share of drafts sent unchanged, edited or discarded.
- Disagreements between the model and the reviewer, by intent.

## Setup

**Requirements:** n8n 2.x (self-hosted or cloud), a Google account, an Anthropic API key from the Claude Console, and a Telegram bot with your chat ID.

1. **Create the Google Sheet** `Inbound Triage Demo` with four tabs and these headers in row 1:

   ```text
   inbox_log:     message_id,received_at,name,email,message,language,intent,urgency,sentiment,confidence,summary,draft_reply,status,error_note
   eval_set:      case_id,language,message,expected_intent,expected_urgency,label_notes
   eval_results:  run_id,case_id,expected_intent,predicted_intent,intent_ok,expected_urgency,predicted_urgency,urgency_ok,confidence,status
   eval_summary:  run_id,run_at,n_cases,intent_accuracy,urgency_accuracy,high_urgency_recall,manual_review_rate
   ```

   In the `eval_set` tab use **File → Import → Upload** with `data/eval_set.csv` and choose **Replace current sheet**.

2. **Create the credentials in n8n:**
   - *Anthropic:* a **Header Auth** credential with name `x-api-key` and your key as the value.
   - *Google Sheets:* OAuth2.
   - *Telegram:* the token from BotFather.

   Keys live only in n8n. Nothing in this repo contains them.

3. **Import the workflows** with **Import from file**, classifier first: `02-classify-message.json`, then `02-inbound-triage.json` and `02-eval.json`.

4. **Replace the placeholders.** The exported files were sanitised with [`scripts/sanitize_workflow.py`](../../scripts/sanitize_workflow.py). Two placeholders use the same names as `.env.example`; n8n does not read that file, so set them by hand in the nodes.

   | Placeholder | Where to set it |
   |---|---|
   | `SPREADSHEET_ID` | In every Google Sheets node, pick your spreadsheet in **Document** and the tab in **Sheet** |
   | `TELEGRAM_CHAT_ID` | `Telegram alert` node, field **Chat ID** |
   | `CLASSIFIER_WORKFLOW_ID` | `Classify message` and `Classify cases` nodes: select `02-classify-message` |
   | `CREDENTIAL_ID`, `CREDENTIAL_NAME` | Select your own credential in each node that asks for one |

5. **Publish `02-classify-message`.** It has an "Executed by another workflow" trigger, so it can be published, and other workflows can only call it once it is. Publish it again after every change.

6. **Run the demo.** Open `02-inbound-triage`, click **Execute workflow**, open the form's test URL and submit a message with a fake name and email. Repeat the click for each new submission. The other two workflows are not published; they run in test mode.

7. **Run the evaluation.** Open `02-eval` and click **Execute workflow**. It takes one to two minutes and adds rows to `eval_results` and `eval_summary`.

Use only synthetic data. The form says so, and nothing here has been reviewed for handling real patient information.

## Known limitations and next steps

- **Prototype only.** It runs in test mode, with no public form, no deployment and no rate limiting. A public form would need spam protection and a spending cap on the API.
- **Real patient data would need a data-protection review** (consent, retention, what is sent to the API) before this is used with real messages.
- **No deduplication** of repeated submissions.
- **Next steps:** a larger evaluation set labelled by someone other than the model's author; a reviewer feedback column in the log (sent unchanged, edited, discarded) to measure whether drafts help; threshold tuning based on the precision and recall trade-off; and a human approval step before any email is sent.

## Repository layout

```text
flows/02-inbound-message-triage/
├── README.md
├── workflows/
│   ├── 02-classify-message.json   classifier sub-workflow: prompt, API call, validation
│   ├── 02-inbound-triage.json     form, classifier, Sheets log and Telegram alert
│   └── 02-eval.json               runs the labelled set and scores it
├── data/
│   ├── eval_set.csv               24 labelled synthetic messages (12 ES, 12 EN)
│   └── eval_results.csv           per-case output of two evaluation runs
└── docs/                          screenshots
```

## Screenshots

| | |
|---|---|
| ![Inbound triage workflow](docs/workflow-inbound-triage.png) | ![Classifier workflow](docs/workflow-classify-message.png) |
| ![Evaluation workflow](docs/workflow-eval.png) | ![Inbox log](docs/inbox-log.png) |

![Evaluation results](docs/eval-results.png)
