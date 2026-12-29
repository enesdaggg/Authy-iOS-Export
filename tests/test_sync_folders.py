import sys
from pathlib import Path

import pytest

from authy_export.sync_folders import describe_sync_risk


@pytest.fixture(autouse=True)
def no_onedrive(monkeypatch):
    for variable in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(variable, raising=False)


@pytest.mark.parametrize("variable", ["OneDrive", "OneDriveConsumer", "OneDriveCommercial"])
def test_warns_about_onedrive(variable, tmp_path, monkeypatch):
    monkeypatch.setenv(variable, str(tmp_path / "OneDrive"))
    risk = describe_sync_risk(tmp_path / "OneDrive" / "Desktop" / "file.json")
    assert risk.startswith("file.json is in a folder that OneDrive may upload.")
    # A similar folder name is not enough.
    assert describe_sync_risk(tmp_path / "OneDrive backup" / "file.json") is None


def test_relative_paths_are_recognized(tmp_path, monkeypatch):
    monkeypatch.setenv("OneDrive", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    assert describe_sync_risk(Path("file.json"))


def test_warns_about_cloud_folders_of_macos(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    library = tmp_path / "Library"
    assert "iCloud Drive" in describe_sync_risk(library / "Mobile Documents" / "file.json")
    assert "a cloud service" in describe_sync_risk(library / "CloudStorage" / "X" / "file.json")
    assert describe_sync_risk(tmp_path / "file.json") is None


def test_says_nothing_without_a_cloud_folder(tmp_path):
    assert describe_sync_risk(tmp_path / "file.json") is None
