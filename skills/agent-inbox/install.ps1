<#
.SYNOPSIS
  Windows installer for the unified agent-inbox skill package.
.DESCRIPTION
  Supports progressive opt-in:
    -Mode base      (default) installs skill + templates
    -Mode herdr     + lets user pick Herdr Desktop App (GUI), Herdr TUI (Terminal), or Both, configures PATH, installs DevTools Glass GUI layout/mods, and offers CLI agent installs
    -Mode launcher  + creates a Desktop shortcut for herdr-launch. Use -LauncherDeps to install both pickers.
#>
[CmdletBinding()]
param(
  [ValidateSet("base", "herdr", "launcher", "all")]
  [string]$Mode = "base",
  [ValidateSet("", "app", "tui", "both")]
  [string]$Ui = "",
  [string]$SkillDir = (Join-Path $env:USERPROFILE ".agents\skills\agent-inbox"),
  [switch]$LauncherDeps,
  [string]$LauncherName = "Herdr Launcher"
)

$ErrorActionPreference = "Stop"
if ($Mode -eq "all") { $Mode = "launcher" }

if ($Mode -in @("herdr", "launcher") -and [string]::IsNullOrWhiteSpace($Ui)) {
  Write-Host "`nWhich Herdr interface would you like to use?" -ForegroundColor Cyan
  Write-Host "  1) Desktop App (GUI — full DevTools Glass rounded cards, logo HUD, Kanban drawer) [Recommended]"
  Write-Host "  2) Terminal TUI (runs inside Windows Terminal / PowerShell)"
  Write-Host "  3) Both        (install both and choose or switch anytime in the launcher)"
  $uiPick = Read-Host "Choice (1/2/3) [1]"
  switch ($uiPick) {
    "2" { $Ui = "tui" }
    "tui" { $Ui = "tui" }
    "3" { $Ui = "both" }
    "both" { $Ui = "both" }
    default { $Ui = "app" }
  }
}

function Find-RealPython {
  foreach ($name in @("python3", "python", "py")) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    if ($cmd.Source -like "*\Microsoft\WindowsApps\*") { continue }
    try {
      & $cmd.Source -c "import sys; sys.exit(0)" *> $null
      if ($LASTEXITCODE -eq 0) { return $cmd.Source }
    } catch {}
  }
  return $null
}

function Test-HerdrAppInstalled {
  if (Get-Command herdr-app -ErrorAction SilentlyContinue) { return $true }
  $cand = Join-Path $env:LOCALAPPDATA "Programs\herdr-app\herdr-app.exe"
  return (Test-Path $cand)
}

function Test-MissingPackages([string]$InstallMode, [string]$UiChoice) {
  $checks = @(
    @{ Name = "git";     Cmd = "git";     Winget = "Git.Git" }
    @{ Name = "python3"; Cmd = "python3"; Winget = "Python.Python.3.12" }
  )
  if ($InstallMode -in @("herdr", "launcher")) {
    if ($UiChoice -in @("app", "both")) {
      $checks += @{ Name = "herdr-app (Desktop GUI + herdr-core)"; Cmd = "herdr-app"; Script = "irm https://releases.herdr.dev/app/install.ps1 | iex" }
    }
    if ($UiChoice -in @("tui", "both")) {
      $checks += @{ Name = "herdr (Terminal TUI)"; Cmd = "herdr"; Script = "irm https://herdr.dev/install.ps1 | iex" }
    }
  }
  if ($InstallMode -eq "launcher" -and $UiChoice -in @("tui", "both")) {
    $checks += @{ Name = "Windows Terminal (optional)"; Cmd = "wt.exe"; Winget = "Microsoft.WindowsTerminal" }
  }
  $missing = @()
  foreach ($c in $checks) {
    if ($c.Cmd -eq "python3") {
      if (-not (Find-RealPython)) { $missing += $c }
      continue
    }
    if ($c.Cmd -eq "herdr-app") {
      if (-not (Test-HerdrAppInstalled)) { $missing += $c }
      continue
    }
    if (-not (Get-Command $c.Cmd -ErrorAction SilentlyContinue)) { $missing += $c }
  }
  return $missing
}

