import json
import re
from pathlib import Path


def release_version() -> str:
    # The manifest is beside the workspace, whether the package is loaded from
    # its source tree or installed in the release's virtual environment.
    for directory in Path(__file__).resolve().parents:
        manifest = directory / "release.json"
        if manifest.is_file():
            version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
            if not isinstance(version, str) or not re.fullmatch(r"v\d+\.\d+\.\d+", version):
                raise ValueError(f"Invalid release version in {manifest}")
            return version
    return "dev"
