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
```bash
#!/bin/bash
sudo dnf update -y

# Install Apache web server (httpd)
sudo dnf install -y httpd
sudo systemctl start httpd
sudo systemctl enable httpd

# Create a simple HTML file to verify the web server is running
echo "<html><h1>Welcome to Apache Web Server on Amazon Linux - $(hostname)!</h1></html>" > /var/www/html/index.html
```

# AWS CLI Commands to setup 2 EC2 instance with http server

```bash
# get vpcs
aws ec2 describe-vpcs \
    --query "Vpcs[].{Name:Tags[?Key=='Name'].Value|[0], CidrBlock:CidrBlock, VpcId:VpcId}" \
    --output table

# get vpc subnets
aws ec2 describe-subnets \
    --filter Name=vpc-id,Values=vpc-09788d22466538b2b \
    --query "Subnets[].{Name:Tags[?Key=='Name'].Value|[0], VpcId:VpcId, CidrBlock:CidrBlock, SubnetId:SubnetId, AZ:AvailabilityZone}" \
    --output table

# Find sg using sg_name
aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=mywebserver-sg" "Name=vpc-id,Values=vpc-09788d22466538b2b" \
  --query "SecurityGroups[].{_1__Name: GroupName, _2__GroupId: GroupId, _5__VpcId: VpcId, _4__Description: Description, _3__Rules: join(', ', IpPermissions[].join(' : ', [join('/', [IpProtocol, to_string(FromPort || 'all')]), IpRanges[0].CidrIp || UserIdGroupPairs[0].GroupId || 'none']))}" \
  --output table

# get instances filtered by Owner tag
aws ec2 describe-instances --filters Name=tag:Owner,Values=ajay.dwivedi2007@gmail.com \
    --query "Reservations[*].Instances[*].{Name:Tags[?Key=='Name']|[0].Value, ID:InstanceId, State:State.Name, PublicIP:PublicIpAddress, PrivateIP:PrivateIpAddress}" --output table

# get security rules
aws ec2 describe-security-group-rules \
  --filters Name=group-id,Values=sg-aeaefe9b6f5cff963 \
  --query "SecurityGroupRules[?!IsEgress].{RuleID:SecurityGroupRuleId,Port:FromPort,CIDR:CidrIpv4}" \
  --output table

# delete or create sg
aws ec2 delete-security-group --group-id sg-048201086786d85f9
aws ec2 create-security-group --group-name 'mywebserver-sg' --description 'Allow http(s) & ssh ports for all' --vpc-id 'vpc-09788d22466538b2b' 

# add sg ingress rules
aws ec2 authorize-security-group-ingress --group-id 'sg-0ec3834808dd136ce' --ip-permissions '{"IpProtocol":"tcp","FromPort":22,"ToPort":22,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' '{"IpProtocol":"tcp","FromPort":80,"ToPort":80,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' '{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' 

# create ec2 using public subnet & sg
aws ec2 run-instances --image-id 'ami-0b536f690ea18620e' --instance-type 't2.micro' --key-name 'ssh-key' --no-ebs-optimized --user-data 'redacted-user-data' --network-interfaces '{"SubnetId":"subnet-0f286dd6eb9ea40f5","AssociatePublicIpAddress":true,"DeviceIndex":0,"Groups":["sg-preview-1"]}' --credit-specification '{"CpuCredits":"standard"}' --tag-specifications '{"ResourceType":"instance","Tags":[{"Key":"Name","Value":"mywebserver"}]}' --metadata-options '{"HttpEndpoint":"enabled","HttpPutResponseHopLimit":2,"HttpTokens":"required"}' --private-dns-name-options '{"HostnameType":"ip-name","EnableResourceNameDnsARecord":false,"EnableResourceNameDnsAAAARecord":false}' --count '2' 

```

