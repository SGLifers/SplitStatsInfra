"""Build a Lambda arm64 package locally. This command never accesses AWS."""

import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="splitstats-package-") as temp:
        stage = Path(temp)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--target",
                str(stage),
                "--platform",
                "manylinux2014_aarch64",
                "--implementation",
                "cp",
                "--python-version",
                "3.13",
                "--abi",
                "cp313",
                "--abi",
                "abi3",
                "--only-binary=:all:",
                "-r",
                str(root / "requirements.txt"),
            ],
            check=True,
        )
        shutil.copytree(
            root / "backend",
            stage,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "README.md"),
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as archive:
            for p in sorted(stage.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    archive.write(p, p.relative_to(stage))
    print("Lambda package created:", args.output)
