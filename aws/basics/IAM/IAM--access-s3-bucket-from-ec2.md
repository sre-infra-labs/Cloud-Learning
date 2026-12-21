# [AWS IAM](../../cheat-sheets/aws-iam.png)

## Create iam policy to allow full access to s3 bucket from ec2 instance

- create an IAM **role** that EC2 can assume
- a **policy** that lists what the role may do
- an **instance profile** that wraps the role so EC2 can use it
- attach the profile to the instance
- instance gets temporary credentials automatically, so no access keys go on the box.

### Step 1: Create the bucket

```bash
export BUCKET="backups--ajaydwivedi"
export BUCKET_PREFIX="pgbackrest"
export IAM_ROLE_NAME="pgbackrest-on-ec2-access-s3-role"
export IAM_ROLE_PERMISSIONS_POLICY_NAME="pgbackrest-on-ec2-access-s3-policy"
export INSTANCE_PROFILE="pgbackrest-on-ec2-access-s3-profile"

# Check whether the bucket already exists (empty output = not there yet)
aws s3api list-buckets --query "Buckets[?Name=='$BUCKET'].Name" --output text

aws s3api create-bucket --bucket "$BUCKET" \
  --create-bucket-configuration LocationConstraint=ap-south-1
```

### Step 2: Write the trust policy (who may assume the role)

This says "the EC2 service may assume this role." It's the only thing that lets EC2 use it.

```bash
cat > /tmp/trust.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "AllowEC2InstanceAssumePgbackrest",
    "Effect": "Allow",
    "Principal": {"Service": "ec2.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
EOF
```


### Step 3: Create the role

```bash
export BUCKET="backups--ajaydwivedi"
export BUCKET_PREFIX="pgbackrest"
export IAM_ROLE_NAME="pgbackrest-on-ec2-access-s3-role"
export IAM_ROLE_PERMISSIONS_POLICY_NAME="pgbackrest-on-ec2-access-s3-policy"
export INSTANCE_PROFILE="pgbackrest-on-ec2-access-s3-profile"

# Check whether the role already exists (NoSuchEntity = not there yet)
aws iam get-role --role-name $IAM_ROLE_NAME --query "Role.Arn" --output text
aws iam get-role --role-name "$IAM_ROLE_NAME" --query "Role.AssumeRolePolicyDocument"

aws iam create-role --role-name $IAM_ROLE_NAME --assume-role-policy-document file:///tmp/trust.json
```


### Step 4: Write the permissions policy (what the role may do)

Least privilege: list and read/write only this one bucket.

```bash
export BUCKET="backups--ajaydwivedi"
export BUCKET_PREFIX="pgbackrest"
export IAM_ROLE_NAME="pgbackrest-on-ec2-access-s3-role"
export IAM_ROLE_PERMISSIONS_POLICY_NAME="pgbackrest-on-ec2-access-s3-policy"
export INSTANCE_PROFILE="pgbackrest-on-ec2-access-s3-profile"

cat > /tmp/s3-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::${BUCKET}",
      "Condition": {
        "StringLike": {
          "s3:prefix": [
            "${BUCKET_PREFIX}",
            "${BUCKET_PREFIX}/*"
          ]
        }
      }
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::${BUCKET}/${BUCKET_PREFIX}/*"
    }
  ]
}
EOF

```

**ListBucket** applies to the bucket ARN. The object actions apply to `bucket/*`. Mixing those up is the most common mistake here.


### Step 5: Attach the policy to the role

```bash
export BUCKET="backups--ajaydwivedi"
export BUCKET_PREFIX="pgbackrest"
export IAM_ROLE_NAME="pgbackrest-on-ec2-access-s3-role"
export IAM_ROLE_PERMISSIONS_POLICY_NAME="pgbackrest-on-ec2-access-s3-policy"
export INSTANCE_PROFILE="pgbackrest-on-ec2-access-s3-profile"

# Check managed policy & if its attached
aws iam list-policies --query "Policies[?PolicyName=='${IAM_ROLE_PERMISSIONS_POLICY_NAME}'].[PolicyName,Arn]" --output table
aws iam list-attached-role-policies --role-name $IAM_ROLE_NAME

# Create policy
POLICY_ARN=$(aws iam create-policy \
  --policy-name $IAM_ROLE_PERMISSIONS_POLICY_NAME --policy-document file:///tmp/s3-policy.json \
  --query "Policy.Arn" --output text)
echo "Created Policy ARN: $POLICY_ARN"

# Attach the policy to the IAM Role
aws iam attach-role-policy \
  --role-name $IAM_ROLE_NAME \
  --policy-arn "$POLICY_ARN"
```


