# VPC, Subnets and Security Groups

This note builds the same network as `tf-aws/tf-module-configure-after-rebuild/modules/vpc` in two ways: with the AWS CLI and with a CloudFormation template.

## Concepts

| Term                    | Meaning                                                                                                   |
| ----------------------- | --------------------------------------------------------------------------------------------------------- |
| **VPC**                 | A private network in one region, defined by a CIDR block such as `10.0.0.0/16`.                          |
| **Subnet**              | A slice of the VPC's CIDR tied to one Availability Zone (AZ). Private subnets have no route to the internet. |
| **Internet gateway**    | Connects the VPC to the internet. It must be attached to the VPC before it can route traffic.            |
| **Route table**         | Rules that say where traffic goes. A `0.0.0.0/0` route to the internet gateway makes a subnet "public".  |
| **Subnet association**  | Links a subnet to a route table. A subnet without one uses the VPC's main route table.                   |
| **Security group**      | A stateful firewall attached to instances or other resources. Rules only allow traffic, they never deny. |
| **Ingress / egress**    | Inbound and outbound rules of a security group.                                                           |
| **DB subnet group**     | A list of subnets in at least two AZs that RDS uses to place database instances.                          |

## How a security group attaches to a VPC and subnet

A security group is never attached to a VPC or a subnet. It attaches to a **network interface (ENI)**, and the ENI is what lives in a subnet. The rules are enforced on that interface.

```
Security group ──(created in)──> VPC
                                   │
Subnet ──(is in)───────────────> VPC   (and one Availability Zone)
                                   │
ENI ──(placed in)──> Subnet        │
  │                                │
  └──(has attached)──> Security group(s)   (the group must be in the same VPC)
  │
Instance ──(uses)──> ENI
```

1. **Security group to VPC.** The `VpcId` you give when creating the group is permanent. The group can only be attached to network interfaces in that VPC.
2. **ENI to subnet.** The ENI is created inside one subnet. The subnet sets the VPC and AZ, and the instance's private IP comes from the subnet's CIDR.
3. **ENI to security group.** The group list is set on the ENI. An instance can have several ENIs, and each has its own list.

The subnet and the security group never link to each other directly. The subnet only says where the interface is.

Each control attaches to a different thing:

| Control          | Attaches to                                                 | Stateful?                                   | Rules                                             |
| ---------------- | ----------------------------------------------------------- | ------------------------------------------- | ------------------------------------------------- |
| Security group   | ENI (instances, load balancers, RDS, Lambda in a VPC)       | Yes, return traffic is allowed automatically | Allow only. No deny rules                         |
| Network ACL      | Subnet                                                      | No, return traffic needs its own rule       | Allow and deny, checked in rule-number order      |
| Route table      | Subnet (association)                                        | Not applicable                              | Destination routes, such as `0.0.0.0/0` to an IGW |

Points that matter when you build:

- **Several groups per ENI:** the rules combine. Traffic is allowed if any attached group allows it.
- **Default group:** each VPC has a `default` group. A new ENI gets it if you don't name a group.
- **Group as a source:** a rule can name another security group instead of a CIDR. For example, "only the web tier can reach the database" without knowing any IPs.
- **Public subnet:** a subnet is public only because its route table sends `0.0.0.0/0` to an internet gateway. The security group still decides which ports are open.

Check the attachment with:

```bash
aws ec2 describe-instances --instance-ids <id> \
  --query 'Reservations[].Instances[].{Subnet:SubnetId,Vpc:VpcId,SGs:SecurityGroups}' --output table

aws ec2 describe-network-interfaces --filters Name=attachment.instance-id,Values=<id> \
  --query 'NetworkInterfaces[].{Eni:NetworkInterfaceId,Subnet:SubnetId,Groups:Groups[].GroupId}' --output table
```

## Values used in this note

These match the Terraform module.

