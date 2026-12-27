-- Flink Kafka source, to be attached to the assignment 3 catalog.
CREATE TABLE bank4_events (
 event_id STRING, kind STRING, payload STRING, created_at STRING,
 kafka_offset BIGINT METADATA FROM 'offset' VIRTUAL,
 pt AS PROCTIME()
) WITH (
 'connector'='kafka','topic'='bank4.events.v1',
 'properties.bootstrap.servers'='kafka:19092','properties.group.id'='bank4_flink',
 'scan.startup.mode'='earliest-offset','format'='json'
);
CREATE VIEW bank4_unique AS SELECT event_id,kind,payload,created_at,kafka_offset FROM (
 SELECT *, ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY pt ASC) AS rn FROM bank4_events
) WHERE rn=1;
CREATE VIEW bank4_counts AS SELECT kind, COUNT(*) AS event_count, MAX(created_at) AS last_update
FROM bank4_unique GROUP BY kind;
