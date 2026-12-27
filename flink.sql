CREATE CATALOG lake WITH (
 'type'='iceberg', 'catalog-type'='rest',
 'uri'='http://polaris:8181/api/catalog', 'warehouse'='bank3',
 'credential'='{writer}', 'scope'='PRINCIPAL_ROLE:ALL',
 'oauth2-server-uri'='http://polaris:8181/api/catalog/v1/oauth/tokens',
 'header.Polaris-Realm'='POLARIS',
 'io-impl'='org.apache.iceberg.aws.s3.S3FileIO',
 's3.endpoint'='http://minio:9000', 's3.path-style-access'='true',
 's3.access-key-id'='labadmin', 's3.secret-access-key'='{S3_KEY}',
 'client.region'='us-east-1', 'cache-enabled'='false'
)
