# Boombox Windows Client (Go + NSSM)

Runs on monitored Windows hosts. The Go program registers with the API, polls
for osquery queries and approved remediation scripts, and runs as a Windows
service through NSSM.

## Build

From an Administrator PowerShell terminal in this directory, install Go, NSSM,
and osquery:

```powershell
.\install-dependencies.ps1
```

Build the client:

```powershell
go build -trimpath -ldflags="-s -w" -o BoomboxClient.exe .
```

Only `BoomboxClient.exe` and `.env` are needed on the target VM. osquery must
also be installed there.

## Install with NSSM

From an Administrator PowerShell terminal in this directory:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
Unblock-File .\install-services.ps1
.\install-services.ps1
```

The installer copies the executable and configuration to
`C:\ProgramData\Boombox`, restricts the directory to LocalSystem and local
administrators, configures manual startup and rotating logs, and leaves the
service stopped so `.env` can be edited first.

Set `API_BASE_URL` in `C:\ProgramData\Boombox\.env`, then start the service:

```powershell
& "C:\Program Files\nssm-2.24-101-g897c7ad\win64\nssm.exe" start BoomboxClient
```

Logs are written to `C:\ProgramData\Boombox\client.log` and
`C:\ProgramData\Boombox\client-error.log`.
