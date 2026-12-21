import json
import os
import smtplib
import ssl
import urllib.parse
from email.message import EmailMessage

import boto3

# Environment variables:
#   SECRET_NAME  - Secrets Manager secret holding {"smtp_user": "...", "smtp_password": "..."}
#   SMTP_HOST    - default smtp.gmail.com
#   SMTP_PORT    - default 587 (STARTTLS)
#   MAIL_FROM    - sender shown in the email; Gmail only honours addresses that are
#                  smtp_user or a verified "Send mail as" alias
#   MAIL_TO      - recipient address (independent of smtp_user and MAIL_FROM)

_secrets = boto3.client("secretsmanager")
_creds_cache = None


def get_smtp_creds():
    global _creds_cache
    if _creds_cache is None:
        resp = _secrets.get_secret_value(SecretId=os.environ["SECRET_NAME"])
        _creds_cache = json.loads(resp["SecretString"])
    return _creds_cache


def lambda_handler(event, context):
    records = event.get("Records", [])
    if not records:
        return {"status": "no records"}

    blocks = []
    bucket = ""
    for rec in records:
        bucket = rec["s3"]["bucket"]["name"]
        obj = rec["s3"]["object"]
        key = urllib.parse.unquote_plus(obj["key"])
        blocks.append(
            "\n".join(
                [
                    f"Event      : {rec['eventName']}",
                    f"Bucket     : {bucket}",
                    f"Key        : {key}",
                    f"Size       : {obj.get('size', 'n/a')} bytes",
                    f"ETag       : {obj.get('eTag', 'n/a')}",
                    f"Time (UTC) : {rec['eventTime']}",
                    f"Principal  : {rec.get('userIdentity', {}).get('principalId', 'n/a')}",
                    f"Region     : {rec.get('awsRegion', 'n/a')}",
                ]
            )
        )

    msg = EmailMessage()
    msg["Subject"] = f"[S3] {len(blocks)} change(s) in {bucket}"
    msg["From"] = os.environ["MAIL_FROM"]
    msg["To"] = os.environ["MAIL_TO"]
    msg.set_content("\n\n----------------------------------------\n\n".join(blocks))

    creds = get_smtp_creds()
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "587"))

    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(creds["smtp_user"], creds["smtp_password"])
        smtp.send_message(msg)

    return {"status": "sent", "count": len(blocks)}
