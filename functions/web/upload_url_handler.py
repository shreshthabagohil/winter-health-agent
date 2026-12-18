"""Issues a presigned S3 PUT URL for the web page's record button (the
browser's MediaRecorder captures audio, PUTs it straight to S3 using this
URL, then calls ingest_handler.py with the resulting `audio_s3_uri` -- no
audio ever passes through a Lambda's own memory).

`build_object_key` is the one piece of real, testable logic: a stable,
collision-resistant naming convention (web-uploads/<phone>/<uuid>.webm).
`lambda_handler` is thin AWS glue (needs a real S3 bucket to presign
against), untested here for the same reason as this package's other
*_handler.py wrappers.
"""
from __future__ import annotations

import re

_PHONE_SAFE = re.compile(r"[^0-9+]")


def build_object_key(phone: str, upload_id: str) -> str:
    """`upload_id` should be a fresh uuid4 per request (caller-supplied so
    this stays a pure function instead of reaching for uuid/time itself)."""
    safe_phone = _PHONE_SAFE.sub("", phone) or "unknown"
    return f"web-uploads/{safe_phone}/{upload_id}.webm"


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, needs a real S3 bucket
    import json
    import os
    import uuid

    import boto3

    body = json.loads(event.get("body") or "{}")
    phone = body.get("phone", "unknown")
    key = build_object_key(phone, str(uuid.uuid4()))

    s3 = boto3.client("s3")
    bucket = os.environ["AUDIO_BUCKET_NAME"]
    put_url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": bucket, "Key": key, "ContentType": "audio/webm"},
        ExpiresIn=300,
    )
    # No Access-Control-Allow-Origin here: HttpApi's own CorsConfiguration
    # (infra/template.yaml, restricted to this stack's website origin) is
    # authoritative -- see ingest_handler.py's _cors_response for why.
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"put_url": put_url, "audio_s3_uri": f"s3://{bucket}/{key}"}),
    }
