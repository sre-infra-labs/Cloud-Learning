# Deploy Apache Web Server on EC2

- Use default vpc
- Create a security group
  - Ingress - open HTTP port tcp/80
  - Egress - all out going
- Create EC2 instance
  - Assign public ip
  - Attach security group created above
  - 

## Method 1 - Using AWS CLI Commands

```bash
# activate floci network
floci

# Create variables
INSTANCE_NAME="webserver-1"
INSTANCE_TYPE="t2.micro"
AMI="ami-0593d733c2fc5bd2e"
SSH_KEY_NAME="ssh-key"
OWNER="ajay.dwivedi2007@gmail.com"
SG_NAME="webserver-sg"

# Fetch default vpc and subnet
VPC_ID=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query "Vpcs[].VpcId" --output text)
echo "VPC Id: $VPC_ID"
SUBNET_ID=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" "Name=availability-zone,Values=ap-south-1a" --query "Subnets[0].SubnetId" --output text)
echo "Subnet Id: $SUBNET_ID"

# Create SG
SG_ID=$(aws ec2 create-security-group --group-name $SG_NAME --vpc-id $VPC_ID \
--description "SG created for $INSTANCE_NAME instance" --query "GroupId" --output text)
DEFAULT_SG_ID=$(aws ec2 describe-security-groups --group-names default --filters "Name=vpc-id,Values=$VPC_ID" --query "SecurityGroups[0].GroupId" --output text)
echo -e "SG_Name: $SG_NAME \nSG_ID: $SG_ID \n"

# Add Ingress Rule - HTTP - tcp/80
aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port 22 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port 80 --cidr 0.0.0.0/0

cat <<'EOF' > /tmp/deploy_apache_server.txt
#!/bin/bash
sudo dnf update -y

# Install Apache web server (httpd)
sudo dnf install -y httpd
sudo systemctl start httpd
sudo systemctl enable httpd

# Create a simple HTML file to verify the web server is running
echo "<html><h1>Welcome to Apache Web Server on Amazon Linux - $(hostname)!</h1></html>" > /var/www/html/index.html
EOF

# Create EC2 instance
INSTANCE_ID=$(aws ec2 run-instances \
  --count 1 \
  --image-id "$AMI" \
  --instance-type "$INSTANCE_TYPE" \
  --subnet-id "$SUBNET_ID" \
  --key-name "$SSH_KEY_NAME" \
  --associate-public-ip-address \
  --security-group-ids "$SG_ID" "$DEFAULT_SG_ID" \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$INSTANCE_NAME},{Key=Owner,Value=$OWNER}]" \
  --user-data file:///tmp/deploy_apache_server.txt \
  --query 'Instances[0].InstanceId' --output text)
echo "Instance Id: $INSTANCE_ID"

# wait for instance stats to show ready
aws ec2 wait instance-status-ok --instance-ids "$INSTANCE_ID"
aws ec2 describe-instances --instance-ids $INSTANCE_ID \
  --query "Reservations[].Instances[].[State.Name,PublicIpAddress,PublicDnsName]" --output table

# wait for another 60 seconds or so for apache server to come online
sleep 60

# cleanup
aws ec2 terminate-instances --instance-ids $INSTANCE_ID
sleep 10
aws ec2 delete-security-group --group-name $SG_NAME

INSTANCE_NAME="webserver-1"
INSTANCE_TYPE="t2.micro"
AMI="ami-0593d733c2fc5bd2e"
SSH_KEY_NAME="ssh-key"
OWNER="ajay.dwivedi2007@gmail.com"
SG_NAME="webserver-sg"
```

## Method 2 - Using AWS CloudFront Stack

Save below `yaml` content to `/tmp/aws/cft-ec2.json`.

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Description: CloudFormation template to deploy an Apache Web Server on EC2

Parameters:
  InstanceName:
    Type: String
    Default: webserver-1
    Description: Name tag for the EC2 Instance

  InstanceType:
    Type: String
    Default: t2.micro
    Description: EC2 instance type

  AmiId:
    Type: AWS::EC2::Image::Id
    Default: ami-0593d733c2fc5bd2e
    Description: Amazon Linux 2023 AMI ID

  KeyName:
    Type: AWS::EC2::KeyPair::KeyName
    Default: ssh-key
    Description: Name of an existing EC2 KeyPair to enable SSH access

  OwnerEmail:
    Type: String
    Default: ajay.dwivedi2007@gmail.com
    Description: Owner email tag for the resource

  # Fetch below parameters dynamically

  VpcId:
    Type: AWS::EC2::VPC::Id
    Description: Select your Default VPC Id

  SubnetId:
    Type: AWS::EC2::Subnet::Id
    Description: Select a Subnet Id (e.g., in ap-south-1a)

  DefaultSecurityGroupId:
    Type: AWS::EC2::SecurityGroup::Id
    Description: Select the Default Security Group Id for the VPC

