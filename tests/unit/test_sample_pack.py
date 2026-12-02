"""Sample-pack script outputs: required files exist and zip stays under 35 MB."""

from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "sample-pack"
ZIP = ROOT / "dist" / "crossexam-sample-pack.zip"
MAX_ZIP = 35 * 1024 * 1024


def test_build_sample_pack_outputs_and_zip_size():
    script = ROOT / "scripts" / "build_sample_pack.sh"
    assert script.is_file()
    result = subprocess.run(
        ["bash", str(script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "SAMPLE PACK OK" in result.stdout

    required = [
        PACK / "README.md",
        PACK / "ARCHITECTURE.md",
        PACK / "dockets" / "mrna-hospitalization.json",
        PACK / "dockets" / "mrna-hospitalization.md",
        PACK / "dockets" / "climate-human-cause.json",
        PACK / "dockets" / "climate-human-cause.md",
        PACK / "dockets" / "live-run-local.json",
        PACK / "dockets" / "live-run-local.md",
    ]
    for path in required:
        assert path.is_file(), f"missing {path.relative_to(ROOT)}"
        assert path.stat().st_size > 0

    assert ZIP.is_file()
    size = ZIP.stat().st_size
    assert size < MAX_ZIP, f"zip {size} bytes >= 35 MB"
    assert size < 5 * 1024 * 1024, f"zip {size} bytes exceeds 5 MB soft target"

    with zipfile.ZipFile(ZIP) as zf:
        names = zf.namelist()
    assert any(n.endswith("sample-pack/README.md") or n == "sample-pack/README.md" for n in names)
    assert any("live-run-local.json" in n for n in names)
