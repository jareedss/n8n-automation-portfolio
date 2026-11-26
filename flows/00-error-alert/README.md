# 00 · Error Alert

A small reusable workflow that sends a Telegram message when another workflow fails.

```mermaid
flowchart LR
  A["Error Trigger"] --> B["Telegram message<br/>(workflow, failing node, error)"]
```

## How it works

n8n runs this workflow when a workflow that has it set as its **error workflow** fails. The Error Trigger receives the failed execution's details and the Telegram node sends them to my chat.

**Used by:** [01 · Daily Shop Digest](../01-daily-shop-digest).

## Setup

1. Import [`workflow.json`](workflow.json) and select your Telegram credential in the Telegram node.
2. Set the chat ID in the Telegram node (named `TELEGRAM_CHAT_ID` in `.env.example`).
3. Publish this workflow.
4. In each workflow you want to monitor: **⋯ → Settings → Error workflow** → choose this one → Save. This link is not stored in the exported JSON files of this repo, so set it by hand after importing.

## Limitations

- It only fires for **automatic** executions (schedule, webhook, published form). Failures in manual test runs do not trigger it, which is why flow 02 handles its own failures inside the workflow.
- It reports the failure; it does not retry or fix anything.
