# AWS ELB & ASG Service

This documents contains instructions to use ELB & ASG on AWS.

## AWS ELB

- **Distributes Traffic**: It splits incoming traffic across multiple servrs so no single server gets overloaded.
- **Improves Availability**: If one server goes down, the load balancer automatically sends traffic to the working servers, ensuring your application stays available.
- **Scales Resources**: It helps manage high demand by adding more servers during peak times and distributing the load.
- Single point of Access need to be expose
- HA across AZs

### Types of Load Balancers

AWS offers different types of load balancers depending on your needs.

- **Application Load Balancer (ALB)** is perfect for web applications, handling complex HTTP and HTTPS requests (Layer 7).
- **Network Load Balancer (NLB)** is designed for high-performance and low latency, perfect for TCP/UDP traffic (ex: gaming, financial apps) (Layer 4).
- **Gateway Load Balancer (GWLB)** helps deploy, scale, and manage third-party virtual appliances, such as firewalls and monitoring solutions.

### Steps to Create an ELB

1. **Set Up EC2 Instances:** Create two or more EC2 instances, install a web server, and tag them for easy identification.
2. **Configure Security Groups:** Set up a security group allowing HTTP and SSH access.
3. **Create the Load Balancer:** Use the EC2 dashboard to create an Application Load Balancer and set it as internet-facing.
4. **Register Targets:** Add EC2 instances to the target group and configure health checks.
5. **Test the Load Balancer:** Access the DNS name of the load balancer and observe load balancing in action.

## AWS ASG (Auto Scaling Group)

AWS ASG (Auto Scaling Group) is a service that automatically adds or removes EC2 instances based on demand to ensure your application is always available.

It helps scale up when more capacity is needed and scale down during low usage to save costs, keeping the right number of servers running at all times.

### Functions

- **Automatic Scaling:** Scale the number of EC2 instances up or down based on demand.
- **Maintain Instance Health:** Replace unhealthy instances automatically to ensure reliability.
- **Use Scaling Policies:** Set rules for scaling based on metrics like CPU usage or request count.
- **Ensure Availability:** Always keep a defined number of instances running to meet application needs.
- **Schedule Scaling:** Pre-configure scaling activities for specific times (e.g., traffic peaks).
- **Distribute Instances:** Deploy instances across multiple Availability Zones for high availability.
- **Integrate with ELB:** Attach instances to an Elastic Load Balancer to automatically balance traffic.
- **Optimize Costs:** Scale down during low demand to save on infrastructure costs.

### Steps to Create ASG

1. Launch Template or Configuration (AMI)
2. Create Auto Scaling Group
3. Select VPC and Subnets
4. Attach Load Balancer (Optional)
5. Configure Scaling Policies
6. Health Checks
7. Add Notifications (Optional)
8. Review and Create

## EC2 User Data Script

The user data is the file [ec2--userdata--setup-web-server.sh](ec2--userdata--setup-web-server.sh) in this folder. The commands below pass it to the two EC2 instances and to the launch template.

# AWS CLI Commands to Set Up 2 EC2 Instances, an ELB and an ASG

Run these commands from this folder, in one shell session, so the variables carry from one block to the next.

Each resource has three steps:
1. **Find**: check whether the resource exists and save its ID.
2. **Delete**: delete it by ID if it was found.
3. **Create**: create it and save the new ID.

A delete can fail with `DependencyViolation` when another resource still uses it, for example a security group that an instance is attached to. On a re-run, delete in reverse order first: ASG, load balancer, target group, EC2 instances, launch template, then the security groups.

## 0. Variables

```bash
export AWS_REGION=ap-south-1

VPC_ID=vpc-09788d22466538b2b
SUBNET_1=subnet-0f286dd6eb9ea40f5
SUBNET_2=subnet-09e9c5748db70f3f9
SUBNET_3=subnet-0e4cfb31ff2e760ed
AMI_ID=ami-0b536f690ea18620e
INSTANCE_TYPE=t2.micro
KEY_NAME=ssh-key
USER_DATA_FILE=ec2--userdata--setup-web-server.sh

WEB_SG_NAME=mywebserver-sg
LB_SG_NAME=mywebserver-lb-sg
TG_NAME=mywebserver-lb-tg
LB_NAME=mywebserver-lb
LT_NAME=mywebserver-template
ASG_NAME=mywebserver-asg
```

## 1. Security Group for the Web Servers

