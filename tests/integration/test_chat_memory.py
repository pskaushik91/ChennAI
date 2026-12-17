"""Tests for the per-conversation chat-memory graph (P12/P16), including delete (P49).

This is the first test file for `memory/` — before P49 its CLAUDE.md documented a Verification
section that nothing actually exercised. Needs no stack and no LLM: the store is a pure persistence
component and the DB path is redirected to a tmp file via CHAT_MEMORY_DB.

`close()` matters here (memory/CLAUDE.md): the sync libSQL client keeps a background thread alive,
so every test closes in a finally.
"""

from __future__ import annotations

import pytest
from chennai_platform.shared.usage import ModelTally

from memory import ConversationMemory

CP = [{"counterparty_id": "GS_001_NYC", "display_name": "Goldman Sachs Intl (demo)"}]
CP2 = [{"counterparty_id": "DB_002_FRA", "display_name": "Deutsche Bank AG (demo)"}]


@pytest.fixture()
def mem(tmp_path, monkeypatch):
    monkeypatch.setenv("CHAT_MEMORY_DB", str(tmp_path / "chat_memory.db"))
    store = ConversationMemory()
    try:
        yield store
    finally:
        store.close()


# --- persistence + isolation (previously untested claims) ---------------------------------------


def test_a_fresh_conversation_has_empty_context(mem):
    assert mem.context("brand-new-id") == ""


def test_turns_entities_and_facts_are_recalled(mem):
    mem.add_turn("c1", "user", "Hi, I'm Priya and I care about counterparty credit risk.",
                 entities=CP, facts=[{"key": "user_name", "value": "Priya"},
                                     {"key": "interest:credit risk", "value": "credit risk"}])
    ctx = mem.context("c1")
    assert "Priya" in ctx
    assert "credit risk" in ctx
    assert "Goldman Sachs Intl (demo)" in ctx


def test_most_recent_counterparty_comes_first(mem):
    # This ordering is what lets a follow-up "what about its limits?" resolve.
    mem.add_turn("c1", "user", "Goldman NSE?", entities=CP)
    mem.add_turn("c1", "user", "And Deutsche Bank?", entities=CP2)
    ctx = mem.context("c1")
    assert ctx.index("Deutsche Bank AG (demo)") < ctx.index("Goldman Sachs Intl (demo)")


def test_each_counterparty_is_recalled_with_its_canonical_id(mem):
    """P79: a follow-up names nobody, so this line is the specialist's only handle on the entity.
    A display name alone made the model invent an ID before resolving; the ID must be there."""
    mem.add_turn("c1", "user", "Goldman NSE?", entities=CP)
    mem.add_turn("c1", "user", "And Deutsche Bank?", entities=CP2)
    ctx = mem.context("c1")
    assert "Deutsche Bank AG (demo) [DB_002_FRA]" in ctx
    assert "Goldman Sachs Intl (demo) [GS_001_NYC]" in ctx


def test_two_counterparties_sharing_a_display_name_are_both_recalled(mem):
    """Six seeded display names are shared by two entities; only the ID tells them apart."""
    mem.add_turn("c1", "user", "the first Acme", entities=[
        {"counterparty_id": "ACME_019_NYC", "display_name": "Acme Holdings (demo)"}])
    mem.add_turn("c1", "user", "the other Acme", entities=[
        {"counterparty_id": "ACME_031_HKG", "display_name": "Acme Holdings (demo)"}])
    ctx = mem.context("c1")
    assert ctx.index("[ACME_031_HKG]") < ctx.index("[ACME_019_NYC]")


def test_conversations_are_fully_isolated(mem):
    mem.add_turn("c1", "user", "Goldman", entities=CP,
                 facts=[{"key": "user_name", "value": "Priya"}])
    mem.add_turn("c2", "user", "Deutsche", entities=CP2)
    assert "Priya" in mem.context("c1")
    assert "Priya" not in mem.context("c2")
    assert "Goldman" not in mem.context("c2")


# --- delete (P49) -------------------------------------------------------------------------------


def test_delete_removes_the_conversation_and_reports_a_count(mem):
    mem.add_turn("c1", "user", "Goldman NSE?", entities=CP,
                 facts=[{"key": "user_name", "value": "Priya"}])
    assert mem.context("c1") != ""

    removed = mem.delete_conversation("c1")
    assert removed > 0, "expected the node count that was purged"
    assert mem.context("c1") == ""


