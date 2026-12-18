"""Step Functions state: Transcribe (T2.1/TECHNICAL.md step 1). Turns the
patient's WhatsApp voice note (already saved to S3 by the ingest Lambda,
T0.2's job) into text, in their own language (PRD FR2: hi/gu/ta/te/kn/mr/
ml/bn/pa).

`extract_transcript_text` is the one piece of real, testable logic: parsing
AWS Transcribe's standard output JSON shape
(`{"results": {"transcripts": [{"transcript": "..."}]}}`). The
StartTranscriptionJob -> poll GetTranscriptionJob -> fetch-from-S3 flow
itself needs a real AWS Transcribe job and S3 bucket, neither available in
this sandbox (see T0.3), so `lambda_handler` is thin, untested glue -- same
convention as agent_handler.py / this package's other AWS-only wrappers.
"""
from __future__ import annotations


class TranscriptionParseError(Exception):
    """Raised when a Transcribe output JSON doesn't have the expected shape."""


def extract_transcript_text(transcribe_output: dict) -> str:
    try:
        transcripts = transcribe_output["results"]["transcripts"]
        return transcripts[0]["transcript"]
    except (KeyError, IndexError, TypeError) as exc:
        raise TranscriptionParseError(
            f"unexpected Transcribe output shape: {transcribe_output!r}"
        ) from exc


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, needs a real Transcribe job + S3
    import json
    import time

    import boto3

    transcribe = boto3.client("transcribe")
    s3 = boto3.client("s3")

    job_name = event["job_name"]
    transcribe.start_transcription_job(
        TranscriptionJobName=job_name,
        LanguageCode=event["language_code"],
        Media={"MediaFileUri": event["audio_s3_uri"]},
        OutputBucketName=event["output_bucket"],
    )

    for _ in range(30):  # ~30s poll loop; Express workflows must stay well under 5 min
        status = transcribe.get_transcription_job(TranscriptionJobName=job_name)
        job_status = status["TranscriptionJob"]["TranscriptionJobStatus"]
        if job_status == "COMPLETED":
            output_key = status["TranscriptionJob"]["Transcript"]["TranscriptFileUri"]
            obj = s3.get_object(Bucket=event["output_bucket"], Key=output_key)
            payload = json.loads(obj["Body"].read())
            return {"symptom_text": extract_transcript_text(payload)}
        if job_status == "FAILED":
            raise RuntimeError(f"Transcribe job {job_name} failed: {status}")
        time.sleep(1)

    raise TimeoutError(f"Transcribe job {job_name} did not complete in time")
