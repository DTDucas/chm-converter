import asyncio
from pathlib import Path

from chm_converter.pipeline import convert_extracted


def write(root: Path, files: dict) -> Path:
    """Create *files* ({relative path: str or bytes}) under *root*."""
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return root


def convert(tmp_path: Path, files: dict, **options) -> tuple[bool, Path]:
    """Convert *files* as if 7-Zip had just extracted them. No 7-Zip needed."""
    source = write(tmp_path / "extracted", files)
    output = tmp_path / "out"
    options.setdefault("remote_images", False)
    ok = asyncio.run(convert_extracted(str(source), str(output), "docs", **options))
    return ok, output
