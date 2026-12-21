# [AWS CloudFormation](https://docs.aws.amazon.com/cloudformation/)

- [CloudFormation Template Snippets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/template-snippets.html)

AWS CloudFormation is an infrastructure-as-code (IaC) service. You describe AWS resources in a
template (YAML or JSON), and CloudFormation creates, updates and deletes them as one unit called
a **stack**.

```
template.yaml ──► CloudFormation ──► stack ──► EC2, S3, IAM role, Lambda, RDS, VPC ...
   (desired state)   (plans, creates,      (all resources share one
                      updates, rolls back)   lifecycle)
```

---

## Basic concepts

| Term                                      | Meaning                                                                                                                                                   |
| ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Template**                              | A YAML or JSON file that declares the resources and how they connect.                                                                                     |
| **Stack**                                 | A running instance of a template. Create, update and delete happen at stack level.                                                                        |
| **Stack set**                             | Deploys one template across many accounts and Regions from one place (AWS Organizations).                                                                 |
| **Resource**                              | One AWS object in the template, such as `AWS::S3::Bucket` or `AWS::Lambda::Function`. Each has a logical ID inside the template and a physical ID in AWS. |
| **Parameter**                             | An input supplied at deploy time, such as an environment name, instance type or CIDR block.                                                               |
| **Mapping**                               | A fixed lookup table, such as AMI IDs per Region.                                                                                                         |
| **Condition**                             | A true/false value that decides whether a resource is created, for example only in `prod`.                                                                |
| **Output**                                | A value the stack returns after creation, such as a bucket name or an API URL. Other stacks can import it.                                                |
| **Change set**                            | A preview of what an update will add, modify, replace or delete, before it runs.                                                                          |
| **Drift detection**                       | Checks whether resources were changed outside CloudFormation.                                                                                             |
| **Stack policy**                          | A JSON policy that blocks updates to chosen resources.                                                                                                    |
| **Intrinsic functions**                   | Built-in helpers such as `!Ref`, `!GetAtt`, `!Sub`, `!Join`, `!Select`, `!ImportValue`, `!If`.                                                            |
| **Pseudo parameters**                     | Values AWS fills in automatically: `AWS::Region`, `AWS::AccountId`, `AWS::StackName`, `AWS::StackId`.                                                     |
| **Transform / macro**                     | Expands shorthand into full resources. Examples: `AWS::Serverless-2016-10-31` (SAM), `AWS::Include`.                                                      |
| **Nested stack**                          | A stack that is created as a resource of another stack, for reuse.                                                                                        |
| **Custom resource**                       | A resource whose create, update and delete logic runs in a Lambda function or SNS-backed handler you write.                                               |
| **Deletion policy / UpdateReplacePolicy** | Controls whether a resource is kept, snapshotted or deleted when the stack is deleted or the resource is replaced.                                        |
| **Termination protection**                | Stops a stack from being deleted by accident.                                                                                                             |
| **Rollback**                              | When a create or update fails, CloudFormation reverts to the last working state by default.                                                               |
| **Service role**                          | An IAM role that CloudFormation assumes to create resources, so users need less direct permission.                                                        |
| **Registry**                              | Lets you define and publish your own resource types (CloudFormation CLI, `cfn` commands).                                                                 |
| **Infrastructure Composer**               | Visual designer that generates templates.                                                                                                                 |
| **CDK**                                   | AWS Cloud Development Kit. Writes infrastructure in TypeScript, Python and others, and synthesizes CloudFormation templates.                              |
| **SAM**                                   | AWS Serverless Application Model. A shorthand layer on CloudFormation for Lambda, API Gateway and DynamoDB.                                               |
| **Resource import**                       | Brings existing resources under stack management without recreating them.                                                                                 |
| **Git sync**                              | Deploys a template stored in a Git repository.                                                                                                            |

---

## Template structure

```yaml
AWSTemplateFormatVersion: "2010-09-09"
Description: Example template
Parameters:      # inputs at deploy time
Mappings:        # static lookup tables
Conditions:      # true/false flags
Transform:       # optional macros (e.g. SAM)
Resources:       # REQUIRED - the AWS resources
Outputs:         # values returned after deploy
```

Only `Resources` is required. Everything else is optional.

### Minimal example 01 - S3 bucket with versioning

