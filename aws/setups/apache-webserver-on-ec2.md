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




