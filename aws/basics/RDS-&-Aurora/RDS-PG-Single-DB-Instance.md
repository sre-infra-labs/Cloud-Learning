# RDS PostgreSQL Single DB instance deployment (Free Tier)

```bash
# Instance settings
DB_INSTANCE_ID="mypostgres-1"
DB_INSTANCE_CLASS="db.t4g.micro"
DB_ENGINE_VERSION="18.3"
DB_NAME="dba"
DB_USERNAME="master"
DB_PASSWORD="${RDS_PASSWORD:?set RDS_PASSWORD in your environment first}"   # not hardcoded

# Networking
VPC_ID=$(aws ec2 describe-vpcs --filters "Name=tag:Name,Values=my-vpc" --query "Vpcs[].VpcId" --output text)
# VPC_ID="vpc-f99b0f0a"
DB_SUBNET_GROUP="public-subnets"
DB_SECURITY_GROUPS=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=postgres-all" --query "SecurityGroups[].GroupId" --output text)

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

# for floci
DB_PARAM_GROUP_ARN=$(aws rds describe-db-parameter-groups --db-parameter-group-name $DB_PARAM_GROUP --query "DBParameterGroups[].DBParameterGroupArn" --output text)
echo "DB_PARAM_GROUP: ${DB_PARAM_GROUP_ARN:-not found}"

# create parameter group if not found
aws rds create-db-parameter-group \
  --db-parameter-group-name default.postgres18 \
  --db-parameter-group-family postgres18 \
  --description "pg18 for floci"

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
  --database-insights-mode standard \
  --query "DBInstance.{Name:DBInstanceIdentifier, Engine:Engine, DBName:DBName, Endpoint_Address:Endpoint.Address, Port:Endpoint.Port}"

# get the instance details like address & port
aws rds describe-db-instances --db-instance-identifier $DB_INSTANCE_ID \
    --query "DBInstances[].{Name:DBInstanceIdentifier, Engine:Engine, DBName:DBName, Endpoint_Address:Endpoint.Address, Port:Endpoint.Port}"

# connect to postgres
PGPASSWORD=$RDS_PASSWORD psql -h 172.19.0.3 -U master -d dba -p 7001

# delete db instance
aws rds delete-db-instance --db-instance-identifier "$DB_INSTANCE_ID" --skip-final-snapshot


```