```yaml
AWSTemplateFormatVersion: "2010-09-09"
Description: One private S3 bucket with versioning

Parameters:
  BucketSuffix:
    Type: String
    Default: demo
    AllowedPattern: "[a-z0-9-]+"

Resources:
  BackupBucket:
    Type: AWS::S3::Bucket
    DeletionPolicy: Retain
    Properties:
      BucketName: !Sub "backups-${AWS::AccountId}-${BucketSuffix}"
      VersioningConfiguration:
        Status: Enabled
      PublicAccessBlockConfiguration:
        BlockPublicAcls: true
        BlockPublicPolicy: true
        IgnorePublicAcls: true
        RestrictPublicBuckets: true

Outputs:
  BucketName:
    Value: !Ref BackupBucket
  BucketArn:
    Value: !GetAtt BackupBucket.Arn
    Export:
      Name: demo-backup-bucket-arn
```

### Minimal example 02 - EC2 instance

```yaml
Description: One EC2 instance

Resources:
  SimpleEC2Instance:
    Type: "AWS::EC2::Instance"
    Properties:
      InstanceType: t2.micro
      ImageId: "ami-0593d733c2fc5bd2e"
      Tags:
        - Key: Name
          Value: MySimpleInstance

```

---

## Common CLI commands

```bash
# check syntax and required fields (no resources created)
aws cloudformation validate-template --template-body file://template.yaml

# preview changes for an existing stack
aws cloudformation deploy --stack-name demo --template-file template.yaml \
  --no-execute-changeset

# create or update (deploy waits for completion)
aws cloudformation deploy --stack-name demo --template-file template.yaml \
  --parameter-overrides BucketSuffix=dev \
  --capabilities CAPABILITY_IAM

# status, outputs, events
aws cloudformation describe-stacks --stack-name demo --query 'Stacks[0].{Status:StackStatus,Outputs:Outputs}'
aws cloudformation describe-stack-events --stack-name demo --max-items 10

# delete
aws cloudformation delete-stack --stack-name demo
```

`--capabilities` is needed when the template creates IAM roles or policies (`CAPABILITY_IAM`),
named IAM resources (`CAPABILITY_NAMED_IAM`), or uses a macro or nested stack
(`CAPABILITY_AUTO_EXPAND`).

---

## Usages

- **Repeatable environments:** create identical dev, test and prod stacks from one template.
- **Disaster recovery:** rebuild an environment in another Region from the same template.
- **Version control:** keep infrastructure in Git and review changes like code.
- **Change safety:** change sets show the effect of an update before it runs.
- **Clean-up:** deleting a stack removes everything it created, which helps avoid leftover costs.
- **Sharing:** nested stacks and cross-stack `Export`/`ImportValue` split large systems into parts.
- **Multi-account rollouts:** StackSets deploy one baseline (IAM roles, logging, VPCs) across accounts.
- **Governance:** combine with Service Catalog, Control Tower and Config rules to limit what teams can deploy.

---

## Benefits

- **Infrastructure as code:** templates are text, so they can be reviewed, tested and versioned.
- **Consistency:** the same template gives the same result every time, which reduces manual drift.
- **Automatic dependency order:** CloudFormation works out which resources to create first from `Ref` and `GetAtt`.
- **Rollback on failure:** a failed create or update reverts to the last good state.
- **Single lifecycle:** one command creates, updates or deletes the whole system.
- **No extra charge:** you pay only for the resources it creates.
- **Broad coverage:** most AWS services, and many third-party types, are supported.
- **Safety tools:** change sets, stack policies, termination protection and deletion policies protect data.
- **Drift detection:** shows resources that were changed by hand.
- **Integrations:** works with CodePipeline, CDK, SAM, Service Catalog and Config.

---

## Limitations

- **Not every service or property is covered.** New features can lag behind the console and CLI. Check the resource type reference.
- **Stack updates can replace resources.** Some property changes destroy and recreate a resource, which can lose data unless you use `DeletionPolicy`, `UpdateReplacePolicy` or snapshots. Always read the change set first.
- **Slow feedback.** Creates and deletes can take a long time, and failures often appear only after several minutes.
- **Rollback can fail.** A stack can end in `UPDATE_ROLLBACK_FAILED`, which needs manual fixing.
- **Template size limits.** Inline templates are limited to about 51,200 bytes. Larger templates must be uploaded to S3 (the limit is then about 1 MB). Check the current quota for resources per stack and stacks per account.
- **Limited logic.** Templates are declarative. Loops and complex conditions are limited, so use CDK or Python-based tools when logic grows.
- **Hard to debug.** Errors are shown as events, which can be vague. CloudTrail and the events list help.
- **Drift is not prevented.** Anyone with console access can still change resources outside the stack.
- **Cross-stack coupling.** `Export`/`ImportValue` makes it hard to change or delete an exported value while other stacks use it.
- **Deleted stacks keep some resources** if they have a `Retain` policy, so you must clean those up yourself.
- **Learning curve.** Intrinsic functions, dependencies and IAM permissions take practice.

