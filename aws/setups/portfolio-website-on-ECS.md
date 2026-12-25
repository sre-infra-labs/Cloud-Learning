# Portfolio Website on ECS

- Docker image - `imajaydwivedi/portfolio:latest`

## Method A - Deployment using aws cli

```bash
CLUSTER_NAME='Portfolio'
SERVICE_NAME='Portfolio'
TASK_FAMILY='Portfolio'
OWNER_EMAIL='ajay.dwivedi2007@gmail.com'

# check existing cluster
CLUSTER_ARN=$(aws ecs describe-clusters --clusters Portfolio --query 'clusters[].clusterArn' --output text)
EXEC_ROLE_ARN=$(aws iam get-role --role-name ecsTaskExecutionRole --query 'Role.Arn' --output text 2>/dev/null || echo "arn:aws:iam::000000000000:role/ecsTaskExecutionRole")

# create execution role only if missing (needed on floci; real account already has it)
if ! aws iam get-role --role-name ecsTaskExecutionRole >/dev/null 2>&1; then
  aws iam create-role --role-name ecsTaskExecutionRole --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
  aws iam attach-role-policy --role-name ecsTaskExecutionRole --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
  EXEC_ROLE_ARN=$(aws iam get-role --role-name ecsTaskExecutionRole --query 'Role.Arn' --output text)
fi

aws ecs create-cluster --cluster-name $CLUSTER_NAME --capacity-providers 'FARGATE' 'FARGATE_SPOT' --settings '{"name":"containerInsights","value":"disabled"}' --configuration '{"executeCommandConfiguration":{"logging":"DEFAULT"}}' --tags "{\"key\":\"Owner\",\"value\":\"$OWNER_EMAIL\"}" "{\"key\":\"Purpose\",\"value\":\"$CLUSTER_NAME\"}"

aws logs create-log-group --log-group-name '/ecs/Portfolio' 

aws ecs register-task-definition --container-definitions '{"name":"Portfolio","image":"imajaydwivedi/portfolio:latest","environmentFiles":[],"essential":true,"portMappings":[{"containerPort":80,"protocol":"tcp","name":"portfolio-80-tcp","appProtocol":"http"}],"logConfiguration":{"logDriver":"awslogs","options":{"awslogs-group":"/ecs/Portfolio","awslogs-region":"ap-south-1","awslogs-stream-prefix":"ecs","awslogs-create-group":"true"},"secretOptions":[]},"ulimits":[]}' --family 'Portfolio' --network-mode 'awsvpc' --requires-compatibilities 'FARGATE' --execution-role-arn "$EXEC_ROLE_ARN" --cpu '1 vCPU' --memory '2 GB' --runtime-platform '{"cpuArchitecture":"X86_64","operatingSystemFamily":"LINUX"}' --tags '{"key":"Owner","value":"ajay.dwivedi2007@gmail.com"}' '{"key":"Purpose","value":"Portfolio"}' --no-enable-fault-injection

# networking: default VPC, its subnets, and a security group allowing HTTP 80
VPC_ID=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SUBNET_IDS=$(aws ec2 describe-subnets --filters Name=vpc-id,Values=$VPC_ID --query 'Subnets[].SubnetId' --output text | tr '\t' ',')
SG_ID=$(aws ec2 create-security-group --group-name Portfolio-ECS --description 'Allow HTTP to Portfolio ECS tasks' --vpc-id $VPC_ID --query 'GroupId' --output text)
aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port 80 --cidr 0.0.0.0/0

# create service (public IP so tasks can pull the image and serve traffic)
aws ecs create-service --cluster $CLUSTER_NAME --service-name Portfolio --task-definition Portfolio:1 --desired-count 1 --capacity-provider-strategy capacityProvider=FARGATE,weight=1 --network-configuration "awsvpcConfiguration={subnets=[$SUBNET_IDS],securityGroups=[$SG_ID],assignPublicIp=ENABLED}" --tags key=Owner,value=$OWNER_EMAIL key=Purpose,value=$CLUSTER_NAME

# wait for the service, then find the public IP of the running task
aws ecs wait services-stable --cluster $CLUSTER_NAME --services Portfolio
TASK_ARN=$(aws ecs list-tasks --cluster $CLUSTER_NAME --service-name Portfolio --query 'taskArns[0]' --output text)
ENI_ID=$(aws ecs describe-tasks --cluster $CLUSTER_NAME --tasks $TASK_ARN --query "tasks[0].attachments[0].details[?name=='networkInterfaceId'].value" --output text)
PUBLIC_IP=$(aws ec2 describe-network-interfaces --network-interface-ids $ENI_ID --query 'NetworkInterfaces[0].Association.PublicIp' --output text)
PRIVATE_IP=$(aws ec2 describe-network-interfaces --network-interface-ids $ENI_ID --query 'NetworkInterfaces[0].PrivateIpAddress' --output text)

# use public IP if assigned; otherwise fall back to private IP (text output prints "None" for a missing value)
if [ -z "$PUBLIC_IP" ] || [ "$PUBLIC_IP" = "None" ]; then
  SITE_IP=$PRIVATE_IP
else
  SITE_IP=$PUBLIC_IP
fi
echo "Site: http://$SITE_IP"


# look up resources instead of hardcoding ARNs (works even if the variables from deploy are gone)
aws ecs delete-service --cluster $CLUSTER_NAME --service $SERVICE_NAME --force
SG_ID=${SG_ID:-$(aws ec2 describe-security-groups --filters Name=group-name,Values=Portfolio-ECS --query 'SecurityGroups[0].GroupId' --output text)}
aws ec2 delete-security-group --group-id $SG_ID  # may need to wait a minute for the task ENI to detach
TASK_DEF_ARN=$(aws ecs list-task-definitions --family-prefix $TASK_FAMILY --status ACTIVE --sort DESC --query 'taskDefinitionArns[0]' --output text)
aws ecs deregister-task-definition --task-definition $TASK_DEF_ARN
aws ecs delete-cluster --cluster $CLUSTER_NAME
```

