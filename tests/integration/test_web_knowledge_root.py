"""An unrelated launcher CWD cannot select the Web Core's reference corpus."""
from knowledge_service import service as knowledge
from test_durable_conversation_service import identity

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_console.bootstrap import ROOT


def test_agent_catalog_loads_application_corpus_outside_project(tmp_path, monkeypatch):
    origin = tmp_path / "unrelated" / "knowledge" / "curated"
    # Emulate a fresh import by a launcher outside the checkout.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(knowledge, "DEFAULT_CORPUS_PATH", origin / "v1_corpus.json")
    monkeypatch.setattr(knowledge, "DEFAULT_DOMAIN_REGISTRY_PATH", origin / "domain_registry.json")
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              enable_agent_profiles=True)
    try:
        assert service.agent_profiles(identity("d"))["agents"] == []
        assert service._core.knowledge_service.corpus_path == (
            ROOT / "knowledge" / "curated" / "v1_corpus.json"
        )
        assert not origin.exists()
    finally:
        service.close()
