# OpenMausBot native tool-call normalization adaptation

Source: [milind-soni/OpenMausBot](https://github.com/milind-soni/OpenMausBot),
commit `0d8eacc65cd3b783a0d28d019d39e6367780b911`, inspected 2026-10-25.
The source is the public core outside `enterprise/`, licensed Apache-2.0.
The complete upstream LICENSE and pertinent NOTICE attribution are retained here.
No upstream trademark right or enterprise license is claimed.

| Source | SHA-256 of source bytes | Adapted scope |
| --- | --- | --- |
| [server/drivers/openai-chat-protocol.ts](https://github.com/milind-soni/OpenMausBot/blob/0d8eacc65cd3b783a0d28d019d39e6367780b911/server/drivers/openai-chat-protocol.ts) | `2e990d8248d45d766fc77708e064e849b7a1936d383ae236c429a7a46e6c271b` | `ChatToolCalls.add` and `finish`, non-stream validation path (source lines 39–99) |

## Changes for JARVIS

- Translate the bounded call/function/argument validation and terminal-reason checks
  to dependency-free Python; remove delta accumulation, maps and streaming.
- Admit exactly one complete native function call, not the upstream ceiling of 32.
  Multi-call replies are rejected as a whole before returning any proposal.
- Narrow IDs to the existing Core's ASCII identifier grammar and 80-character cap;
  retain the upstream 64-character function-name token grammar. Do not invent IDs,
  truncate them, coerce types or silently discard incomplete calls.
- Lower the argument-text ceiling from 256,000 to 8,000 characters. Require a JSON
  object, reject duplicate keys, non-finite/overflowing floats, malformed UTF-8,
  escaped invalid Unicode and NUL; bound depth to 32 and decoded values to 4,096.
- Require exact Python built-in types and string keys, including optional non-stream
  index zero. Accept only `stop` or `tool_calls`, not null, legacy or truncated finishes.
- Reject mixed non-empty assistant prose, refusals, audio, legacy function_call and
  unknown message/call/function fields. Assistant content is never parsed as a tool.
- Return a fresh `(id, name, arguments)` proposal. This module does not choose allowed
  tools, validate their domain schema, grant permissions, perform I/O or execute calls.

This is reuse of a protocol-validation implementation, not adoption of the OpenMausBot
agent loop, provider runtime, memory, dispatcher, VM, sandbox, browser or enterprise
features. It does not prove model obedience, quality, factual correctness or capability
promotion. The integrator remains responsible for request/response envelopes, deadlines,
phase/schema checks and the native Core's authorization/execution/finalization.

Rollback: omit the opt-in caller; this package has no import-time I/O or mutable runtime
state and changes no canonical data. Unit tests use literal synthetic native responses;
they do not invoke models or tools.
