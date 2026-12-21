# S3 change notifier (Lambda + Gmail SMTP)

Sends an email whenever an object under `s3://backups--ajaydwivedi/personal/` is
added (`ObjectCreated:*`), updated (an overwrite is also an `ObjectCreated` event) or
deleted (`ObjectRemoved:*`). The email contains the event name, bucket, key, size,
ETag, time and principal.

```
S3 (backups--ajaydwivedi, prefix personal/)
  └─ event notification ──► Lambda (s3-change-notifier)
                               ├─ reads smtp_user / smtp_password ◄── Secrets Manager
                               └─ SMTP STARTTLS :587 ──► smtp.gmail.com ──► your inbox
```

Region: `ap-south-1`. AWS does not provide default SMTP credentials; the only AWS-native
option is SES. This guide uses Gmail as requested.

## Summary of steps

1. **Gmail:** turn on 2-Step Verification and create an App password (section 0).
2. **Shell:** set `SMTP_USER`, `MAIL_FROM`, `MAIL_TO` and the other variables (section 1).
3. **Secret:** store `smtp_user` and `smtp_password` in Secrets Manager (2.2).
4. **IAM role:** create the Lambda role with log access and read access to that one secret (2.3).
5. **Lambda:** create the function with the environment variables, then export `LAMBDA_ARN` (2.4).
6. **Permission:** allow S3 to invoke the function (2.5).
7. **Bucket notification:** merge the `personal/` rule into the bucket's config (2.6).
8. **Test:** upload and delete a file under `personal/`, then check the logs and your inbox (3).

Before creating anything, run the **get / describe** command for each resource. Create it only
if it does not exist. To change environment variables on an existing function, use "Fix Lambda
environment variables" under section 2.4.

---

## 0. Gmail prerequisites (manual, one time)

1. Turn on 2-Step Verification for the Gmail account.
2. Create an **App password** (Google Account → Security → App passwords). Copy the
   16-character value. Regular account passwords do not work with SMTP.

---

## 1. Set variables

```bash
export AWS_REGION=ap-south-1
export ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export BUCKET=backups--ajaydwivedi
export PREFIX=personal/
export SECRET_NAME=s3-change-notifier/smtp
export ROLE_NAME=s3-change-notifier-role
export FN_NAME=s3-change-notifier
export SMTP_USER=sqlagentservice@gmail.com         # Gmail account that logs in (stored in the secret)
export MAIL_FROM=sqlagentservice+aws-alerts@gmail.com          # sender shown in the email (see note below)
export MAIL_TO=sqlagentservice+aws-alerts@gmail.com       # recipient; can be any address
```

These three can all differ. `SMTP_USER` is only used to log in, so it goes in the secret.
`MAIL_FROM` and `MAIL_TO` are plain Lambda environment variables.

---

## 2. Check-then-create workflow

For every resource: run the **get / describe** command first. If it returns the resource, it
exists, so inspect it and skip the create step. If it fails with `ResourceNotFound`,
`NoSuchEntity`, `NoSuchBucket` or `404`, it does not exist, so run the create step.

### 2.1 S3 bucket

```bash
# get: does the bucket exist and can I access it? (no output = success)
aws s3api head-bucket --bucket "$BUCKET" && echo "EXISTS" 

# describe: region, and what is already under the prefix
aws s3api get-bucket-location --bucket "$BUCKET"
aws s3api list-objects-v2 --bucket "$BUCKET" --prefix "$PREFIX" --max-items 5 \
  --query '{Count:KeyCount,Sample:Contents[].Key}'
```

Create: not needed. The bucket already exists.

### 2.2 Secret (SMTP credentials)

```bash
# get / describe: metadata only, the secret value is NOT printed
aws secretsmanager list-secrets --region "$AWS_REGION" \
  --filter Key=name,Values="$SECRET_NAME" --query 'SecretList[].{Name:Name,ARN:ARN,Updated:LastChangedDate}'
aws secretsmanager describe-secret --secret-id "$SECRET_NAME" --region "$AWS_REGION"

# to retrieve secret
aws secretsmanager get-secret-value --secret-id $SECRET_NAME --query "SecretString" --output text | jq -c '.'
```

Create: the password is read silently so it does not end up in shell history.

```bash
read -rsp "Gmail app password: " GMAIL_APP_PW; echo
aws secretsmanager create-secret --region "$AWS_REGION" --name "$SECRET_NAME" \
  --description "SMTP credentials for s3-change-notifier" \
  --secret-string "$(jq -nc --arg u "$SMTP_USER" --arg p "$GMAIL_APP_PW" '{smtp_user:$u, smtp_password:$p}')"
unset GMAIL_APP_PW
```

