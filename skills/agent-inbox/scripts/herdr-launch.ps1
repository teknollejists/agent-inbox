<#
.SYNOPSIS
  Native Windows PowerShell launcher for Agent Inbox Herdr workspaces (Desktop App GUI & Terminal TUI).
.DESCRIPTION
  Feature-parity companion to scripts/herdr-launch for Windows (PowerShell 5.1 & 7+).
  Reads and writes $env:APPDATA\herdr-launch\config.json with the same schema as
  Linux/macOS (~/.config/herdr-launch/config.json), including `ui_mode` ("app" | "tui" | "ask").
#>
[CmdletBinding()]
param(
  [switch]$Gui, [switch]$Tui, [switch]$Classic, [switch]$Desktop,
  [string]$ConfigPath = (Join-Path $env:APPDATA "herdr-launch\config.json")
)

$ErrorActionPreference = "Stop"

function Save-Config($cfg) {
  $json = ($cfg | ConvertTo-Json -Depth 4) + "`n"
  $tmp = "$ConfigPath.tmp"
  [System.IO.File]::WriteAllText($tmp, $json, [System.Text.UTF8Encoding]::new($false))
  Move-Item -Force -Path $tmp -Destination $ConfigPath
}

function Load-Config {
  $dir = Split-Path -Parent $ConfigPath
  if (-not (Test-Path $ConfigPath)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $defaultRoot = if ($env:PROJECTS_ROOT) { $env:PROJECTS_ROOT } else { Join-Path $env:USERPROFILE "Documents\GitHub" }
    $cfg = [pscustomobject]@{
      projects_root  = $defaultRoot
      projects_roots = @($defaultRoot)
      favorites      = @()
      resume_last    = $false
      ui_mode        = "ask"
    }
    Save-Config $cfg
    return $cfg
  }
  $raw = [System.IO.File]::ReadAllText($ConfigPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
  if (-not $raw.projects_roots) {
    $seed = if ($raw.projects_root) { @($raw.projects_root) } else { @(Join-Path $env:USERPROFILE "Documents\GitHub") }
    $raw | Add-Member -NotePropertyName projects_roots -NotePropertyValue $seed -Force
  }
  if (-not $raw.projects_root -and $raw.projects_roots.Count -gt 0) {
    $raw | Add-Member -NotePropertyName projects_root -NotePropertyValue $raw.projects_roots[0] -Force
  }
  if (-not $raw.favorites) { $raw | Add-Member -NotePropertyName favorites -NotePropertyValue @() -Force }
  if ($null -eq $raw.resume_last) { $raw | Add-Member -NotePropertyName resume_last -NotePropertyValue $false -Force }
  if (-not $raw.ui_mode) { $raw | Add-Member -NotePropertyName ui_mode -NotePropertyValue "ask" -Force }
  return $raw
}

function Resolve-RepoPath($cfg, [string]$entry) {
  if ([System.IO.Path]::IsPathRooted($entry)) { return $entry }
  foreach ($r in @($cfg.projects_roots)) {
    $cand = Join-Path $r $entry
    if (Test-Path $cand) { return $cand }
  }
  return (Join-Path $cfg.projects_root $entry)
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

if (-not $Classic) {
  $python = Find-RealPython
  if (-not $python) { throw "Python is required for the launcher." }
  $launchArgs = @((Join-Path $PSScriptRoot "inbox_launcher.py"), "--config", $ConfigPath)
  if ($Gui) { $launchArgs += "--gui" }
  if ($Tui) { $launchArgs += "--tui" }
  if ($Desktop) { $launchArgs += "--desktop" }
  & $python @launchArgs
  exit $LASTEXITCODE
}

function Find-HerdrApp {
  $cmd = Get-Command herdr-app -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $cand = Join-Path $env:LOCALAPPDATA "Programs\herdr-app\herdr-app.exe"
  if (Test-Path $cand) { return $cand }
  return $null
}

function Get-UiModeLabel($cfg) {
  switch ($cfg.ui_mode) {
    "app" { return "Desktop App (GUI)" }
    "tui" { return "Terminal TUI" }
    default { return "Ask on launch" }
  }
}

function Choose-UiMode($cfg) {
  $items = @(
    "Desktop App (GUI — full DevTools Glass rounded cards, logo HUD, Kanban drawer)",
    "Terminal TUI (runs inside Windows Terminal / PowerShell)",
    "Ask me each time I launch a workspace",
    "Back"
  )
  $pick = Show-Menu -Title "Herdr Interface Mode" -Items $items
  switch ($pick) {
    0 { $cfg.ui_mode = "app"; Save-Config $cfg }
    1 { $cfg.ui_mode = "tui"; Save-Config $cfg }
    2 { $cfg.ui_mode = "ask"; Save-Config $cfg }
  }
  return $cfg
}

function Resolve-LaunchUi($cfg) {
  $hasApp = [bool](Find-HerdrApp)
  $hasTui = [bool](Get-Command herdr -ErrorAction SilentlyContinue)
  if ($cfg.ui_mode -eq "app" -and $hasApp) { return "app" }
  if ($cfg.ui_mode -eq "tui" -and $hasTui) { return "tui" }
  if ($hasApp -and (-not $hasTui)) { return "app" }
  if ($hasTui -and (-not $hasApp)) { return "tui" }
  if ((-not $hasApp) -and (-not $hasTui)) { return "none" }

  $items = @(
    "Desktop App (GUI) — this launch",
    "Terminal TUI      — this launch",
    "Desktop App (GUI) — always use by default",
    "Terminal TUI      — always use by default",
    "Cancel"
  )
  $pick = Show-Menu -Title "Open workspace in Desktop App (GUI) or Terminal TUI?" -Items $items
  switch ($pick) {
    0 { return "app" }
    1 { return "tui" }
    2 { $cfg.ui_mode = "app"; Save-Config $cfg; return "app" }
    3 { $cfg.ui_mode = "tui"; Save-Config $cfg; return "tui" }
    default { return "" }
  }
}

function Show-Menu {
  param(
    [string]$Title,
    [string[]]$Items,
    [string]$Hint = "Up/Down move | Enter select | Esc back"
  )
  if ($Items.Count -eq 0) { return -1 }
  $idx = 0
  while ($true) {
    Clear-Host
    Write-Host ""
    Write-Host "  $Title" -ForegroundColor Cyan
    Write-Host "  $Hint" -ForegroundColor DarkGray
    Write-Host ""
    for ($i = 0; $i -lt $Items.Count; $i++) {
      if ($i -eq $idx) {
        Write-Host "  > $($Items[$i])" -ForegroundColor Black -BackgroundColor Cyan
      } else {
        Write-Host "    $($Items[$i])"
      }
    }
    $key = [Console]::ReadKey($true)
    switch ($key.Key) {
      "UpArrow"   { if ($idx -gt 0) { $idx-- } else { $idx = $Items.Count - 1 } }
      "DownArrow" { if ($idx -lt $Items.Count - 1) { $idx++ } else { $idx = 0 } }
      "Enter"     { return $idx }
      "Escape"    { return -1 }
      "Q"         { return -1 }
      "R"         { return -2 }
      "M"         { return -3 }
    }
  }
}

function Manage-ScanFolders($cfg) {
  while ($true) {
    $roots = @($cfg.projects_roots)
    $items = @()
    foreach ($r in $roots) { $items += "Remove: $r" }
    $items += @("Add a scan folder...", "Back")
    $pick = Show-Menu -Title "Manage project scan folders" -Items $items
    if ($pick -lt 0 -or $items[$pick] -eq "Back") { return $cfg }
    if ($items[$pick] -eq "Add a scan folder...") {
      $newDir = (Read-Host "`nEnter full folder path to scan for git repos").Trim('"').Trim()
      if ($newDir -and (Test-Path $newDir)) {
        $resolved = (Resolve-Path $newDir).Path
        if (-not ($roots | Where-Object { $_ -ieq $resolved })) {
          $roots += $resolved
          $cfg.projects_roots = @($roots)
          if (-not $cfg.projects_root) { $cfg.projects_root = $roots[0] }
          Save-Config $cfg
        }
      } elseif ($newDir) {
        Write-Host "Folder does not exist: $newDir" -ForegroundColor Yellow
        [void][Console]::ReadKey($true)
      }
    } else {
      if ($roots.Count -le 1) {
        Write-Host "`nKeep at least one scan folder (add another before removing the last one)." -ForegroundColor Yellow
        [void][Console]::ReadKey($true)
        continue
      }
      $toRemove = $roots[$pick]
      $cfg.projects_roots = @($roots | Where-Object { $_ -ne $toRemove })
      $cfg.projects_root = $cfg.projects_roots[0]
      Save-Config $cfg
    }
  }
}

function Browse-Favorites($cfg) {
  $primary = $cfg.projects_root
  $entries = @()
  foreach ($root in @($cfg.projects_roots)) {
    if (-not (Test-Path $root)) { continue }
    $dirs = @(Get-ChildItem -Path $root -Directory -ErrorAction SilentlyContinue |
      Where-Object { Test-Path (Join-Path $_.FullName ".git") } |
      Sort-Object Name)
    foreach ($d in $dirs) {
      $key = if ($root -ieq $primary) { $d.Name } else { $d.FullName }
      if (-not ($entries | Where-Object { $_ -ieq $key })) { $entries += $key }
    }
  }
  $repos = @($entries)
  if ($repos.Count -eq 0) {
    Write-Host "No git repositories found across configured scan folders: $($cfg.projects_roots -join ', ')" -ForegroundColor Yellow
    [void][Console]::ReadKey($true)
    return $cfg
  }

  $selected = New-Object System.Collections.Generic.HashSet[string]
  foreach ($f in $cfg.favorites) { [void]$selected.Add($f) }
  $idx = 0

  while ($true) {
    Clear-Host
    Write-Host ""
    Write-Host "  Browse & add favorites ($($cfg.projects_roots -join '; '))" -ForegroundColor Cyan
    Write-Host "  Up/Down move | Space toggle | Enter save | Esc cancel" -ForegroundColor DarkGray
    Write-Host ""
    for ($i = 0; $i -lt $repos.Count; $i++) {
      $mark = if ($selected.Contains($repos[$i])) { "[x]" } else { "[ ]" }
      $line = "$mark $($repos[$i])"
      if ($i -eq $idx) {
        Write-Host "  > $line" -ForegroundColor Black -BackgroundColor Cyan
      } else {
        Write-Host "    $line"
      }
    }
    $key = [Console]::ReadKey($true)
    switch ($key.Key) {
      "UpArrow"   { if ($idx -gt 0) { $idx-- } else { $idx = $repos.Count - 1 } }
      "DownArrow" { if ($idx -lt $repos.Count - 1) { $idx++ } else { $idx = 0 } }
      "Spacebar"  {
        $name = $repos[$idx]
        if ($selected.Contains($name)) { [void]$selected.Remove($name) } else { [void]$selected.Add($name) }
      }
      "Enter"     {
        $cfg.favorites = @($selected | Sort-Object)
        Save-Config $cfg
        return $cfg
      }
      "Escape"    { return $cfg }
    }
  }
}

function Get-SessionState([string]$repoPath) {
  if (-not (Test-Path $repoPath)) { return "MISSING" }
  $pyExe = Find-RealPython
  $herdrProjectPy = Join-Path $PSScriptRoot "herdr_project.py"
  if ($pyExe -and (Test-Path $herdrProjectPy)) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
      $st = (& $pyExe $herdrProjectPy --status $repoPath 2>$null | Out-String).Trim()
      if ($st) { return $st }
    } catch {} finally {
      $ErrorActionPreference = $prev
    }
  }
  return "stopped"
}

