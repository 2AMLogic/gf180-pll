"""Load a campaign's identically named testbench modules in isolation."""

import importlib.util
import sys
from unittest.mock import patch


def campaign_modules(bench):
    # fleet_archive imports fleet_batch by its plain name in both campaigns.
    with patch.dict(sys.modules), patch.object(sys, "path", sys.path.copy()):
        for name in ("fleet_batch", "fleet_archive"):
            spec = importlib.util.spec_from_file_location(name, bench / f"{name}.py")
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
        return sys.modules["fleet_batch"], sys.modules["fleet_archive"]
