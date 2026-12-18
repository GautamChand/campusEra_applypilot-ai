"""
Hill Talks — S3-Compatible Storage Abstraction with Local Disk Fallback
Works with MinIO (dev), AWS S3, Cloudflare R2, Oracle Object Storage,
and transparently falls back to local disk (/app/uploads) if S3 is not configured/reachable.
"""

import os
import uuid
import logging
from typing import Optional
import boto3
from botocore.config import Config
from app.core.config import settings

logger = logging.getLogger(__name__)
LOCAL_UPLOAD_DIR = os.environ.get("LOCAL_UPLOAD_DIR", "/app/uploads")


class StorageClient:
    """
    S3-compatible storage client with automatic local disk fallback.
    """

    def __init__(self):
        endpoint = (settings.S3_ENDPOINT_URL or "").strip()
        self._bucket = settings.S3_BUCKET_NAME
        if endpoint.startswith("http://") or endpoint.startswith("https://"):
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=settings.S3_ACCESS_KEY,
                aws_secret_access_key=settings.S3_SECRET_KEY,
                region_name=settings.S3_REGION,
                config=Config(signature_version="s3v4", connect_timeout=3, read_timeout=10),
            )
        else:
            self._client = None
            logger.info("S3_ENDPOINT_URL not configured; using local disk storage (%s)", LOCAL_UPLOAD_DIR)

    def _local_path(self, key: str) -> str:
        safe_key = key.lstrip("/").replace("..", "_")
        return os.path.join(LOCAL_UPLOAD_DIR, safe_key)

    def upload_file(
        self,
        file_data: bytes,
        filename: str,
        folder: str = "uploads",
        content_type: str = "application/octet-stream",
    ) -> str:
        """
        Upload a file to S3 storage, falling back to local disk if S3 is unreachable.
        Returns the object key (or 'local:<key>').
        """
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        unique_name = f"{uuid.uuid4().hex}.{ext}" if ext else uuid.uuid4().hex
        key = f"{folder}/{unique_name}"

        if self._client is not None:
            try:
                self._client.put_object(
                    Bucket=self._bucket,
                    Key=key,
                    Body=file_data,
                    ContentType=content_type,
                )
                return key
            except Exception as e:
                logger.warning(f"S3 upload unavailable ({e}); storing locally at {key}")

        local_path = self._local_path(key)
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        with open(local_path, "wb") as f:
            f.write(file_data)
        return f"local:{key}"

    def read_file(self, key_or_url: str) -> Optional[bytes]:
        """Read file bytes directly from local storage or S3 by key or stored URL."""
        if not key_or_url:
            return None
        if key_or_url.startswith("local:"):
            path = self._local_path(key_or_url[len("local:"):])
            if os.path.exists(path):
                with open(path, "rb") as f:
                    return f.read()
            return None
        if not key_or_url.startswith("http"):
            if self._client is not None:
                try:
                    obj = self._client.get_object(Bucket=self._bucket, Key=key_or_url)
                    return obj["Body"].read()
                except Exception:
                    pass
            path = self._local_path(key_or_url)
            if os.path.exists(path):
                with open(path, "rb") as f:
                    return f.read()
        return None

    def get_file_url(self, key: str, expires_in: int = 3600) -> str:
        """Generate an access URL for a stored file."""
        if key.startswith("local:"):
            return f"/api/v1/resumes/blob/{key[len('local:'):]}"
        if self._client is None:
            return f"/api/v1/resumes/blob/{key}"
        if key.startswith("public/"):
            return f"{settings.S3_ENDPOINT_URL}/{self._bucket}/{key}"
        try:
            return self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in,
            )
        except Exception:
            return f"/api/v1/resumes/blob/{key}"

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
        if key.startswith("local:") or self._client is None:
            clean = key[len("local:"):] if key.startswith("local:") else key
            path = self._local_path(clean)
            if os.path.exists(path):
                os.remove(path)
            return
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except Exception:
            pass


# Singleton instance
storage = StorageClient()
