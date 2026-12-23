"""Windows-only key-file ACL enforcement, using built-in Windows PowerShell."""

import os
import subprocess
from pathlib import Path

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = [System.Security.AccessControl.FileSecurity]::new()
$acl.SetOwner($sid)
$acl.SetAccessRuleProtection($true, $false)
$rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
    $sid, [System.Security.AccessControl.FileSystemRights]::FullControl,
    [System.Security.AccessControl.AccessControlType]::Allow)
$acl.AddAccessRule($rule)
# Avoid loading PowerShell 7 modules inherited by Windows PowerShell 5.1.
[System.IO.File]::SetAccessControl($env:ETHORG_PRIVATE_KEY_FILE, $acl)
"""


def restrict_windows_key(path: Path):
    environment = dict(os.environ, ETHORG_PRIVATE_KEY_FILE=str(path.resolve()))
    powershell = (
        Path(os.environ.get("SystemRoot", r"C:\Windows"))
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    try:
        subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
            env=environment,
            check=True,
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        raise OSError(
            "Cannot protect private key file with a current-user Windows ACL"
        ) from None
