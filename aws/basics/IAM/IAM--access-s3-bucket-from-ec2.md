# [AWS IAM](../../cheat-sheets/aws-iam.png)

## Create iam policy to allow full access to s3 bucket from ec2 instance

- create an IAM **role** that EC2 can assume
- a **policy** that lists what the role may do
- an **instance profile** that wraps the role so EC2 can use it
- attach the profile to the instance
- instance gets temporary credentials automatically, so no access keys go on the box.

### Step 1: Create the bucket

```bash
export BUCKET=my-app-bucket-demo-001

# Check whether the bucket already exists (empty output = not there yet)
aws s3api list-buckets --query "Buckets[?Name=='$BUCKET'].Name" --output text

aws s3api create-bucket --bucket "$BUCKET" \
  --create-bucket-configuration LocationConstraint=ap-south-1
```

### Step 2: Write the trust policy (who may assume the role)

This says "the EC2 service may assume this role." It's the only thing that lets EC2 use it.

```bash
cat > trust.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "ec2.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
EOF
```


### Step 3: Create the role

```bash
# Check whether the role already exists (NoSuchEntity = not there yet)
aws iam get-role --role-name ec2-s3-access-role --query "Role.Arn" --output text

aws iam create-role --role-name ec2-s3-access-role \
  --assume-role-policy-document file://trust.json
```


### Step 4: Write the permissions policy (what the role may do)

Least privilege: list and read/write only this one bucket.

```bash
export BUCKET=my-app-bucket-demo-001
cat > s3-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::${BUCKET}"
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::${BUCKET}/*"
    }
  ]
}
EOF
```

**ListBucket** applies to the bucket ARN. The object actions apply to `bucket/*`. Mixing those up is the most common mistake here.


### Step 5: Attach the policy to the role

```bash
# Check which inline policies the role already has, and the current document if it exists
aws iam list-role-policies --role-name ec2-s3-access-role
aws iam get-role-policy --role-name ec2-s3-access-role --policy-name s3-bucket-access

aws iam put-role-policy --role-name ec2-s3-access-role \
  --policy-name s3-bucket-access --policy-document file://s3-policy.json
```


### Step 6: Wrap the role in an instance profile

EC2 attaches instance profiles, not roles directly.

```bash
# Check whether the profile already exists and which roles it holds (NoSuchEntity = not there yet)
aws iam get-instance-profile --instance-profile-name ec2-s3-access-profile

aws iam create-instance-profile --instance-profile-name ec2-s3-access-profile
aws iam add-role-to-instance-profile \
  --instance-profile-name ec2-s3-access-profile \
  --role-name ec2-s3-access-role
```

Checkpoint: `aws iam get-instance-profile --instance-profile-name ec2-s3-access-profile` should show your role under **Roles**.


### Step 7: Attach the profile to the instance (needs a running instance)

```bash
# Check the instance's current profile (empty = none attached yet)
aws ec2 describe-iam-instance-profile-associations \
  --filters Name=instance-id,Values=i-0a05d918437ced6df

aws ec2 associate-iam-instance-profile \
  --instance-id i-0a05d918437ced6df \
  --iam-instance-profile Name=ec2-s3-access-profile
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
aws s3 ls s3://my-app-bucket-demo-001
echo "hello" > t.txt && aws s3 cp t.txt s3://my-app-bucket-demo-001/
aws s3 cp s3://my-app-bucket-demo-001/t.txt -

# Negative test: a bucket the role isn't allowed to use should fail with AccessDenied
aws s3 ls s3://some-other-bucket
```