function Open-Workspace($cfg, [string]$entry) {
  $repo = Resolve-RepoPath $cfg $entry
  $name = Split-Path -Leaf $repo
  $herdrProjectPy = Join-Path $PSScriptRoot "herdr_project.py"
  if (-not (Test-Path $repo)) {
    Write-Host "$name no longer exists at $repo." -ForegroundColor Red
    [void][Console]::ReadKey($true)
    return
  }

  $state = Get-SessionState $repo
  $resumeNote = if ($cfg.resume_last) { "on" } else { "off" }
  $uiNote = Get-UiModeLabel $cfg
  $actions = @(
    "Launch / focus workspace ($uiNote, resume_last: $resumeNote)",
    "Stop workspace session / space",
    "Run agent-inbox-doctor",
    "Back"
  )
  $pick = Show-Menu -Title "$name  [$state] — $repo" -Items $actions
  switch ($pick) {
    0 {
      $agentsMd = Join-Path $repo ".agent-inbox\AGENTS.md"
      $initPy = Join-Path $PSScriptRoot "inbox_init.py"
      $pyExe = Find-RealPython
      if ($state -match "^running \((app|tui)\)$") {
        & $pyExe $herdrProjectPy --focus --ui $Matches[1] $repo
        return
      }
      if ($state -like "unknown*") {
        Write-Warning "Workspace status is unknown. Refresh before launching."
        return
      }
      if (-not (Test-Path $agentsMd) -and (Test-Path $initPy)) {
        $runInit = Read-Host "`n$name has no .agent-inbox/AGENTS.md yet. Run setup wizard now? (Y/n)"
        if ($runInit -notmatch "^(?i)n(o)?$") {
          if ($pyExe) {
            & $pyExe $initPy $repo
          } else {
            Write-Host "`n[error] Real Python 3 not found." -ForegroundColor Red
            [void][Console]::ReadKey($true)
            return
          }
        }
      }

      $targetUi = Resolve-LaunchUi $cfg
      if (-not $targetUi) { return }
      if ($targetUi -eq "none") {
        Write-Host "`nNeither Herdr Desktop App ('herdr-app') nor Herdr TUI ('herdr') was found." -ForegroundColor Red
        Write-Host "  Desktop App (GUI): irm https://releases.herdr.dev/app/install.ps1 | iex" -ForegroundColor Yellow
        Write-Host "  Terminal TUI:      irm https://herdr.dev/install.ps1 | iex" -ForegroundColor Yellow
        [void][Console]::ReadKey($true)
        return
      }

      if ($targetUi -eq "app") {
        if (-not $pyExe) {
          Write-Host "Real Python 3 is required to configure Herdr Desktop App workspaces." -ForegroundColor Red
          [void][Console]::ReadKey($true)
          return
        }
        Write-Host "`nOpening $name in Herdr Desktop App (DevTools Glass GUI)..." -ForegroundColor Cyan
        $argsList = @($herdrProjectPy, "--ui", "app", $repo)
        if ($cfg.resume_last) { $argsList += "--resume" }
        & $pyExe @argsList
        Start-Sleep -Milliseconds 800
        return
      }

      if ($pyExe -and (Test-Path $herdrProjectPy) -and (Get-Command herdr -ErrorAction SilentlyContinue)) {
        $wt = Get-Command wt.exe -ErrorAction SilentlyContinue
        $qPy = $pyExe.Replace("'", "''")
        $qProj = $herdrProjectPy.Replace("'", "''")
        $qRepo = $repo.Replace("'", "''")
        $qName = $name.Replace("'", "''")
        $resumeFlag = if ($cfg.resume_last) { " '--resume'" } else { "" }
        $psCmd = "`$Host.UI.RawUI.WindowTitle = 'agent-inbox - $qName'; & '$qPy' '$qProj' '--ui' 'tui' '$qRepo'$resumeFlag"
        $encoded = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($psCmd))
        if ($wt) {
          Start-Process -FilePath $wt.Source -ArgumentList "-w new --suppressApplicationTitle --title `"agent-inbox - $name`" powershell.exe -ExecutionPolicy Bypass -EncodedCommand $encoded"
        } else {
          Start-Process -FilePath "powershell.exe" -ArgumentList "-ExecutionPolicy Bypass -EncodedCommand $encoded"
        }
        Write-Host "`nStarting $name in Terminal TUI..." -ForegroundColor Cyan
        for ($w = 0; $w -lt 8; $w++) {
          Start-Sleep -Milliseconds 750
          if ((Get-SessionState $repo) -like "running*") { break }
        }
      }
    }
    1 {
      $pyExe = Find-RealPython
      if ($pyExe -and (Test-Path $herdrProjectPy)) {
        if ((Read-Host "Stop all panes and dispatchers for $repo and risk losing unfinished work? (y/N)") -match "^y(es)?$") {
          & $pyExe $herdrProjectPy --stop $repo
        }
      }
      Write-Host "`nPress any key to continue..."
      [void][Console]::ReadKey($true)
    }
    2 {
      $doctorPy = Join-Path $PSScriptRoot "inbox_doctor.py"
      $pyExe = Find-RealPython
      if ($pyExe -and (Test-Path $doctorPy)) {
        & $pyExe $doctorPy $repo
      }
      Write-Host "`nPress any key to continue..."
      [void][Console]::ReadKey($true)
    }
  }
}

