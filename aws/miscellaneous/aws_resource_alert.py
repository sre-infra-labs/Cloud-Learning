#!/usr/bin/env python3
"""
AWS cost-driver alert.

Checks EC2, RDS, Aurora, ECS, EKS, EBS, AMI and S3 resources in an AWS account and
alerts over Slack and/or email when they breach configured thresholds.

  * One Slack message (or email) per resource type, with a table of the resources.
  * Nothing is sent when no threshold is breached, unless --force-alert is given.
  * Console logs report the outcome for every resource type.

Every option can be set on the command line or through an environment variable.
Precedence: command line > environment variable > built-in default.
Options marked "required" fail the script when they are missing.

Requires: boto3   (pip install boto3)

Examples:

  # Slack only (SLACK_WEBHOOK_URL in the environment), default thresholds
  python3 aws_resource_alert.py

  # Both Slack and email, 48h age threshold, only EC2 and S3
  python3 aws_resource_alert.py --channels slack,email --age-hours 48 \
      --resources ec2,s3 --s3-bucket-size-mb 5120 \
      --slack-webhook-url "https://hooks.slack.com/services/..." \
      --smtp-host smtp.gmail.com --smtp-port 587 --smtp-user me@example.com \
      --smtp-password "app-password" --email-from me@example.com --email-to ops@example.com

  # Send a forced test alert to every channel regardless of thresholds
  python3 aws_resource_alert.py --force-alert --channels slack

Environment variables:
  AWS_ALERT_AGE_HOURS, AWS_ALERT_S3_BUCKET_SIZE_MB, AWS_ALERT_RESOURCES,
  AWS_ALERT_CHANNELS, AWS_ALERT_FORCE_ALERT, AWS_REGION / AWS_DEFAULT_REGION,
  AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN,
  SLACK_WEBHOOK_URL, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD,
  EMAIL_FROM, EMAIL_TO

CRONTAB Entry for every 30 minutes
*/30 * * * * . /home/saanvi/.custom_vars; /home/saanvi/.venv/bin/python3 /stale-storage/GitHub/Cloud-Learning/aws/miscellaneous/aws_resource_alert.py --channels slack,email >> /tmp/aws_resource_alert.log 2>&1
"""

import argparse
import json
import logging
import os
import smtplib
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

import boto3

log = logging.getLogger("aws_resource_alert")

ALL_RESOURCES = ["ec2", "rds", "aurora", "ecs", "eks", "ebs", "ami", "snapshot", "s3"]
ALL_CHANNELS = ["slack", "email"]
DEFAULT_AGE_HOURS = 24.0
DEFAULT_S3_BUCKET_SIZE_MB = 1024.0
DEFAULT_REGION = "us-east-1"
DEFAULT_CHANNELS = "slack"
DEFAULT_SMTP_PORT = 587
SLACK_TEXT_LIMIT = 35000  # Slack rejects very long text; keep well under the cap


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

@dataclass
class Config:
    age_hours: float
    s3_bucket_size_mb: float
    region: str
    access_key: Optional[str]
    access_key_secret: Optional[str]
    session_token: Optional[str]
    resources: list
    channels: list
    force_alert: bool
    slack_webhook_url: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    email_from: str
    email_to: list


def _pick(cli_value, env_name, default=None):
    """Command line value wins, then the environment variable, then the default."""
    if cli_value not in (None, ""):
        return cli_value
    env_value = os.getenv(env_name)
    if env_value not in (None, ""):
        return env_value
    return default


def _env_flag(name):
    """1/true/yes/on (case-insensitive) -> True; anything else -> False."""
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


