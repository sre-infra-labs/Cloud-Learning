# RDS PostgreSQL Single-AZ DB instance deployment (Free Tier)

```bash
# Instance settings
DB_INSTANCE_ID="mypostgres-1"
DB_INSTANCE_CLASS="db.t4g.micro"
DB_ENGINE_VERSION="18.3"
DB_NAME="dba"
DB_USERNAME="master"
DB_PASSWORD="${DB_PASSWORD:?set DB_PASSWORD in your environment first}"   # not hardcoded

# Networking
DB_SUBNET_GROUP="public-subnets"
DB_SECURITY_GROUPS=("sg-0062195593775bf99" "sg-054b530cea878d17c")
DB_PORT="5432"

# Storage and backup
DB_STORAGE_TYPE="gp3"
DB_STORAGE_GB="20"
DB_BACKUP_RETENTION_DAYS="0"
PI_RETENTION_DAYS="7"

# Parameter and option groups
DB_PARAM_GROUP="default.postgres18"
DB_OPTION_GROUP="default:postgres-18"
CA_CERT_ID="rds-ca-rsa2048-g1"

# Tags
OWNER_EMAIL="ajay.dwivedi2007@gmail.com"

# create PostgreSQL RDS - single-az db instance
aws rds create-db-instance \
  --no-multi-tenant \
  --engine postgres \
  --engine-version "$DB_ENGINE_VERSION" \
  --engine-lifecycle-support open-source-rds-extended-support-disabled \
  --db-instance-identifier "$DB_INSTANCE_ID" \
  --db-instance-class "$DB_INSTANCE_CLASS" \
  --master-username "$DB_USERNAME" \
  --master-user-password "$DB_PASSWORD" \
  --db-name "$DB_NAME" \
  --no-multi-az \
  --db-subnet-group-name "$DB_SUBNET_GROUP" \
  --publicly-accessible \
  --vpc-security-group-ids "${DB_SECURITY_GROUPS[@]}" \
  --port "$DB_PORT" \
  --storage-type "$DB_STORAGE_TYPE" \
  --allocated-storage "$DB_STORAGE_GB" \
  --storage-encrypted \
  --enable-cloudwatch-logs-exports postgresql \
  --auto-minor-version-upgrade \
  --backup-retention-period "$DB_BACKUP_RETENTION_DAYS" \
  --enable-performance-insights \
  --performance-insights-retention-period "$PI_RETENTION_DAYS" \
  --copy-tags-to-snapshot \
  --enable-iam-database-authentication \
  --no-deletion-protection \
  --db-parameter-group-name "$DB_PARAM_GROUP" \
  --option-group-name "$DB_OPTION_GROUP" \
  --ca-certificate-identifier "$CA_CERT_ID" \
  --tags "Key=Owner,Value=$OWNER_EMAIL" \
  --database-insights-mode standard

# for floci
aws rds create-db-parameter-group \
  --db-parameter-group-name default.postgres18 \
  --db-parameter-group-family postgres18 \
  --description "pg18 for floci"

# delete db instance
aws rds delete-db-instance --db-instance-identifier "$DB_INSTANCE_ID" --skip-final-snapshot


```