# AWS CLI Commands to create security group required for ELB
```bash
# Find existing sg_id by sg_name & delete it
aws ec2 describe-security-groups \
    --filters "Name=group-name,Values=mywebserver-lb-sg" "Name=vpc-id,Values=vpc-09788d22466538b2b" \
    --query "SecurityGroups[*].GroupId" \
    --output text
aws ec2 delete-security-group --group-id sg-0ed103e65050b52c2

# create sg for lb
aws ec2 create-security-group --group-name 'mywebserver-lb-sg' --description 'Allow ssh & http(s) port for all' --vpc-id 'vpc-09788d22466538b2b' 

# create sg ingress rules
aws ec2 authorize-security-group-ingress --group-id 'sg-0ed103e65050b52c2' --ip-permissions '{"FromPort":22,"ToPort":22,"IpProtocol":"tcp","IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' '{"FromPort":80,"ToPort":80,"IpProtocol":"tcp","IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' '{"FromPort":443,"ToPort":443,"IpProtocol":"tcp","IpRanges":[{"CidrIp":"0.0.0.0/0"}]}' 
```

# AWS CLI Commands to create Target Group required for ALB Routing

```bash

```

# AWS CLI Commands to create ELB of type ALB.

```bash
aws elbv2 create-load-balancer --name 'mywebserver-lb' --subnet-mappings '{"SubnetId":"subnet-0f286dd6eb9ea40f5"}' '{"SubnetId":"subnet-09e9c5748db70f3f9"}' '{"SubnetId":"subnet-0e4cfb31ff2e760ed"}' --security-groups 'sg-0062195593775bf99' 'sg-0ed103e65050b52c2' --scheme 'internet-facing' --type 'application' --ip-address-type 'ipv4' 

aws elbv2 create-listener --protocol 'HTTP' --port '80' --default-actions '{"Type":"forward","Order":1,"ForwardConfig":{"TargetGroups":[{"Weight":1,"TargetGroupArn":"arn:aws:elasticloadbalancing:ap-south-1:518561007476:targetgroup/mywebserver-lb-tg/2f5d235493949646"}],"TargetGroupStickinessConfig":{"Enabled":false,"DurationSeconds":3600}}}' --load-balancer-arn 'preview-lb-arn' 
```

# AWS CLI Commands - Mixed Up