| Item                  | Value                                                                  |
| --------------------- | ---------------------------------------------------------------------- |
| Region                | `ap-south-1`                                                           |
| VPC                   | `my-vpc`, `10.0.0.0/16`, DNS support and hostnames enabled             |
| Private subnets       | `private-subnet-az1` `10.0.1.0/24` (ap-south-1a), `private-subnet-az2` `10.0.2.0/24` (ap-south-1b), `private-subnet-az3` `10.0.3.0/24` (ap-south-1c) |
| Public subnets        | `public-subnet-az1` `10.0.101.0/24` (ap-south-1a), `public-subnet-az2` `10.0.102.0/24` (ap-south-1b), `public-subnet-az3` `10.0.103.0/24` (ap-south-1c) |
| Internet gateway      | One, attached to the VPC                                               |
| Public route table    | `0.0.0.0/0` to the internet gateway, associated with the three public subnets |
| DB subnet groups      | `private-subnets` (three private subnets), `public-subnets` (three public subnets) |

### Security groups

There are two sets. The `vpc` set only accepts traffic from the VPC's CIDR. The `all` set accepts traffic from `0.0.0.0/0`.

| Group        | Ingress ports                                  |
| ------------ | ---------------------------------------------- |
| `webserver`  | tcp 80, 443, 8080                              |
| `ssh`        | tcp 22, tcp 9100 (node_exporter), ICMP         |
| `postgres`   | tcp 5432, tcp 9187 (pgexporter)                |
| `sqlserver`  | tcp 1433, tcp 9182 (win_exporter), tcp 9399 (sql_exporter) |
| `cockpit`    | tcp 9090 (Prometheus)                          |

The `ssh` group's egress is limited to the VPC CIDR. The other groups have no egress rules in Terraform, which removes the default allow-all egress rule.

> [!WARNING]
> `0.0.0.0/0` on port 22 or 5432 lets anyone on the internet try to connect. Use the `vpc` set unless you need public access.

---

## 1) AWS CLI

Set the variables first. The commands use `--query` and `--output text` so each ID can be stored in a shell variable.

```bash
export AWS_REGION=ap-south-1
export VPC_CIDR=10.0.0.0/16
```

### Create the VPC

```bash
VPC_ID=$(aws ec2 create-vpc \
  --cidr-block "$VPC_CIDR" \
  --tag-specifications 'ResourceType=vpc,Tags=[{Key=Name,Value=my-vpc}]' \
  --query 'Vpc.VpcId' --output text)

aws ec2 modify-vpc-attribute --vpc-id "$VPC_ID" --enable-dns-support '{"Value":true}'
aws ec2 modify-vpc-attribute --vpc-id "$VPC_ID" --enable-dns-hostnames '{"Value":true}'
```

### Create the subnets

A small helper function keeps the six subnet commands short.

```bash
create_subnet() {   # usage: create_subnet <name> <cidr> <az>
  aws ec2 create-subnet \
    --vpc-id "$VPC_ID" \
    --cidr-block "$2" \
    --availability-zone "$3" \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=$1}]" \
    --query 'Subnet.SubnetId' --output text
}

PRIV1=$(create_subnet private-subnet-az1 10.0.1.0/24   ap-south-1a)
PRIV2=$(create_subnet private-subnet-az2 10.0.2.0/24   ap-south-1b)
PRIV3=$(create_subnet private-subnet-az3 10.0.3.0/24   ap-south-1c)
PUB1=$(create_subnet public-subnet-az1   10.0.101.0/24 ap-south-1a)
PUB2=$(create_subnet public-subnet-az2   10.0.102.0/24 ap-south-1b)
PUB3=$(create_subnet public-subnet-az3   10.0.103.0/24 ap-south-1c)
```

### Internet gateway and public route table

```bash
IGW_ID=$(aws ec2 create-internet-gateway \
  --tag-specifications 'ResourceType=internet-gateway,Tags=[{Key=Name,Value=my-vpc-igw}]' \
  --query 'InternetGateway.InternetGatewayId' --output text)
aws ec2 attach-internet-gateway --vpc-id "$VPC_ID" --internet-gateway-id "$IGW_ID"

RTB_ID=$(aws ec2 create-route-table --vpc-id "$VPC_ID" \
  --tag-specifications 'ResourceType=route-table,Tags=[{Key=Name,Value=public-rtb}]' \
  --query 'RouteTable.RouteTableId' --output text)
aws ec2 create-route --route-table-id "$RTB_ID" \
  --destination-cidr-block 0.0.0.0/0 --gateway-id "$IGW_ID"

for SUBNET in "$PUB1" "$PUB2" "$PUB3"; do
  aws ec2 associate-route-table --route-table-id "$RTB_ID" --subnet-id "$SUBNET"
done
```

