"""Shared pytest helpers: load Lambda handlers the way Lambda would (layer on the path)."""
import importlib
import importlib.util
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LAYER_PATH = os.path.join(ROOT, "layers", "common", "python")

if LAYER_PATH not in sys.path:
    sys.path.insert(0, LAYER_PATH)


def _purge_modules():
    """Forget the shared layer and handlers so every test starts with fresh in-memory data."""
    for name in list(sys.modules):
        if name == "common" or name.startswith(("common.", "layers.", "lambda_handler_")):
            del sys.modules[name]


@pytest.fixture(autouse=True)
def fresh_modules():
    _purge_modules()
    yield
    _purge_modules()


@pytest.fixture
def load_handler():
    """load_handler("create_product") -> that Lambda's `handler` function."""

    def _load(folder):
        path = os.path.join(ROOT, "lambdas", folder, "lambda_function.py")
        spec = importlib.util.spec_from_file_location(f"lambda_handler_{folder}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module.handler

    return _load


@pytest.fixture
def products():
    """The shared products module (same instance the handlers import)."""
    return importlib.import_module("common.products")


@pytest.fixture
def call():
    """call(handler, event) -> (status_code, parsed_body_or_None)."""
    import json

    def _call(handler, event):
        res = handler(event, None)
        body = res.get("body")
        return res["statusCode"], (json.loads(body) if body else None)

    return _call
