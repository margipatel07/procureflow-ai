from io import BytesIO

from minio import Minio
from minio.error import S3Error

from app.core.config import settings


class FileStorageService:
    """Stores and retrieves private files from MinIO."""

    def __init__(self) -> None:
        self.client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_root_user,
            secret_key=settings.minio_root_password,
            secure=False,
        )
        self.bucket_name = settings.minio_bucket

    def ensure_bucket(self) -> None:
        try:
            if not self.client.bucket_exists(self.bucket_name):
                self.client.make_bucket(self.bucket_name)
        except S3Error as exc:
            raise RuntimeError(
                f"MinIO bucket initialization failed: {exc.code}"
            ) from exc

    def upload_file(
        self,
        storage_key: str,
        file_data: bytes,
        content_type: str,
    ) -> None:
        self.ensure_bucket()

        try:
            self.client.put_object(
                bucket_name=self.bucket_name,
                object_name=storage_key,
                data=BytesIO(file_data),
                length=len(file_data),
                content_type=content_type,
            )
        except S3Error as exc:
            raise RuntimeError(
                f"File upload to object storage failed: {exc.code}"
            ) from exc

    def download_file(self, storage_key: str) -> bytes:
        try:
            response = self.client.get_object(
                self.bucket_name,
                storage_key,
            )
            try:
                return response.read()
            finally:
                response.close()
                response.release_conn()
        except S3Error as exc:
            raise RuntimeError(
                f"File retrieval from object storage failed: {exc.code}"
            ) from exc

    def delete_file(self, storage_key: str) -> None:
        try:
            self.client.remove_object(
                self.bucket_name,
                storage_key,
            )
        except S3Error as exc:
            raise RuntimeError(
                f"File deletion from object storage failed: {exc.code}"
            ) from exc