If the secret exists but the value is wrong, update it with
`aws secretsmanager put-secret-value --secret-id "$SECRET_NAME" --secret-string ...`.

### 2.3 IAM role for the Lambda

```bash
# get / describe
aws iam get-role --role-name "$ROLE_NAME" --query 'Role.{Name:RoleName,ARN:Arn,Created:CreateDate}'
aws iam list-attached-role-policies --role-name "$ROLE_NAME"
aws iam list-role-policies --role-name "$ROLE_NAME"
```

Create (only if `get-role` returned `NoSuchEntity`):

```bash
cat > /tmp/trust.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "lambda.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
EOF
aws iam create-role --role-name "$ROLE_NAME" --assume-role-policy-document file:///tmp/trust.json

# CloudWatch Logs permissions
aws iam attach-role-policy --role-name "$ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

# read only this one secret
cat > /tmp/read-secret.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": "secretsmanager:GetSecretValue",
    "Resource": "arn:aws:secretsmanager:${AWS_REGION}:${ACCOUNT_ID}:secret:${SECRET_NAME}-*"
  }]
}
EOF
aws iam put-role-policy --role-name "$ROLE_NAME" \
  --policy-name read-smtp-secret --policy-document file:///tmp/read-secret.json

# IAM is eventually consistent, so wait before creating the function
sleep 10
```

### 2.4 Lambda function

```bash
# get / describe
aws lambda get-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --query '{Name:FunctionName,Runtime:Runtime,Role:Role,Memory:MemorySize,Timeout:Timeout,Env:Environment.Variables,Updated:LastModified}'
aws lambda list-functions --region "$AWS_REGION" --query 'Functions[].FunctionName'
```

Create:

```bash
cd /stale-storage/GitHub/Cloud-Learning/aws/basics/Lambda-Function/s3-change-notifier
zip -j /tmp/s3-change-notifier.zip lambda_function.py # strip away any junk path

# pass zip as raw binary file (image, certificates, zip files etc)
aws lambda create-function --region "$AWS_REGION" \
  --function-name "$FN_NAME" \
  --runtime python3.13 \
  --handler lambda_function.lambda_handler \
  --role "arn:aws:iam::${ACCOUNT_ID}:role/${ROLE_NAME}" \
  --zip-file fileb:///tmp/s3-change-notifier.zip \
  --timeout 30 --memory-size 128 \
  --environment "Variables={SECRET_NAME=${SECRET_NAME},SMTP_HOST=smtp.gmail.com,SMTP_PORT=587,MAIL_FROM=${MAIL_FROM},MAIL_TO=${MAIL_TO}}"

export LAMBDA_ARN=$(aws lambda get-function-configuration --function-name "$FN_NAME" \
  --region "$AWS_REGION" --query FunctionArn --output text)
```

To update code later: `aws lambda update-function-code --function-name "$FN_NAME" --zip-file fileb:///tmp/s3-change-notifier.zip`.

#### Fix Lambda environment variables

Updating environment variables replaces the whole set, so always include every variable.

```bash
# check the current values
aws lambda get-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --query 'Environment.Variables'

# set all variables (values come from your shell)
aws lambda update-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --environment "Variables={SECRET_NAME=${SECRET_NAME},SMTP_HOST=smtp.gmail.com,SMTP_PORT=587,MAIL_FROM=${MAIL_FROM},MAIL_TO=${MAIL_TO}}"

# confirm
aws lambda get-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --query 'Environment.Variables'
```

### 2.5 Permission for S3 to invoke the Lambda

```bash
# get / describe
aws lambda get-policy --function-name "$FN_NAME" --region "$AWS_REGION" 2>&1
```

Create (if the statement `s3-invoke` is not listed):

```bash
aws lambda add-permission --region "$AWS_REGION" \
  --function-name "$FN_NAME" \
  --statement-id s3-invoke \
  --action lambda:InvokeFunction \
  --principal s3.amazonaws.com \
  --source-arn "arn:aws:s3:::${BUCKET}" \
  --source-account "$ACCOUNT_ID"
```

### 2.6 S3 event notification

Bucket notifications replace the whole configuration on `put`, so existing rules must be
kept. Read the current config first and merge into it.

```bash
# get / describe (prints {} if none is configured)
aws s3api get-bucket-notification-configuration --bucket "$BUCKET"
```

Create or add the rule (merges into any existing configuration):