def test_delete_leaves_sibling_conversations_untouched(mem):
    mem.add_turn("c1", "user", "Goldman", entities=CP,
                 facts=[{"key": "user_name", "value": "Priya"}])
    mem.add_turn("c2", "user", "Deutsche", entities=CP2,
                 facts=[{"key": "user_name", "value": "Arun"}])

    mem.delete_conversation("c1")

    assert mem.context("c1") == ""
    survivor = mem.context("c2")
    assert "Arun" in survivor
    assert "Deutsche Bank AG (demo)" in survivor


def test_deleting_an_unknown_conversation_returns_zero_and_does_not_raise(mem):
    # The UI calls this fire-and-forget for ids that may never have reached the server.
    assert mem.delete_conversation("never-existed") == 0


def test_delete_is_idempotent(mem):
    mem.add_turn("c1", "user", "Goldman", entities=CP)
    first = mem.delete_conversation("c1")
    second = mem.delete_conversation("c1")
    assert first > 0 and second == 0
    assert mem.context("c1") == ""


def test_a_deleted_conversation_id_can_be_written_again(mem):
    """Nothing about the delete may poison the id — the UNIQUE(conversation_id, kind, key)
    upsert rows must be genuinely gone, not merely unreachable."""
    mem.add_turn("c1", "user", "Goldman", entities=CP,
                 facts=[{"key": "user_name", "value": "Priya"}])
    mem.delete_conversation("c1")

    mem.add_turn("c1", "user", "Deutsche", entities=CP2,
                 facts=[{"key": "user_name", "value": "Arun"}])
    ctx = mem.context("c1")
    assert "Arun" in ctx
    assert "Deutsche Bank AG (demo)" in ctx
    assert "Priya" not in ctx
    assert "Goldman Sachs Intl (demo)" not in ctx


def test_explicit_db_path_beats_env(monkeypatch, tmp_path):
    """BUG-4 (T1.3): an explicit ``db_path`` argument used to lose to ``CHAT_MEMORY_DB``."""
    env_db = tmp_path / "from_env.db"
    explicit = tmp_path / "explicit.db"
    monkeypatch.setenv("CHAT_MEMORY_DB", str(env_db))
    ConversationMemory(db_path=explicit).close()   # an unclosed libSQL client hangs pytest's exit
    assert explicit.exists()
    assert not env_db.exists()


def test_env_db_is_used_when_no_path_is_given(monkeypatch, tmp_path):
    env_db = tmp_path / "from_env.db"
    monkeypatch.setenv("CHAT_MEMORY_DB", str(env_db))
    ConversationMemory().close()
    assert env_db.exists()


# --- per-conversation API cost (P86) -------------------------------------------------------------


def test_costs_accumulate_per_model_across_turns(mem):
    mem.add_costs("c1", {"m-a": ModelTally(0.001, 3, 0), "m-b": ModelTally(0.0005, 1, 0)})
    mem.add_costs("c1", {"m-a": ModelTally(0.002, 2, 1)})
    got = mem.costs("c1")
    assert got["m-a"].calls == 5 and got["m-a"].unreported == 1
    assert got["m-a"].usd == pytest.approx(0.003)
    assert got["m-b"] == ModelTally(pytest.approx(0.0005), 1, 0)


def test_costs_are_isolated_per_conversation_and_unknown_is_empty(mem):
    mem.add_costs("c1", {"m": ModelTally(0.01, 1, 0)})
    assert mem.costs("c2") == {}
    assert mem.costs("never-written") == {}


def test_delete_conversation_purges_its_costs_only(mem):
    mem.add_costs("c1", {"m": ModelTally(0.01, 1, 0)})
    mem.add_costs("c2", {"m": ModelTally(0.02, 1, 0)})
    mem.delete_conversation("c1")
    assert mem.costs("c1") == {}
    assert mem.costs("c2")["m"].usd == pytest.approx(0.02)


def test_an_empty_turn_adds_nothing(mem):
    mem.add_costs("c1", {})
    assert mem.costs("c1") == {}


def test_costs_never_enter_the_memory_context(mem):
    mem.add_costs("c1", {"m": ModelTally(0.01, 1, 0)})
    assert mem.context("c1") == ""
