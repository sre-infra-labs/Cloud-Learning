# AWS ARN (Amazon Resource Name)

An ARN is the unique identifier for one AWS resource. AWS uses it in policies, CLI output, and API calls to say exactly which resource is meant.

## Format

```
arn:partition:service:region:account-id:resource
```

Fields are separated by colons:

| Field        | Meaning                                             | Examples                                                    |
| ------------ | --------------------------------------------------- | ----------------------------------------------------------- |
| `arn`        | Fixed prefix                                        | `arn`                                                       |
| `partition`  | AWS partition                                       | `aws` (standard), `aws-cn` (China), `aws-us-gov` (GovCloud) |
| `service`    | Service namespace                                   | `ec2`, `iam`, `s3`, `rds`, `sts`                            |
| `region`     | Region, or empty for global and regionless services | `ap-south-1`, or blank for IAM and S3                       |
| `account-id` | 12-digit account ID, or empty for S3 buckets        | `000000000000`                                              |
| `resource`   | What the resource is (three shapes, see below)      |                                                             |

## The resource part

The `resource` part takes one of three shapes:

1. **Just an ID or name**, no type prefix:
   `arn:aws:s3:::backups--ajaydwivedi`
2. **`resource-type/resource-id`**, separated by a slash:
   `arn:aws:ec2:ap-south-1:000000000000:instance/i-928a34d71735d7ee0`
3. **`resource-type:resource-id`**, separated by a colon:
   `arn:aws:rds:ap-south-1:000000000000:db:mypostgres-1`

Which shape a service uses is set by that service. Check the service's documentation when you write a policy.

## Empty fields

Empty fields are normal, so `::` is expected in many ARNs:

- **IAM** is global, so the region is empty: `arn:aws:iam::<account>:role/<name>`
- **S3** has neither region nor account: `arn:aws:s3:::<bucket>/<key>`
- **EC2 instance ARNs** can have an empty account field when they come from `describe-instances`: `arn:aws:ec2:ap-south-1::instance/i-...`

## Examples

```
arn:aws:iam::000000000000:instance-profile/pgbackrest-on-ec2-access-s3-profile
  IAM is global, so region is empty. Resource is instance-profile/<name>.

arn:aws:ec2:ap-south-1::instance/i-928a34d71735d7ee0
  EC2 is regional. Account is empty in the ARN that describe-instances returns.

arn:aws:rds:ap-south-1:000000000000:db:mypostgres-1
  RDS uses resource-type:name, with a colon.

arn:aws:s3:::backups--ajaydwivedi/pgbackrest/*
  S3 has no region or account. Resource is bucket/key. The * is a wildcard.

arn:aws:sts::000000000000:assumed-role/pgbackrest-on-ec2-access-s3-role/i-928a34d71735d7ee0
  Returned by get-caller-identity. The last part is the session name,
  here the EC2 instance ID.
```

## More examples by service

### Storage and compute

| Resource             | ARN                                                                      |
| -------------------- | ------------------------------------------------------------------------ |
| S3 bucket            | `arn:aws:s3:::my-bucket`                                                 |
| S3 object            | `arn:aws:s3:::my-bucket/reports/2026/summary.csv`                        |
| EC2 instance         | `arn:aws:ec2:us-east-1:123456789012:instance/i-0abc123def4567890`        |
| EBS volume           | `arn:aws:ec2:us-east-1:123456789012:volume/vol-0123456789abcdef0`        |
| Security group       | `arn:aws:ec2:us-east-1:123456789012:security-group/sg-0123456789abcdef0` |
| Lambda function      | `arn:aws:lambda:us-east-1:123456789012:function:my-function`             |
| Lambda alias         | `arn:aws:lambda:us-east-1:123456789012:function:my-function:prod`        |
| CloudWatch log group | `arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/my-function`  |

### IAM identities

Users, groups, and roles live under the IAM service, so the region is empty. A path (such as `engineering/`) becomes part of the ARN.

| Resource             | ARN                                                               |
| -------------------- | ----------------------------------------------------------------- |
| IAM user             | `arn:aws:iam::123456789012:user/alice`                            |
| IAM user with path   | `arn:aws:iam::123456789012:user/engineering/alice`                |
| IAM group            | `arn:aws:iam::123456789012:group/developers`                      |
| IAM role             | `arn:aws:iam::123456789012:role/pgbackrest-on-ec2-access-s3-role` |
| IAM role with path   | `arn:aws:iam::123456789012:role/service-role/my-lambda-role`      |
| Instance profile     | `arn:aws:iam::123456789012:instance-profile/my-profile`           |
| Root user            | `arn:aws:iam::123456789012:root`                                  |
| Assumed-role session | `arn:aws:sts::123456789012:assumed-role/my-role/alice-session`    |

### IAM policies

Policies have ARNs, but a policy document is not one. AWS-managed policies use `aws` as the account. An inline policy has no ARN of its own; it is identified by the user, group, or role it is attached to, plus its name.

| Resource                         | ARN                                                 |
| -------------------------------- | --------------------------------------------------- |
| AWS managed: AdministratorAccess | `arn:aws:iam::aws:policy/AdministratorAccess`       |
| AWS managed: AmazonS3FullAccess  | `arn:aws:iam::aws:policy/AmazonS3FullAccess`        |
| AWS managed: AmazonEC2FullAccess | `arn:aws:iam::aws:policy/AmazonEC2FullAccess`       |
| AWS managed: ReadOnlyAccess      | `arn:aws:iam::aws:policy/ReadOnlyAccess`            |
| Customer managed policy          | `arn:aws:iam::123456789012:policy/my-custom-policy` |

### Trust (assume-role) policies