## Method B - Deployment using CloudFormation

```yaml
AWSTemplateFormatVersion: "2010-09-09"
Description: Portfolio website on ECS Fargate (cluster, task definition, service)

Parameters:
  VpcId:
    Type: AWS::EC2::VPC::Id
    Description: VPC to launch the tasks in (default VPC is fine)
  SubnetIds:
    Type: List<AWS::EC2::Subnet::Id>
    Description: Public subnets for the tasks (tasks get a public IP to pull the image)
  AppName:
    Type: String
    Default: Portfolio
    Description: Shared name for the cluster, service, task family, container and Purpose tag
  ContainerImage:
    Type: String
    Default: imajaydwivedi/portfolio:latest
  ContainerPort:
    Type: Number
    Default: 80
  TaskCpu:
    Type: String
    Default: "1024"
    Description: CPU units (1024 = 1 vCPU)
  TaskMemory:
    Type: String
    Default: "2048"
    Description: Memory in MiB
  DesiredCount:
    Type: Number
    Default: 1
  LogGroupName:
    Type: String
    Default: /ecs/Portfolio
  SecurityGroupName:
    Type: String
    Default: Portfolio-ECS
  OwnerEmail:
    Type: String
    Default: ajay.dwivedi2007@gmail.com

Resources:
  LogGroup:
    Type: AWS::Logs::LogGroup
    Properties:
      LogGroupName: !Ref LogGroupName

  Cluster:
    Type: AWS::ECS::Cluster
    Properties:
      ClusterName: !Ref AppName
      CapacityProviders:
        - FARGATE
        - FARGATE_SPOT
      ClusterSettings:
        - Name: containerInsights
          Value: disabled
      Configuration:
        ExecuteCommandConfiguration:
          Logging: DEFAULT
      Tags:
        - Key: Owner
          Value: !Ref OwnerEmail
        - Key: Purpose
          Value: !Ref AppName

  TaskExecutionRole:
    Type: AWS::IAM::Role
    Properties:
      AssumeRolePolicyDocument:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Principal:
              Service: ecs-tasks.amazonaws.com
            Action: sts:AssumeRole
      ManagedPolicyArns:
        - arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy

  TaskDefinition:
    Type: AWS::ECS::TaskDefinition
    Properties:
      Family: !Ref AppName
      NetworkMode: awsvpc
      RequiresCompatibilities:
        - FARGATE
      Cpu: !Ref TaskCpu
      Memory: !Ref TaskMemory
      RuntimePlatform:
        CpuArchitecture: X86_64
        OperatingSystemFamily: LINUX
      ExecutionRoleArn: !GetAtt TaskExecutionRole.Arn
      ContainerDefinitions:
        - Name: !Ref AppName
          Image: !Ref ContainerImage
          Essential: true
          PortMappings:
            - Name: !Sub ${AppName}-${ContainerPort}-tcp
              ContainerPort: !Ref ContainerPort
              Protocol: tcp
              AppProtocol: http
          LogConfiguration:
            LogDriver: awslogs
            Options:
              awslogs-group: !Ref LogGroup
              awslogs-region: !Ref AWS::Region
              awslogs-stream-prefix: ecs
      Tags:
        - Key: Owner
          Value: !Ref OwnerEmail
        - Key: Purpose
          Value: !Ref AppName

  SecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupName: !Ref SecurityGroupName
      GroupDescription: Allow HTTP to Portfolio ECS tasks
      VpcId: !Ref VpcId
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: !Ref ContainerPort
          ToPort: !Ref ContainerPort
          CidrIp: 0.0.0.0/0

  Service:
    Type: AWS::ECS::Service
    Properties:
      ServiceName: !Ref AppName
      Cluster: !Ref Cluster
      TaskDefinition: !Ref TaskDefinition
      DesiredCount: !Ref DesiredCount
      CapacityProviderStrategy:
        - CapacityProvider: FARGATE
          Weight: 1
      NetworkConfiguration:
        AwsvpcConfiguration:
          AssignPublicIp: ENABLED
          Subnets: !Ref SubnetIds
          SecurityGroups:
            - !Ref SecurityGroup
      Tags:
        - Key: Owner
          Value: !Ref OwnerEmail
        - Key: Purpose
          Value: !Ref AppName

Outputs:
  ClusterName:
    Value: !Ref Cluster
  ServiceArn:
    Value: !Ref Service
```