def _csv(value):
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def build_parser():
    p = argparse.ArgumentParser(
        description="Alert (Slack and/or email) on AWS resources that exceed cost thresholds.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--age-hours", default=None,
                   help=f"Alert when a resource is older than this many hours "
                        f"(env AWS_ALERT_AGE_HOURS, default {DEFAULT_AGE_HOURS:g})")
    p.add_argument("--s3-bucket-size-mb", default=None,
                   help=f"Alert when an S3 bucket is larger than this many MB "
                        f"(env AWS_ALERT_S3_BUCKET_SIZE_MB, default {DEFAULT_S3_BUCKET_SIZE_MB:g})")
    p.add_argument("--resources", default=None,
                   help=f"Comma-separated resource types to check: {','.join(ALL_RESOURCES)} "
                        f"(env AWS_ALERT_RESOURCES, default: all)")
    p.add_argument("--channels", default=None,
                   help=f"Comma-separated alert channels: {','.join(ALL_CHANNELS)} "
                        f"(env AWS_ALERT_CHANNELS, default {DEFAULT_CHANNELS})")
    p.add_argument("--force-alert", action="store_true",
                   help="Send alerts even when no threshold is breached. Headers are marked [FORCED] "
                        "and every resource of each type is listed (env AWS_ALERT_FORCE_ALERT=1)")
    p.add_argument("--region", default=None,
                   help=f"AWS region (env AWS_REGION or AWS_DEFAULT_REGION, default {DEFAULT_REGION})")
    p.add_argument("--access-key", default=None,
                   help="AWS access key ID (env AWS_ACCESS_KEY_ID; falls back to the standard AWS credential chain)")
    p.add_argument("--access-key-secret", default=None,
                   help="AWS secret access key (env AWS_SECRET_ACCESS_KEY). Must be paired with --access-key")
    p.add_argument("--session-token", default=None,
                   help="AWS session token for temporary credentials (env AWS_SESSION_TOKEN)")
    p.add_argument("--slack-webhook-url", default=None,
                   help="Slack incoming webhook URL (env SLACK_WEBHOOK_URL). REQUIRED when the slack channel is used")
    p.add_argument("--smtp-host", default=None,
                   help="SMTP server host (env SMTP_HOST). REQUIRED when the email channel is used")
    p.add_argument("--smtp-port", default=None,
                   help=f"SMTP port; 465 uses implicit SSL, otherwise STARTTLS (env SMTP_PORT, default {DEFAULT_SMTP_PORT})")
    p.add_argument("--smtp-user", default=None, help="SMTP login user (env SMTP_USER), optional")
    p.add_argument("--smtp-password", default=None, help="SMTP login password (env SMTP_PASSWORD), optional")
    p.add_argument("--email-from", default=None,
                   help="Sender address (env EMAIL_FROM). REQUIRED when the email channel is used")
    p.add_argument("--email-to", default=None,
                   help="Comma-separated recipient addresses (env EMAIL_TO). REQUIRED when the email channel is used")
    return p


def build_config(args, parser):
    def number(raw, name, cast):
        try:
            value = cast(raw)
        except (TypeError, ValueError):
            parser.error(f"invalid number for {name}: {raw!r}")
        if value < 0:
            parser.error(f"{name} must not be negative: {value}")
        return value

    age_hours = number(_pick(args.age_hours, "AWS_ALERT_AGE_HOURS", DEFAULT_AGE_HOURS), "--age-hours", float)
    s3_mb = number(_pick(args.s3_bucket_size_mb, "AWS_ALERT_S3_BUCKET_SIZE_MB", DEFAULT_S3_BUCKET_SIZE_MB),
                   "--s3-bucket-size-mb", float)
    smtp_port = number(_pick(args.smtp_port, "SMTP_PORT", DEFAULT_SMTP_PORT), "--smtp-port", int)

    resources = _csv(_pick(args.resources, "AWS_ALERT_RESOURCES", ",".join(ALL_RESOURCES)))
    unknown = [r for r in resources if r not in ALL_RESOURCES]
    if unknown:
        parser.error(f"unknown resource type(s): {', '.join(unknown)} (valid: {', '.join(ALL_RESOURCES)})")

    channels = _csv(_pick(args.channels, "AWS_ALERT_CHANNELS", DEFAULT_CHANNELS))
    unknown = [c for c in channels if c not in ALL_CHANNELS]
    if unknown or not channels:
        parser.error(f"invalid channel(s): {', '.join(unknown) or '(none)'} (valid: {', '.join(ALL_CHANNELS)})")

    access_key = _pick(args.access_key, "AWS_ACCESS_KEY_ID")
    access_secret = _pick(args.access_key_secret, "AWS_SECRET_ACCESS_KEY")
    if bool(access_key) != bool(access_secret):
        parser.error("--access-key and --access-key-secret (or AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY) must be given together")

    region = (_pick(args.region, "AWS_REGION")
              or _pick(None, "AWS_DEFAULT_REGION")
              or DEFAULT_REGION)

    slack_url = _pick(args.slack_webhook_url, "SLACK_WEBHOOK_URL", "")
    if "slack" in channels and not slack_url:
        parser.error("slack channel selected but no webhook given: pass --slack-webhook-url or set SLACK_WEBHOOK_URL")

    email_to = [a.strip() for a in _pick(args.email_to, "EMAIL_TO", "").split(",") if a.strip()]
    email_from = _pick(args.email_from, "EMAIL_FROM", "")
    smtp_host = _pick(args.smtp_host, "SMTP_HOST", "")
    if "email" in channels:
        missing = [name for name, val in (("--smtp-host / SMTP_HOST", smtp_host),
                                          ("--email-from / EMAIL_FROM", email_from),
                                          ("--email-to / EMAIL_TO", email_to)) if not val]
        if missing:
            parser.error("email channel selected but missing: " + ", ".join(missing))

    force = bool(args.force_alert) or _env_flag("AWS_ALERT_FORCE_ALERT")

    return Config(
        age_hours=age_hours,
        s3_bucket_size_mb=s3_mb,
        region=region,
        access_key=access_key or None,
        access_key_secret=access_secret or None,
        session_token=_pick(args.session_token, "AWS_SESSION_TOKEN") or None,
        resources=resources,
        channels=channels,
        force_alert=force,
        slack_webhook_url=slack_url,
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        smtp_user=_pick(args.smtp_user, "SMTP_USER", ""),
        smtp_password=_pick(args.smtp_password, "SMTP_PASSWORD", ""),
        email_from=email_from,
        email_to=email_to,
    )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

