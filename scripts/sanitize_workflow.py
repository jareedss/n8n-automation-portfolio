"""Sanitise an exported n8n workflow before committing it to a public repo.

Replaces credential IDs, spreadsheet IDs, chat IDs and instance identifiers
with placeholders, then scans the result for anything that still looks like a
secret. Running it twice on the same file is safe.

Usage:
    python scripts/sanitize_workflow.py path/to/workflow.json
"""
import json
import re
import sys
from pathlib import Path

# SPREADSHEET_ID and TELEGRAM_CHAT_ID use the same names as .env.example.
# The others have no .env equivalent: they are set inside n8n.
PLACEHOLDERS = {
    "spreadsheet": "SPREADSHEET_ID",
    "chat": "TELEGRAM_CHAT_ID",
    "classifier": "CLASSIFIER_WORKFLOW_ID",
    "error_workflow": "ERROR_WORKFLOW_ID",
    "credential_id": "CREDENTIAL_ID",
    "credential_name": "CREDENTIAL_NAME",
}

CHECKS = [
    ("Anthropic key", r"sk-ant-[A-Za-z0-9_\-]+"),
    ("Telegram bot token", r"\d{6,}:[A-Za-z0-9_\-]{30,}"),
    ("Google Sheet ID in a URL", rf"spreadsheets/d/(?!{PLACEHOLDERS['spreadsheet']})[\w\-]+"),
    ("Numeric chat or shop ID", r'"(?:chatId|shop_id)"\s*:\s*"?\d{5,}'),
    ("Email address", r"[\w.+\-]+@(?!example\.com)[\w\-]+\.[\w.\-]+"),
    ("API key header set inside a node", r'"name"\s*:\s*"x-api-key"'),
]


def clean_locator(value, placeholder):
    """Resource locator fields (documentId, workflowId): keep the shape, drop the real ID."""
    value["value"] = placeholder
    value["mode"] = "id"
    value.pop("cachedResultName", None)
    value.pop("cachedResultUrl", None)


def clean_sheet_name(value):
    """sheetName: use the tab name instead of the file-specific numeric gid."""
    name = value.get("cachedResultName")
    if name:
        value["value"] = name
        value["mode"] = "name"
    value.pop("cachedResultName", None)
    value.pop("cachedResultUrl", None)


def walk(node):
    if isinstance(node, dict):
        for key, value in list(node.items()):
            if key == "credentials" and isinstance(value, dict):
                for cred in value.values():
                    if isinstance(cred, dict):
                        cred["id"] = PLACEHOLDERS["credential_id"]
                        cred["name"] = PLACEHOLDERS["credential_name"]
            elif key == "chatId" and isinstance(value, str):
                node[key] = PLACEHOLDERS["chat"]
            elif key == "documentId" and isinstance(value, dict):
                clean_locator(value, PLACEHOLDERS["spreadsheet"])
            elif key == "workflowId" and isinstance(value, dict):
                clean_locator(value, PLACEHOLDERS["classifier"])
            elif key == "workflowId" and isinstance(value, str):
                node[key] = PLACEHOLDERS["classifier"]
            elif key == "sheetName" and isinstance(value, dict):
                clean_sheet_name(value)
            elif key == "webhookId":
                del node[key]
            else:
                walk(value)
    elif isinstance(node, list):
        for item in node:
            walk(item)


def sanitise(workflow):
    out = {
        "name": workflow.get("name", "workflow"),
        "nodes": workflow.get("nodes", []),
        "connections": workflow.get("connections", {}),
        "pinData": {},
        "settings": workflow.get("settings", {}),
        "meta": {k: v for k, v in workflow.get("meta", {}).items() if k != "instanceId"},
    }
    if "errorWorkflow" in out["settings"]:
        out["settings"]["errorWorkflow"] = PLACEHOLDERS["error_workflow"]
    walk(out)
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/sanitize_workflow.py path/to/workflow.json")
    path = Path(sys.argv[1])
    workflow = json.loads(path.read_text(encoding="utf-8"))
    text = json.dumps(sanitise(workflow), indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")
    print(f"Sanitised {path}")

    warnings = 0
    for label, pattern in CHECKS:
        for match in re.finditer(pattern, text):
            warnings += 1
            print(f"  WARNING ({label}): starts with {match.group(0)[:6]}...")
    if warnings:
        print("Review the warnings above before committing.")
    else:
        print("No leftovers found. Still open the file and read it before committing.")


if __name__ == "__main__":
    main()