### DB subnet groups

```bash
aws rds create-db-subnet-group \
  --db-subnet-group-name private-subnets \
  --db-subnet-group-description "Private subnets for multi az setup" \
  --subnet-ids "$PRIV1" "$PRIV2" "$PRIV3"

aws rds create-db-subnet-group \
  --db-subnet-group-name public-subnets \
  --db-subnet-group-description "Public subnets for multi az setup" \
  --subnet-ids "$PUB1" "$PUB2" "$PUB3"
```

### Security groups

```bash
create_sg() {   # usage: create_sg <name> <description>
  aws ec2 create-security-group \
    --vpc-id "$VPC_ID" \
    --group-name "$1" \
    --description "$2" \
    --tag-specifications "ResourceType=security-group,Tags=[{Key=Name,Value=$1}]" \
    --query 'GroupId' --output text
}

# usage: allow <sg-id> <protocol> <port> <cidr>   (use port -1 for ICMP)
allow() {
  aws ec2 authorize-security-group-ingress \
    --group-id "$1" --protocol "$2" --port "$3" --cidr "$4"
}

# A new group gets an allow-all egress rule. Terraform removes it, so remove it here too.
drop_default_egress() {
  aws ec2 revoke-security-group-egress \
    --group-id "$1" --protocol -1 --cidr 0.0.0.0/0
}

WEB_VPC=$(create_sg webserver-vpc "Allow inbound HTTP(s) traffic for vpc network")
for PORT in 80 443 8080; do allow "$WEB_VPC" tcp "$PORT" "$VPC_CIDR"; done
drop_default_egress "$WEB_VPC"

SSH_VPC=$(create_sg ssh-vpc "Allow inbound SSH traffic for vpc network")
allow "$SSH_VPC" tcp 22 "$VPC_CIDR"
allow "$SSH_VPC" tcp 9100 "$VPC_CIDR"
allow "$SSH_VPC" icmp -1 "$VPC_CIDR"
# Egress is limited to the VPC CIDR, as in the module
aws ec2 revoke-security-group-egress --group-id "$SSH_VPC" --protocol -1 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-egress --group-id "$SSH_VPC" --protocol -1 --cidr "$VPC_CIDR"

PG_VPC=$(create_sg postgres-vpc "Allow inbound PostgreSQL traffic (tcp/5432) for vpc network")
allow "$PG_VPC" tcp 5432 "$VPC_CIDR"
allow "$PG_VPC" tcp 9187 "$VPC_CIDR"
drop_default_egress "$PG_VPC"

SQL_VPC=$(create_sg sqlserver-vpc "Allow inbound SQLServer traffic (tcp/1433) for vpc network")
for PORT in 1433 9182 9399; do allow "$SQL_VPC" tcp "$PORT" "$VPC_CIDR"; done
drop_default_egress "$SQL_VPC"

COCKPIT_VPC=$(create_sg cockpit-vpc "Allow inbound Cockpit/Prometheus traffic (tcp/9090) for vpc network")
allow "$COCKPIT_VPC" tcp 9090 "$VPC_CIDR"
drop_default_egress "$COCKPIT_VPC"
```

The `all` set uses the same commands with `0.0.0.0/0` in place of `"$VPC_CIDR"`. Keep the default egress for `ssh-all`, since the module allows all egress there.

### Verify

```bash
aws ec2 describe-vpcs --vpc-ids "$VPC_ID" --query 'Vpcs[].{Id:VpcId,Cidr:CidrBlock}' --output table
aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" \
  --query 'Subnets[].{Name:Tags[?Key==`Name`]|[0].Value,Cidr:CidrBlock,AZ:AvailabilityZone}' --output table
aws ec2 describe-route-tables --route-table-ids "$RTB_ID" \
  --query 'RouteTables[].Routes' --output table
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" \
  --query 'SecurityGroups[].{Name:GroupName,Ingress:IpPermissions[].FromPort}' --output table
```

### Clean up

Delete things in the reverse order of creation. Each step fails if something still depends on it.