@dataclass
class Report:
    """Result of checking one resource type."""
    key: str                 # "ec2"
    title: str               # "EC2 Instances"
    rule: str                # human-readable threshold, e.g. "older than 24h"
    headers: list
    rows: list = field(default_factory=list)   # list of (cells: list[str], breached: bool)

    @property
    def breaches(self):
        return [cells for cells, breached in self.rows if breached]


def hours_since(ts):
    if ts is None:
        return None
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - ts).total_seconds() / 3600


def fmt_age(hours):
    return "-" if hours is None else f"{hours:.1f}h"


def fmt_ts(ts):
    if ts is None:
        return "-"
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")


def tag_value(tags, key):
    return next((t["Value"] for t in (tags or []) if t.get("Key") == key), "-")


def over_age(hours, cfg):
    return hours is not None and hours > cfg.age_hours


def render_table(headers, rows):
    widths = [len(h) for h in headers]
    for cells in rows:
        for i, cell in enumerate(cells):
            widths[i] = max(widths[i], len(cell))

    def line(cells):
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    out = [line(headers), "  ".join("-" * w for w in widths)]
    out.extend(line(cells) for cells in rows)
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Resource checks: each returns a Report. Add new resource types here and
# register them in CHECKS.
# --------------------------------------------------------------------------- #

def check_ec2(session, cfg):
    ec2 = session.client("ec2")
    rep = Report("ec2", "EC2 Instances", f"running longer than {cfg.age_hours:g}h",
                 ["Name", "Instance ID", "Type", "State", "Launched (UTC)", "Age"])
    pages = ec2.get_paginator("describe_instances").paginate(
        Filters=[{"Name": "instance-state-name", "Values": ["running"]}])
    for page in pages:
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                age = hours_since(inst["LaunchTime"])
                rep.rows.append(([
                    tag_value(inst.get("Tags"), "Name"),
                    inst["InstanceId"],
                    inst["InstanceType"],
                    inst["State"]["Name"],
                    fmt_ts(inst["LaunchTime"]),
                    fmt_age(age),
                ], over_age(age, cfg)))
    return rep


def check_rds(session, cfg):
    rds = session.client("rds")
    rep = Report("rds", "RDS Instances", f"existing longer than {cfg.age_hours:g}h",
                 ["DB Instance", "Class", "Engine", "Status", "Storage (GB)", "Created (UTC)", "Age"])
    for page in rds.get_paginator("describe_db_instances").paginate():
        for db in page["DBInstances"]:
            if db["Engine"].startswith("aurora"):
                continue  # Aurora instances are reported by the "aurora" check
            created = db.get("InstanceCreateTime")
            age = hours_since(created)
            rep.rows.append(([
                db["DBInstanceIdentifier"],
                db["DBInstanceClass"],
                db["Engine"],
                db["DBInstanceStatus"],
                str(db.get("AllocatedStorage", "-")),
                fmt_ts(created),
                fmt_age(age),
            ], over_age(age, cfg)))
    return rep


