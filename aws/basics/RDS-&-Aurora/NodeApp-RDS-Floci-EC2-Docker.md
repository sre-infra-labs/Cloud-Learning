# Node App in Docker inside EC2 with RDS PostgreSQL Backend

![nodeapp-ui.png](nodeapp-ui.png)

- EC2
  - Install Docker and Docker Compose inside the EC2 instance (floci)
  - Run the NodeApp container with `docker compose` to serve the frontend
- RDS - MySQL **or** PostgreSQL
  - Serves the backend for NodeApp (one compose file per engine)

The app lets you:
- Add a username (saved in a `contacts` table in RDS)
- Show all contacts
- Select one or more contacts and delete them

Project files (in `nodeapp/`):

```text
nodeapp/
├── app/                     # Node.js + Express app (built into the image)
│   ├── Dockerfile
│   ├── package.json
│   ├── server.js            # API + MySQL/PostgreSQL adapters (chosen by DB_ENGINE)
│   └── public/index.html    # Contact App UI
├── mysql/
│   ├── docker-compose.yml   # NodeApp -> RDS MySQL
│   └── .env.example
└── postgres/
    ├── docker-compose.yml   # NodeApp -> RDS PostgreSQL
    └── .env.example
```

---

## [RDS Instance - PostgreSQL Single-AZ](./RDS-PG-Single-DB-Instance.md)