```bash
aws rds delete-db-subnet-group --db-subnet-group-name private-subnets
aws rds delete-db-subnet-group --db-subnet-group-name public-subnets

for SG in "$WEB_VPC" "$SSH_VPC" "$PG_VPC" "$SQL_VPC" "$COCKPIT_VPC"; do
  aws ec2 delete-security-group --group-id "$SG"
done

ASSOC_ID=$(aws ec2 describe-route-tables --route-table-ids "$RTB_ID" \
  --query 'RouteTables[0].Associations[?!Main].RouteTableAssociationId' --output text)
for A in $ASSOC_ID; do aws ec2 disassociate-route-table --association-id "$A"; done
aws ec2 delete-route-table --route-table-id "$RTB_ID"

aws ec2 detach-internet-gateway --internet-gateway-id "$IGW_ID" --vpc-id "$VPC_ID"
aws ec2 delete-internet-gateway --internet-gateway-id "$IGW_ID"

for S in "$PRIV1" "$PRIV2" "$PRIV3" "$PUB1" "$PUB2" "$PUB3"; do
  aws ec2 delete-subnet --subnet-id "$S"
done
aws ec2 delete-vpc --vpc-id "$VPC_ID"
```

---

## 2) CloudFormation YAML

The template below creates everything above in one stack. Save it as `vpc-stack.yaml`.