def check_aurora(session, cfg):
    rds = session.client("rds")
    rep = Report("aurora", "Aurora Clusters", f"existing longer than {cfg.age_hours:g}h",
                 ["Cluster", "Engine", "Version", "Status", "Members", "Created (UTC)", "Age"])
    for page in rds.get_paginator("describe_db_clusters").paginate():
        for cluster in page["DBClusters"]:
            if not cluster["Engine"].startswith("aurora"):
                continue
            created = cluster.get("ClusterCreateTime")
            age = hours_since(created)
            rep.rows.append(([
                cluster["DBClusterIdentifier"],
                cluster["Engine"],
                cluster.get("EngineVersion", "-"),
                cluster["Status"],
                str(len(cluster.get("DBClusterMembers", []))),
                fmt_ts(created),
                fmt_age(age),
            ], over_age(age, cfg)))
    return rep


def check_ecs(session, cfg):
    ecs = session.client("ecs")
    rep = Report("ecs", "ECS Running Tasks", f"running longer than {cfg.age_hours:g}h",
                 ["Cluster", "Task ID", "Group", "Launch", "Started (UTC)", "Age"])
    for cpage in ecs.get_paginator("list_clusters").paginate():
        for cluster_arn in cpage["clusterArns"]:
            cluster_name = cluster_arn.split("/")[-1]
            task_arns = []
            for tpage in ecs.get_paginator("list_tasks").paginate(cluster=cluster_arn, desiredStatus="RUNNING"):
                task_arns.extend(tpage["taskArns"])
            for i in range(0, len(task_arns), 100):  # describe_tasks accepts at most 100 tasks
                resp = ecs.describe_tasks(cluster=cluster_arn, tasks=task_arns[i:i + 100])
                for task in resp["tasks"]:
                    started = task.get("startedAt") or task.get("createdAt")
                    age = hours_since(started)
                    rep.rows.append(([
                        cluster_name,
                        task["taskArn"].split("/")[-1],
                        task.get("group", "-"),
                        task.get("launchType") or "EC2/capacity-provider",
                        fmt_ts(started),
                        fmt_age(age),
                    ], over_age(age, cfg)))
    return rep


def check_eks(session, cfg):
    eks = session.client("eks")
    rep = Report("eks", "EKS Clusters", f"existing longer than {cfg.age_hours:g}h",
                 ["Cluster", "Version", "Status", "Created (UTC)", "Age"])
    for page in eks.get_paginator("list_clusters").paginate():
        for name in page["clusters"]:
            cluster = eks.describe_cluster(name=name)["cluster"]
            created = cluster.get("createdAt")
            age = hours_since(created)
            rep.rows.append(([
                name,
                cluster.get("version", "-"),
                cluster.get("status", "-"),
                fmt_ts(created),
                fmt_age(age),
            ], over_age(age, cfg)))
    return rep


def check_ebs(session, cfg):
    ec2 = session.client("ec2")
    rep = Report("ebs", "EBS Volumes", f"older than {cfg.age_hours:g}h",
                 ["Volume ID", "Size (GB)", "Type", "State", "Attached to", "Created (UTC)", "Age"])
    for page in ec2.get_paginator("describe_volumes").paginate():
        for vol in page["Volumes"]:
            attachments = vol.get("Attachments") or []
            attached_to = attachments[0]["InstanceId"] if attachments else "-"
            created = vol["CreateTime"]
            age = hours_since(created)
            rep.rows.append(([
                vol["VolumeId"],
                str(vol["Size"]),
                vol["VolumeType"],
                vol["State"],
                attached_to,
                fmt_ts(created),
                fmt_age(age),
            ], over_age(age, cfg)))
    return rep


def check_ami(session, cfg):
    ec2 = session.client("ec2")
    rep = Report("ami", "AMIs", f"owned by this account and older than {cfg.age_hours:g}h",
                 ["Image ID", "Name", "State", "Created (UTC)", "Age"])
    for image in ec2.describe_images(Owners=["self"])["Images"]:
        created = image.get("CreationDate")
        age = hours_since(created)
        rep.rows.append(([
            image["ImageId"],
            image.get("Name", "-"),
            image.get("State", "-"),
            fmt_ts(created),
            fmt_age(age),
        ], over_age(age, cfg)))
    return rep


