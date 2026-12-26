# EKS - Elastic Kubernetes Service

A managed Kubernetes service. AWS runs and patches the Kubernetes control plane (API server, etcd, scheduler) across multiple Availability Zones. You run the worker nodes, or let AWS run them with Fargate or Auto Mode, and deploy workloads with standard Kubernetes tools such as `kubectl`, Helm and GitOps controllers.

# Usage

- Run containerised apps that need Kubernetes APIs, CRDs, operators or Helm charts
- Move existing Kubernetes workloads to AWS without running the control plane yourself
- Run multi-team platforms with namespaces, RBAC and shared clusters
- Run ML or batch workloads with Kubernetes schedulers such as Kueue or Volcano
- For simpler container workloads without Kubernetes, see ECS

# Core concepts

| Term                 | What it is                                                                                                    |
| -------------------- | ------------------------------------------------------------------------------------------------------------- |
| Cluster              | The EKS control plane plus the nodes registered to it. Has an endpoint, a Kubernetes version and a VPC config |
| Control plane        | Managed by AWS. Runs in AWS-owned accounts, you cannot SSH into it                                            |
| Node                 | EC2 instance (or Fargate microVM) that runs pods. Registers to the cluster with the kubelet                   |
| Managed node group   | EKS-managed Auto Scaling group of EC2 nodes. AWS handles node AMI updates and draining                        |
| Fargate profile      | Rule (namespace and labels) that runs matching pods on Fargate, with no nodes to manage                       |
| EKS Auto Mode        | Managed compute, networking, storage and load balancing. AWS provisions and scales nodes for you              |
| Pod                  | Smallest deployable unit in Kubernetes. One or more containers that share network and storage                 |
| Deployment / Service | Kubernetes objects. Deployment keeps N pods running. Service gives pods a stable network name or endpoint     |
| Add-on               | AWS-managed component installed on the cluster: `vpc-cni`, `coredns`, `kube-proxy`, `aws-ebs-csi-driver`      |
| Access entry         | Maps an IAM principal to Kubernetes permissions. Replaces the older `aws-auth` ConfigMap                      |
| Pod Identity / IRSA  | Gives a pod its own IAM role for AWS API calls, without node-level credentials                                |

# Node options

| Option             | Who manages the nodes                           | Typical use                                        |
| ------------------ | ----------------------------------------------- | -------------------------------------------------- |
| Managed node group | You choose instance types, AWS handles upgrades | Most general-purpose clusters                      |
| Self-managed nodes | You manage AMIs, ASGs and upgrades              | Custom AMIs, unusual OS or bootstrapping needs     |
| Fargate            | AWS (no nodes)                                  | Small, spiky or isolated workloads                 |
| EKS Auto Mode      | AWS (compute, storage, LB included)             | Teams that want the least node management          |
| Karpenter (add-on) | Karpenter provisions EC2 on demand              | Fast, cost-aware scaling with mixed instance types |

# Benefits

- AWS runs the control plane across 3 AZs, with automatic patching and control plane scaling
- Standard Kubernetes API, so existing manifests, Helm charts and tools work unchanged
- Large ecosystem of operators, CRDs and third-party add-ons
- Integrations: ALB/NLB via the AWS Load Balancer Controller, EBS/EFS via CSI drivers, IAM for pod permissions, CloudWatch Container Insights, and Secrets Manager via CSI driver
- Pod-level IAM roles with Pod Identity or IRSA
- Upgrades run in place with control plane and node version skew rules

# Limitations

- Control plane has a per-cluster hourly charge in addition to the nodes. Check current pricing for your region.
- More moving parts than ECS: you need to understand Kubernetes, networking (VPC CNI assigns VPC IPs to pods), RBAC and upgrades
- Each Kubernetes minor version has a limited support window. Clusters on an unsupported version move to extended support at extra cost, or are upgraded.
- Pod density on EC2 nodes is limited by ENI and IP counts per instance type
- Fargate pods have no DaemonSets, no privileged containers, and no host networking
- Deleting a cluster does not delete load balancers or volumes created by Kubernetes objects. Delete those Services and PVCs first.
- Some limits and features change over time. Check the EKS docs and Service Quotas before relying on a specific number.

# Install cli utilities for EKS (`kubectl` & `eksctl`)

```bash
# Install homebrew on linux
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
sudo apt-get install build-essential

# Install eksctl using homebrew
brew tap aws/tap
brew install aws/tap/eksctl
```

