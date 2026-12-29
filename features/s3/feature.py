"""
S3-compatible object storage backup engine: Cloudflare R2, Sevalla, Supabase
Storage, AWS S3, B2, MinIO … One backup = every object under the bucket/prefix,
streamed into a single tar archive, then sealed.
"""
from __future__ import annotations

import tarfile
from datetime import timezone
from pathlib import Path

from core.feature import Export, ExportContext, Feature, Field, TestResult, load_presets


def _client(cfg: dict, secrets: dict):
    import boto3
    from botocore.config import Config
    return boto3.client(
        "s3",
        endpoint_url=(cfg.get("endpoint") or None),
        region_name=(cfg.get("region") or None),
        aws_access_key_id=secrets.get("access_key_id"),
        aws_secret_access_key=secrets.get("secret_access_key"),
        config=Config(signature_version="s3v4", retries={"max_attempts": 5, "mode": "standard"},
                      s3={"addressing_style": cfg.get("addressing") or "auto"}),
    )


def _iter_objects(client, bucket: str, prefix: str):
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix or ""):
        for obj in page.get("Contents", []):
            if not obj["Key"].endswith("/") or obj.get("Size", 0) > 0:
                yield obj


def export_extract(ctx: ExportContext) -> Path:
    archive = ctx.plain_files["objects.tar"]
    files_dir = ctx.out_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:") as tar:
        members = tar.getmembers()
        for i, m in enumerate(members, 1):
            tar.extract(m, files_dir, filter="data")      # refuses absolute paths / traversal
            if i % 50 == 0 or i == len(members):
                ctx.progress(i / max(1, len(members)), f"Extracted {i:,}/{len(members):,}")
    archive.unlink(missing_ok=True)
    return ctx.out_dir


class S3Feature(Feature):
    id = "s3"
    name = "S3-Compatible Storage"
    category = "storage"
    icon = "hard-drive"
    description = "Every object in a bucket (or under a prefix), archived into one backup file."
    fields = (
        Field("endpoint", "Endpoint", placeholder="https://…", mono=True,
              help="Leave empty only for Amazon S3."),
        Field("region", "Region", default="auto", mono=True),
        Field("bucket", "Bucket", required=True, mono=True),
        Field("prefix", "Prefix", placeholder="empty = whole bucket", mono=True),
        Field("access_key_id", "Access key ID", "secret", required=True),
        Field("secret_access_key", "Secret access key", "secret", required=True),
    )
    presets = load_presets(Path(__file__).with_name("presets.json"))
    exports = (Export("extract", "Extract files", "folder-open", export_extract),)

    def summary(self, config: dict) -> str:
        p = config.get("prefix") or ""
        return f"{config.get('bucket', '')}/{p}".rstrip("/")

    def test_connection(self, config: dict, secrets: dict) -> TestResult:
        try:
            c = _client(config, secrets)
            r = c.list_objects_v2(Bucket=config["bucket"], Prefix=config.get("prefix") or "", MaxKeys=1)
        except Exception as e:
            return TestResult(False, str(e).splitlines()[0])
        any_obj = "objects found" if r.get("KeyCount") else "bucket is reachable (empty)"
        return TestResult(True, f"Connected · {any_obj}")

    def backup(self, ctx) -> dict:
        cfg = ctx.config
        client = _client(cfg, ctx.secrets)
        bucket, prefix = cfg["bucket"], cfg.get("prefix") or ""

        ctx.progress(None, "Listing objects…")
        objects = []
        for obj in _iter_objects(client, bucket, prefix):
            objects.append(obj)
            if len(objects) % 1000 == 0:
                ctx.progress(None, f"Listing… {len(objects):,} objects")
            ctx.check_cancel()
        total = sum(o["Size"] for o in objects) or 1

        done = 0
        with ctx.payload("objects.tar", {"bucket": bucket, "prefix": prefix}) as out:
            with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                for i, obj in enumerate(objects, 1):
                    ctx.check_cancel()
                    body = client.get_object(Bucket=bucket, Key=obj["Key"])["Body"]
                    info = tarfile.TarInfo(obj["Key"])
                    info.size = obj["Size"]
                    info.mtime = obj["LastModified"].astimezone(timezone.utc).timestamp()
                    info.pax_headers = {"T9.etag": obj.get("ETag", "").strip('"')}
                    tar.addfile(info, body)
                    body.close()
                    done += obj["Size"]
                    ctx.progress(done / total, f"{i:,}/{len(objects):,} objects · {done / 1e6:,.1f} MB")
        return {
            "bucket": bucket,
            "prefix": prefix,
            "endpoint": cfg.get("endpoint") or "aws",
            "object_count": len(objects),
            "object_bytes": done,
        }


FEATURE = S3Feature()