```bash
aws elbv2 create-target-group --name 'mywebserver-tg' --target-type 'instance' --health-check-path '/' --healthy-threshold-count '5' --unhealthy-threshold-count '2' --health-check-timeout-seconds '5' --health-check-interval-seconds '30' --matcher '{"HttpCode":"200"}' --port '80' --protocol 'HTTP' --protocol-version 'HTTP1' --ip-address-type 'ipv4' --health-check-port 'traffic-port' --health-check-protocol 'HTTP' --vpc-id 'vpc-09788d22466538b2b' 
aws elbv2 register-targets --target-group-arn 'arn:aws:elasticloadbalancing:ap-south-1:518561007476:targetgroup/mywebserver-tg/96339de07c395ae8' --targets '{"Id":"i-0fcce21a63f9bef56","Port":80}' '{"Id":"i-050ed6c839b7f06af","Port":80}' 
aws elbv2 create-target-group --name 'mywebserver-lb-tg' --target-type 'instance' --health-check-path '/' --healthy-threshold-count '5' --unhealthy-threshold-count '2' --health-check-timeout-seconds '5' --health-check-interval-seconds '30' --matcher '{"HttpCode":"200"}' --port '80' --protocol 'HTTP' --protocol-version 'HTTP1' --ip-address-type 'ipv4' --health-check-port 'traffic-port' --health-check-protocol 'HTTP' --vpc-id 'vpc-09788d22466538b2b' 
aws elbv2 register-targets --target-group-arn 'arn:aws:elasticloadbalancing:ap-south-1:518561007476:targetgroup/mywebserver-lb-tg/2f5d235493949646' --targets '{"Id":"i-0fcce21a63f9bef56","Port":80}' '{"Id":"i-050ed6c839b7f06af","Port":80}' 
aws elbv2 create-load-balancer --name 'mywebserver-lb' --subnet-mappings '{"SubnetId":"subnet-0f286dd6eb9ea40f5"}' '{"SubnetId":"subnet-09e9c5748db70f3f9"}' '{"SubnetId":"subnet-0e4cfb31ff2e760ed"}' --security-groups 'sg-0062195593775bf99' 'sg-0ed103e65050b52c2' --scheme 'internet-facing' --type 'application' --ip-address-type 'ipv4' 
aws elbv2 create-listener --protocol 'HTTP' --port '80' --default-actions '{"Type":"forward","Order":1,"ForwardConfig":{"TargetGroups":[{"Weight":1,"TargetGroupArn":"arn:aws:elasticloadbalancing:ap-south-1:518561007476:targetgroup/mywebserver-lb-tg/2f5d235493949646"}],"TargetGroupStickinessConfig":{"Enabled":false,"DurationSeconds":3600},"DefaultSpilloverConfig":{}}}' --load-balancer-arn 'arn:aws:elasticloadbalancing:ap-south-1:518561007476:loadbalancer/app/mywebserver-lb/1e8ba13c8157a90c' 
aws ec2 create-image --instance-id 'i-0fcce21a63f9bef56' --name 'mywebserver-image' --description '' --no-no-reboot --block-device-mappings '{"DeviceName":"/dev/xvda","Ebs":{"VolumeSize":8,"DeleteOnTermination":true}}' 
aws ec2 run-instances --image-id 'ami-0787fad545e50bda2' --instance-type 't2.micro' --dry-run --count '1' 
aws ec2 create-launch-template --launch-template-name 'mywebserver-template' --version-description 'Load Balancing Setup of mywebserver' --launch-template-data '{"KeyName":"ssh-key","ImageId":"ami-0787fad545e50bda2","InstanceType":"t2.micro","SecurityGroupIds":["sg-0ed103e65050b52c2"]}' 
aws ec2 run-instances --launch-template '{"LaunchTemplateId":"lt-0da5c55fdb5492b6c","Version":"1"}' --dry-run --instance-type 't2.micro' --subnet-id 'subnet-0f286dd6eb9ea40f5' --count '1' 
aws ec2 run-instances --launch-template '{"LaunchTemplateId":"lt-0da5c55fdb5492b6c","Version":"1"}' --dry-run --instance-type 't2.micro' --subnet-id 'subnet-0e4cfb31ff2e760ed' --count '1' 
aws ec2 run-instances --launch-template '{"LaunchTemplateId":"lt-0da5c55fdb5492b6c","Version":"1"}' --dry-run --instance-type 't2.micro' --subnet-id 'subnet-09e9c5748db70f3f9' --count '1' 
aws autoscaling create-auto-scaling-group --auto-scaling-group-name 'mywebserver-asg' --max-size '3' --min-size '1' --desired-capacity '2' --health-check-grace-period '300' --default-instance-warmup '-1' --launch-template '{"LaunchTemplateId":"lt-0da5c55fdb5492b6c","Version":"$Default"}' --availability-zone-distribution '{"CapacityDistributionStrategy":"balanced-best-effort"}' --capacity-reservation-specification '{"CapacityReservationPreference":"default"}' --vpc-zone-identifier 'subnet-0f286dd6eb9ea40f5,subnet-0e4cfb31ff2e760ed,subnet-09e9c5748db70f3f9' --health-check-type 'ELB' --target-group-arns 'arn:aws:elasticloadbalancing:ap-south-1:518561007476:targetgroup/mywebserver-lb-tg/2f5d235493949646' --no-new-instances-protected-from-scale-in --deletion-protection 'none' 
aws autoscaling delete-auto-scaling-group --auto-scaling-group-name 'mywebserver-asg' --force-delete 
aws ec2 deregister-image --image-id 'ami-0787fad545e50bda2' --delete-associated-snapshots 
aws elbv2 delete-target-group --target-group-arn 'arn:aws:elasticloadbalancing:ap-south-1:518561007476:targetgroup/mywebserver-lb-tg/2f5d235493949646' 
```



