import pytest


@pytest.fixture(autouse=True)
def _own_footage_library(tmp_path, monkeypatch):
    """Every test gets an empty footage library: the real one (in the app's cache) is never read or written."""
    from crcontent import footage_library

    monkeypatch.setattr(footage_library, "PATH", tmp_path / "footage-library.json")
