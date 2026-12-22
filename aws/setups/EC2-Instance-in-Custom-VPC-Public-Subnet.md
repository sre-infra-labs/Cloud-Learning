# EC2 Instance in a Custom VPC Public Subnet

This note builds the same instance as `tf-aws/tf-module-standalone-pg-on-ec2`, with the AWS CLI and with CloudFormation. The instance is a PostgreSQL host with SSH, placed in a public subnet of an existing VPC.

It assumes the VPC and subnets from [VPC-Subnets-SecurityGroups.md](VPC-Subnets-SecurityGroups.md) already exist, and that the IAM instance profile `pgbackrest-on-ec2-access-s3-profile` exists.

## What the Terraform module builds

| Item                  | Value                                                                          |
| --------------------- | ------------------------------------------------------------------------------ |
| Instance name         | `my-postgres` (tag `Name`), plus tag `Owner` set to the owner email             |
| AMI                   | `ami-0593d733c2fc5bd2e` (Amazon Linux 2023 image used by the module)            |
| Instance type         | `t2.micro`                                                                     |
| Key pair              | `ssh-key`                                                                      |
| VPC                   | Looked up by tag `Name = my-vpc`                                               |
| Subnet                | `public-subnet-az1`, looked up by tag `Name` inside that VPC                   |
| Public IP             | Yes. Set because the subnet name contains `public`                             |
| Security group        | `my-postgres-sg`: ingress tcp/22 and tcp/5432 from `0.0.0.0/0`; egress all     |
| Root volume           | 8 GiB gp3                                                                      |
| IAM instance profile  | `pgbackrest-on-ec2-access-s3-profile`                                          |
| User data             | First-boot script: installs tools, creates the `ansible` user with passwordless sudo, copies SSH keys |
| Wait                  | AWS only: wait up to 300 s for "2/2 checks passed"                              |

Terraform also writes the public IP into `hosts.yaml` for Ansible. The CLI section does the same with `sed`.

> [!NOTE]
> The module is in `ap-south-1` and uses `ec2-user` as the login user on AWS.

### First-boot script

This is the cloud-init script from the module, without the Floci-only parts. Save it as `user-data.sh`. Replace `<login-user>` with the account you SSH in with.

```bash
#!/bin/bash
set -euxo pipefail
dnf install -y nano vim-enhanced less
dnf install -y sudo
install -d -m 750 /etc/sudoers.d
id -u ansible >/dev/null 2>&1 || useradd -m ansible
getent group sudo-nopw >/dev/null || groupadd sudo-nopw
echo '%sudo-nopw ALL=(ALL:ALL) NOPASSWD: ALL' > /etc/sudoers.d/sudo-nopw
echo '<login-user> ALL=(ALL) NOPASSWD: /sbin/shutdown, /sbin/poweroff, /sbin/reboot' > /etc/sudoers.d/shutdown
chmod 440 /etc/sudoers.d/sudo-nopw /etc/sudoers.d/shutdown
visudo -cf /etc/sudoers.d/sudo-nopw
visudo -cf /etc/sudoers.d/shutdown
usermod -aG sudo-nopw ansible
# Give ansible the same SSH keys as the default login account.
# ec2-user first: on AWS, root's authorized_keys has a forced command that rejects logins.
install -d -m 700 -o ansible -g ansible /home/ansible/.ssh
for f in /home/ec2-user/.ssh/authorized_keys /root/.ssh/authorized_keys; do
  if [ -s "$f" ]; then
    install -m 600 -o ansible -g ansible "$f" /home/ansible/.ssh/authorized_keys
    break
  fi
done
```

---

## 1) AWS CLI

### Set variables

```bash
export AWS_REGION=ap-south-1
export INSTANCE_NAME=my-postgres
export OWNER_EMAIL='<owner-email>'
export KEY_NAME=ssh-key
export AMI_ID=ami-0593d733c2fc5bd2e
export INSTANCE_TYPE=t2.micro
export PROFILE_NAME=pgbackrest-on-ec2-access-s3-profile
```

### Look up the VPC and subnet by tag

The module finds these by tag, so the CLI does the same.

```bash
VPC_ID=$(aws ec2 describe-vpcs \
  --filters "Name=tag:Name,Values=my-vpc" \
  --query 'Vpcs[0].VpcId' --output text)

SUBNET_ID=$(aws ec2 describe-subnets \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=tag:Name,Values=public-subnet-az1" \
  --query 'Subnets[0].SubnetId' --output text)

echo "VPC=$VPC_ID SUBNET=$SUBNET_ID"
```

### Create the security group

Ingress is SSH and PostgreSQL from anywhere. A new security group already has an allow-all egress rule, which matches the module.

```bash
SG_ID=$(aws ec2 create-security-group \
  --group-name "${INSTANCE_NAME}-sg" \
  --description "Ingress rules for custom ports" \
  --vpc-id "$VPC_ID" \
  --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=${INSTANCE_NAME}-sg}]" \
  --query 'GroupId' --output text)

aws ec2 authorize-security-group-ingress --group-id "$SG_ID" \
  --protocol tcp --port 22 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" \
  --protocol tcp --port 5432 --cidr 0.0.0.0/0
```

