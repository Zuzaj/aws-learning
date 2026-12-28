#!/usr/bin/env python3
"""Install the Lambda layer's third-party packages as Linux wheels.

Lambda runs on Linux (x86_64 here) but you develop on a Mac, and pydantic ships
compiled code, so a plain `pip install` would produce the wrong binaries.
`--platform` makes pip download the Linux wheels instead. No Docker needed.

Runs before every `cdk` command (see "app" in cdk.json) and does nothing when
requirements.txt has not changed since the last build.
"""
import hashlib
import pathlib
import shutil
import subprocess
import sys

PYTHON_VERSION = "3.12"  # keep in sync with the Lambda runtime in the stack
PLATFORM = "manylinux2014_x86_64"  # keep in sync with Architecture.X86_64 in the stack

LAYER = pathlib.Path(__file__).resolve().parent.parent / "layers" / "dependencies"
REQUIREMENTS = LAYER / "requirements.txt"
TARGET = LAYER / "python"  # Lambda puts <layer>/python on sys.path
STAMP = LAYER / ".build-stamp"


def main() -> int:
    wanted = hashlib.sha256(
        REQUIREMENTS.read_bytes() + f"{PYTHON_VERSION}{PLATFORM}".encode()
    ).hexdigest()

    if TARGET.is_dir() and STAMP.exists() and STAMP.read_text() == wanted:
        return 0

    shutil.rmtree(TARGET, ignore_errors=True)
    print(f"Building Lambda dependencies layer ({PLATFORM}, Python {PYTHON_VERSION})...", file=sys.stderr)
    subprocess.run(
        [
            sys.executable, "-m", "pip", "install",
            "--quiet", "--disable-pip-version-check",
            "--platform", PLATFORM,
            "--python-version", PYTHON_VERSION,
            "--implementation", "cp",
            "--only-binary", ":all:",
            "--target", str(TARGET),
            "-r", str(REQUIREMENTS),
        ],
        check=True,
        stdout=sys.stderr,  # keep stdout clean: the CDK CLI reads it
    )
    STAMP.write_text(wanted)
    return 0


if __name__ == "__main__":
    sys.exit(main())
