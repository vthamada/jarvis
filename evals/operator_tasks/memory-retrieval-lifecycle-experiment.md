# Offline lifecycle admission before FTS5

The original v1 corpus, oracle, and experiment remain unchanged. This optional
A/B reuses the frozen synthetic turns and the same canonical projection/FTS5
ranking. Only the candidate admits source lifecycle metadata before indexing.
The source annotations are versioned separately and declare the history of the
six revised fictional observations explicitly. Selection never receives the
grader's expected or superseded IDs; only the scorer sees those inputs.

```powershell
.venv/Scripts/python.exe -m evals.operator_tasks.memory_retrieval_lifecycle_experiment --split development
.venv/Scripts/python.exe -m evals.operator_tasks.memory_retrieval_lifecycle_experiment --split reserved
```

The selector scopes by exact subject and session before grouping revisions.
A synthetic trusted group must have exactly one active record. Empty, unknown,
unauthorized, duplicate, or ambiguous evidence does not promote a record into the
index. The synthetic fixture authority is a test input, not an attestation
scheme. Record text cannot confer authority. A record missing lifecycle metadata
is rejected, but cannot be correlated with a logical group without a key.

This experiment uses only synthetic evidence, with no model, account, network,
or production store. It cannot measure answer correctness or abstention and
does not authorize promotion. A runtime experiment still needs authenticated
provenance and persistence/recovery semantics; it must not treat this fixture
authority label or text annotations as production inputs.

## Local comparison — 2026-11-22

Five timing repetitions per case, 20 development and 10 public reserved cases.

| Metric | Control: FTS5 | Candidate: lifecycle then FTS5 |
| --- | --- | --- |
| All expected sources (development / reserved) | 12/12 / 6/6 | 12/12 / 6/6 |
| Clean corrections (development / reserved) | 0/4 / 0/2 | 4/4 / 2/2 |
| Cases returning superseded context (development / reserved) | 4 / 2 | 0 / 0 |
| Empty retrieval on no-evidence controls (development / reserved) | 8/8 / 4/4 | 8/8 / 4/4 |
| Observed scope violations (development / reserved) | 0 / 0 | 0 / 0 |
| Mean context (reserved) | 153.8 characters | 126.5 characters |

This confirms the effect only when the supplied synthetic lifecycle evidence is
available and reliable. It does not test obtaining that evidence from real
conversation, user intent, storage, or cross-device/group synchronization.
