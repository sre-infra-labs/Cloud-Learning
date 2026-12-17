# Important points about EBS

- Region & AZ specific
- Build-in Redundancy
  - EBS volumes are automatically replicated within the same Availability Zone to prevent data loss due to hardware failures.
- Different Volume Types
  - gp2/3, io1/2, st1, sc1
- Allow Encryption & Snapshot for backup
- Scalable (Volume can be resizeable)
  - No data loss will occur during resizing.
  - No need to restart the EC2 instance during the process.

# gp2 vs gp3 (side by side)

| Feature                        | gp2                                                 | gp3                         |
| ------------------------------ | --------------------------------------------------- | --------------------------- |
| Baseline IOPS                  | 3 IOPS/GiB (burst to 3,000 on volumes under ~1 TiB) | 3,000 flat                  |
| Max IOPS                       | 16,000                                              | 16,000                      |
| Max throughput                 | 250 MiB/s                                           | 1,000 MiB/s                 |
| IOPS/throughput tied to size?  | Yes                                                 | No (provisioned separately) |
| Burst credits                  | Yes                                                 | No (consistent performance) |
| Size range                     | 1 GiB – 16 TiB                                      | 1 GiB – 16 TiB              |
| Price per GB-month (us-east-1) | ~$0.10                                              | ~$0.08 (about 20% cheaper)  |

- gp3 is the recommended default for new volumes.
- Migrate gp2 to gp3 in place (no detach or downtime):

```bash
aws ec2 modify-volume --volume-id vol-xxxx --volume-type gp3
```

- Only one modification every 6 hours per volume.
- Prices vary by region; confirm on the EBS pricing page.

# Command commands using aws cli

```bash
# get ec2 instances that are running
aws ec2 describe-instances --filter "Name=instance-state-name,Values=running"

# get instances filtered by Name
aws ec2 describe-instances --filters Name=tag:Name,Values=my-postgres \
    --query "Reservations[*].Instances[*].{Name:Tags[?Key=='Name']|[0].Value, ID:InstanceId, State:State.Name, PublicIP:PublicIpAddress, PrivateIP:PrivateIpAddress}" --output table

# get instances filtered by Owner tag
aws ec2 describe-instances --filters Name=tag:Owner,Values=ajay.dwivedi2007@gmail.com \
    --query "Reservations[*].Instances[*].{Name:Tags[?Key=='Name']|[0].Value, ID:InstanceId, State:State.Name, PublicIP:PublicIpAddress, PrivateIP:PrivateIpAddress}" --output table

# get volume by id
aws ec2 describe-volumes --filter Name=Volume-VolumeId,Values=vol-391c4ed89ca185b80

# modify volume to gp3
aws ec2 modify-volume --volume-id vol-391c4ed89ca185b80 --volume-type gp3
aws ec2 modify-volume --volume-id vol-1234567890abcdef0 --size 150

# create a volume
aws ec2 create-volume --size 100 --volume-type gp3 --availability-zone ap-south-1a
aws ec2 attach-volume --volume-id vol-758184492d03f059d --instance-id i-477651fa6d31d361f --device /dev/xvdb

# delete a volume
aws ec2 delete-volume --volume-id vol-2ddfa6f3fdd4f5eae --region ap-south-1

```