def check_snapshot(session, cfg):
    ec2 = session.client("ec2")
    rep = Report("snapshot", "EBS Snapshots", f"owned by this account and older than {cfg.age_hours:g}h",
                 ["Snapshot ID", "Size (GB)", "Volume ID", "State", "Description", "Created (UTC)", "Age"])
    for page in ec2.get_paginator("describe_snapshots").paginate(OwnerIds=["self"]):
        for snap in page["Snapshots"]:
            created = snap["StartTime"]
            age = hours_since(created)
            description = snap.get("Description", "") or "-"
            rep.rows.append(([
                snap["SnapshotId"],
                str(snap["VolumeSize"]),
                snap.get("VolumeId", "-"),
                snap["State"],
                description[:40],
                fmt_ts(created),
                fmt_age(age),
            ], over_age(age, cfg)))
    return rep


def check_s3(session, cfg):
    s3 = session.client("s3")
    rep = Report("s3", "S3 Buckets", f"larger than {cfg.s3_bucket_size_mb:g} MB",
                 ["Bucket", "Region", "Size (MB)", "Latest metric (UTC)"])
    now = datetime.now(timezone.utc)
    cloudwatch_clients = {}
    for bucket in s3.list_buckets()["Buckets"]:
        name = bucket["Name"]
        try:
            location = s3.get_bucket_location(Bucket=name)["LocationConstraint"] or "us-east-1"
        except Exception as e:
            log.warning("[S3] skipping bucket %s: cannot read its location (%s)", name, e)
            continue
        location = {"EU": "eu-west-1"}.get(location, location)
        if location not in cloudwatch_clients:
            cloudwatch_clients[location] = session.client("cloudwatch", region_name=location)
        # S3 storage metrics are published once a day, so look back a few days.
        points = cloudwatch_clients[location].get_metric_statistics(
            Namespace="AWS/S3",
            MetricName="BucketSizeBytes",
            Dimensions=[{"Name": "BucketName", "Value": name},
                        {"Name": "StorageType", "Value": "AllStorageTypes"}],
            StartTime=now - timedelta(days=3),
            EndTime=now,
            Period=86400,
            Statistics=["Average"],
        )["Datapoints"]
        if points:
            latest = max(points, key=lambda p: p["Timestamp"])
            size_mb = latest["Average"] / (1024 * 1024)
            seen = fmt_ts(latest["Timestamp"])
        else:
            size_mb, seen = 0.0, "no data yet"
        rep.rows.append(([name, location, f"{size_mb:,.1f}", seen], size_mb > cfg.s3_bucket_size_mb))
    return rep


CHECKS = {
    "ec2": check_ec2,
    "rds": check_rds,
    "aurora": check_aurora,
    "ecs": check_ecs,
    "eks": check_eks,
    "ebs": check_ebs,
    "ami": check_ami,
    "snapshot": check_snapshot,
    "s3": check_s3,
}


# --------------------------------------------------------------------------- #
# Delivery
# --------------------------------------------------------------------------- #

def type_table(rep, forced, cfg):
    """Table of the resources to show for one type (all of them when forced)."""
    shown = [cells for cells, _ in rep.rows] if forced else rep.breaches
    if shown:
        return render_table(rep.headers, shown)
    return f"No {rep.title.lower()} found in {cfg.region}."


def build_slack_text(rep, forced, cfg):
    """One Slack message for one resource type."""
    breached = len(rep.breaches)
    total = len(rep.rows)
    prefix = "[FORCED] " if forced else ""

    summary = [
        f"Region: {cfg.region}",
        f"Threshold: {rep.rule}",
        f"Over threshold: {breached} of {total}",
    ]
    if forced:
        summary.append("FORCED alert: thresholds may not be breached; listing all resources of this type.")

    table = type_table(rep, forced, cfg)
    if len(table) > SLACK_TEXT_LIMIT:
        table = table[:SLACK_TEXT_LIMIT] + "\n... (truncated)"

    icon = ":rotating_light:" if forced else ":warning:"
    return (f"{icon} *{prefix}AWS {rep.title} alert*\n"
            + "\n".join(summary) + "\n```\n" + table + "\n```")


