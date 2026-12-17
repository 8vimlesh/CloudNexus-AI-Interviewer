from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings


class Storage:
    def __init__(self):
        endpoint = settings.s3_endpoint_url or None
        options = {}
        if endpoint and settings.minio_access_key and settings.minio_secret_key:
            options = dict(
                aws_access_key_id=settings.minio_access_key,
                aws_secret_access_key=settings.minio_secret_key.get_secret_value(),
            )
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=settings.s3_region,
            config=Config(
                signature_version="s3v4",
                connect_timeout=5,
                read_timeout=20,
                retries={"max_attempts": 2},
                s3={"addressing_style": "path" if endpoint else "auto"},
            ),
            **options,
        )
        self.signer = self.client
        if endpoint and settings.s3_public_endpoint:
            self.signer = boto3.client("s3",endpoint_url=settings.s3_public_endpoint,
                region_name=settings.s3_region,config=self.client.meta.config,**options)
        self.bucket = settings.s3_bucket

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code not in {"404", "NoSuchBucket", "NotFound"} and status != 404:
                raise

        params = {"Bucket": self.bucket}
        if not settings.s3_endpoint_url and settings.s3_region != "us-east-1":
            params["CreateBucketConfiguration"] = {
                "LocationConstraint": settings.s3_region
            }
        try:
            self.client.create_bucket(**params)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "BucketAlreadyOwnedByYou":
                raise

    def upload_file(self, key: str, data: bytes, content_type: str) -> None:
        self.ensure_bucket()
        params = dict(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            ContentDisposition="attachment",
        )
        self.client.put_object(**params)

    def signed_download_url(
        self, key: str, expires_in: int = 300, *, inline: bool = False
    ) -> str:
        params = {"Bucket": self.bucket, "Key": key}
        if inline:
            params["ResponseContentDisposition"] = "inline"
        return self.signer.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=expires_in
        )

    def get_file_bytes(self, key: str, max_bytes: int = 5 * 1024 * 1024) -> bytes:
        stream = self.client.get_object(Bucket=self.bucket, Key=key)["Body"]
        try:
            data = stream.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError("Object too large")
            return data
        finally:
            stream.close()

    def delete_file(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


@lru_cache
def get_storage() -> Storage:
    return Storage()