$missing = Test-MissingPackages $Mode $Ui
if ($missing.Count -gt 0) {
  Write-Host "`nYou're missing the following packages for -Mode ${Mode} (-Ui ${Ui}):" -ForegroundColor Yellow
  foreach ($m in $missing) { Write-Host "  - $($m.Name)" -ForegroundColor Yellow }
  $ans = Read-Host "`nWant me to install them for you now? (y/N)"
  if ($ans -match "^(?i)y(es)?$") {
    $hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)
    foreach ($m in $missing) {
      if ($m.Winget) {
        if ($hasWinget) {
          Write-Host "[install] Running winget install $($m.Winget)..." -ForegroundColor Cyan
          & winget install --id $m.Winget --source winget
        } else {
          Write-Host "[warn] winget not found; install $($m.Name) manually." -ForegroundColor Yellow
        }
      } elseif ($m.Script) {
        Write-Host "[install] Installing $($m.Name)..." -ForegroundColor Cyan
        Invoke-Expression $m.Script
      }
    }
  } else {
    Write-Host "[skip] Continuing without installing missing prerequisites." -ForegroundColor DarkGray
  }
}

$SrcDir = (Resolve-Path (Split-Path -Parent $MyInvocation.MyCommand.Path)).Path
New-Item -ItemType Directory -Force -Path $SkillDir | Out-Null
$DstReal = (Resolve-Path $SkillDir).Path
if ($DstReal -ine $SrcDir) {
  Copy-Item -Path (Join-Path $SrcDir "*") -Destination $DstReal -Recurse -Force
}
Write-Host "[install] base skill -> $DstReal" -ForegroundColor Green

