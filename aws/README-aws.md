# Cloud-Learning
In this repo, I share my learning regarding cloud providers

## AWS CLI Configuration - https://docs.aws.amazon.com/cli/latest/userguide/cli-chap-configure.html#configure-precedence

```bash
# validate
aws iam list-users

# Setup non-default
aws configure --profile adwivedi

# Setup default
aws configure

# validate profile
cat ~/.aws/config
cat ~/.aws/credentials

# validate access
aws iam list-users
```

## EC2 Commands

```bash
# ssh to ec2 using Instance Connect
aws ec2-instance-connect ssh --instance-id i-a136838a5c28f75a0 --os-user ec2-user

# ssh to ec2 using AWS SSM Session Manager
aws ssm start-session --target i-a136838a5c28f75a0

# get vpcs
aws ec2 describe-vpcs \
    --query "Vpcs[].{Name:Tags[?Key=='Name'].Value|[0], CidrBlock:CidrBlock, VpcId:VpcId}" \
    --output table

# get vpc subnets
aws ec2 describe-subnets \
    --filter Name=vpc-id,Values=vpc-09788d22466538b2b \
    --query "Subnets[].{Name:Tags[?Key=='Name'].Value|[0], VpcId:VpcId, CidrBlock:CidrBlock, SubnetId:SubnetId, AZ:AvailabilityZone}" \
    --output table

# get security groups
aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=mywebserver-sg" "Name=vpc-id,Values=vpc-09788d22466538b2b" \
  --query "SecurityGroups[].{_1__Name: GroupName, _2__GroupId: GroupId, _5__VpcId: VpcId, _4__Description: Description, _3__Rules: join(', ', IpPermissions[].join(' : ', [join('/', [IpProtocol, to_string(FromPort || 'all')]), IpRanges[0].CidrIp || UserIdGroupPairs[0].GroupId || 'none']))}" \
  --output table

# get security group ingress rules


# get instances filtered by Owner tag
aws ec2 describe-instances --filters Name=tag:Owner,Values=ajay.dwivedi2007@gmail.com \
    --query "Reservations[*].Instances[*].{Name:Tags[?Key=='Name']|[0].Value, ID:InstanceId, State:State.Name, PublicIP:PublicIpAddress, PrivateIP:PrivateIpAddress}" --output table

# get security rules
aws ec2 describe-security-group-rules \
  --filters Name=group-id,Values=sg-aeaefe9b6f5cff963 \
  --query "SecurityGroupRules[?!IsEgress].{RuleID:SecurityGroupRuleId,Port:FromPort,CIDR:CidrIpv4}" \
  --output table

terraform import 'module.ec2.aws_vpc_security_group_ingress_rule.custom["0.0.0.0/0_postgres"]' <sgr-id-for-5432>
terraform import 'module.ec2.aws_vpc_security_group_ingress_rule.custom["0.0.0.0/0_ssh"]' <sgr-id-for-22>


```


# Certification Paths
- AWS
  1. Cloud Practitioner (Basic for all)
  2. CloudOps Engineer Associate (Jr DevOps)
  3. Developer Associate (Jr DevOps)
  4. DevOps Engineer Professional (DevOps Engineer, SRE)
- Azure
  1. Azure Fundamentals - AZ-900 (Basic for all)
  2. Azure Administrator Associate - AZ-104 (Jr DevOps, prerequisite for AZ-400)
  3. Azure DevOps Engineer Expert - AZ-400 (DevOps Engineer, SRE)
- GCP
  1. Cloud Digital Leader (Basic for all)
  2. Associate Cloud Engineer (Jr DevOps)
  3. Professional Cloud DevOps Engineer (DevOps Engineer, SRE)