### Step 6: Wrap the role in an instance profile

EC2 attaches instance profiles, not roles directly.

```bash
export BUCKET="backups--ajaydwivedi"
export BUCKET_PREFIX="pgbackrest"
export IAM_ROLE_NAME="pgbackrest-on-ec2-access-s3-role"
export IAM_ROLE_PERMISSIONS_POLICY_NAME="pgbackrest-on-ec2-access-s3-policy"
export INSTANCE_PROFILE="pgbackrest-on-ec2-access-s3-profile"

# Check whether the profile already exists and which roles it holds (NoSuchEntity = not there yet)
aws iam get-instance-profile --instance-profile-name $INSTANCE_PROFILE

# Create Instance profile, and add role to it
aws iam create-instance-profile --instance-profile-name $INSTANCE_PROFILE
aws iam add-role-to-instance-profile --instance-profile-name $INSTANCE_PROFILE --role-name $IAM_ROLE_NAME
```

Checkpoint: `aws iam get-instance-profile --instance-profile-name $INSTANCE_PROFILE` should show your role under **Roles**.


### Step 7: Attach the profile to the instance (needs a running instance)

```bash
export BUCKET="backups--ajaydwivedi"
export BUCKET_PREFIX="pgbackrest"
export IAM_ROLE_NAME="pgbackrest-on-ec2-access-s3-role"
export IAM_ROLE_PERMISSIONS_POLICY_NAME="pgbackrest-on-ec2-access-s3-policy"
export INSTANCE_PROFILE="pgbackrest-on-ec2-access-s3-profile"
export EC2_INSTANCE_ID="i-0a05d918437ced6df"

# Check the instance's current profile (empty = none attached yet)
aws ec2 describe-iam-instance-profile-associations --filters Name=instance-id,Values=$EC2_INSTANCE_ID

aws ec2 associate-iam-instance-profile --instance-id $EC2_INSTANCE_ID --iam-instance-profile Name=$INSTANCE_PROFILE
  # or
  aws ec2 replace-iam-instance-profile-association --association-id iip-assoc-otve2v1gchfq2b1s8 --iam-instance-profile Name="$INSTANCE_PROFILE"

```

This doesn't reach a running OS. The instance picks up the role through the metadata service. Creating the profile and role can take a few seconds to show up.


### Step 8: Verify from inside the instance

```bash
# ssh to ec2
ssh root@10.0.101.15 -i ~/.ssh/floci-ssh-key.pem

# For floci, update AWS_ENDPOINT_URL temporarily
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
export AWS_DEFAULT_REGION=ap-south-1
export AWS_ENDPOINT_URL=http://floci-aws:4566
export AWS_EC2_METADATA_SERVICE_ENDPOINT=http://floci-aws:9169

aws sts get-caller-identity
    {
      "UserId": "AROAE1BARUOCL92XP0TQ:i-0a05d918437ced6df",
      "Account": "000000000000",
      "Arn": "arn:aws:sts::000000000000:assumed-role/pgbackrest-on-ec2-access-s3-role/i-0a05d918437ced6df"
    }

# For floci, add AWS_ENDPOINT_URL in profile.d
docker exec floci-aws-ec2-i-0a05d918437ced6df sh -c \
  "echo 'export AWS_ENDPOINT_URL=http://172.19.0.2:4566' > /etc/profile.d/floci.sh && chmod 644 /etc/profile.d/floci.sh"

# Fetch an IMDSv2 token and show which role the instance has
TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
  http://169.254.169.254/latest/meta-data/iam/security-credentials/

# Confirm the identity the CLI sees (no keys configured on the instance)
aws sts get-caller-identity

# Test the bucket
aws s3 ls s3://backups--ajaydwivedi
echo "hello" > t.txt && "pgbackrest"aws s3 cp t.txt s3://backups--ajaydwivedi/
aws s3 cp s3://backups--ajaydwivedi/t.txt -"pgbackrest"
"pgbackrest"
# Negative test: a bucket the role isn't allowed to use should fail with AccessDenied
aws s3 ls s3://some-other-bucket
```