$localBin = Join-Path $env:USERPROFILE ".local\bin"
New-Item -ItemType Directory -Force -Path $localBin | Out-Null
$pyShimExe = Find-RealPython
if ($pyShimExe) {
  $pyTools = @{
    "agent-inbox-lab" = "inbox_lab.py"
    "agent-inbox-watchdog" = "inbox_watchdog.py"
    "agent-inbox-lane" = "inbox_lane.py"
    "agent-inbox-quiet" = "inbox_quiet.py"
    "agent-inbox-graph" = "inbox_graph.py"
    "codex-legacy-goals" = "codex_legacy_goals.py"
    "agent-inbox-suggest" = "inbox_suggest.py"
    "agent-inbox-init"     = "inbox_init.py"
    "agent-inbox-doctor"   = "inbox_doctor.py"
    "agent-inbox-diagnose" = "inbox_diagnose.py"
    "agent-inbox-run"      = "inbox_run.py"
    "agent-inbox-route"    = "inbox_route.py"
  }
  if ($Mode -in @("herdr", "launcher")) {
    $pyTools["agent-inbox-notify"]   = "inbox_notify.py"
    $pyTools["agent-inbox-hud"]      = "inbox_hud.py"
    $pyTools["herdr-inbox-dispatch"] = "inbox_dispatch.py"
    $pyTools["herdr-inbox-prune"]    = "inbox_prune.py"
    $pyTools["herdr-project"]        = "herdr_project.py"
  }
  if ($Mode -eq "launcher") { $pyTools["herdr-launch"] = "inbox_launcher.py" }
  foreach ($kv in $pyTools.GetEnumerator()) {
    $shimPath = Join-Path $localBin "$($kv.Key).cmd"
    $targetPy = Join-Path $DstReal "scripts\$($kv.Value)"
    [System.IO.File]::WriteAllText($shimPath, "@echo off`r`n`"$pyShimExe`" `"$targetPy`" %*`r`n", [System.Text.Encoding]::ASCII)
  }
  Write-Host "[install] created CLI .cmd shims in $localBin" -ForegroundColor Green
}

if ($Mode -in @("herdr", "launcher")) {
  $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
  $entries = @()
  if ($userPath) { $entries = @($userPath -split ";" | Where-Object { $_.Trim() -ne "" }) }
  if (-not ($entries | Where-Object { $_.TrimEnd("\") -ieq $localBin.TrimEnd("\") })) {
    $newUserPath = (@($entries) + $localBin) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
    Write-Host "[install] added $localBin to user PATH (new terminals pick it up automatically)." -ForegroundColor Green
  }
  if (-not (($env:Path -split ";") | Where-Object { $_.TrimEnd("\") -ieq $localBin.TrimEnd("\") })) {
    $env:Path = "$env:Path;$localBin"
  }

  $pyExe = Find-RealPython
  if ($pyExe -and ($Ui -in @("app", "both") -or (Test-HerdrAppInstalled))) {
    $projPy = Join-Path $DstReal "scripts\herdr_project.py"
    if (Test-Path $projPy) {
      & $pyExe $projPy --install-app-layout
    }
  }

  # Save UI mode preference to %APPDATA%\herdr-launch\config.json
  $cfgDir = Join-Path $env:APPDATA "herdr-launch"
  New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
  $cfgPath = Join-Path $cfgDir "config.json"
  $savedUi = if ($Ui -eq "both") { "ask" } elseif ($Ui) { $Ui } else { "app" }
  $defaultRoot = if ($env:PROJECTS_ROOT) { $env:PROJECTS_ROOT } else { Join-Path $env:USERPROFILE "Documents\GitHub" }
  if (Test-Path $cfgPath) {
    $cfgObj = [System.IO.File]::ReadAllText($cfgPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
    $cfgObj | Add-Member -NotePropertyName ui_mode -NotePropertyValue $savedUi -Force
  } else {
    $cfgObj = [pscustomobject]@{
      projects_root  = $defaultRoot
      projects_roots = @($defaultRoot)
      favorites      = @()
      resume_last    = $false
      launcher_mode  = "auto"
      ui_mode        = $savedUi
    }
  }
  [System.IO.File]::WriteAllText($cfgPath, (($cfgObj | ConvertTo-Json -Depth 4) + "`n"), [System.Text.UTF8Encoding]::new($false))

  $offerAgents = Read-Host "`nWant to install any CLI coding agents now? (y/N)"
  if ($offerAgents -match "^(?i)y(es)?$") {
    Write-Host "`nAvailable CLI agents:" -ForegroundColor Cyan
    Write-Host "  1) Claude Code (native Windows)"
    Write-Host "  2) OpenAI Codex CLI (native Windows)"
    Write-Host "  3) Oh My Pi / omp (native Windows)"
    Write-Host "  4) Cursor CLI / cursor-agent (requires WSL2)"
    $pickRaw = Read-Host "Enter numbers comma-separated (e.g. 1,3) or blank to skip"
    $picks = @($pickRaw -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" })
    foreach ($p in $picks) {
      switch ($p) {
        "1" {
          Write-Host "[install] Installing Claude Code..." -ForegroundColor Cyan
          Invoke-Expression "irm https://claude.ai/install.ps1 | iex"
        }
        "2" {
          Write-Host "[install] Installing OpenAI Codex CLI..." -ForegroundColor Cyan
          if (Get-Command winget -ErrorAction SilentlyContinue) {
            & winget install --id OpenAI.Codex --source winget
            if ($LASTEXITCODE -ne 0) {
              Write-Host "[warn] WinGet package not found; install Codex from https://developers.openai.com/codex/cli" -ForegroundColor Yellow
            } else {
              $codexExe = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\OpenAI.Codex*\codex-*-pc-windows-msvc.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
              if ($codexExe) {
                $shim = Join-Path $localBin "codex.cmd"
                [System.IO.File]::WriteAllText($shim, "@echo off`r`n`"$($codexExe.FullName)`" %*`r`n", [System.Text.Encoding]::ASCII)
                Write-Host "[install] created $shim wrapper -> $($codexExe.Name)" -ForegroundColor Green
              }
            }
          } else {
            Write-Host "[warn] winget not found; install Codex from https://developers.openai.com/codex/cli" -ForegroundColor Yellow
          }
        }
        "3" {
          Write-Host "[install] Installing Oh My Pi (omp)..." -ForegroundColor Cyan
          Invoke-Expression "irm https://omp.sh/install.ps1 | iex"
        }
        "4" {
          $wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
          $hasDistro = $false
          if ($wsl) {
            $prevEA = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            try {
              $distros = @(& wsl.exe --list --quiet 2>$null | ForEach-Object { ($_ -replace "`0", "").Trim() } | Where-Object { $_ -ne "" })
              $hasDistro = ($distros.Count -gt 0)
            } catch {
              $hasDistro = $false
            } finally {
              $ErrorActionPreference = $prevEA
            }
          }
          if (-not $hasDistro) {
            Write-Host "`n[info] Cursor CLI officially runs inside WSL2, and no WSL distro was detected." -ForegroundColor Yellow
            Write-Host "       Steps to enable WSL2 (requires Administrator + reboot):"
            Write-Host "         1. Run: wsl --install"
            Write-Host "         2. Reboot Windows and complete Ubuntu user setup"
            Write-Host "         3. Inside WSL, run: curl https://cursor.com/install -fsS | bash"
            $enableWsl = Read-Host "Run 'wsl --install' now? (requires Admin prompt) (y/N)"
            if ($enableWsl -match "^(?i)y(es)?$") {
              Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoExit -Command wsl --install"
            }
          } else {
            Write-Host "[install] Installing Cursor CLI inside default WSL2 distro..." -ForegroundColor Cyan
            & wsl.exe bash -lc "curl https://cursor.com/install -fsS | bash"
          }
        }
        default { Write-Host "[skip] Unknown selection: $p" -ForegroundColor DarkGray }
      }
    }
  }
}

if ($Mode -eq "launcher") {
  if (-not $pyExe) { throw "Python is required for the launcher." }
  $launchScript = Join-Path $DstReal "scripts\inbox_launcher.py"
  if ($LauncherDeps -or ((Read-Host "Install both pickers in a private Python environment? (Y/n)") -notmatch "^n")) {
    & $pyExe $launchScript --install-ui
    if ($LASTEXITCODE -ne 0) { throw "Launcher dependency installation failed." }
  }
  $desktop = [Environment]::GetFolderPath("Desktop")
  if ([string]::IsNullOrWhiteSpace($desktop)) {
    $desktop = Join-Path $env:USERPROFILE "Desktop"
  }
  New-Item -ItemType Directory -Force -Path $desktop | Out-Null
  $shortcutPath = Join-Path $desktop "$LauncherName.lnk"

  $shell = New-Object -ComObject WScript.Shell
  $sc = $shell.CreateShortcut($shortcutPath)
  $pythonPath = (& $pyExe -c "import sys; print(sys.executable)").Trim()
  $pythonWindow = Join-Path (Split-Path -Parent $pythonPath) "pythonw.exe"
  $sc.TargetPath = if (Test-Path $pythonWindow) { $pythonWindow } else { $pythonPath }
  $sc.Arguments = "`"$launchScript`" --desktop"
  $ico = Join-Path $SkillDir "assets\agent-inbox.ico"
  if (Test-Path $ico) { $sc.IconLocation = $ico }
  $sc.Description = "Pick a favorite project and open its Agent Inbox Herdr workspace"
  $sc.Save()
  Write-Host "[install] desktop launcher -> $shortcutPath" -ForegroundColor Green
}

Write-Host "`nDone! Run inside any repo: python `"$SkillDir\scripts\inbox_init.py`""
if ($Mode -eq "launcher") { Write-Host "Run herdr-launch or use the desktop shortcut." }
