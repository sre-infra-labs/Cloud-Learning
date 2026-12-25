# ECS - Elastic Container Service

A fully managed container orchestration service. You define containers (image, CPU, memory, ports, env vars) and ECS schedules, runs, restarts and scales them across a cluster.

# Usage

- Run containerised web apps, APIs and microservices
- Run batch or scheduled jobs (`run-task`, or EventBridge Scheduler to launch tasks)
- Run background workers that consume from SQS or Kinesis
- Deploy to AWS without managing Kubernetes control planes (for Kubernetes, see EKS)

# Core concepts

| Term                 | What it is                                                                                  |
| -------------------- | ------------------------------------------------------------------------------------------- |
| Cluster              | Logical group of capacity (Fargate, EC2 instances, or both) that tasks and services run in |
| Task definition      | JSON blueprint: image(s), CPU/memory, ports, env, IAM roles, log config. Versioned as `family:revision` |
| Task                 | A running instance of a task definition                                                     |
| Service              | Keeps a desired number of tasks running, replaces failed ones, rolls out new revisions, optionally attaches to a load balancer |
| Container instance   | EC2 host registered to a cluster (only for the EC2 launch type / capacity provider)         |
| Capacity provider    | Strategy that decides Fargate vs EC2 (or Fargate Spot) capacity for a service               |

# Launch types

| Feature            | Fargate                                       | EC2                                            |
| ------------------ | --------------------------------------------- | ---------------------------------------------- |
| Servers to manage  | None                                          | You patch and scale EC2 instances              |
| Billing            | Per vCPU and GB-memory per second             | EC2 instance pricing (plus any ECS overhead)   |
| Host access        | No SSH to host                                | Full host access                               |
| Typical use        | Most new workloads                            | Large steady workloads, GPUs, custom AMIs      |

# Benefits

- No cluster control plane to run (unlike EKS)
- Native integration with ALB/NLB, IAM task roles, Secrets Manager, SSM Parameter Store, CloudWatch Logs and Service Connect
- Rolling and blue/green deployments, with automatic rollback on failed health checks
- Auto Scaling for services (target tracking on CPU, memory or ALB request count)
- Fargate Spot for interruptible workloads at lower cost
- Works with the Docker-compatible image format and images stored in ECR

# Limitations

- Container-only: you can't run arbitrary VMs or non-containerised processes
- Task definitions are immutable. Every change creates a new revision.
- Fargate restrictions: no privileged containers, no GPU, no host-level networking, fixed CPU/memory combinations, and no direct access to the host
- Fargate ephemeral storage is limited (default 20 GiB, configurable up to 200 GiB). Use EFS for persistent data.
- `awsvpc` networking gives each task its own ENI, so subnets need enough free IP addresses, and EC2 hosts have an ENI limit
- No native cron. Use EventBridge Scheduler to run tasks on a schedule.
- ECS Exec needs the SSM agent in the image and the Session Manager plugin on your machine
- Service quotas (tasks per service, clusters per region, etc.) are limits you may hit. Check the current values in Service Quotas.
- Some limits and features change over time. Check the ECS docs before relying on a specific number.

# Common commands using aws cli

```bash
# --- Clusters ---
aws ecs create-cluster --cluster-name demo
aws ecs list-clusters
aws ecs describe-clusters --clusters demo

# --- Task definitions ---
aws ecs register-task-definition --cli-input-json file://taskdef.json
aws ecs list-task-definitions --family-prefix web
aws ecs describe-task-definition --task-definition web
aws ecs deregister-task-definition --task-definition web:1

# --- Services ---
aws ecs create-service --cluster demo --service-name web \
  --task-definition web:1 --desired-count 2 --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[subnet-xxxx],securityGroups=[sg-xxxx],assignPublicIp=ENABLED}"
aws ecs list-services --cluster demo
aws ecs describe-services --cluster demo --services web
aws ecs update-service --cluster demo --service web --desired-count 3
aws ecs update-service --cluster demo --service web --force-new-deployment
aws ecs update-service --cluster demo --service web --task-definition web:2

# --- Tasks ---
aws ecs run-task --cluster demo --task-definition web:1 --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[subnet-xxxx],securityGroups=[sg-xxxx],assignPublicIp=ENABLED}"
aws ecs list-tasks --cluster demo --service-name web
aws ecs describe-tasks --cluster demo --tasks <task-arn>
aws ecs stop-task --cluster demo --task <task-arn>

# --- Debugging ---
aws ecs execute-command --cluster demo --task <task-arn> --container web \
  --interactive --command "/bin/sh"          # needs enableExecuteCommand on the service
aws logs tail /ecs/web --follow               # if the task uses the awslogs driver with that group

# --- Scale down and clean up ---
aws ecs update-service --cluster demo --service web --desired-count 0
aws ecs delete-service --cluster demo --service web --force
aws ecs delete-cluster --cluster demo
```