```bash
REGION=ap-south-1
STACK_NAME=Portfolio-ECS
APP_NAME=Portfolio

# Deploy (creates an unnamed IAM role, so CAPABILITY_IAM is required)
aws cloudformation deploy \
  --region $REGION \
  --stack-name $STACK_NAME \
  --capabilities CAPABILITY_IAM \
  --template-file portfolio-ecs.yaml \
  --parameter-overrides VpcId=vpc-xxxxxxxx SubnetIds=subnet-aaaaaaaa,subnet-bbbbbbbb AppName=$APP_NAME

# Find the site address (public IP of the running task)
aws ecs wait services-stable --region $REGION --cluster $APP_NAME --services $APP_NAME
TASK_ARN=$(aws ecs list-tasks --region $REGION --cluster $APP_NAME --service-name $APP_NAME --query 'taskArns[0]' --output text)
ENI_ID=$(aws ecs describe-tasks --region $REGION --cluster $APP_NAME --tasks $TASK_ARN --query "tasks[0].attachments[0].details[?name=='networkInterfaceId'].value" --output text)
aws ec2 describe-network-interfaces --region $REGION --network-interface-ids $ENI_ID --query 'NetworkInterfaces[0].Association.PublicIp' --output text

# Delete
aws cloudformation delete-stack --region $REGION --stack-name $STACK_NAME
```

## Method C - Deployment using Terraform

