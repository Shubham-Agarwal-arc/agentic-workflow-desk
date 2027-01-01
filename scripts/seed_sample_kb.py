"""Explicitly seed the packaged sample KB into one verified organization.

This command never runs automatically. It requires a real active admin
membership and uses the same tenant-scoped service and RLS path as the API.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

from src.ingest import KB_DIR, get_onnx_embeddings
from src.m5_knowledge import KnowledgeBaseService
from src.tenant_db import TenantConnectionPool


def main() -> None:
    database_url = os.getenv("DATABASE_URL", "").strip()
    user_id = os.getenv("AWD_SAMPLE_USER_ID", "").strip()
    org_id = os.getenv("AWD_SAMPLE_ORG_ID", "").strip()
    if not database_url or not user_id or not org_id:
        raise SystemExit(
            "Set DATABASE_URL, AWD_SAMPLE_USER_ID and AWD_SAMPLE_ORG_ID; "
            "the user must be an active admin/owner of that organization."
        )
    try:
        actor = UUID(user_id)
        organization = UUID(org_id)
    except ValueError as error:
        raise SystemExit("Sample KB user and organization IDs must be UUIDs.") from error

    host = urlparse(database_url).hostname or ""
    sslmode = "disable" if host in {"localhost", "127.0.0.1", "::1"} else "require"
    pool = TenantConnectionPool(database_url, min_size=1, max_size=2, sslmode=sslmode)
    try:
        service = KnowledgeBaseService(pool, get_onnx_embeddings())
        existing = {
            item["title"]: item["id"]
            for item in service.list_documents(actor, organization, limit=100)
        }
        for path in sorted(Path(KB_DIR).glob("*.md")):
            content = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(content.strip().encode("utf-8")).hexdigest()
            document_id = existing.get(path.name)
            if document_id is None:
                result = service.create_document(
                    actor, organization, title=path.name, content=content,
                    idempotency_key=f"sample-kb-create-{path.stem}-{checksum[:32]}",
                )
                document_id = result["id"]
                version = 1
            else:
                details = service.get_document(actor, organization, UUID(str(document_id)))
                latest = details["versions"][0] if details["versions"] else None
                if latest and latest["checksum"] == checksum:
                    if latest["status"] == "draft":
                        service.publish(actor, organization, UUID(str(document_id)), latest["version"])
                        print(f"PUBLISHED {path.name} version {latest['version']}")
                        continue
                    if details["document"]["status"] == "published":
                        print(f"UNCHANGED {path.name}")
                        continue
                result = service.update_document(
                    actor, organization, UUID(str(document_id)),
                    title=path.name, content=content,
                    idempotency_key=f"sample-kb-update-{path.stem}-{checksum[:32]}",
                )
                version = result["version"]
            service.publish(actor, organization, UUID(str(document_id)), version)
            print(f"PUBLISHED {path.name} version {version}")
    finally:
        pool.close()


if __name__ == "__main__":
    main()
