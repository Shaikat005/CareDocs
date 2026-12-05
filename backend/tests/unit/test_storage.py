"""Local storage behavior."""

import hashlib
import io
from pathlib import Path
from uuid import uuid4

import pytest

from app.storage.errors import StorageLimitError, StorageNotFoundError, StoragePathError
from app.storage.local import LocalFileStorage


def test_save_hashes_content_and_ignores_the_filename_as_a_path(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    payload = b"CareDocs"
    stored = storage.save_original(
        io.BytesIO(payload),
        original_filename="../../invoices/march.pdf",
        max_bytes=1024,
    )

    assert stored.original_filename == "march.pdf"
    assert stored.sha256 == hashlib.sha256(payload).hexdigest()
    assert stored.byte_size == len(payload)
    assert stored.storage_key.startswith("originals/")
    assert "invoices" not in stored.storage_key
    with storage.open(stored.storage_key) as handle:
        assert handle.read() == payload


def test_originals_and_artifacts_are_separate(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    original = storage.save_original(io.BytesIO(b"pdf"), original_filename="a.pdf", max_bytes=100)
    artifact = storage.save_artifact(
        io.BytesIO(b"text"),
        group_id=uuid4(),
        name="page-1.txt",
        max_bytes=100,
    )
    assert original.storage_key.startswith("originals/")
    assert artifact.storage_key.startswith("artifacts/")


def test_size_limit_removes_the_partial_file(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    with pytest.raises(StorageLimitError):
        storage.save_original(io.BytesIO(b"0123456789"), original_filename="big.bin", max_bytes=4)
    assert list((tmp_path / "originals").iterdir()) == []
    assert list((tmp_path / "tmp").iterdir()) == []


def test_write_errors_remove_the_partial_file(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    class ExplodingStream(io.BytesIO):
        def read(self, size: int = -1) -> bytes:
            if self.tell() > 0:
                raise OSError("read failed")
            return super().read(1)

    with pytest.raises(OSError, match="read failed"):
        storage.save_original(ExplodingStream(b"abcdef"), original_filename="a.bin", max_bytes=100)
    assert list((tmp_path / "tmp").iterdir()) == []
    assert list((tmp_path / "originals").iterdir()) == []


@pytest.mark.parametrize(
    "key",
    [
        "../etc/passwd",
        "originals/../../etc/passwd",
        "/etc/passwd",
        "tmp/note.txt",
        "originals/../tmp/x",
    ],
)
def test_path_traversal_is_rejected(tmp_path: Path, key: str) -> None:
    storage = LocalFileStorage(tmp_path)
    with pytest.raises(StoragePathError):
        storage.open(key)


def test_missing_object_and_cleanup(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    with pytest.raises(StorageNotFoundError):
        storage.delete(f"originals/{uuid4()}")
    leftover = tmp_path / "tmp" / "partial.bin"
    leftover.write_bytes(b"incomplete")
    assert storage.cleanup_incomplete() == 1
    assert not leftover.exists()


def test_artifact_name_cannot_escape_the_group_directory(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    group_id = uuid4()
    stored = storage.save_artifact(
        io.BytesIO(b"x"),
        group_id=group_id,
        name="../secret",
        max_bytes=10,
    )
    assert stored.storage_key == f"artifacts/{group_id}/secret"
    assert ".." not in stored.storage_key

    with pytest.raises(StoragePathError):
        storage.save_artifact(io.BytesIO(b"x"), group_id=group_id, name="bad name!", max_bytes=10)