# AWS Topics
- [x] [IAM - Identity & Access Management](https://youtu.be/CH1EhkBzkyo)
- [x] [VPC - Virtual Private Cloud](https://youtu.be/ZMJV5AIfVBE)
- [x] [EC2 - Elastic Compute Cloud](https://youtu.be/Ens8asZLomk)
- [x] [EBS - Elastic Block Storage](https://youtu.be/zz53IxmODpY)
- [x] [ELB - Elastic Load Balancer & Auto Scaling Groups](https://youtu.be/QTTn-RaVZn4)
- [x] [S3 - Simple Storage Service](https://youtu.be/9vK7fwAhVtA)
- [x] [AMI - Amazon Machine Image](https://youtu.be/GW87ZIK9fJw)
- [x] [Lambda](https://youtu.be/NWzfgAw_DYA)
- [x] [ECS/Fargate - Elastic Container Service](https://youtu.be/kE9crVneLUk)
- [ ] [EKS](https://www.youtube.com/watch?v=CukYk43agA4)
- [ ] [RDS - Relation Database Service](https://youtu.be/3WdoBWdkEBA)
- [ ] Aurora
- [ ] [Route 53](https://youtu.be/csXEbgwH7Vs)
- [ ] [DynamoDB](https://youtu.be/7U8hEV_1uLM)
- [ ] [Cloud Formation](https://youtu.be/JmjXWKO7hWg)
- [ ] [Terraform](https://youtu.be/lo0M1FCgC-I)
- [ ] [DMS - Database Migration Service]()
- [ ] [Global Databases]()
- [ ] API Gateway
- [ ] SQS / SNS
- [ ] [CloudFront](https://youtu.be/akwAv_L1XQ4)
- [x] CloudWatch
- [ ] CloudTrail
- [ ] Security Groups & NACLs
- [ ] KMS
- [ ] Secrets Manager
- [x] [PostgreSQL Major Version Upgrade - Blue/Green Deployment](https://youtu.be/k3dzrtzC37Q)
- [x] [PostgreSQL Major Version Upgrade - In Place](https://youtu.be/uihiTuMiTZY)
- [x] [Kubernetes](https://youtu.be/rBeyHDKLVqM)
- [ ] [JenKins](https://youtu.be/NVaP8qtLm6Q)
- [ ] [NGinx](https://youtu.be/NTOcdjMs8E4)

# Azure Topics
- [ ] Microsoft Entra ID (identity, RBAC, managed identities)
- [ ] Azure Resource Manager (resource groups, subscriptions, management groups)
- [ ] Virtual Network (VNet, subnets, NSGs, peering)
- [ ] Virtual Machines
- [ ] Managed Disks
- [ ] Virtual Machine Scale Sets
- [ ] Azure Load Balancer & Application Gateway
- [ ] Blob Storage
- [ ] Azure Files
- [ ] Azure Kubernetes Service (AKS)
- [ ] Azure Container Apps / Azure Container Instances
- [ ] App Service
- [ ] Azure Functions
- [ ] Azure SQL Database
- [ ] Cosmos DB
- [ ] Azure DNS
- [ ] Azure Key Vault
- [ ] Azure Monitor & Log Analytics
- [ ] Bicep / ARM templates
- [ ] Terraform on Azure

# GCP Topics

- [Associate Cloud Engineer](https://youtu.be/jpno8FSqpc8)
- [Professional Cloud Architect](https://youtu.be/u43gJJrVa1I)

- [ ] Cloud IAM (roles, service accounts, workload identity)
- [ ] Resource hierarchy (organization, folders, projects)
- [ ] VPC networks (subnets, firewall rules, peering, Shared VPC)
- [ ] Compute Engine
- [ ] Persistent Disk & Filestore
- [ ] Managed Instance Groups & autoscaling
- [ ] Cloud Load Balancing
- [ ] Cloud Storage
- [ ] Google Kubernetes Engine (GKE)
- [ ] Cloud Run
- [ ] Cloud Functions
- [ ] Cloud SQL
- [ ] Cloud Spanner
- [ ] Firestore / Bigtable
- [ ] Cloud DNS
- [ ] Secret Manager & Cloud KMS
- [ ] Cloud Monitoring & Cloud Logging
- [ ] Pub/Sub
- [ ] Deployment Manager / Terraform on GCP

# Miscellaneous Topics
- [ ] [Kubernetes CI/CD: Build a Pipeline \(ArgoCD + Github Actions\)](https://youtu.be/GlhK7mz5IJo)
- [ ] [System Design](https://youtu.be/soTfFFIQQ8U)
- [ ] [Stream your PostgreSQL changes into Kafka with Debezium](https://youtu.be/YZRHqRznO-o)
- [ ] Networking fundamentals (TCP/IP, DNS, HTTP/HTTPS, TLS, subnetting, NAT, load balancing)
- [ ] Git & GitOps workflows (branching, pull requests, code review)
- [ ] Kubernetes fundamentals (pods, deployments, services, ingress, ConfigMaps, Secrets, Helm)
- [ ] [AI-Assisted Coding Tutorial – OpenClaw, GitHub Copilot, Claude Code, CodeRabbit, Gemini CLI](https://youtu.be/wlpBCazAY9Q)
- [ ] [How to automate code reviews and testing with GitHub Copilot](https://youtu.be/HDEGFNAUkX8)