- Create a RDS PostgreSQL instance
  - Use Free Tier
  - Username will be `master` and you can set password (you can't use special character)
  - Keep the Public access to `True` to access it from Local or remote server
  - Create a security group (and allow `5432` from everywhere)
  - After creating, you can find Endpoint (hostname) to connect to this DB.

> [!NOTE] Follow instructions on below document to setup Single-AZ PostgreSQL DB Instance.
> [RDS-PG-Single-DB-Instance.md](./RDS-PG-Single-DB-Instance.md)

```bash
# get the instance details like address & port
aws rds describe-db-instances \
    --query "DBInstances[].{Name:DBInstanceIdentifier, Engine:Engine, DBName:DBName, Endpoint_Address:Endpoint.Address, Port:Endpoint.Port}"

# connect to rds postgresql
PGPASSWORD=$RDS_PASSWORD psql -h 172.19.0.3 -U master -d dba -p 7001

```

## [EC2 Instance](/stale-storage/GitHub/Terraform-Learning/tf-aws/tf-module-standalone-pg-on-ec2/README--standalone-pg-on-ec2.md)

Create ec2 instance for `node-app` using below AWS CLI Commands.

```bash
VPC_ID="vpc-f99b0f0a"
INSTANCE_NAME="node-app"

SUBNET_ID=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" "Name=tag:Name,Values=public-subnet-az1" --query "Subnets[].SubnetId" --output text)
SG_NAMES="ssh-all,webserver-all"   # confirm these are the names you want
SG_IDS=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=$SG_NAMES" --query "SecurityGroups[].GroupId" --output text | tr '\t' ',')
SG_JSON="[\"${SG_IDS//,/\",\"}\"]"

# create ec2 instance "node-app"
aws ec2 run-instances \
  --image-id 'ami-0d95ab50794462f60' \
  --instance-type 't2.micro' \
  --key-name 'ssh-key' \
  --no-ebs-optimized \
  --block-device-mappings '{"DeviceName":"/dev/xvda","Ebs":{"Encrypted":false,"DeleteOnTermination":true,"Iops":3000,"VolumeSize":20,"VolumeType":"gp3","Throughput":125}}' \
  --network-interfaces "[{\"SubnetId\":\"$SUBNET_ID\",\"AssociatePublicIpAddress\":true,\"DeviceIndex\":0,\"Groups\":$SG_JSON}]" \
  --credit-specification '{"CpuCredits":"standard"}' \
  --tag-specifications "[{\"ResourceType\":\"instance\",\"Tags\":[{\"Key\":\"Name\",\"Value\":\"$INSTANCE_NAME\"},{\"Key\":\"Owner\",\"Value\":\"ajay.dwivedi2007@gmail.com\"}]}]" \
  --metadata-options '{"HttpEndpoint":"enabled","HttpPutResponseHopLimit":2,"HttpTokens":"required"}' \
  --private-dns-name-options '{"HostnameType":"ip-name","EnableResourceNameDnsARecord":false,"EnableResourceNameDnsAAAARecord":false}' \
  --count 1

# get ec2 instance details
aws ec2 describe-instances --filters "Name=instance-state-name,Values=running" "Name=tag:Name,Values=node-app" \
    --query "Reservations[].Instances[].{InstanceId:InstanceId, State:State.Name, PublicIpAddress:PublicIpAddress, PrivateIpAddress:PrivateIpAddress}" \
    --output table


```

## EC2 Instance (floci) - install Docker and Compose

SSH into the EC2 instance, then:

```bash
# ssh to ec2 host
ssh ec2-user@168.145.3.2 -i ~/.ssh/aws-ssh-key.pem
ssh root@10.0.101.12 -i ~/.ssh/floci-ssh-key.pem

# install docker (floci instances have no systemd, so `service`/`systemctl` won't work)
dnf install -y docker

# start the docker daemon in the background (logs in /var/log/dockerd.log)
dockerd > /var/log/dockerd.log 2>&1 &
sleep 5
docker info | head -5

# Docker Compose v2 plugin (docker compose ...)
mkdir -p /usr/local/lib/docker/cli-plugins
curl -SL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

# Buildx plugin (required by `docker compose up --build`, needs 0.17.0 or later)
ARCH=$(uname -m); [ "$ARCH" = "x86_64" ] && ARCH=amd64; [ "$ARCH" = "aarch64" ] && ARCH=arm64
BUILDX_VER=v0.19.3
curl -SL "https://github.com/docker/buildx/releases/download/${BUILDX_VER}/buildx-${BUILDX_VER}.linux-${ARCH}" \
  -o /usr/local/lib/docker/cli-plugins/docker-buildx
chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx

docker --version
docker compose version
docker buildx version
docker run --rm hello-world
```

> [!NOTE] Floci instances run as `root`, so the `sudo` and `usermod -aG docker` steps are not needed. If you SSH in as a non-root user, prefix commands with `sudo` and add the user to the `docker` group.
>
> The Docker daemon is not managed by systemd here. If the instance container restarts, run the `dockerd ... &` line again before using `docker compose`.
>
> If `docker compose up --build` fails with `compose build requires buildx 0.17.0 or later`, the Buildx plugin is missing or too old. Re-run the Buildx lines above and check `docker buildx version`.

Security groups:
- RDS security group: inbound `3306` (MySQL) or `5432` (PostgreSQL) from the EC2 instance (or from everywhere, as in the steps above).
- EC2 security group: inbound `80` (NodeApp UI, HTTP) from your IP, and `22` (SSH).

> The original reference image used `sudo docker pull philippaul/node-mysql-app:02`. The compose files below build the app from `nodeapp/app/` instead, so you don't need that pull.

## Copy the project to EC2

From your local machine (the EC2 public IP or DNS is in the console):

```bash
cd "/stale-storage/GitHub/Cloud-Learning/aws/basics/RDS-&-Aurora"
scp -r -i ~/.ssh/floci-ssh-key.pem "nodeapp" root@10.0.101.12:~/
```

Or clone the repo on EC2 and go to `aws/basics/RDS-&-Aurora/nodeapp`.

---

## Run NodeApp with RDS MySQL

```bash
cd ~/nodeapp/mysql
cp .env.example .env
nano .env        # set DB_HOST (MySQL endpoint), DB_NAME, DB_USER, DB_PASSWORD

docker compose up -d --build
docker compose logs -f contact-app     # wait for "Connected to mysql" and "listening on port 3000"
```

Open `http://<EC2-PUBLIC-IP>/` (port 80, no port number in the URL).

## Run NodeApp with RDS PostgreSQL

Stop the MySQL version first if it's running on the same EC2 (both use port 80):

```bash
cd ~/nodeapp/mysql && docker compose down

cd ~/nodeapp/postgres
cp .env.example .env
nano .env        # set DB_HOST (PostgreSQL endpoint), DB_NAME, DB_USER, DB_PASSWORD

docker compose up -d --build
docker compose logs -f contact-app     # wait for "Connected to postgres"
```

Open `http://<EC2-PUBLIC-IP>/`.

> Only one app can own port 80 at a time. To run both at once, set `APP_PORT` in one `.env` to another port (for example `8080`) and open `http://<EC2-PUBLIC-IP>:8080`, and open that port in the security group.

## Test the app

1. Type `raju@email.com` in the box and click **Add Username**.
2. Click **Show All Contacts** to see the table.
3. Tick one or more rows and click **Delete Selected**.

Check the table directly on RDS (optional, from EC2):

```bash
# MySQL
sudo yum install -y mariadb105
mysql -h <MYSQL-ENDPOINT> -u admin -p contacts -e "SELECT * FROM contacts;"

# PostgreSQL
sudo yum install -y postgresql15
psql "host=<PG-ENDPOINT> port=5432 dbname=dba user=admin sslmode=require" -c "SELECT * FROM contacts;"
```

## Troubleshooting

| Symptom | Check |
|---|---|
| `DB connect attempt ... failed` in logs | `DB_HOST`, port, and security group (RDS must allow the EC2 instance on 3306/5432) |
| `Server requested authentication using caching_sha2_password` (MySQL) | Keep `DB_SSL=true` in `mysql/.env` |
| PostgreSQL connection rejected / SSL error | Keep `DB_SSL=true` in `postgres/.env` (RDS forces SSL) |
| UI loads but add fails with "Database error" | `docker compose logs contact-app` for the SQL error |
| Permission denied running `docker` | Log out and back in after `usermod -aG docker ec2-user` |
| Browser can't reach the UI | Security group must allow inbound `80`; check `docker compose ps` shows `0.0.0.0:80->3000/tcp` |
| `bind: address already in use` on port 80 | Another app owns port 80; `docker compose down` the other stack or change `APP_PORT` |

## Cleanup

```bash
cd ~/nodeapp/mysql    && docker compose down     # or ~/nodeapp/postgres
```

Delete the RDS instance and EC2 instance from the console when finished (Free Tier, but still billable if left running after the free hours).


