# Bank4 · Customer retention lab

[English station](http://127.0.0.1:7865/) · [Hebrew station](http://127.0.0.1:7864/) · [Acceptance](ACCEPTANCE.md) · [Hebrew report](Report_HE.html) · [Assignment 3 interface](INTEGRATION.md)

Assignment 4, specification 2.0. Keep the instructor's data folder next to Bank4 or place a copy under Bank4/data. Load CSV only. All customers, accounts and money are synthetic. Run python -m bank.ui_en for the English UI on 7865, or python -m bank.ui for the required Hebrew RTL version on 7864. Both use the same persistent accounts. The exercise clock for interactive decisions is 2 December 2026 at 10:00 UTC. The feature cutoff is 1 December at 00:00 UTC. Real system timestamps are retained for technical logs.

## Reproduce locally

Tested on Apple Silicon with Docker Desktop, uv, Python 3.12, PostgreSQL 16, Cube 1.3.35, Ontop 5.3.0 (amd64 emulation), Kafka 4.1.2, Flink 2.3.0, scikit-learn 1.10.0, Google ADK 1.40.0, Gradio 6.34.0 and Ollama qwen3:14b. Exact Python versions are locked in uv.lock. Use a trusted copy of the model artifact only. The local lab binds all published ports to loopback. It assumes a trusted computer and does not isolate administrators or other local processes from the infrastructure ports.

Start Docker Desktop and Ollama. Install the model once with `ollama pull qwen3:14b`. In Terminal, enter the Bank4 directory. On macOS use `./start.command` or run the following steps individually in a POSIX shell. No cloud API key is used. The shell installer downloads the PostgreSQL driver and checks its digest. Local credentials are generated on first use. Keep .env, .private, caches and virtual environments out of any submission.

```sh
sh prepare.sh
. .venv/bin/activate
python -m bank.initialise
python -m bank.ontology
python -m bank.trays build
docker compose up -d --wait cube kafka ontop
python -m bank.model
python -m bank.trays
python -m bank.billing
python -m bank.graph
python -m bank.retrieval
python -m bank.stream
python -m bank.ui
```

If Cube is starting, retry bank.trays after it reports ready. An incomplete or inconsistent batch stops prediction. Existing source hashes are checked before reuse. The model command reuses the locked test metrics after first evaluation. Do not retune on TEST. The predictions and comparisons describe the initial demonstration state.

## Data platform
Follow [the integration guide](INTEGRATION.md) for the required Bank3 deployment and the analytics refresh. The recorded role-play decisions were made by the user in chat and entered through the authenticated Gradio client by Codex. See output/operational/entry_*.json. The isolated fixtures remain separate. Reproduce in a fresh working copy to preserve the evidence.

## Two human roles

1. Open .private/demo.tsv locally. Each line contains the username and a random lab password separated by a tab. Keep these private. See [the Hebrew walkthrough](DEMO_HE.html). Use the sign-out link to switch roles.
2. Sign in as C001, select P01 and explicitly request a price comparison. This only records an inquiry. The customer is below threshold, so a proactive offer is blocked. Use a customer request only when actually acting in the customer role.
3. Sign in as R001. Refresh the list, choose C001 and P01, leave the optional quantity empty and run the analysis. Check 8 transfers, PAYG 64 ILS, TRANSFER8 35 ILS and 29 ILS estimated savings. Inspect the cited terms. Create a draft, select its ID under הצעות והחלטות and review it before choosing a representative action. A rejection requires a reason. Request clarification before creating a new quote when expectations change.
4. As C001 refresh the offers and open exactly the approved ID. Choose the customer decision yourself. Acceptance schedules the change for 1 January 2027. A decline keeps PAYG. No further approval is required. The fixture covers the month boundary without advancing the operational clock.
5. To exercise the other branch, use C003, P02 and R001. For a decline, supply a reason only if provided and choose callback consent separately. R002 handles the assigned case. An unknown permission blocks calls. No customer messages are sent.
6. Refresh or log in again to verify persistence. Run `python -m bank.stream` then `python -m bank.export` to publish the newly recorded events and save fresh operational CSV and JSON files. After a decision the UI also attempts to publish and export automatically. Use the commands above to retry after an interruption.

## Reproduce the experiments

Run from an activated virtual environment in a separate terminal. Use a fresh demonstration database before completing interactive decisions. Do not run synthetic tests against a real database. Unit and integration tests use rolled-back transactions. The smoke test requires the UI and the original low-risk C001 state.

```sh
python -m bank.team
python tests/ui_smoke.py
python tests/ui_sandbox.py
python tests/ui_en_sandbox.py
python -m bank.fixture setup
docker compose -f compose.yaml -f fixture.yaml up -d --wait fixturegraph
python -m bank.fixture
docker build -f Dockerfile.flink -t flink-lesson-runtime:2.3.0-kafka5.1.0 .
python -m bank.flink_check
python -m pytest -q
docker compose -f compose.yaml -f fixture.yaml stop fixturegraph
```

The fixture setup creates a separate bank4_fixture database once and refuses to overwrite it. Its C001 and C003 scores and user decisions are explicitly artificial. Do not submit them as human decisions. The bounded replay uses a dedicated Kafka topic. The local Flink Dockerfile is reused from the assignment 2 course workshop. Check output/fixture separately from output/operational.

Stop the UI with Control+C and use `docker compose -f compose.yaml -f fixture.yaml stop` to preserve the databases. The model remains installed. Never include the generated credentials when sharing the code.

## Evidence map

- output/load.json and billing.json document the initial load and all 90 reconciled bills.
- output/*Tray.json, predictions.json, frozen.json, model.joblib and test.json cover Cube inputs and model evaluation.
- graph/*.rq, bank.owl, bank.obda and output/graph.json contain the graph definitions and observations.
- output/chunks.json and retrieval.json store source metadata, the 12 queries and ranked hits.
- output/comparison.json records the 18 local conversations. The field error includes unavailable sources. The field state records the server decision. See Report_HE.html for limitations.
- output/kafka.json, output/fixture/flink.log and flink.json document two distinct datasets.
- output/ui_smoke.json records a server API test, not a human approval.


## Decision audit

The two earlier benchmark logs are preserved under output/comparison_v1.json and output/comparison_v2.json. The current version presents actual restrictions to Qwen and removes OFFER from the permitted outputs when an eligibility condition fails. It does not pass the expected label or server verdict to the model. The benchmark measures constrained choices on the same six development scenarios, not generalization. Tools are counted at the business-operation level. Stored evidence IDs identify the available records and do not independently verify the model's reasoning.

The separate UI sandbox exercises both roles through an isolated local Gradio server and a transaction rolled back in full. Run it only before any operational approvals. It neither signs in to the interactive server nor commits decisions. Please never include .private, .env or generated passwords in a package.

## Independent verification

Assignment 4 version 2.0 requires Google ADK, retrieval, Ontop and the same language model across the three configurations. It does not prescribe an OpenAI endpoint. All 18 conversations used local Qwen3:14B. The optional OpenAI demonstration in the parent directory belongs to Assignment 3 only. No API credits or key are needed for Assignment 4.

Run `python verify_recheck.py` from this directory to validate the [second capture](output/recheck/) offline. This checks recorded outputs and does not call a model. See [verification details](ACCEPTANCE.md) for the isolation procedure and the model's classification error.

## Review changes

Use Python 3.12.16 for reproduction. Frozen metrics and model fingerprints remain mandatory. A representative may request clarification with a reason. This closes the current draft for approval. Create a new offer after clarification. The customer cannot see or accept the old draft. The route query selects candidates and the database checks branch, skill, and active status again. An empty candidate set leaves the case unassigned.

Run `python -m bank.ranking` for retrieval metrics. Nine supported questions in the original capture retrieved the expected passage at rank one. Three negative controls are evaluated separately. The sample is small and product filtering narrows the candidate set. B and C each matched six of six model decisions. This does not establish an incremental accuracy benefit from the graph. C adds graph evidence and eligibility checks. New comparison runs log actual read-tool calls, timestamps and outcomes. Historical captures predate these changes.

Run the full suite in the isolated environment described above, including tests/test_clarification.py. Before presenting, use two separate authenticated browser sessions for the representative and customer and verify persistence after refreshing.
