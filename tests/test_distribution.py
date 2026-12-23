import os
import subprocess
import sys
from pathlib import Path

import pytest

from ethorg import config
from ethorg.config import AppConfig, ensure_key_file
from ethorg.importing import ImportFailure, Keyring


def test_installed_app_uses_user_data_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(config, "user_data_path", lambda *args, **kwargs: tmp_path)
    for name in ("ETHORG_DATABASE", "ETHORG_KEY_FILE", "ETHORG_ARCHIVE_DIR"):
        monkeypatch.delenv(name, raising=False)
    paths = AppConfig.from_env()
    assert paths.database == tmp_path / "ethorg.sqlite3"
    assert paths.key_file == tmp_path / "keys.json"
    assert paths.archive_dir == tmp_path / "archive"


def test_first_launch_creates_keys_once_and_does_not_replace_them(tmp_path):
    paths = AppConfig(
        tmp_path / "data.sqlite3", tmp_path / "keys.json", tmp_path / "archive"
    )
    ensure_key_file(paths)
    original = paths.key_file.read_bytes()
    Keyring.load(paths.key_file)
    ensure_key_file(paths)
    assert paths.key_file.read_bytes() == original
    assert not paths.database.exists()


def test_existing_database_with_missing_keys_fails_closed(tmp_path):
    database = tmp_path / "data.sqlite3"
    database.write_bytes(b"existing database")
    paths = AppConfig(database, tmp_path / "missing.json", tmp_path / "archive")
    with pytest.raises(ImportFailure, match="Restore"):
        ensure_key_file(paths)
    assert not paths.key_file.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ACL integration")
def test_windows_key_acl_has_only_current_user_access(tmp_path):
    path = tmp_path / "keys.json"
    Keyring.generate(path)
    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    script = r"""
$ErrorActionPreference = 'Stop'
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$acl = [System.IO.File]::GetAccessControl($env:ETHORG_PRIVATE_KEY_FILE)
$rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
if (!$acl.AreAccessRulesProtected -or $rules.Count -ne 1) { throw 'Unexpected ACL' }
if ($rules[0].IdentityReference.Value -ne $sid -or $rules[0].IsInherited) { throw 'Unexpected user' }
if ($rules[0].AccessControlType -ne 'Allow' -or $rules[0].FileSystemRights -ne 'FullControl') { throw 'Unexpected rights' }
"""
    subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
        env=dict(os.environ, ETHORG_PRIVATE_KEY_FILE=str(path)),
        check=True,
        capture_output=True,
        timeout=15,
    )