---

## Keywords to remember

`Template`, `Stack`, `StackSet`, `Resource`, `Parameter`, `Mapping`, `Condition`, `Output`,
`Export`, `ImportValue`, `Ref`, `Fn::GetAtt`, `Fn::Sub`, `Fn::Join`, `Fn::Select`, `Fn::If`,
`AWS::Region`, `AWS::AccountId`, `DependsOn`, `ChangeSet`, `DriftDetection`, `StackPolicy`,
`TerminationProtection`, `DeletionPolicy`, `UpdateReplacePolicy`, `Rollback`,
`UPDATE_ROLLBACK_FAILED`, `CAPABILITY_IAM`, `CAPABILITY_NAMED_IAM`, `CAPABILITY_AUTO_EXPAND`,
`NestedStack`, `Transform`, `SAM`, `CDK`, `CustomResource`, `CloudFormation Registry`,
`Infrastructure Composer`, `cfn-lint`, `cfn-guard`, `Service Role`.

---

## Practice scenarios

Work through these in a sandbox account. Run `validate-template` and read the change set before
each deploy. Delete each stack when you finish.

1. **First stack.** Write a template with one S3 bucket that has versioning and blocked public
   access. Deploy it with `aws cloudformation deploy`, then open the Outputs and check the bucket.

2. **Parameters and conditions.** Add an `Environment` parameter (`dev` or `prod`). Enable
   versioning only in `prod` with a `Condition`. Deploy twice and compare the results.

3. **Change set practice.** Change the bucket name in the template. Use `--no-execute-changeset`
   and read the change set. Note which changes are `Replacement: True`, then decide whether you
   would accept that in production.

4. **Dependencies.** Create a VPC, a subnet and a security group, where the security group uses
   `!Ref` to the VPC. Confirm the creation order in `describe-stack-events`.

5. **IAM role for Lambda.** Create a role that Lambda can assume, with a policy for one S3 bucket.
   Deploy with `CAPABILITY_NAMED_IAM` if you name the role. Compare this with the role you built
   by hand in `aws/basics/IAM`.

6. **Lambda with an S3 trigger.** Move the `s3-change-notifier` setup from
   `aws/basics/Lambda-Function/s3-change-notifier` into one template: secret, role, function,
   permission and bucket notification. Use `!GetAtt` to link them. Note the merge problem with
   bucket notifications: a template owns the whole notification config.

7. **Outputs and cross-stack export.** Stack A creates a bucket and exports its ARN. Stack B reads
   it with `!ImportValue`. Try deleting stack A while stack B uses it, and observe the error.

8. **Rollback.** Add a resource with a wrong property, such as an invalid bucket name. Deploy it,
   watch the rollback in the events, then fix the template and deploy again.

9. **Protect data.** Give a DynamoDB table or S3 bucket `DeletionPolicy: Retain` and
   `UpdateReplacePolicy: Retain`. Delete the stack and check that the resource survives. Then
   delete it manually.

10. **Stack policy and termination protection.** Add a stack policy that denies replacement of a
    resource. Try to change that resource and see it blocked. Turn on termination protection and
    try `delete-stack`.

11. **Drift detection.** Deploy a stack, change one property in the console, then run
    `aws cloudformation detect-stack-drift` and `describe-stack-resource-drifts`. Fix the drift by
    reverting the console change or updating the template.

12. **Nested stacks.** Put the VPC in a child template and the app in a parent. Pass the VPC ID
    through parameters and outputs.

13. **Conditions and mappings.** Use a `Mappings` table to choose an AMI per Region and an
    instance type per environment.

14. **Linting.** Install `cfn-lint` and run it on every template you wrote. Fix each warning, then
    compare with `cfn-guard` rules for security checks.

15. **Compare with CDK.** Write the scenario 1 bucket in CDK (TypeScript or Python), run
    `cdk synth`, and compare the output with your hand-written template.

16. **Clean-up exercise.** Deploy scenario 6, then delete the stack. List all resources afterwards
    (S3, Lambda, IAM roles, Secrets Manager, log groups) to confirm nothing is left behind.
    Compare with the manual clean-up steps in the Lambda guide.