$cfg = Load-Config
while ($true) {
  $favs = @($cfg.favorites)
  $resumeLabel = if ($cfg.resume_last) { "[x] Resume last session" } else { "[ ] Resume last session" }
  $uiItem = "Interface mode: $(Get-UiModeLabel $cfg)  [M]"
  $items = @()
  $map = @{}
  foreach ($f in $favs) {
    $rpath = Resolve-RepoPath $cfg $f
    $state = Get-SessionState $rpath
    $display = "$f  [$state]"
    $items += $display
    $map[$display] = $f
  }
  $items += @(
    "Browse & add favorites...",
    "Manage scan folders...",
    $uiItem,
    $resumeLabel,
    "Quit"
  )
  $subtitle = if ($favs.Count -eq 0) { "Agent Inbox — Herdr Launcher (no favorites yet)" } else { "Agent Inbox — Herdr Launcher" }
  $choice = Show-Menu -Title $subtitle -Items $items -Hint "Up/Down move | Enter select | M interface | R refresh | Q quit"
  if ($choice -eq -2) { continue }
  if ($choice -eq -3) { $cfg = Choose-UiMode $cfg; continue }
  if ($choice -lt 0) { break }
  $picked = $items[$choice]
  if ($picked -eq "Quit") { break }
  elseif ($picked -eq "Browse & add favorites...") { $cfg = Browse-Favorites $cfg }
  elseif ($picked -eq "Manage scan folders...") { $cfg = Manage-ScanFolders $cfg }
  elseif ($picked -eq $uiItem) { $cfg = Choose-UiMode $cfg }
  elseif ($picked -eq $resumeLabel) {
    $cfg.resume_last = -not [bool]$cfg.resume_last
    Save-Config $cfg
  } elseif ($map.ContainsKey($picked)) {
    Open-Workspace $cfg $map[$picked]
  }
}
