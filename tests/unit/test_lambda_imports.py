"""Smoke test: every handler must import with ONLY its own folder + the layer on the path.

That is exactly what Lambda provides, so this catches the 'No module named ...'
errors (wrong import path, missing function in the layer, empty file) before deploy.
"""
import glob
import os
import subprocess
import sys

import pytest

from tests.conftest import LAYER_PATH, ROOT

HANDLER_DIRS = sorted(glob.glob(os.path.join(ROOT, "lambdas", "*", "lambda_function.py")))


@pytest.mark.parametrize("path", HANDLER_DIRS, ids=lambda p: os.path.basename(os.path.dirname(p)))
def test_handler_imports_like_lambda(path, tmp_path):
    code = "import lambda_function; assert callable(lambda_function.handler), 'no handler()'"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,  # not the repo root, so `layers.` style imports can't sneak in
        env={"PYTHONPATH": os.pathsep.join([os.path.dirname(path), LAYER_PATH])},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr.strip().splitlines()[-1] if result.stderr else ""
