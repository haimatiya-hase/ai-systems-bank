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
