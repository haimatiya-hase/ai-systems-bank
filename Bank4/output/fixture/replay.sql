SET 'execution.runtime-mode'='batch';
SET 'execution.target'='local';
SET 'parallelism.default'='1';
SET 'sql-client.execution.result-mode'='tableau';
-- Flink Kafka source, to be attached to the assignment 3 catalog.
CREATE TABLE bank4_events (
 event_id STRING, kind STRING, payload STRING, created_at STRING,
 kafka_offset BIGINT METADATA FROM 'offset' VIRTUAL,
 partition_id INT METADATA FROM 'partition' VIRTUAL
) WITH (
 'connector'='kafka','topic'='bank4.fixture.92778ae544',
 'properties.bootstrap.servers'='kafka:19092','properties.group.id'='bank4_flink',
 'scan.startup.mode'='earliest-offset','scan.bounded.mode'='latest-offset','format'='json'
);

SELECT kind, count(*) AS event_count FROM
(SELECT kind,event_id,ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY kafka_offset) AS rn FROM bank4_events) d
WHERE rn=1 GROUP BY kind;
