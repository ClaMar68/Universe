import importlib

import pytest

from universe.__main__ import main

def test_startup(capsys):
    main()
    assert "Universe Simulator" in capsys.readouterr().out

@pytest.mark.parametrize(
    "module",
    [
        "numpy",
        "scipy",
        "astropy",
        "astroquery",
        "duckdb",
        "pyarrow",
        "rebound",
        "panda3d.core",
        "pybind11",
    ],
)
def test_dependency(module):
    assert importlib.import_module(module) is not None