A trust policy is attached to a role and says who may assume it. The `Principal` field holds ARNs or service names. A trust policy is not a resource with its own ARN.

Trust one account's root (any principal in that account, subject to its own permissions):

```json
{ "Principal": { "AWS": "arn:aws:iam::123456789012:root" } }
```

Trust one user:

```json
{ "Principal": { "AWS": "arn:aws:iam::123456789012:user/alice" } }
```

Trust another role, for example a CI runner:

```json
{ "Principal": { "AWS": "arn:aws:iam::123456789012:role/ci-runner" } }
```

Trust an AWS service. Services have no ARN, so the value is a service name:

```json
{ "Principal": { "Service": "ec2.amazonaws.com" } }
```

Trust anyone, which is a dangerous "access anywhere" trust. Only use it with strong `Condition` keys:

```json
{ "Principal": { "AWS": "*" } }
```

Attached policies are listed by the policy ARN, not the role's. For example, `aws iam list-attached-role-policies` returns `arn:aws:iam::aws:policy/ReadOnlyAccess`.

### Permissions (Action and Resource)

A permission statement pairs an `Action` with a `Resource` ARN. `*` is a wildcard. For S3, object actions need a separate `/*` resource.

S3 full access to every bucket:

```json
{
  "Effect": "Allow",
  "Action": "s3:*",
  "Resource": ["arn:aws:s3:::*", "arn:aws:s3:::*/*"]
}
```

S3 full access to one bucket only:

```json
{
  "Effect": "Allow",
  "Action": "s3:*",
  "Resource": ["arn:aws:s3:::my-bucket", "arn:aws:s3:::my-bucket/*"]
}
```

EC2 full access (all EC2 actions, all resources):

```json
{
  "Effect": "Allow",
  "Action": "ec2:*",
  "Resource": "*"
}
```

Account admin (every action on every resource). Avoid giving this out:

```json
{
  "Effect": "Allow",
  "Action": "*",
  "Resource": "*"
}
```

### Databases

| Resource        | ARN                                                                |
| --------------- | ------------------------------------------------------------------ |
| RDS DB instance | `arn:aws:rds:us-east-1:123456789012:db:mydb`                       |
| Aurora cluster  | `arn:aws:rds:us-east-1:123456789012:cluster:my-aurora-cluster`     |
| Aurora instance | `arn:aws:rds:us-east-1:123456789012:db:my-aurora-instance-1`       |
| RDS snapshot    | `arn:aws:rds:us-east-1:123456789012:snapshot:mydb-snap-2026-12-01` |
| DynamoDB table  | `arn:aws:dynamodb:us-east-1:123456789012:table/Orders`             |

### Secrets and keys

Secrets Manager adds a random 6-character suffix to a secret's ARN. Refer to a secret by name in the console and CLI, but keep the full ARN in policies.

| Resource               | ARN                                                                            |
| ---------------------- | ------------------------------------------------------------------------------ |
| Secrets Manager secret | `arn:aws:secretsmanager:us-east-1:123456789012:secret:prod/db-password-AbCdEf` |
| SSM parameter          | `arn:aws:ssm:us-east-1:123456789012:parameter/app/db/password`                 |
| KMS key                | `arn:aws:kms:us-east-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab`  |
| KMS alias              | `arn:aws:kms:us-east-1:123456789012:alias/my-key`                              |

### Containers

| Resource            | ARN                                                                         |
| ------------------- | --------------------------------------------------------------------------- |
| ECS cluster         | `arn:aws:ecs:us-east-1:123456789012:cluster/my-cluster`                     |
| ECS service         | `arn:aws:ecs:us-east-1:123456789012:service/my-cluster/web`                 |
| ECS task definition | `arn:aws:ecs:us-east-1:123456789012:task-definition/web:3`                  |
| ECS task            | `arn:aws:ecs:us-east-1:123456789012:task/my-cluster/0123456789abcdef`       |
| EKS cluster         | `arn:aws:eks:us-east-1:123456789012:cluster/my-cluster`                     |
| EKS node group      | `arn:aws:eks:us-east-1:123456789012:nodegroup/my-cluster/ng-workers/<uuid>` |
| ECR repository      | `arn:aws:ecr:us-east-1:123456789012:repository/my-app`                      |

### Billing and accounts

Budgets and Organizations accounts have ARNs. Billing view ARNs follow the same pattern, but check the exact form in your console before you rely on it.

| Resource                     | ARN                                                                       |
| ---------------------------- | ------------------------------------------------------------------------- |
| AWS Budget                   | `arn:aws:budgets::123456789012:budget/monthly-cap`                        |
| Organizations member account | `arn:aws:organizations::111111111111:account/o-exampleorgid/222222222222` |
| Billing view (verify)        | `arn:aws:billing::123456789012:billingview/<id>`                          |

### Not ARNs

Some things people call "the role" or "the profile" do not have ARNs of their own:

- **A named CLI profile** in `~/.aws/config` has no ARN. The role or user it points at does.
- **An inline policy** has no ARN. Use the parent user, group, or role plus the policy name.
- **A service principal** such as `ec2.amazonaws.com` is a service name, not an ARN.

## Where you see ARNs

- **IAM policies:** the `Resource` field takes ARNs, and it can contain `*` wildcards.
- **Roles and instance profiles:** the resource path starts with `role/` or `instance-profile/`.
- **`aws sts get-caller-identity`:** returns the ARN of the caller. An ARN with `assumed-role/` means a role; `user/` means an IAM user.
- **CLI output:** many `describe-*` commands return ARNs as fields.

## Quick reading checklist

1. Split on `:`. You get `arn`, partition, service, region, account, and the resource.
2. In the resource, find the first `/` or `:`. The part before it is the resource type.
3. Empty region or account is normal for global services and S3.
