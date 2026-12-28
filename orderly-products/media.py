import os
from functools import lru_cache
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

BUCKET = "orderly-media"
REGION = "ap-southeast-1"


@lru_cache
def storage():
    return boto3.client(
        "s3",
        region_name=REGION,
        endpoint_url=os.getenv("S3_ENDPOINT", "http://localstack:4566"),
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(
            s3={"addressing_style": "path"}, connect_timeout=3, read_timeout=6
        ),
    )


def ensure_bucket():
    s3 = storage()
    try:
        s3.head_bucket(Bucket=BUCKET)
    except ClientError as e:
        if e.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        try:
            s3.create_bucket(
                Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION}
            )
        except s3.exceptions.BucketAlreadyOwnedByYou:
            pass


def put(key, content, mime):
    ensure_bucket()
    storage().put_object(Bucket=BUCKET, Key=key, Body=content, ContentType=mime)


def get(key):
    return storage().get_object(Bucket=BUCKET, Key=key)["Body"].read()


def put_catalog():
    put(
        "products/catalog.png",
        Path(__file__).with_name("catalog.png").read_bytes(),
        "image/png",
    )