# Install EKS Cluster

```bash
# create a cluster
eksctl create cluster --name="my-cluster" --enable-auto-mode

# check
kubectl cluster-info
```

# Common commands using aws cli

```bash
# --- Cluster ---
aws eks create-cluster --name demo \
  --role-arn arn:aws:iam::123456789012:role/eksClusterRole \
  --resources-vpc-config subnetIds=subnet-aaaa,subnet-bbbb,securityGroupIds=sg-xxxx
aws eks list-clusters
aws eks describe-cluster --name demo --query 'cluster.{Status:status,Version:version,Endpoint:endpoint}'
aws eks update-cluster-version --name demo --kubernetes-version <next-version>   # one minor version at a time
aws eks update-kubeconfig --name demo --region ap-south-1                         # writes ~/.kube/config

# --- Managed node groups ---
aws eks create-nodegroup --cluster-name demo --nodegroup-name workers \
  --node-role arn:aws:iam::123456789012:role/eksNodeRole \
  --subnets subnet-aaaa subnet-bbbb \
  --instance-types t3.medium --ami-type AL2023_x86_64_STANDARD \
  --scaling-config minSize=1,maxSize=3,desiredSize=2
aws eks list-nodegroups --cluster-name demo
aws eks describe-nodegroup --cluster-name demo --nodegroup-name workers
aws eks update-nodegroup-config --cluster-name demo --nodegroup-name workers \
  --scaling-config minSize=1,maxSize=5,desiredSize=3

# --- Fargate profiles ---
aws eks create-fargate-profile --cluster-name demo --fargate-profile-name app \
  --pod-execution-role-arn arn:aws:iam::123456789012:role/eksFargatePodRole \
  --subnets subnet-aaaa subnet-bbbb \
  --selectors namespace=app

# --- Add-ons ---
aws eks list-addons --cluster-name demo
aws eks create-addon --cluster-name demo --addon-name vpc-cni
aws eks describe-addon-versions --addon-name coredns --kubernetes-version <version>

# --- Access ---
aws eks create-access-entry --cluster-name demo \
  --principal-arn arn:aws:iam::123456789012:role/DevRole
aws eks associate-access-policy --cluster-name demo \
  --principal-arn arn:aws:iam::123456789012:role/DevRole \
  --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSViewPolicy \
  --access-scope type=cluster

# --- Clean up (node groups and Fargate profiles first) ---
aws eks delete-nodegroup --cluster-name demo --nodegroup-name workers
aws eks delete-fargate-profile --cluster-name demo --fargate-profile-name app
aws eks delete-cluster --name demo
```

# Common commands using eksctl

`eksctl` creates the cluster, VPC, node groups and IAM roles with CloudFormation under the hood.

```bash
eksctl create cluster --name demo --region ap-south-1 \
  --nodegroup-name workers --node-type t3.medium --nodes 2 --managed
eksctl get cluster --region ap-south-1
eksctl get nodegroup --cluster demo --region ap-south-1
eksctl scale nodegroup --cluster demo --name workers --nodes 3 --region ap-south-1
eksctl delete cluster --name demo --region ap-south-1
```

# Common commands using kubectl

```bash
# --- Cluster and nodes ---
kubectl config current-context
kubectl get nodes -o wide
kubectl get pods -A
kubectl cluster-info

# --- Workloads ---
kubectl create namespace app
kubectl apply -f deployment.yaml -n app
kubectl get deploy,svc,pods -n app
kubectl rollout status deployment/web -n app
kubectl scale deployment/web --replicas=3 -n app
kubectl set image deployment/web web=imajaydwivedi/portfolio:v2 -n app
kubectl rollout undo deployment/web -n app

# --- Exposure and testing ---
kubectl expose deployment web --port=80 --type=LoadBalancer -n app   # creates an AWS load balancer
kubectl port-forward deployment/web 8080:80 -n app                   # local test, no LB needed
kubectl get svc web -n app -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'

# --- Debugging ---
kubectl describe pod <pod> -n app
kubectl logs deployment/web -n app --tail=100 -f
kubectl exec -it <pod> -n app -- /bin/sh
kubectl get events -n app --sort-by=.lastTimestamp

# --- Clean up ---
kubectl delete -f deployment.yaml -n app          # removes LBs created by Services
kubectl delete namespace app
```