```bash
# find
WEB_SG_ID=$(aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=$WEB_SG_NAME" "Name=vpc-id,Values=$VPC_ID" \
  --query 'SecurityGroups[].GroupId' --output text)
echo "web sg: ${WEB_SG_ID:-not found}"

# delete by id
if [ -n "$WEB_SG_ID" ]; then
  aws ec2 delete-security-group --group-id "$WEB_SG_ID"
fi

# create, then allow ssh, http and https
WEB_SG_ID=$(aws ec2 create-security-group --group-name "$WEB_SG_NAME" \
  --description 'Allow http(s) & ssh ports for all' --vpc-id "$VPC_ID" \
  --query GroupId --output text)
aws ec2 authorize-security-group-ingress --group-id "$WEB_SG_ID" \
  --ip-permissions '{"IpProtocol":"tcp","FromPort":22,"ToPort":22,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' \
                   '{"IpProtocol":"tcp","FromPort":80,"ToPort":80,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' \
                   '{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}'
```

## 2. Security Group for the Load Balancer

```bash
# find
LB_SG_ID=$(aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=$LB_SG_NAME" "Name=vpc-id,Values=$VPC_ID" \
  --query 'SecurityGroups[].GroupId' --output text)
echo "lb sg: ${LB_SG_ID:-not found}"

# delete by id
if [ -n "$LB_SG_ID" ]; then
  aws ec2 delete-security-group --group-id "$LB_SG_ID"
fi

# create, then allow http and https from anywhere
LB_SG_ID=$(aws ec2 create-security-group --group-name "$LB_SG_NAME" \
  --description 'Allow http(s) ports for all' --vpc-id "$VPC_ID" \
  --query GroupId --output text)
aws ec2 authorize-security-group-ingress --group-id "$LB_SG_ID" \
  --ip-permissions '{"IpProtocol":"tcp","FromPort":80,"ToPort":80,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' \
                   '{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}'
```

## 3. Two EC2 Instances

Each instance gets the user data from `$USER_DATA_FILE`. The two instances go in different subnets.

```bash
# find
OLD_EC2_IDS=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=mywebserver-1,mywebserver-2" \
            "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text)
echo "existing ec2: ${OLD_EC2_IDS:-none}"

# delete by id, then wait until they are gone
if [ -n "$OLD_EC2_IDS" ]; then
  aws ec2 terminate-instances --instance-ids $OLD_EC2_IDS
  aws ec2 wait instance-terminated --instance-ids $OLD_EC2_IDS
fi

# create instance 1 in subnet 1
EC2_1_ID=$(aws ec2 run-instances --image-id "$AMI_ID" --instance-type "$INSTANCE_TYPE" \
  --key-name "$KEY_NAME" --subnet-id "$SUBNET_1" --security-group-ids "$WEB_SG_ID" \
  --associate-public-ip-address --user-data "file://$USER_DATA_FILE" \
  --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=mywebserver-1}]' \
  --query 'Instances[0].InstanceId' --output text)

# create instance 2 in subnet 2
EC2_2_ID=$(aws ec2 run-instances --image-id "$AMI_ID" --instance-type "$INSTANCE_TYPE" \
  --key-name "$KEY_NAME" --subnet-id "$SUBNET_2" --security-group-ids "$WEB_SG_ID" \
  --associate-public-ip-address --user-data "file://$USER_DATA_FILE" \
  --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=mywebserver-2}]' \
  --query 'Instances[0].InstanceId' --output text)

aws ec2 wait instance-running --instance-ids "$EC2_1_ID" "$EC2_2_ID"
```

## 4. Target Group

```bash
# find
TG_ARN=$(aws elbv2 describe-target-groups \
  --query "TargetGroups[?TargetGroupName=='$TG_NAME'].TargetGroupArn" --output text)
echo "target group: ${TG_ARN:-not found}"

# delete by arn (fails if a listener still uses it, so run section 5 first on a re-run)
if [ -n "$TG_ARN" ]; then
  aws elbv2 delete-target-group --target-group-arn "$TG_ARN"
fi

# create
TG_ARN=$(aws elbv2 create-target-group --name "$TG_NAME" \
  --protocol HTTP --port 80 --vpc-id "$VPC_ID" --target-type instance \
  --health-check-protocol HTTP --health-check-path / --matcher HttpCode=200 \
  --query 'TargetGroups[0].TargetGroupArn' --output text)

# attach the two instances
aws elbv2 register-targets --target-group-arn "$TG_ARN" \
  --targets Id="$EC2_1_ID",Port=80 Id="$EC2_2_ID",Port=80
```

## 5. Application Load Balancer and Listener

The listener is deleted together with its load balancer, so the delete step covers both.

```bash
# find
LB_ARN=$(aws elbv2 describe-load-balancers \
  --query "LoadBalancers[?LoadBalancerName=='$LB_NAME'].LoadBalancerArn" --output text)
echo "load balancer: ${LB_ARN:-not found}"

# delete by arn, then wait until it is gone
if [ -n "$LB_ARN" ]; then
  aws elbv2 delete-load-balancer --load-balancer-arn "$LB_ARN"
  aws elbv2 wait load-balancers-deleted --load-balancer-arns "$LB_ARN"
fi

# create the internet-facing ALB across 3 subnets
LB_ARN=$(aws elbv2 create-load-balancer --name "$LB_NAME" \
  --subnets "$SUBNET_1" "$SUBNET_2" "$SUBNET_3" --security-groups "$LB_SG_ID" \
  --scheme internet-facing --type application --ip-address-type ipv4 \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text)
aws elbv2 wait load-balancer-available --load-balancer-arns "$LB_ARN"

# create the listener on port 80 that forwards to the target group
aws elbv2 create-listener --load-balancer-arn "$LB_ARN" --protocol HTTP --port 80 \
  --default-actions Type=forward,TargetGroupArn="$TG_ARN"
```

