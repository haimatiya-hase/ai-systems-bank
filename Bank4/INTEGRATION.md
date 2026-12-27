# Certified analytical batch

Bank3 and Bank4 run as separate Compose projects. Bank4 owns the operational PostgreSQL database. Ontop reads this database through a restricted account. Bank3 owns the separate PostgreSQL catalog database. No bank records are stored in the catalog database.

Run Bank3 first, including its Java compiler step. After loading Bank4, training and making the two role-play decisions, run `./refresh_lake.sh` from Bank4. By default its parent is the Bank3 checkout. For a separate extraction, set `BANK3_DIR` to the absolute path of Bank3. The command runs a bounded refresh. Repeat after additional operational events. Use `python -m bank.postcheck` after the demonstrated acceptance and decline.

```mermaid
flowchart LR
  UI[Gradio] --> ADK[ADK and local Qwen]
  ADK --> PG[(Operational PostgreSQL)]
  ADK --> RAG[Product and policy retrieval]
  ADK --> Ontop --> PG
  PG --> B[Outbox and as-of views]
  B --> K[Kafka]
  K --> F[Flink bounded batch]
  F --> I[Iceberg]
  I --> M[MinIO]
  I --> P[Polaris]
  P --> D[Doris]
  M --> D
  D --> C[Cube analytics]
  C --> S[Superset operations]
  C --> ML[Feature validation and churn model]
  ML --> PG
```

The operational publisher uses port 39094. The lake publisher reads a repeatable-read snapshot of the same outbox and six trays, then sends it to a content-addressed Kafka topic on 39092. Its Flink job validates the event key, retains one identical payload per key and omits conflicting keys. A full comparison against the source rejects incomplete output. Role-specific SQL access is granted only after verification. A replay of the same successful batch reuses its private receipt. A changed batch gets a fresh topic and table.

The initial model and temporal joins are bootstrapped from the operational views through Cube on 54004. The independent calculation on port 54005 reads the certified Iceberg snapshot through Doris. The model reads five trays and validates the sixth risk tray. It checks source timestamps, features and predictions against the stored baseline. The historical views are aggregated before publication. Superset uses only Operations with its own SQL identity. Its timestamp is the latest event creation time. The batch ingestion timestamp is stored separately in output/operational/lake.json. The UI does not refresh the lake continuously.

Measured results are in [the receipt](output/operational/lake.json), [dashboard](output/operational/dashboard.json), [monthly check](output/operational/period_check.json) and six operational tray outputs. For shutdown use `docker compose -f compose.yaml -f lake.yaml -f fixture.yaml stop` before stopping Bank3.