> [!WARNING]
> `0.0.0.0/0` on port 22 and 5432 lets anyone on the internet try to connect. The module does this on purpose for the lab. Restrict the CIDR for anything real.

### Launch the instance

Use `--network-interfaces` rather than `--subnet-id` and `--security-group-ids`. This is the only way to set `AssociatePublicIpAddress` in the CLI, and the module needs it for a public IP.

```bash
INSTANCE_ID=$(aws ec2 run-instances \
  --image-id "$AMI_ID" \
  --instance-type "$INSTANCE_TYPE" \
  --key-name "$KEY_NAME" \
  --network-interfaces "DeviceIndex=0,SubnetId=$SUBNET_ID,Groups=$SG_ID,AssociatePublicIpAddress=true" \
  --iam-instance-profile "Name=$PROFILE_NAME" \
  --block-device-mappings '[{"DeviceName":"/dev/xvda","Ebs":{"VolumeSize":8,"VolumeType":"gp3"}}]' \
  --user-data file://user-data.sh \
  --tag-specifications \
    "ResourceType=instance,Tags=[{Key=Name,Value=$INSTANCE_NAME},{Key=Owner,Value=$OWNER_EMAIL}]" \
  --query 'Instances[0].InstanceId' --output text)

echo "Launched $INSTANCE_ID"
```

The CLI base64-encodes `file://` user data for you.

### Wait for the instance

This is the same wait the module does on AWS. It returns when "2/2 checks passed".

```bash
aws ec2 wait instance-status-ok --instance-ids "$INSTANCE_ID"
```

### Read the IPs

```bash
read -r PUBLIC_IP PRIVATE_IP < <(aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
  --query 'Reservations[0].Instances[0].[PublicIpAddress,PrivateIpAddress]' --output text)
echo "public=$PUBLIC_IP private=$PRIVATE_IP"
```

### Update hosts.yaml for Ansible

The module uses the public IP when it is set, and the private IP otherwise. These `sed` commands do the same thing as the `update_ansible_hosts` step.

```bash
HOST_IP=${PUBLIC_IP:-$PRIVATE_IP}
sed -i.bak -E "s/^([[:space:]]*ansible_host:).*/\1 $HOST_IP/" hosts.yaml
sed -i.bak -E "s/^([[:space:]]*ssh_command:.*@)[0-9.]+/\1$HOST_IP/" hosts.yaml
sed -i.bak -E "s/^([[:space:]]*psql_command:.*-h )[0-9.]+/\1$HOST_IP/" hosts.yaml
```

### Verify

```bash
ssh -i ~/.ssh/aws-ssh-key.pem ec2-user@"$HOST_IP" 'id; sudo -n true && echo sudo-ok'
aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
  --query 'Reservations[0].Instances[0].IamInstanceProfile.Arn' --output text
```

### Clean up

```bash
aws ec2 terminate-instances --instance-ids "$INSTANCE_ID"
aws ec2 wait instance-terminated --instance-ids "$INSTANCE_ID"
aws ec2 delete-security-group --group-id "$SG_ID"
```

---

## 2) CloudFormation

Save this as `ec2-postgres.yaml`. CloudFormation cannot look up a VPC or subnet by tag, so the template takes the VPC and subnet IDs as parameters. Get them with the lookup commands above.

