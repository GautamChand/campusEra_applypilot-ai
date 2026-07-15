"""
Hill Talks — S3-Compatible Storage Abstraction
Works with MinIO (dev), AWS S3, Oracle Object Storage, etc.
"""

import uuid
from typing import Optional
import boto3
from botocore.config import Config
from app.core.config import settings


class StorageClient:
    """
    S3-compatible storage client.
    Abstracts the underlying provider — MinIO for dev, any S3-compatible
    service for production (AWS S3, Oracle, DigitalOcean Spaces, etc.)
    """

    def __init__(self):
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=Config(signature_version="s3v4"),
        )
        self._bucket = settings.S3_BUCKET_NAME

    def upload_file(
        self,
        file_data: bytes,
        filename: str,
        folder: str = "uploads",
        content_type: str = "application/octet-stream",
    ) -> str:
        """
        Upload a file to S3 storage.
        Returns the object key (path) of the uploaded file.
        """
        # Generate unique filename to prevent collisions
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        unique_name = f"{uuid.uuid4().hex}.{ext}" if ext else uuid.uuid4().hex
        key = f"{folder}/{unique_name}"

        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=file_data,
            ContentType=content_type,
        )

        return key

    def get_file_url(self, key: str, expires_in: int = 3600) -> str:
        """
        Generate a pre-signed URL for accessing a file.
        For public files, returns a direct URL.
        For private files, returns a time-limited signed URL.
        """
        if key.startswith("public/"):
            # Public files are directly accessible via MinIO/S3
            return f"{settings.S3_ENDPOINT_URL}/{self._bucket}/{key}"

        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    def generate_upload_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in: int = 3600,
    ) -> str:
        """Generate a pre-signed URL for client-side uploads."""
        return self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )

    def delete_file(self, key: str) -> None:
        """Delete a file from storage."""
        self._client.delete_object(Bucket=self._bucket, Key=key)


# Singleton instance
storage = StorageClient()
