# Assignment 4 verification

The [test log](output/tests.log) records the final regression suite. Fixture data is separate from operational role-play evidence. Tests that mutate business state run against a dedicated baseline PostgreSQL database in rolled-back transactions. Ontop reads the operational graph in those baseline tests. The test-only graph has its own endpoint and database for the concurrency scenario.

| Requirement | Input and expected outcome | Evidence |
|---|---|---|
| 1 | High-risk fixture and two matching decisions yield one order. Real scores for all ten customers remain below threshold. | [Fixture](output/fixture/evidence.json), [model](output/predictions.json) |
| 2 | C001 has no proactive outreach. Only a customer request allows a quote. | test_low, [comparisons](output/comparison.json) |
| 3 | Two transfers give zero savings. Seven transfers require a new review. | test_updated_quantity_new_offer_no_carried_approval |
| 4 | Representative rejection creates no order and no customer decision. | test_rep, test_representative_rejection_side_effects |
| 5 | C003 stays on PAYG. One case goes to R002 without invented reason. | [Cases](output/operational/retention_cases.csv), test_decline |
| 6 | Timeout and expiry cannot schedule a change. | test_expiry, test_no_response_does_not_create_customer_decision |
| 7 | Do-not-contact overrides permission. Unknown permission prevents a call. | Four test_decline variants |
| 8 | PAYG in December and TRANSFER8 in January. Historical bills reconcile. | [Billing](output/operational/period_check.json), [baseline](output/billing.json) |
| 9 | For 0, 4, 8 and 10 units the fee is 35, 35, 35 and 51 ILS. | test_prices |
| 10 | A modified rate or row version invalidates the quote. | test_stale, test_stale_assignment |
| 11 | Concurrent retries, another offer and a fault after the outbox write cannot duplicate the change. | test_accept_and_retry, test_failure_rolls_back, [concurrent fixture](output/fixture/evidence.json) |
| 12 | Another branch or wrong actor receives a server error. | test_denied, [graph](output/graph.json) |
| 13 | The temporal profile query reflects the old and new assignment on either side of January. | [Profile and bill](output/operational/period_check.json) |
| 14 | Future labels are excluded. Obsolete or inconsistent content cannot substantiate a price. | test_retrieval, [12 retrieval checks](output/retrieval.json), [features](output/frozen.json) |

Run the capture regression before replacing the recorded outputs with your own role-play. The chat-entry receipts describe this specific run. Future manual UI decisions use the normal server audit. They must not reuse the original receipt IDs.

## Second verification run

The [27 tests](output/recheck/pytest.log) passed. The [ADK comparison](output/recheck/comparison.json) used six scenarios and three configurations on the baseline test database. All 18 server states matched the expected outcomes. The language model selected the expected reason in 17 cases. For C007 in A it returned LOW_RISK. The server enforced CONTACT_BLOCKED. Both B and C selected CONTACT_BLOCKED.

The authenticated [smoke test](output/recheck/ui_smoke.json) ran on port 57864. Both [Hebrew](output/recheck/ui_sandbox.json) and [English](output/recheck/ui_en_sandbox.json) suites used a clean bank4_tests baseline with rollback. The verification harness redirected the database connection and smoke port for isolation. The operational Ontop endpoint supplied the baseline graph. The [concurrent fixture](output/recheck/evidence.json) used a separate database and an Ontop instance on 58086. [Kafka and Flink](output/recheck/flink.json) processed 599 distinct events and 599 duplicates. No automated test decisions count as human approvals.

The [period check](output/recheck/period_check.json) used the existing human decisions. The [90 historical bills](output/recheck/billing.json), [12 retrieval cases](output/recheck/retrieval.json), [graph queries](output/recheck/graph.json) and [10 predictions](output/recheck/predictions.json) were checked again. The frozen classifier was reused without retuning on the test split.
