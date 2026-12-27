


CREATE CATALOG IF NOT EXISTS lake PROPERTIES (
    'type' = 'iceberg',
    'iceberg.catalog.type' = 'rest',
    'iceberg.rest.uri' = 'http://polaris:8181/api/catalog',
    'warehouse' = 'bank3',
    'iceberg.rest.security.type' = 'oauth2',
    'iceberg.rest.oauth2.credential' = '{reader}',
    'iceberg.rest.oauth2.server-uri' = 'http://polaris:8181/api/catalog/v1/oauth/tokens',
    'iceberg.rest.oauth2.scope' = 'PRINCIPAL_ROLE:ALL',
    'iceberg.rest.vended-credentials-enabled' = 'false',
    's3.endpoint' = 'http://minio:9000',
    's3.region' = 'us-east-1',
    's3.access_key' = 'labadmin',
    's3.secret_key' = '{S3_KEY}',
    'use_path_style' = 'true',
    'meta.cache.iceberg.table.ttl-second' = '0',
    'meta.cache.iceberg.schema.ttl-second' = '0'
)
