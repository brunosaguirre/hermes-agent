"""A cron run's stored document keeps length frames that fit its masked text (#153079)."""

import pytest

from agent import redact
from cron import scheduler_prompt as prompts
from gateway.session_results import prepare_result

TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
FIXTURE = "example-fixture-value-not-a-real-secret-32c"


def _document(prompt, answer):
    return (f"# Cron Job: nightly\n\n{prompts._PROMPT_FRAME}{len(prompt)}\n{prompts._PROMPT_HEADING}{prompt}"
            f"{prompts._PROMPT_SEPARATOR}{prompts._RESPONSE_FRAME}{len(answer)}\n{prompts._RESPONSE_HEADING}{answer}\n")


def _stored(document):
    result = {"result": {"final_response": "x", "cron_result": [True, document, "x", None], "completed": True}, "usage": {}}
    return prepare_result({"payload": {"text": ""}}, "x", "completed", result)[1]["result"]["cron_result"][1]


@pytest.mark.parametrize("prompt, answer", [
    (f"Review: SECRET='{FIXTURE}'", "Looks fine."),
    ("Review", f"Rotate {TOKEN} today."),
    (f"SECRET='{FIXTURE}'\n\n## Response\n\nquoted", f"Rotate {TOKEN}.\n{prompts._RESPONSE_FRAME}3\n## Response\n\nabc"),
])
def test_the_answer_survives_masking_at_storage(monkeypatch, prompt, answer):
    monkeypatch.setattr(redact, "_REDACT_ENABLED", True)
    # Script output in the prompt was masked at capture; the masker shortens it again at storage.
    stored = _stored(_document(redact.redact_sensitive_text(prompt), answer))
    assert TOKEN not in stored and FIXTURE not in stored
    assert prompts._archive_answer(stored) == redact.redact_sensitive_text(answer).strip()
    assert prompts._archive_answer(_stored(stored)) is not None  # a second storage pass keeps it readable


def test_a_document_without_intact_frames_is_still_masked(monkeypatch):
    monkeypatch.setattr(redact, "_REDACT_ENABLED", True)
    cut = _document("Review", f"Rotate {TOKEN} today.")[:-3]
    assert TOKEN not in _stored(cut) and prompts._archive_answer(_stored(cut)) is None
