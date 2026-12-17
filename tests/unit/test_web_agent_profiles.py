"""Web profile metadata stays in governed canonical storage, without inference."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from sqlite3 import connect

import pytest

from apps.jarvis_api.agent_profiles import AgentProfiles
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.types import PermissionDecision


@pytest.fixture
def profiles(tmp_path):
    return AgentProfiles(_isolated_core(tmp_path / "runtime"), authorized=True)


def test_profiles_groups_pause_and_restart_are_canonical(tmp_path):
    runtime = tmp_path / "runtime"
    first = AgentProfiles(_isolated_core(runtime), authorized=True)
    research = first.create_agent(
        name="Pesquisador", role="Reúna fontes públicas", model_ref="default",
    )
    review = first.create_agent(name="Revisor", role="Verifique as conclusões", model_ref="default")
    group = first.create_group(
        title="Projeto JARVIS", agent_ids=[research["agent_id"], review["agent_id"]],
    )
    assert set(research) == {"agent_id", "name", "role", "model_ref", "status"}
    assert research["status"] == "active"
    resolved = first.resolve_agent(research["agent_id"])
    assert resolved["revision"] == 0
    with pytest.raises(TypeError):
        resolved["role"] = "Overwrite"
    first.set_agent_status(agent_id=research["agent_id"], status="paused")
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        first.resolve_agent(research["agent_id"])
    first.set_agent_status(agent_id=research["agent_id"], status="active")
    assert first.resolve_agent(research["agent_id"])["revision"] == 2
    restarted = AgentProfiles(_isolated_core(runtime), authorized=True)
    snapshot = restarted.snapshot()
    assert snapshot["schema_version"] == "jarvis-agent-profiles-v1"
    assert snapshot["agents"] == [research, review]
    assert snapshot["groups"] == [group]
    assert snapshot["models"] == [{"model_ref": "default", "label": "Modelo autorizado do host"}]
    assert set(group) == {"group_id", "title", "agent_ids"}
    with connect(runtime / "memory.db") as connection:
        assert connection.execute("SELECT COUNT(*) FROM interaction_turns").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM collaboration_agents").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(*) FROM collaboration_grants").fetchone()[0] == 0


def test_only_this_explicit_workspace_owner_is_exposed(tmp_path):
    core = _isolated_core(tmp_path / "runtime")
    other = core.collaboration_for("operator://different-workspace", authorized=True)
    other.create_agent(agent_id="private", name="Private", role="Never expose this")
    visible = AgentProfiles(core, authorized=True)
    assert visible.snapshot()["agents"] == []
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        visible.resolve_agent("private")


def test_explicit_host_authorization_is_required_before_storage(tmp_path):
    runtime = tmp_path / "runtime"
    core = _isolated_core(runtime)
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        AgentProfiles(core)
    with connect(runtime / "memory.db") as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'collaboration_%'",
        ).fetchone()[0] == 0


@pytest.mark.parametrize("values", [
    {"name": "", "role": "Help", "model_ref": "default"},
    {"name": "N" * 81, "role": "Help", "model_ref": "default"},
    {"name": "Name", "role": "R" * 2001, "model_ref": "default"},
    {"name": "Name", "role": "   ", "model_ref": "default"},
    {"name": "Name", "role": "Help", "model_ref": "https://remote.example/api"},
    {"name": "Name", "role": "Help", "model_ref": "gpt-6.1-sol"},
    {"name": "Name", "role": "Help", "model_ref": True},
    {"name": "Name\u200b", "role": "Help", "model_ref": "default"},
    {"name": "Name", "role": "Help\x00", "model_ref": "default"},
])
def test_invalid_profile_never_writes(profiles, values):
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_agent(**values)
    assert profiles.snapshot()["agents"] == []


@pytest.mark.parametrize("members", [[], ["missing"], ["missing", "missing"], "missing", None])
def test_invalid_group_members_never_write(profiles, members):
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_group(title="Group", agent_ids=members)
    assert profiles.snapshot()["groups"] == []


def test_duplicate_unknown_paused_members_are_refused(profiles):
    first = profiles.create_agent(name="One", role="Help", model_ref="default")
    second = profiles.create_agent(name="Two", role="Help", model_ref="default")
    ids = [first["agent_id"], second["agent_id"]]
    for members in ([ids[0], ids[0]], [ids[0], "agent-" + "a" * 32]):
        with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
            profiles.create_group(title="Group", agent_ids=members)
    profiles.set_agent_status(agent_id=second["agent_id"], status="paused")
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_group(title="Group", agent_ids=ids)
    assert profiles.snapshot()["groups"] == []


def test_metadata_result_copies_do_not_mutate_storage(profiles):
    agent = profiles.create_agent(name="Name", role="Help", model_ref="default")
    agent["role"] = "Mutated"
    snapshot = profiles.snapshot()
    snapshot["agents"][0]["role"] = "Mutated again"
    snapshot["models"][0]["model_ref"] = "untrusted"
    assert profiles.snapshot()["agents"][0]["role"] == "Help"
    assert profiles.snapshot()["models"][0]["model_ref"] == "default"


def test_agent_cap_is_serialized_under_parallel_requests(profiles):
    def create(index):
        try:
            return profiles.create_agent(name=f"Name {index}", role="Help", model_ref="default")
        except LocalWebRejected as error:
            assert error.code == "agent_profiles_refused"
            return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(create, range(36)))
    assert sum(result is not None for result in results) == 32
    assert len(profiles.snapshot()["agents"]) == 32


def test_group_cap_does_not_create_unbounded_records(profiles):
    first = profiles.create_agent(name="One", role="Help", model_ref="default")
    second = profiles.create_agent(name="Two", role="Help", model_ref="default")
    members = [first["agent_id"], second["agent_id"]]
    for index in range(32):
        profiles.create_group(title=f"Group {index}", agent_ids=members)
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_group(title="Too many", agent_ids=members)
    assert len(profiles.snapshot()["groups"]) == 32


def test_core_governance_refuses_profile_reads_and_writes(tmp_path, monkeypatch):
    core = _isolated_core(tmp_path / "runtime")
    profiles = AgentProfiles(core, authorized=True)
    def unavailable(**_values):
        raise RuntimeError("do-not-leak-private-path-or-credentials")
    monkeypatch.setattr(core.governance_service, "assess_memory_operation", unavailable)
    for operation in (profiles.snapshot,
                      lambda: profiles.create_agent(name="N", role="R", model_ref="default")):
        with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$") as result:
            operation()
        assert result.value.code == "agent_profiles_refused"


def test_actual_governance_denial_and_missing_audit_do_not_create_schema(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    core = _isolated_core(runtime)
    profiles = AgentProfiles(core, authorized=True)
    assess = core.governance_service.assess_memory_operation

    def deny(**values):
        assessment = assess(**values)
        return replace(assessment, governance_decision=replace(
            assessment.governance_decision, decision=PermissionDecision.BLOCK,
        ))

    monkeypatch.setattr(core.governance_service, "assess_memory_operation", deny)
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_agent(name="Name", role="Help", model_ref="default")
    monkeypatch.setattr(core.governance_service, "assess_memory_operation", assess)
    monkeypatch.setattr(core.observability_service, "ingest_events", lambda _events: None)
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.snapshot()
    with connect(runtime / "memory.db") as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'collaboration_%'",
        ).fetchone()[0] == 0


@pytest.mark.parametrize("title", ["", "T" * 121, "Title\x00", True])
def test_invalid_titles_are_refused_before_writes(profiles, title):
    first = profiles.create_agent(name="One", role="Help", model_ref="default")
    second = profiles.create_agent(name="Two", role="Help", model_ref="default")
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_group(title=title, agent_ids=[first["agent_id"], second["agent_id"]])
    assert profiles.snapshot()["groups"] == []


def test_groups_allow_eight_members_but_not_nine(profiles):
    members = [
        profiles.create_agent(name=f"N {index}", role="Help", model_ref="default")["agent_id"]
        for index in range(9)
    ]
    assert len(profiles.create_group(title="Eight", agent_ids=members[:8])["agent_ids"]) == 8
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.create_group(title="Nine", agent_ids=members)
    assert len(profiles.snapshot()["groups"]) == 1


@pytest.mark.parametrize("status", ["deleted", True, None, "Active", " active"])
def test_status_is_a_closed_enum(profiles, status):
    agent = profiles.create_agent(name="One", role="Help", model_ref="default")
    with pytest.raises(LocalWebRejected, match="^agent_profiles_refused$"):
        profiles.set_agent_status(agent_id=agent["agent_id"], status=status)
    assert profiles.resolve_agent(agent["agent_id"])["status"] == "active"