```yaml
AWSTemplateFormatVersion: "2010-09-09"
Description: VPC, subnets, internet gateway, public route table, DB subnet groups and security groups (matches tf-module-configure-after-rebuild)

Resources:
  # ---------- VPC ----------
  VPC:
    Type: AWS::EC2::VPC
    Properties:
      CidrBlock: 10.0.0.0/16
      EnableDnsSupport: true
      EnableDnsHostnames: true
      Tags:
        - Key: Name
          Value: my-vpc

  # ---------- Private subnets ----------
  PrivateSubnetAz1:
    Type: AWS::EC2::Subnet
    Properties:
      VpcId: !Ref VPC
      CidrBlock: 10.0.1.0/24
      AvailabilityZone: ap-south-1a
      Tags:
        - Key: Name
          Value: private-subnet-az1

  PrivateSubnetAz2:
    Type: AWS::EC2::Subnet
    Properties:
      VpcId: !Ref VPC
      CidrBlock: 10.0.2.0/24
      AvailabilityZone: ap-south-1b
      Tags:
        - Key: Name
          Value: private-subnet-az2

  PrivateSubnetAz3:
    Type: AWS::EC2::Subnet
    Properties:
      VpcId: !Ref VPC
      CidrBlock: 10.0.3.0/24
      AvailabilityZone: ap-south-1c
      Tags:
        - Key: Name
          Value: private-subnet-az3

  # ---------- Public subnets ----------
  PublicSubnetAz1:
    Type: AWS::EC2::Subnet
    Properties:
      VpcId: !Ref VPC
      CidrBlock: 10.0.101.0/24
      AvailabilityZone: ap-south-1a
      Tags:
        - Key: Name
          Value: public-subnet-az1

  PublicSubnetAz2:
    Type: AWS::EC2::Subnet
    Properties:
      VpcId: !Ref VPC
      CidrBlock: 10.0.102.0/24
      AvailabilityZone: ap-south-1b
      Tags:
        - Key: Name
          Value: public-subnet-az2

  PublicSubnetAz3:
    Type: AWS::EC2::Subnet
    Properties:
      VpcId: !Ref VPC
      CidrBlock: 10.0.103.0/24
      AvailabilityZone: ap-south-1c
      Tags:
        - Key: Name
          Value: public-subnet-az3

  # ---------- Internet gateway ----------
  InternetGateway:
    Type: AWS::EC2::InternetGateway
    Properties:
      Tags:
        - Key: Name
          Value: my-vpc-igw

  InternetGatewayAttachment:
    Type: AWS::EC2::VPCGatewayAttachment
    Properties:
      VpcId: !Ref VPC
      InternetGatewayId: !Ref InternetGateway

  # ---------- Public route table ----------
  PublicRouteTable:
    Type: AWS::EC2::RouteTable
    Properties:
      VpcId: !Ref VPC
      Tags:
        - Key: Name
          Value: public-rtb

  PublicDefaultRoute:
    Type: AWS::EC2::Route
    DependsOn: InternetGatewayAttachment
    Properties:
      RouteTableId: !Ref PublicRouteTable
      DestinationCidrBlock: 0.0.0.0/0
      GatewayId: !Ref InternetGateway

  PublicSubnetAz1RouteAssociation:
    Type: AWS::EC2::SubnetRouteTableAssociation
    Properties:
      SubnetId: !Ref PublicSubnetAz1
      RouteTableId: !Ref PublicRouteTable

  PublicSubnetAz2RouteAssociation:
    Type: AWS::EC2::SubnetRouteTableAssociation
    Properties:
      SubnetId: !Ref PublicSubnetAz2
      RouteTableId: !Ref PublicRouteTable

  PublicSubnetAz3RouteAssociation:
    Type: AWS::EC2::SubnetRouteTableAssociation
    Properties:
      SubnetId: !Ref PublicSubnetAz3
      RouteTableId: !Ref PublicRouteTable

  # ---------- DB subnet groups ----------
  PrivateDbSubnetGroup:
    Type: AWS::RDS::DBSubnetGroup
    Properties:
      DBSubnetGroupName: private-subnets
      DBSubnetGroupDescription: Private subnets for multi az setup
      SubnetIds:
        - !Ref PrivateSubnetAz1
        - !Ref PrivateSubnetAz2
        - !Ref PrivateSubnetAz3
      Tags:
        - Key: Name
          Value: private-subnets

  PublicDbSubnetGroup:
    Type: AWS::RDS::DBSubnetGroup
    Properties:
      DBSubnetGroupName: public-subnets
      DBSubnetGroupDescription: Public subnets for multi az setup
      SubnetIds:
        - !Ref PublicSubnetAz1
        - !Ref PublicSubnetAz2
        - !Ref PublicSubnetAz3
      Tags:
        - Key: Name
          Value: public-subnets

  # ---------- Security groups: VPC CIDR only ----------
  WebserverVpcSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: webserver-vpc
      GroupDescription: Allow inbound HTTP(s) traffic for vpc network
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 80, ToPort: 80, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: tcp, FromPort: 443, ToPort: 443, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: tcp, FromPort: 8080, ToPort: 8080, CidrIp: 10.0.0.0/16 }
      Tags:
        - Key: Name
          Value: webserver-vpc

  SshVpcSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: ssh-vpc
      GroupDescription: Allow inbound SSH traffic for vpc network
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 22, ToPort: 22, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: tcp, FromPort: 9100, ToPort: 9100, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: icmp, FromPort: -1, ToPort: -1, CidrIp: 10.0.0.0/16 }
      SecurityGroupEgress:
        - { IpProtocol: -1, CidrIp: 10.0.0.0/16 }
      Tags:
        - Key: Name
          Value: ssh-vpc

  PostgresVpcSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: postgres-vpc
      GroupDescription: Allow inbound PostgreSQL traffic (tcp/5432) for vpc network
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 5432, ToPort: 5432, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: tcp, FromPort: 9187, ToPort: 9187, CidrIp: 10.0.0.0/16 }
      Tags:
        - Key: Name
          Value: postgres-vpc

  SqlServerVpcSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: sqlserver-vpc
      GroupDescription: Allow inbound SQLServer traffic (tcp/1433) for vpc network
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 1433, ToPort: 1433, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: tcp, FromPort: 9182, ToPort: 9182, CidrIp: 10.0.0.0/16 }
        - { IpProtocol: tcp, FromPort: 9399, ToPort: 9399, CidrIp: 10.0.0.0/16 }
      Tags:
        - Key: Name
          Value: sqlserver-vpc

  CockpitVpcSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: cockpit-vpc
      GroupDescription: Allow inbound Cockpit/Prometheus traffic (tcp/9090) for vpc network
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 9090, ToPort: 9090, CidrIp: 10.0.0.0/16 }
      Tags:
        - Key: Name
          Value: cockpit-vpc

  # ---------- Security groups: anywhere (0.0.0.0/0) ----------
  # Use with caution: SSH and PostgreSQL open to the internet.
  WebserverAllSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: webserver-all
      GroupDescription: Allow inbound HTTP(s) traffic for anywhere
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 80, ToPort: 80, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 443, ToPort: 443, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 8080, ToPort: 8080, CidrIp: 0.0.0.0/0 }
      Tags:
        - Key: Name
          Value: webserver-all

  SshAllSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: ssh-all
      GroupDescription: Allow inbound SSH traffic for anywhere
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 22, ToPort: 22, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 9100, ToPort: 9100, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: icmp, FromPort: -1, ToPort: -1, CidrIp: 0.0.0.0/0 }
      SecurityGroupEgress:
        - { IpProtocol: -1, CidrIp: 0.0.0.0/0 }
      Tags:
        - Key: Name
          Value: ssh-all

  PostgresAllSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: postgres-all
      GroupDescription: Allow inbound PostgreSQL traffic (tcp/5432) for anywhere
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 5432, ToPort: 5432, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 9187, ToPort: 9187, CidrIp: 0.0.0.0/0 }
      Tags:
        - Key: Name
          Value: postgres-all

  SqlServerAllSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: sqlserver-all
      GroupDescription: Allow inbound SQLServer traffic (tcp/1433) for anywhere
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 1433, ToPort: 1433, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 9182, ToPort: 9182, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 9399, ToPort: 9399, CidrIp: 0.0.0.0/0 }
      Tags:
        - Key: Name
          Value: sqlserver-all

  CockpitAllSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: cockpit-all
      GroupDescription: Allow inbound Cockpit/Prometheus traffic (tcp/9090) for anywhere
      VpcId: !Ref VPC
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 9090, ToPort: 9090, CidrIp: 0.0.0.0/0 }
      Tags:
        - Key: Name
          Value: cockpit-all

Outputs:
  VpcId:
    Value: !Ref VPC
  PublicSubnetIds:
    Value: !Join [",", [!Ref PublicSubnetAz1, !Ref PublicSubnetAz2, !Ref PublicSubnetAz3]]
  PrivateSubnetIds:
    Value: !Join [",", [!Ref PrivateSubnetAz1, !Ref PrivateSubnetAz2, !Ref PrivateSubnetAz3]]
  WebserverVpcSecurityGroupId:
    Value: !Ref WebserverVpcSecurityGroup
  PostgresVpcSecurityGroupId:
    Value: !Ref PostgresVpcSecurityGroup
```