## 6. Launch Template

The launch template holds the same settings as the EC2 instances, including the user data. AWS requires user data in a launch template to be base64-encoded, so the command encodes the file first.

The network interface sets `AssociatePublicIpAddress=true` and attaches the web security group. The subnets do not auto-assign public IPs and the VPC has no NAT gateway, so without a public IP the instances cannot reach the package repositories and `dnf install httpd` fails. The security group goes inside `NetworkInterfaces` because the two cannot be set at the top level together.

```bash
# find
LT_ID=$(aws ec2 describe-launch-templates \
  --query "LaunchTemplates[?LaunchTemplateName=='$LT_NAME'].LaunchTemplateId" --output text)
echo "launch template: ${LT_ID:-not found}"

# delete by id
if [ -n "$LT_ID" ]; then
  aws ec2 delete-launch-template --launch-template-id "$LT_ID"
fi

# create, with user data from file (base64-encoded)
USER_DATA_B64=$(base64 -w 0 "$USER_DATA_FILE")
LT_ID=$(aws ec2 create-launch-template --launch-template-name "$LT_NAME" \
  --version-description 'Load balancing setup of mywebserver' \
  --launch-template-data "{\"ImageId\":\"$AMI_ID\",\"InstanceType\":\"$INSTANCE_TYPE\",\"KeyName\":\"$KEY_NAME\",\"NetworkInterfaces\":[{\"DeviceIndex\":0,\"AssociatePublicIpAddress\":true,\"Groups\":[\"$WEB_SG_ID\"]}],\"UserData\":\"$USER_DATA_B64\",\"TagSpecifications\":[{\"ResourceType\":\"instance\",\"Tags\":[{\"Key\":\"Name\",\"Value\":\"mywebserver-asg\"}]}]}" \
  --query 'LaunchTemplate.LaunchTemplateId' --output text)
```

## 7. Auto Scaling Group

```bash
# find
ASG_FOUND=$(aws autoscaling describe-auto-scaling-groups \
  --auto-scaling-group-names "$ASG_NAME" \
  --query 'AutoScalingGroups[].AutoScalingGroupName' --output text)
echo "asg: ${ASG_FOUND:-not found}"

# delete by name (--force-delete also terminates its instances)
if [ -n "$ASG_FOUND" ]; then
  aws autoscaling delete-auto-scaling-group --auto-scaling-group-name "$ASG_NAME" --force-delete
fi

# create, attached to the target group and spread across the 3 subnets
aws autoscaling create-auto-scaling-group --auto-scaling-group-name "$ASG_NAME" \
  --launch-template "LaunchTemplateId=$LT_ID,Version=1" \
  --min-size 1 --max-size 3 --desired-capacity 2 \
  --vpc-zone-identifier "$SUBNET_1,$SUBNET_2,$SUBNET_3" \
  --target-group-arns "$TG_ARN" \
  --health-check-type ELB --health-check-grace-period 120
```

The ASG launches its own two instances and registers them with the target group. The two instances from section 3 are also registered in section 4, so the target group ends up with four instances. If you want only the ASG instances behind the load balancer, skip the `register-targets` command in section 4.


## 8. Delete the previous manually created EC2 Instances

```bash
# find
OLD_EC2_IDS=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=mywebserver-1,mywebserver-2" \
            "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text)
echo "existing ec2: ${OLD_EC2_IDS:-none}"

# delete by id, then wait until they are gone
if [ -n "$OLD_EC2_IDS" ]; then
  aws ec2 terminate-instances --instance-ids $OLD_EC2_IDS
  aws ec2 wait instance-terminated --instance-ids $OLD_EC2_IDS
fi

# delete another ec2 instance just to see ASG detecting the UnHealthy state, and spinning up new instances using template
aws ec2 terminate-instances --instance-ids i-06c0fe51812266301 i-0d5c3229480d2515c
```


# Verify the Setup

```bash
# health of each target
aws elbv2 describe-target-health --target-group-arn "$TG_ARN" \
  --query 'TargetHealthDescriptions[].{Id:Target.Id,State:TargetHealth.State}' --output table

# DNS name of the load balancer, then request the page
LB_DNS=$(aws elbv2 describe-load-balancers --load-balancer-arns "$LB_ARN" \
  --query 'LoadBalancers[0].DNSName' --output text)
curl -s "http://$LB_DNS"
```