```yaml
AWSTemplateFormatVersion: "2010-09-09"
Description: Standalone PostgreSQL host on EC2 in a public subnet (matches tf-module-standalone-pg-on-ec2)

Parameters:
  VpcId:
    Type: AWS::EC2::VPC::Id
    Description: VPC with tag Name=my-vpc
  PublicSubnetId:
    Type: AWS::EC2::Subnet::Id
    Description: Subnet with tag Name=public-subnet-az1 in that VPC
  KeyName:
    Type: AWS::EC2::KeyPair::KeyName
    Default: ssh-key
  InstanceType:
    Type: String
    Default: t2.micro
  AmiId:
    Type: AWS::EC2::Image::Id
    Default: ami-0593d733c2fc5bd2e
  IamInstanceProfileName:
    Type: String
    Default: pgbackrest-on-ec2-access-s3-profile
  OwnerEmail:
    Type: String
    Description: Owner email, set as the Owner tag

Resources:
  InstanceSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: my-postgres-sg
      GroupDescription: Ingress rules for custom ports
      VpcId: !Ref VpcId
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 22, ToPort: 22, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 5432, ToPort: 5432, CidrIp: 0.0.0.0/0 }
      SecurityGroupEgress:
        - { IpProtocol: -1, CidrIp: 0.0.0.0/0 }
      Tags:
        - Key: Name
          Value: my-postgres-sg

  PostgresInstance:
    Type: AWS::EC2::Instance
    Properties:
      ImageId: !Ref AmiId
      InstanceType: !Ref InstanceType
      KeyName: !Ref KeyName
      IamInstanceProfile: !Ref IamInstanceProfileName
      NetworkInterfaces:
        - DeviceIndex: "0"
          SubnetId: !Ref PublicSubnetId
          GroupSet:
            - !Ref InstanceSecurityGroup
          AssociatePublicIpAddress: true
      BlockDeviceMappings:
        - DeviceName: /dev/xvda
          Ebs:
            VolumeSize: 8
            VolumeType: gp3
      UserData:
        Fn::Base64: |
          #!/bin/bash
          set -euxo pipefail
          dnf install -y nano vim-enhanced less
          dnf install -y sudo
          install -d -m 750 /etc/sudoers.d
          id -u ansible >/dev/null 2>&1 || useradd -m ansible
          getent group sudo-nopw >/dev/null || groupadd sudo-nopw
          echo '%sudo-nopw ALL=(ALL:ALL) NOPASSWD: ALL' > /etc/sudoers.d/sudo-nopw
          echo '<login-user> ALL=(ALL) NOPASSWD: /sbin/shutdown, /sbin/poweroff, /sbin/reboot' > /etc/sudoers.d/shutdown
          chmod 440 /etc/sudoers.d/sudo-nopw /etc/sudoers.d/shutdown
          visudo -cf /etc/sudoers.d/sudo-nopw
          visudo -cf /etc/sudoers.d/shutdown
          usermod -aG sudo-nopw ansible
          install -d -m 700 -o ansible -g ansible /home/ansible/.ssh
          for f in /home/ec2-user/.ssh/authorized_keys /root/.ssh/authorized_keys; do
            if [ -s "$f" ]; then
              install -m 600 -o ansible -g ansible "$f" /home/ansible/.ssh/authorized_keys
              break
            fi
          done
      Tags:
        - Key: Name
          Value: my-postgres
        - Key: Owner
          Value: !Ref OwnerEmail

Outputs:
  InstanceId:
    Value: !Ref PostgresInstance
  PublicIp:
    Value: !GetAtt PostgresInstance.PublicIp
  PrivateIp:
    Value: !GetAtt PostgresInstance.PrivateIp
  SshCommand:
    Value: !Sub "ssh -i ~/.ssh/aws-ssh-key.pem ec2-user@${PostgresInstance.PublicIp}"
```

Deploy and read the outputs:

```bash
aws cloudformation validate-template --template-body file://ec2-postgres.yaml

aws cloudformation deploy \
  --template-file ec2-postgres.yaml \
  --stack-name my-postgres-ec2 \
  --parameter-overrides \
    VpcId="$VPC_ID" \
    PublicSubnetId="$SUBNET_ID" \
    OwnerEmail="$OWNER_EMAIL"

aws cloudformation describe-stacks --stack-name my-postgres-ec2 \
  --query 'Stacks[0].Outputs' --output table

# Remove the instance and the security group
aws cloudformation delete-stack --stack-name my-postgres-ec2
```

### Differences from the module

- **Status-check wait:** CloudFormation reports the instance as created before its status checks pass. Run `aws ec2 wait instance-status-ok` after deploy if you need that.
- **Tag lookups:** the module finds the VPC and subnet by tag. The template takes their IDs as parameters, so run the lookup commands from the CLI section first.
- **`hosts.yaml`:** CloudFormation does not write `hosts.yaml`. Use the `PublicIp` output and the `sed` commands from the CLI section.
- **Ansible password:** the module can set one through `TF_VAR_ansible_password`. The template leaves it out. Add a `NoEcho` parameter and a `chpasswd` line to the user data if you need it.
- **Floci:** the module's Floci-only user data (endpoint and region settings for the AWS CLI) and its SSH port check are not included here. This note is for real AWS.

## Comparison

| Task                    | Terraform module                  | AWS CLI                                  | CloudFormation                            |
| ----------------------- | --------------------------------- | ---------------------------------------- | ----------------------------------------- |
| Find VPC and subnet     | `data "aws_vpc"`, `data "aws_subnets"` | `describe-vpcs`, `describe-subnets` | Parameters (IDs passed in)                |
| Security group          | `aws_security_group` + ingress rules | `create-security-group` + `authorize-security-group-ingress` | `AWS::EC2::SecurityGroup`   |
| Public IP               | `associate_public_ip_address`     | `--network-interfaces ...AssociatePublicIpAddress=true` | `NetworkInterfaces` with `AssociatePublicIpAddress` |
| Root volume             | `root_block_device`               | `--block-device-mappings`                | `BlockDeviceMappings`                     |
| User data               | `user_data`                       | `--user-data file://...`                 | `UserData: Fn::Base64`                    |
| Wait for status checks  | `local-exec` with `aws ec2 wait`  | `aws ec2 wait instance-status-ok`        | Not built in                              |
| Teardown                | `terraform destroy`               | `terminate-instances`, `delete-security-group` | `delete-stack`                      |