Deploy and check it:

```bash
aws cloudformation validate-template --template-body file://vpc-stack.yaml

aws cloudformation deploy \
  --template-file vpc-stack.yaml \
  --stack-name my-vpc-stack \
  --region "$AWS_REGION"

aws cloudformation describe-stacks --stack-name my-vpc-stack \
  --query 'Stacks[0].Outputs' --output table

# Delete everything the stack created
aws cloudformation delete-stack --stack-name my-vpc-stack
```

Notes on the template:

- **Egress:** the `vpc` and `all` groups without a `SecurityGroupEgress` property get the default allow-all egress rule. The module removes it. Compare the rules with `describe-security-groups` after deploy, and remove extra egress with `AWS::EC2::SecurityGroupEgress` if you need to match the module exactly.
- **Public IPs:** the module does not set `MapPublicIpOnLaunch` on the public subnets. Instances get public IPs from the instance settings, not the subnet. The template matches that.
- **Names:** CloudFormation creates resources with generated physical IDs. Only the `Name` tag and the outputs show the names used here.
- **Cross-stack reuse:** `Outputs` can be imported by other stacks with `!ImportValue`. Export the outputs with `Export: { Name: ... }` if another stack needs them.

## Comparison

| Task                   | Terraform module                     | AWS CLI                                  | CloudFormation                          |
| ---------------------- | ------------------------------------ | ---------------------------------------- | --------------------------------------- |
| Create the VPC         | `aws_vpc`                            | `aws ec2 create-vpc`                     | `AWS::EC2::VPC`                         |
| Create a subnet        | `aws_subnet` with `for_each`         | `aws ec2 create-subnet`                  | `AWS::EC2::Subnet`                      |
| Internet gateway       | `aws_internet_gateway`               | `create-internet-gateway` + `attach-...` | `AWS::EC2::InternetGateway` + `VPCGatewayAttachment` |
| Route to internet      | `aws_route_table` with a `route` block | `create-route-table` + `create-route`  | `AWS::EC2::RouteTable` + `AWS::EC2::Route` |
| Security group rule    | `ingress` block                      | `authorize-security-group-ingress`       | `SecurityGroupIngress` list             |
| Teardown               | `terraform destroy`                  | manual deletes in reverse order          | `delete-stack`                          |
