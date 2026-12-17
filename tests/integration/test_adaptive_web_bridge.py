"""Read a real reopened workspace through the same JS module as the chat view."""

import json
import subprocess
from pathlib import Path

from test_adaptive_web import SOURCES, ask, identity, open_host

ROOT = Path(__file__).resolve().parents[2]


def test_projection_across_real_python_and_node_contract_after_reopening(tmp_path):
    service, _ = open_host(tmp_path)
    try:
        owner = identity("a")
        ask(service, owner, required=SOURCES)
        (tmp_path / "profile" / "observability.txt").rename(tmp_path / "away.txt")
        ask(service, owner)
        selected = service.conversation_list(owner)["selected_conversation_id"]
    finally:
        service.close()
    service, peer = open_host(tmp_path, enabled=False)
    try:
        turns = service.conversation_turns(identity("b"), selected)["turns"]
        assert len(turns) == 2 and not peer.payloads
    finally:
        service.close()
    program = """
    import { readFileSync } from 'node:fs';
    import assert from 'node:assert/strict';
    import { projectDialogueToolsResult }
      from './apps/jarvis_web/live-dialogue-tools-projection.mjs';
    const turns = JSON.parse(readFileSync(0, 'utf-8'));
    for (const [i, {result, schema_version}] of turns.entries()) {
      assert.equal(schema_version, "jarvis-local-dialogue-tools-v2");
      const view = await projectDialogueToolsResult(result, schema_version);
      assert.ok(view);
      assert.equal(Boolean(view.partial), i === 1);
      assert.equal(view.citations.length, 2 - i);
      assert.ok(view.citations.some(c => c.quote.includes("13 reviewed items")));
      assert.equal(await projectDialogueToolsResult(result), null);
    }
    """
    subprocess.run(
        ["node", "--input-type=module", "-e", program], cwd=ROOT, check=True,
        input=json.dumps(turns).encode("ascii"), timeout=15,
    )
