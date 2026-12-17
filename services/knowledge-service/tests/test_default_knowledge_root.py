"""Fresh imports outside the source checkout must not select unrelated data."""

import subprocess
import sys
from pathlib import Path

from knowledge_service.service import KnowledgeService


def test_external_working_directory_cannot_select_default_knowledge(tmp_path):
    root = Path(__file__).resolve().parents[3]
    decoys = tmp_path / "knowledge" / "curated"
    decoys.mkdir(parents=True)
    for name in ("v1_corpus.json", "domain_registry.json"):
        (decoys / name).write_text("{}", encoding="utf-8")

    # The old defaults used the import-time cwd. Changing cwd after importing the
    # service in pytest would therefore make this test pass for the wrong reason.
    probe = """
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path[:0] = [str(root), str(root / "services/knowledge-service/src")]
from knowledge_service.service import KnowledgeService

reference = root / "knowledge" / "curated"
expected = KnowledgeService(str(reference / "v1_corpus.json"),
                            str(reference / "domain_registry.json"))
actual = KnowledgeService()
assert actual.corpus_path == reference / "v1_corpus.json"
assert actual.domains == expected.domains and actual.domains
assert actual.domain_routes == expected.domain_routes and actual.domain_routes
assert actual.canonical_domain_registry == expected.canonical_domain_registry
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", probe, str(root)],
        cwd=tmp_path, check=True, timeout=30,
    )


def test_explicit_paths_remain_independent_of_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "custom-corpus.json").write_text("{}", encoding="utf-8")
    (tmp_path / "custom-registry.json").write_text("{}", encoding="utf-8")

    corpus = KnowledgeService(corpus_path="custom-corpus.json")
    assert not corpus.domains and corpus.domain_routes
    registry = KnowledgeService(domain_registry_path="custom-registry.json")
    assert registry.domains and not registry.domain_routes