Resources:
  WebServerSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: !Sub "SG created for ${InstanceName} instance"
      VpcId: !Ref VpcId
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: 22
          ToPort: 22
          CidrIp: 0.0.0.0/0
          Description: Allow SSH access
        - IpProtocol: tcp
          FromPort: 80
          ToPort: 80
          CidrIp: 0.0.0.0/0
          Description: Allow HTTP access
      Tags:
        - Key: Name
          Value: webserver-sg
        - Key: Owner
          Value: !Ref OwnerEmail
  WebServerInstance:
    Type: AWS::EC2::Instance
    Properties:
      ImageId: !Ref AmiId
      InstanceType: !Ref InstanceType
      KeyName: !Ref KeyName
      NetworkInterfaces:
        - DeviceIndex: '0'
          AssociatePublicIpAddress: true
          SubnetId: !Ref SubnetId
          GroupSet:
            - !Ref WebServerSecurityGroup
            - !Ref DefaultSecurityGroupId
      Tags:
        - Key: Name
          Value: !Ref InstanceName
        - Key: Owner
          Value: !Ref OwnerEmail
      UserData:
        fn::Base64: |
          #!/bin/bash
          sudo dnf update -y

          # Install Apache web server (httpd)
          sudo dnf install -y httpd
          sudo systemctl start httpd
          sudo systemctl enable httpd

          # Create a simple HTML file to verify the web server is running
          echo "<html><h1>Welcome to Apache Web Server on Amazon Linux - $(hostname)!</h1></html>" > /var/www/html/index.html
Outputs:
  WebServerInstance:
    Description: EC2 Instance ID
    Value: !Ref WebServerInstance

  WebServerSecurityGroup:
    Description: SG Crated for Instance
    Value: !Ref WebServerSecurityGroup

  PublicIPAddress:
    Description: Public IP Address of the Apache Web Server
    Value: !GetAtt WebServerInstance.PublicIp

  WebServerAddress:
    Description: URL to access the Apache Web Server
    Value: !Sub "http://${WebServerInstance.PublicIp}:80/"

```

```bash
REGION="ap-south-1"
STACK_NAME="webserver-1-stack"
TEMPLATE_FILE="/tmp/aws/cft-ec2/webserver.yaml"

VPC_ID=$(aws ec2 describe-vpcs \
  --region "$REGION" \
  --filters "Name=is-default,Values=true" \
  --query "Vpcs[0].VpcId" --output text)

SUBNET_ID=$(aws ec2 describe-subnets \
  --region "$REGION" \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=availability-zone,Values=ap-south-1a" \
  --query "Subnets[0].SubnetId" --output text)

DEFAULT_SG_ID=$(aws ec2 describe-security-groups \
  --region "$REGION" \
  --group-names default \
  --filters "Name=vpc-id,Values=$VPC_ID" \
  --query "SecurityGroups[0].GroupId" --output text)

# Validate the template
aws cloudformation validate-template \
  --region "$REGION" \
  --template-body "file://$TEMPLATE_FILE"

# Deploy the CFT Stack
aws cloudformation deploy \
  --region "$REGION" \
  --stack-name "$STACK_NAME" \
  --template-file "$TEMPLATE_FILE" \
  --parameter-overrides \
    InstanceName="webserver-1" \
    InstanceType="t2.micro" \
    AmiId="ami-0593d733c2fc5bd2e" \
    KeyName="ssh-key" \
    OwnerEmail="ajay.dwivedi2007@gmail.com" \
    VpcId="$VPC_ID" \
    SubnetId="$SUBNET_ID" \
    DefaultSecurityGroupId="$DEFAULT_SG_ID"

# Check status, outputs, and clean up
# View stack outputs (SecurityGroupId, InstanceId, PublicIpAddress, WebServerAddress)
aws cloudformation describe-stacks \
  --region "$REGION" \
  --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs" \
  --output table

# Watch recent stack events if something fails
aws cloudformation describe-stack-events \
  --region "$REGION" \
  --stack-name "$STACK_NAME" \
  --query "StackEvents[0:10].[Timestamp,LogicalResourceId,ResourceStatus,ResourceStatusReason]" \
  --output table

# Delete the stack when finished
aws cloudformation delete-stack \
  --region "$REGION" \
  --stack-name "$STACK_NAME"

```

## Method 3 - Using Terraform Config

Save below content to `/tmp/aws/tf-ec2/main.tf`.

```hcl
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region     = var.region
  access_key = "test"
  secret_key = "test"

  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  s3_use_path_style           = true

  endpoints {
    s3               = var.endpoint
    sqs              = var.endpoint
    sns              = var.endpoint
    dynamodb         = var.endpoint
    lambda           = var.endpoint
    iam              = var.endpoint
    sts              = var.endpoint
    ssm              = var.endpoint
    secretsmanager   = var.endpoint
    cognitoidp       = var.endpoint
    rds              = var.endpoint
    cloudwatch       = var.endpoint
    ec2              = var.endpoint
    route53          = var.endpoint
    appautoscaling   = var.endpoint
    guardduty        = var.endpoint
    elasticache      = var.endpoint
    ecr              = var.endpoint
    ecs              = var.endpoint
    kms              = var.endpoint
    kinesis          = var.endpoint
    logs             = var.endpoint
    events           = var.endpoint
    sfn              = var.endpoint
    cloudformation   = var.endpoint
    eks              = var.endpoint
    codebuild        = var.endpoint
    apigateway       = var.endpoint
    apigatewayv2     = var.endpoint
    appconfig        = var.endpoint
    appsync          = var.endpoint
    athena           = var.endpoint
    backup           = var.endpoint
    servicediscovery = var.endpoint
    codedeploy       = var.endpoint
    acm              = var.endpoint
    ses              = var.endpoint
    scheduler        = var.endpoint
    transfer         = var.endpoint
    wafv2            = var.endpoint
    cloudtrail       = var.endpoint
    cur              = var.endpoint
    glue             = var.endpoint
    firehose         = var.endpoint
    pipes            = var.endpoint
    batch            = var.endpoint
    neptune          = var.endpoint
    opensearch       = var.endpoint
  }
}

