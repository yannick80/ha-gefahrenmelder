"""Shared test setup.

The pure modules (analysis) are tested without
Home Assistant. When pytest-homeassistant-custom-component is not installed
(e.g. on a Mac with an old Python), the package is registered as a namespace
so those modules import without running ``__init__.py``, and the Home
Assistant tests are skipped.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

HAS_HA = importlib.util.find_spec("pytest_homeassistant_custom_component") is not None

if HAS_HA:

    @pytest.fixture(autouse=True)
    def auto_enable_custom_integrations(enable_custom_integrations):
        """Enable loading of custom integrations in every test."""
        yield

else:
    collect_ignore = ["test_integration.py"]
    root = Path(__file__).resolve().parent.parent / "custom_components"
    for name, path in (
        ("custom_components", root),
        ("custom_components.gefahrenmelder", root / "gefahrenmelder"),
    ):
        module = types.ModuleType(name)
        module.__path__ = [str(path)]
        sys.modules.setdefault(name, module)
