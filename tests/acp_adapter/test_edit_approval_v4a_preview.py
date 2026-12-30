"""ACP edit approval shows what a V4A patch will do to each file, and a stale approval never applies.

Builds on the single-file preview of #160088 (rakeshgangwar) and #92374 (ianovi)."""
import json

import pytest

from acp_adapter.edit_approval import (
    build_acp_edit_tool_call, edit_changes, maybe_require_edit_approval, reset_edit_approval_requester,
    set_edit_approval_requester,
)
from tools.builtin.files.tool import patch_tool


def _patch(*operations):
    return "\n".join(["*** Begin Patch", *operations, "*** End Patch"])


def _run(requester, patch_body):
    token = set_edit_approval_requester(requester)
    try:
        return maybe_require_edit_approval("patch", {"mode": "patch", "patch": patch_body})
    finally:
        reset_edit_approval_requester(token)


def _card(patch_body):
    """The diffs the editor is shown, ``path -> (before, after)``; the edit is then denied."""
    cards = []
    denied = _run(lambda p: cards.append(build_acp_edit_tool_call(p, edit_changes(p))) and False, patch_body)
    assert "denied" in json.loads(denied)["error"]
    return {diff.path: (diff.old_text, diff.new_text) for diff in cards[0].content}


@pytest.fixture
def ws(tmp_path):
    folder = tmp_path / "ws"
    folder.mkdir()
    (folder / "a.txt").write_text("same\n")
    (folder / "b.txt").write_text("old\n")
    return folder


def test_the_card_shows_each_file_and_a_moved_link_not_its_target(ws):
    (ws / "link.txt").symlink_to(ws / "b.txt")
    body = _patch(f"*** Move File: {ws / 'link.txt'} -> {ws / 'moved.txt'}",
                  f"*** Update File: {ws / 'a.txt'}", "@@", "-same", "+new")
    assert _card(body) == {
        str(ws / "link.txt"): (f"symlink to {ws / 'b.txt'}", ""),
        str(ws / "moved.txt"): (None, f"symlink to {ws / 'b.txt'}"),
        str(ws / "a.txt"): ("same\n", "new\n"),
    }
    assert (ws / "link.txt").is_symlink() and (ws / "a.txt").read_text() == "same\n"
    # The card said what the edit does.
    assert _run(lambda _p: True, body) is None
    assert json.loads(patch_tool(mode="patch", patch=body))["success"] is True
    assert (ws / "moved.txt").is_symlink() and (ws / "b.txt").read_text() == "old\n"

    # A patch that will not apply keeps the exact raw patch as the card, as before.
    broken = body.replace("-same", "-a line that is nowhere in a.txt at all")
    ((_, raw),) = _card(broken).values()
    assert raw == broken


def test_a_file_edited_while_the_card_was_open_voids_the_approval(ws):
    """a.txt is deleted and added back with the same text, so no diff shows it; the user's newer edit of
    it would still be lost."""
    body = _patch(f"*** Delete File: {ws / 'a.txt'}", f"*** Add File: {ws / 'a.txt'}", "+same", "+",
                  f"*** Update File: {ws / 'b.txt'}", "@@", "-old", "+new")
    assert str(ws / "a.txt") not in _card(body)

    def approve_after_the_user_typed(_proposal):
        (ws / "a.txt").write_text("the user's newer text\n")
        return True

    refused = _run(approve_after_the_user_typed, body)
    assert refused is not None and "no longer applies" in json.loads(refused)["error"]
    assert (ws / "a.txt").read_text() == "the user's newer text\n" and (ws / "b.txt").read_text() == "old\n"
    assert _run(lambda _p: True, body) is None  # nobody typed: the approval applies
