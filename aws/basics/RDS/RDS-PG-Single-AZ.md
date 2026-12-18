# RDS PostgreSQL Single-AZ DB instance deployment (Free Tier)

```bash
# create PostgreSQL RDS - single-az db instance
aws rds create-db-instance --no-multi-tenant --engine 'postgres' --engine-version '18.3' --engine-lifecycle-support 'open-source-rds-extended-support-disabled' --db-instance-identifier 'mypostgres-1' --master-username 'master' --db-instance-class 'db.t4g.micro' --no-multi-az --db-subnet-group-name 'public-subnets' --db-name 'dba' --publicly-accessible --vpc-security-group-ids 'sg-0062195593775bf99' 'sg-054b530cea878d17c' --port '5432' --storage-type 'gp3' --allocated-storage '20' --storage-encrypted --enable-cloudwatch-logs-exports 'postgresql' --auto-minor-version-upgrade --backup-retention-period '0' --enable-performance-insights --performance-insights-retention-period '7' --copy-tags-to-snapshot --enable-iam-database-authentication --no-deletion-protection --db-parameter-group-name 'default.postgres18' --option-group-name 'default:postgres-18' --ca-certificate-identifier 'rds-ca-rsa2048-g1' --tags '{"Key":"Owner","Value":"ajay.dwivedi2007@gmail.com"}' --master-user-password 'redacted-master-user-password' --database-insights-mode 'standard' 

# for floci
aws rds create-db-parameter-group \
  --db-parameter-group-name default.postgres18 \
  --db-parameter-group-family postgres18 \
  --description "pg18 for floci"

# delete db instance
aws rds delete-db-instance --db-instance-identifier 'mypostgres-1' --skip-final-snapshot 


```