def build_email(reports, failed, forced, cfg):
    """One combined email (subject, body) covering every resource type that breached."""
    prefix = "[FORCED] " if forced else ""
    included = [r for r in reports if forced or r.breaches]
    types_over = [r for r in reports if r.breaches]

    subject = (f"{prefix}AWS resource alert: {len(types_over)} resource type(s) over threshold "
               f"({cfg.region})")
    lines = [f"Region: {cfg.region}", ""]
    if forced:
        lines.append("FORCED alert: thresholds may not be breached; all resources of each type are listed.")
        lines.append("")

    for rep in included:
        lines.append(f"== {rep.title}: {len(rep.breaches)} of {len(rep.rows)} over threshold ==")
        lines.append(f"Threshold: {rep.rule}")
        lines.append("")
        lines.append(type_table(rep, forced, cfg))
        lines.append("")

    if failed:
        lines.append("Checks that failed (see the log for details): " + ", ".join(failed))
    return subject, "\n".join(lines).rstrip() + "\n"


def send_slack(url, text):
    data = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status != 200:
                log.error("Slack webhook returned HTTP %s", resp.status)
                return False
            return True
    except (urllib.error.URLError, OSError) as e:
        log.error("Slack alert failed: %s", e)
        return False


def send_email(cfg, subject, body):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.email_from
    msg["To"] = ", ".join(cfg.email_to)
    msg.set_content(body)
    try:
        server_cls = smtplib.SMTP_SSL if cfg.smtp_port == 465 else smtplib.SMTP
        with server_cls(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
            if cfg.smtp_port != 465:
                server.starttls()
            if cfg.smtp_user:
                server.login(cfg.smtp_user, cfg.smtp_password)
            server.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as e:
        log.error("Email alert failed: %s", e)
        return False


def dispatch_slack(rep, cfg):
    """Send one Slack message for one resource type, if it breached or the alert is forced.
    Returns False if the message failed to send."""
    label = rep.key.upper()
    breached = len(rep.breaches)
    total = len(rep.rows)

    if not cfg.force_alert and breached == 0:
        log.info("[%s] %d checked, none over threshold (%s). No Slack alert sent.", label, total, rep.rule)
        return True

    sent = send_slack(cfg.slack_webhook_url, build_slack_text(rep, cfg.force_alert, cfg))
    kind = "FORCED alert" if cfg.force_alert else "Alert"
    log.info("[%s] %d checked, %d over threshold (%s). Slack %s: %s",
             label, total, breached, rep.rule, kind, "sent" if sent else "FAILED")
    return sent


def dispatch_email(reports, failed, cfg):
    """Send a single combined email for all resource types. Returns False if it failed."""
    types_over = [r for r in reports if r.breaches]
    if not cfg.force_alert and not types_over:
        log.info("No resource type over threshold. No email sent.")
        return True

    subject, body = build_email(reports, failed, cfg.force_alert, cfg)
    included = len(reports) if cfg.force_alert else len(types_over)
    sent = send_email(cfg, subject, body)
    log.info("Email (%d resource type(s) included): %s", included, "sent" if sent else "FAILED")
    return sent


def make_session(cfg):
    return boto3.Session(
        region_name=cfg.region,
        aws_access_key_id=cfg.access_key,
        aws_secret_access_key=cfg.access_key_secret,
        aws_session_token=cfg.session_token,
    )


def main():
    parser = build_parser()
    args = parser.parse_args()
    cfg = build_config(args, parser)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log.info("Checking %s in %s (age > %gh, S3 > %gMB, channels: %s%s)",
             ", ".join(cfg.resources), cfg.region, cfg.age_hours, cfg.s3_bucket_size_mb,
             ", ".join(cfg.channels), ", FORCED" if cfg.force_alert else "")

    session = make_session(cfg)
    if session.get_credentials() is None:
        log.error("No AWS credentials found: pass --access-key/--access-key-secret or configure the AWS credential chain")
        return 1

    reports, failed = [], []
    for key in cfg.resources:
        try:
            reports.append(CHECKS[key](session, cfg))
        except Exception as e:  # one failing resource type must not stop the others
            log.error("[%s] check failed: %s", key.upper(), e)
            failed.append(key)

    all_ok = True
    if "slack" in cfg.channels:
        for report in reports:
            all_ok &= dispatch_slack(report, cfg)
    if "email" in cfg.channels:
        all_ok &= dispatch_email(reports, failed, cfg)
    return 0 if all_ok and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