```tf
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    external = {
      source  = "hashicorp/external"
      version = "~> 2.3"
    }
  }
}

# ---- Variables (override with -var, or a terraform.tfvars file) ----
variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "owner_email" {
  type    = string
  default = "ajay.dwivedi2007@gmail.com"
}

variable "app_name" {
  type    = string
  default = "Portfolio"
}

variable "container_image" {
  type    = string
  default = "imajaydwivedi/portfolio:latest"
}

variable "container_port" {
  type    = number
  default = 80
}

variable "task_cpu" {
  type        = string
  default     = "1024"
  description = "CPU units (1024 = 1 vCPU)"
}

variable "task_memory" {
  type        = string
  default     = "2048"
  description = "Memory in MiB"
}

variable "desired_count" {
  type    = number
  default = 1
}

variable "log_group_name" {
  type    = string
  default = "/ecs/Portfolio"
}

variable "security_group_name" {
  type    = string
  default = "Portfolio-ECS"
}

variable "execution_role_name_prefix" {
  type    = string
  default = "Portfolio-ecsTaskExecutionRole-"
}

variable "capacity_providers" {
  type    = list(string)
  default = ["FARGATE", "FARGATE_SPOT"]
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Owner   = var.owner_email
      Purpose = var.app_name
    }
  }
}

# Default VPC and its subnets (tasks get a public IP to pull the image)
data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# Task execution role (created here so a fresh account works without a pre-existing role)
resource "aws_iam_role" "ecs_task_execution" {
  name_prefix = var.execution_role_name_prefix
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_task_execution" {
  role       = aws_iam_role.ecs_task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_cloudwatch_log_group" "portfolio" {
  name = var.log_group_name
}

resource "aws_ecs_cluster" "portfolio" {
  name = var.app_name

  setting {
    name  = "containerInsights"
    value = "disabled"
  }

  configuration {
    execute_command_configuration {
      logging = "DEFAULT"
    }
  }
}

resource "aws_ecs_cluster_capacity_providers" "portfolio" {
  cluster_name       = aws_ecs_cluster.portfolio.name
  capacity_providers = var.capacity_providers
}

resource "aws_ecs_task_definition" "portfolio" {
  family                   = var.app_name
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  runtime_platform {
    cpu_architecture        = "X86_64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([
    {
      name      = var.app_name
      image     = var.container_image
      essential = true
      portMappings = [
        {
          name          = "${var.app_name}-${var.container_port}-tcp"
          containerPort = var.container_port
          protocol      = "tcp"
          appProtocol   = "http"
        }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.portfolio.name
          awslogs-region        = var.region
          awslogs-stream-prefix = "ecs"
        }
      }
    }
  ])
}

resource "aws_security_group" "portfolio" {
  name        = var.security_group_name
  description = "Allow HTTP to ${var.app_name} ECS tasks"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "HTTP"
    from_port   = var.container_port
    to_port     = var.container_port
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_ecs_service" "portfolio" {
  name            = var.app_name
  cluster         = aws_ecs_cluster.portfolio.id
  task_definition = aws_ecs_task_definition.portfolio.arn
  desired_count   = var.desired_count

  capacity_provider_strategy {
    capacity_provider = "FARGATE"
    weight            = 1
  }

  network_configuration {
    subnets          = data.aws_subnets.default.ids
    security_groups  = [aws_security_group.portfolio.id]
    assign_public_ip = true
  }

  depends_on = [
    aws_ecs_cluster_capacity_providers.portfolio,
    aws_iam_role_policy_attachment.ecs_task_execution,
  ]
}

# ECS creates the task's network interface asynchronously and Terraform has no
# attribute for it, so an external data source waits for the service to be
# stable and then looks up the public IP of the running task.
data "external" "site_ip" {
  program = ["bash", "-c", <<-EOT
    set -e
    CLUSTER=${aws_ecs_cluster.portfolio.name}
    SERVICE=${aws_ecs_service.portfolio.name}
    aws ecs wait services-stable --region ${var.region} --cluster "$CLUSTER" --services "$SERVICE" >&2
    TASK_ARN=$(aws ecs list-tasks --region ${var.region} --cluster "$CLUSTER" --service-name "$SERVICE" --query 'taskArns[0]' --output text)
    ENI_ID=$(aws ecs describe-tasks --region ${var.region} --cluster "$CLUSTER" --tasks "$TASK_ARN" --query "tasks[0].attachments[0].details[?name=='networkInterfaceId'].value" --output text)
    IP=$(aws ec2 describe-network-interfaces --region ${var.region} --network-interface-ids "$ENI_ID" --query 'NetworkInterfaces[0].Association.PublicIp' --output text)
    if [ -z "$IP" ] || [ "$IP" = "None" ]; then
      echo "Task has no public IP yet" >&2
      exit 1
    fi
    printf '{"ip":"%s"}\n' "$IP"
  EOT
  ]

  depends_on = [aws_ecs_service.portfolio]
}

output "cluster_name" {
  value = aws_ecs_cluster.portfolio.name
}

output "site_url" {
  value = "http://${data.external.site_ip.result.ip}"
}
```

```bash
terraform init
terraform plan
terraform apply

# Override a variable at apply time, e.g.
# terraform apply -var "desired_count=2"

# Site address (output by apply)
terraform output site_url

# Delete
terraform destroy
```