```bash
# fail early if the variables from section 1 and 2.4 are not set in this shell
: "${BUCKET:?BUCKET not set - run the export block in section 1}"
: "${PREFIX:?PREFIX not set - run the export block in section 1}"
: "${LAMBDA_ARN:?LAMBDA_ARN not set - run the export at the end of 2.4}"

if aws s3api get-bucket-notification-configuration --bucket "$BUCKET" > /tmp/notif-existing.json; then
  # real AWS returns {} when there are no rules; some emulators (e.g. floci) return an empty body
  [ -s /tmp/notif-existing.json ] || echo '{}' > /tmp/notif-existing.json
else
  echo "could not read existing notification config"; false
fi
jq -e . /tmp/notif-existing.json > /dev/null || { echo "existing notification config is not valid JSON"; false; }

jq --arg arn "$LAMBDA_ARN" --arg prefix "$PREFIX" '
  .LambdaFunctionConfigurations = ((.LambdaFunctionConfigurations // []) + [{
    "Id": "s3-change-notifier",
    "LambdaFunctionArn": $arn,
    "Events": ["s3:ObjectCreated:*", "s3:ObjectRemoved:*"],
    "Filter": {"Key": {"FilterRules": [{"Name": "prefix", "Value": $prefix}]}}
  }])' /tmp/notif-existing.json > /tmp/notif.json

aws s3api put-bucket-notification-configuration --bucket "$BUCKET" \
  --notification-configuration file:///tmp/notif.json
```

### 2.7 CloudWatch log group (created automatically on first run)

```bash
aws logs describe-log-groups --region "$AWS_REGION" \
  --log-group-name-prefix "/aws/lambda/$FN_NAME" --query 'logGroups[].logGroupName'
```

---

## 3. Test

```bash
echo "hello $(date -u +%FT%TZ)" > /tmp/test-notify.txt

# add (ObjectCreated)
aws s3 cp /tmp/test-notify.txt "s3://${BUCKET}/${PREFIX}test-notify.txt"

# delete (ObjectRemoved)
aws s3 rm "s3://${BUCKET}/${PREFIX}test-notify.txt"

# watch the Lambda logs
aws logs tail "/aws/lambda/${FN_NAME}" --region "$AWS_REGION" --follow
```

Each event should produce one email. A multipart upload can produce one email per part,
depending on how the object is written.

---

## 4. Update Environment variables

```bash
# 0. Check variables
echo "MAIL_TO=$MAIL_TO MAIL_FROM=$MAIL_FROM SECRET_NAME=$SECRET_NAME"

# 1. Check the current values
aws lambda get-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --query 'Environment.Variables'

# 2. Set all variables (uses the values in your shell)
aws lambda update-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --environment "Variables={SECRET_NAME=${SECRET_NAME},SMTP_HOST=smtp.gmail.com,SMTP_PORT=587,MAIL_FROM=${MAIL_FROM},MAIL_TO=${MAIL_TO}}"

# 3. Confirm the new values
aws lambda get-function-configuration --function-name "$FN_NAME" --region "$AWS_REGION" \
  --query 'Environment.Variables'

```


## 5. Clean-up (reverse order)

```bash
# remove the S3 rule (set an empty config, or re-put the file without the rule)
echo '{}' > /tmp/empty.json
aws s3api put-bucket-notification-configuration --bucket "$BUCKET" --notification-configuration file:///tmp/empty.json

aws lambda remove-permission --function-name "$FN_NAME" --statement-id s3-invoke --region "$AWS_REGION"
aws lambda delete-function --function-name "$FN_NAME" --region "$AWS_REGION"
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name read-smtp-secret
aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam delete-role --role-name "$ROLE_NAME"
aws secretsmanager delete-secret --secret-id "$SECRET_NAME" --recovery-window-in-days 7
```

Clean-up step 1 removes every bucket notification. If other rules exist, re-run 2.6 using a
`jq` filter that drops only the `s3-change-notifier` entry.

---

## Notes

- Gmail only sends as the account that logged in (`SMTP_USER`), or as an alias you added under
  Gmail Settings → Accounts → "Send mail as" and verified. Any other `MAIL_FROM` is replaced
  by Gmail with `SMTP_USER`. `MAIL_TO` has no such restriction.
- Gmail sends are limited to a few hundred per day. A bulk copy of many objects will hit that
  limit, so consider SES for high volume.
- The Lambda has no VPC config, so it can reach `smtp.gmail.com` directly.
- Secret values are never printed by the commands above. Only `describe-secret` and
  `list-secrets` are used for checks.