var "endpoint" {
  type = string
  default = "http://localhost:4566"
}

variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "instance_name" {
  type    = string
  default = "webserver-1"
}

variable "instance_type" {
  type    = string
  default = "t2.micro"
}

variable "ami_id" {
  type        = string
  default     = "ami-0593d733c2fc5bd2e"
  description = "Amazon Linux 2023 AMI ID"
}

variable "key_name" {
  type    = string
  default = "ssh-key"
}

variable "owner_email" {
  type    = string
  default = "ajay.dwivedi2007@gmail.com"
}

variable "availability_zone" {
  type    = string
  default = "ap-south-1a"
}

# Default VPC, subnet and default security group
data "aws_vpc" "default" {
  default = true
}

data "aws_subnet" "selected" {
  vpc_id            = data.aws_vpc.default.id
  availability_zone = var.availability_zone
}

data "aws_security_group" "default" {
  vpc_id = data.aws_vpc.default.id
  name   = "default"
}

resource "aws_security_group" "webserver" {
  name        = "webserver-sg"
  description = "SG created for ${var.instance_name} instance"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "Allow SSH access"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "Allow HTTP access"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Allow all outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name  = "webserver-sg"
    Owner = var.owner_email
  }
}

resource "aws_instance" "webserver" {
  ami                         = var.ami_id
  instance_type               = var.instance_type
  subnet_id                   = data.aws_subnet.selected.id
  key_name                    = var.key_name
  associate_public_ip_address = true
  vpc_security_group_ids = [
    aws_security_group.webserver.id,
    data.aws_security_group.default.id,
  ]

  user_data = <<-EOF
    #!/bin/bash
    sudo dnf update -y

    # Install Apache web server (httpd)
    sudo dnf install -y httpd
    sudo systemctl start httpd
    sudo systemctl enable httpd

    # Create a simple HTML file to verify the web server is running
    echo "<html><h1>Welcome to Apache Web Server on Amazon Linux - $(hostname)!</h1></html>" > /var/www/html/index.html
  EOF

  tags = {
    Name  = var.instance_name
    Owner = var.owner_email
  }
}

output "instance_id" {
  description = "EC2 Instance ID"
  value       = aws_instance.webserver.id
}

output "security_group_id" {
  description = "SG created for the instance"
  value       = aws_security_group.webserver.id
}

output "public_ip" {
  description = "Public IP address of the Apache web server"
  value       = aws_instance.webserver.public_ip
}

output "web_address" {
  description = "URL to access the Apache web server"
  value       = "http://${aws_instance.webserver.public_ip}:80/"
}
```

```bash
cd /tmp/aws/terraform-ec2

# Download the AWS provider and check the configuration
terraform init
terraform validate

# Preview and deploy
terraform plan
terraform apply

# Show outputs later
terraform output

# Clean up when finished
terraform destroy
```

```hcl

```




