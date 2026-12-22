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
```

## Method 2 - Using AWS CloudFront Stack

## Method 3 - Using Terraform Config




