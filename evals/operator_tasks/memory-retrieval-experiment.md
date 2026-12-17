# Offline memory retrieval experiment — PT-BR v1

This is a retrieval-only experiment, not an activation flag for JARVIS. The
30 fictional tasks have independent subject/session scopes, with recent and
older facts, multi-source questions, explicit corrections, no-evidence controls
and data available only in a neighboring group or subject. The 20 development
and 10 reserved cases are disjoint. The reserve is public, not a secret holdout.
Freeze candidate parameters before scoring it; changing fixtures requires a new
version and digest. The rankers never receive expected or superseded IDs.

Run from the repository root:

```powershell
.venv/Scripts/python.exe -m evals.operator_tasks.memory_retrieval_experiment --split development --repeats 10
.venv/Scripts/python.exe -m evals.operator_tasks.memory_retrieval_experiment --split reserved --repeats 10
```

- **Recent** uses the actual bounded projection of the last six session rows.
- **Lexical** uses the actual query-history selector with its recent fallback.
- **FTS5** indexes only complete USER records already admitted by the same
  canonical projection for the exact scope. It uses BM25 over a fresh
  `:memory:` database, accent folding, bounded literal terms and no fallback.
  This changes both ranking and fallback policy; differences do not isolate BM25.
  It adapts the idea of searching original observations from
  [ai-memory v3.5.1](https://github.com/akitaonrails/ai-memory/tree/v3.5.1);
  no upstream code, daemon, Git wiki, hooks, embeddings or stored history are used.

All arms enforce at most three pairs and a 4,000-character context. Latency
includes fixture row preparation and, for FTS5, index admission/build/search;
it excludes answer generation, scoring and storage I/O. JSON exports counts,
timing and stable synthetic case IDs, not queries or source text. Missing FTS5
is an explicit failure, not a fallback. No model calls or promotion.

## Initial local run (2026-11-22)

Ten timing repetitions per case; repeated outputs were stable. These are
bounded fixture results, not production latency or an official LongMemEval score.

| Strategy | All evidence, dev / reserve | Empty no-evidence, dev / reserve | Clean correction, dev / reserve | Reserve mean chars / p95 ms |
| --- | --- | --- | --- | --- |
| Recent | 4/12; 2/6 | 0/8; 0/4 | 1/4; 1/2 | 382.1; 0.42 |
| Lexical | 12/12; 6/6 | 0/8; 0/4 | 0/4; 0/2 | 379.1; 1.73 |
| FTS5 | 12/12; 6/6 | 8/8; 4/4 | 0/4; 0/2 | 153.8; 2.13 |

All arms had zero observed scope violations. Empty retrieval is not answer
abstention; recent fallback can still be useful to a model. Both lexical and
FTS5 exposed a superseded source in all six correction cases. FTS5 matched
coverage and reduced context in this fixture, but did not earn promotion.
Next test: supply trusted lifecycle evidence before ranking and then measure
answer-level behavior, including cases of ambiguous or missing evidence.
