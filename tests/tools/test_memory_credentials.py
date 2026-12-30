"""The model reads saved memory with credentials masked; ordinary facts and the file stay as written."""

import json

import pytest

from agent import redact
from tools.memory_tool import memory_tool
from tools.memory_tool_store import MemoryStore, mask_memory_reply

SECRET = "Zq9Xw7Lk2Vb8Nm4Rt6Yp"
FACTS = ("Build host: ssh://deployuser@build.example.com", "Call Ann on +14155551234",
         "Password: stored in the 1Password vault", "DB_PASSWORD=<ask Bob>", "deploy@build.example.com has MAX_TOKENS=4096")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "_REDACT_ENABLED", True)
    monkeypatch.setattr("tools.memory_tool.get_memory_dir", lambda: tmp_path)
    return MemoryStore()


@pytest.mark.parametrize("entry", [
    f"deploy key ghp_{SECRET}", f"Staging DB_PASSWORD={SECRET}, port 5432", f"Service https://user:{SECRET}@host.example.com/x"])
def test_a_saved_credential_never_reaches_the_model_and_stays_editable(store, tmp_path, entry):
    assert json.loads(memory_tool("add", "memory", entry, store=store))["success"]
    store.load_from_disk()
    shown = store.format_for_system_prompt("memory")
    assert SECRET not in shown and entry.split()[0] in shown
    assert SECRET in (tmp_path / "MEMORY.md").read_text(encoding="utf-8")
    # The model only knows the masked form, so that form selects the entry.
    masked = store.saved_entries("memory", [])[0]
    reply = mask_memory_reply(memory_tool("remove", "memory", old_text=masked, store=store))
    assert json.loads(reply)["success"] and SECRET not in reply


def test_ordinary_facts_are_saved_and_shown_unchanged(store):
    for fact in FACTS:
        assert json.loads(memory_tool("add", "memory", fact, store=store))["success"]
    store.load_from_disk()
    assert store.saved_entries("memory", []) == list(FACTS)
    assert all(fact in store.format_for_system_prompt("memory") for fact in FACTS)
