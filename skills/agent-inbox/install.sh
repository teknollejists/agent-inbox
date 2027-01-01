#!/usr/bin/env bash
# Installer for the unified agent-inbox skill package.
# Supports progressive opt-in:
#   --mode base      (default) board, templates and local command-line tools
#   --mode herdr     + event dispatcher, multi-pane scripts & Herdr UI (Desktop App GUI, Terminal TUI, or Both)
#   --mode launcher  + desktop launcher .desktop / .command shortcut for herdr-launch
#   --mode all       same as launcher
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Options:
  --mode base|herdr|launcher|all   Install mode (default: base)
  --ui app|tui|both                Herdr interface: Desktop App GUI, Terminal TUI, or Both
  --skill-dir PATH                 Where to install the skill (default: ~/.agents/skills/agent-inbox)
  --bin-dir PATH                   Where to symlink helper scripts (default: ~/.local/bin)
  --terminal CMD                   Terminal command for interactive Linux tasks (auto-detected)
  --launcher-deps                  Install Qt and Textual for the launcher in a private venv
  --launcher-name NAME             Desktop entry display name (default: Herdr Launcher)
  --init-repo PATH                 Immediately run agent-inbox-init in PATH after installing
  --non-interactive                Do not prompt
  -h, --help                       Show this help
EOF
}

src_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
mode=""
ui_choice=""
skill_dst="$HOME/.agents/skills/agent-inbox"
bin_dir="$HOME/.local/bin"
terminal_exec=""
launcher_name="Herdr Launcher"
init_repo=""
non_interactive=0

launcher_deps=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; mode="$2"; shift 2 ;;
    --ui) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; ui_choice="$2"; shift 2 ;;
    --skill-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; skill_dst="$2"; shift 2 ;;
    --bin-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; bin_dir="$2"; shift 2 ;;
    --terminal) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; terminal_exec="$2"; shift 2 ;;
    --launcher-deps) launcher_deps=1; shift ;;
    --launcher-name) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; launcher_name="$2"; shift 2 ;;
    --init-repo) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; init_repo="$2"; shift 2 ;;
    --non-interactive) non_interactive=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'install.sh: unknown option: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if [[ -z "$mode" ]]; then
  if (( non_interactive )); then
    mode="base"
  else
    printf 'Choose install mode:\n'
    printf '  1) base     — board, templates and local command-line tools (default)\n'
    printf '  2) herdr    — adds event dispatcher & multi-pane Herdr workspace support\n'
    printf '  3) launcher — adds desktop Launcher shortcut\n'
    read -r -p "Choice (1/2/3) [1]: " choice || true
    case "${choice:-1}" in
      2|herdr) mode="herdr" ;;
      3|launcher|all) mode="launcher" ;;
      *) mode="base" ;;
    esac
  fi
fi

[[ "$mode" == "all" ]] && mode="launcher"
case "$mode" in
  base|herdr|launcher) ;;
  *) printf 'install.sh: invalid --mode: %s\n' "$mode" >&2; exit 2 ;;
esac

if [[ "$mode" == "herdr" || "$mode" == "launcher" ]]; then
  if [[ -z "$ui_choice" ]]; then
    if (( non_interactive )); then
      ui_choice="both"
    else
      printf '\nWhich Herdr interface would you like to use?\n'
      printf '  1) Desktop App (GUI with host meters, card graph and mailbox) [Recommended]\n'
      printf '  2) Terminal TUI (runs inside Ghostty / kitty / SSH terminal sessions)\n'
      printf '  3) Both        (install both and choose or switch anytime in the launcher)\n'
      read -r -p "Choice (1/2/3) [1]: " uic || true
      case "${uic:-1}" in
        2|tui) ui_choice="tui" ;;
        3|both) ui_choice="both" ;;
        *) ui_choice="app" ;;
      esac
    fi
  fi
  case "$ui_choice" in
    app|tui|both) ;;
    *) printf 'install.sh: invalid --ui: %s (expected app|tui|both)\n' "$ui_choice" >&2; exit 2 ;;
  esac
fi

export PATH="$bin_dir:$HOME/.local/bin:$PATH"

if [[ "$mode" == launcher && "$launcher_deps" == 0 && "$non_interactive" == 0 ]]; then
  read -r -p 'Install the graphical and terminal pickers in a private Python environment? (Y/n) ' answer || answer=n
  case "$answer" in n|N|no|No|NO) ;; *) launcher_deps=1 ;; esac
fi

offer_missing_packages() {
  local os missing=() cmd pkg
  os=$(uname -s)
  for cmd in git python3; do
    command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
  done
  if [[ "$mode" == "herdr" || "$mode" == "launcher" ]]; then
    if [[ "$ui_choice" == "app" || "$ui_choice" == "both" ]]; then
      command -v herdr-app >/dev/null 2>&1 || missing+=("herdr-app")
    fi
    if [[ "$ui_choice" == "tui" || "$ui_choice" == "both" ]]; then
      command -v herdr >/dev/null 2>&1 || missing+=("herdr")
    fi
    command -v jq >/dev/null 2>&1 || missing+=("jq")
  fi
  if [[ "$mode" == "launcher" && "$launcher_deps" == 0 ]]; then
    command -v whiptail >/dev/null 2>&1 || missing+=("whiptail")
  fi
  [[ ${#missing[@]} -eq 0 ]] && return 0

  printf '\nMissing prerequisite(s) for --mode %s (--ui %s):\n' "$mode" "${ui_choice:-none}"
  for cmd in "${missing[@]}"; do
    printf '  - %s\n' "$cmd"
  done
  if (( non_interactive )); then
    printf '[warn] non-interactive mode: skipping automatic package install.\n'
    return 0
  fi
  read -r -p "Want me to install them for you now? (y/N): " ans || true
  ans_lc=$(printf '%s' "${ans:-}" | tr '[:upper:]' '[:lower:]')
  case "$ans_lc" in
    y|yes) ;;
    *) printf '[skip] continuing without installing missing prerequisites.\n'; return 0 ;;
  esac

  for cmd in "${missing[@]}"; do
    if [[ "$cmd" == "herdr-app" ]]; then
      printf '[install] Installing Herdr Desktop App + herdr-core (hc)...\n'
      curl -fsSL https://releases.herdr.dev/app/install.sh | sh || printf '[warn] herdr-app install failed; see https://herdr.dev\n'
      continue
    fi
    if [[ "$cmd" == "herdr" ]]; then
      printf '[install] Installing Herdr TUI...\n'
      curl -fsSL https://herdr.dev/install.sh | sh || printf '[warn] herdr TUI install failed; see https://herdr.dev/tui\n'
      continue
    fi
    pkg="$cmd"
    if [[ "$os" == "Darwin" ]]; then
      [[ "$cmd" == "whiptail" ]] && pkg="newt"
      if command -v brew >/dev/null 2>&1; then
        brew install "$pkg" || printf '[warn] brew install %s failed\n' "$pkg"
      else
        printf '[warn] Homebrew not found; install %s manually.\n' "$pkg"
      fi
    else
      if command -v apt-get >/dev/null 2>&1; then
        sudo apt-get install -y "$pkg" || printf '[warn] apt-get install %s failed\n' "$pkg"
      elif command -v dnf >/dev/null 2>&1; then
        [[ "$cmd" == "whiptail" ]] && pkg="newt"
        sudo dnf install -y "$pkg" || printf '[warn] dnf install %s failed\n' "$pkg"
      elif command -v pacman >/dev/null 2>&1; then
        [[ "$cmd" == "whiptail" ]] && pkg="libnewt"
        sudo pacman -S --needed "$pkg" || printf '[warn] pacman install %s failed\n' "$pkg"
      else
        printf '[warn] no supported package manager found; install %s manually.\n' "$pkg"
      fi
    fi
  done
}

offer_missing_packages

mkdir -p "$skill_dst" "$bin_dir"
skill_dst_real=$(cd "$skill_dst" && pwd -P)
if [[ "$skill_dst_real" != "$src_dir" ]]; then
  cp -R "$src_dir/." "$skill_dst_real/"
fi
chmod +x "$skill_dst_real/scripts/"* "$skill_dst_real/install.sh"

for tool in codex-legacy-goals agent-inbox-init agent-inbox-setup agent-inbox-watchdog agent-inbox-lab agent-inbox-lane agent-inbox-quiet agent-inbox-graph agent-inbox-suggest agent-inbox-doctor agent-inbox-run agent-inbox-diagnose agent-inbox-route agent-inbox-measure; do
  ln -sf "$skill_dst/scripts/$tool" "$bin_dir/$tool"
done
printf '[install] base skill -> %s\n' "$skill_dst"
printf '[install] linked codex-legacy-goals, agent-inbox-init, agent-inbox-setup, agent-inbox-watchdog, agent-inbox-lab, agent-inbox-lane, agent-inbox-quiet, agent-inbox-graph, agent-inbox-suggest, agent-inbox-doctor, agent-inbox-run, agent-inbox-diagnose, agent-inbox-route, agent-inbox-measure -> %s\n' "$bin_dir"

if [[ "$mode" == "herdr" || "$mode" == "launcher" ]]; then
  for tool in agent-inbox-notify agent-inbox-hud herdr-inbox-dispatch herdr-inbox-prune herdr-project herdr-stop; do
    ln -sf "$skill_dst/scripts/$tool" "$bin_dir/$tool"
  done
  printf '[install] linked herdr scripts -> %s\n' "$bin_dir"

  if [[ "$ui_choice" == "app" || "$ui_choice" == "both" ]] || command -v herdr-app >/dev/null 2>&1; then
    if command -v python3 >/dev/null 2>&1; then
      python3 "$skill_dst/scripts/herdr_project.py" --install-app-layout || true
    fi
  fi

  # Save UI mode preference for herdr-launch
  if command -v python3 >/dev/null 2>&1 && [[ -n "$ui_choice" ]]; then
    python3 - "$ui_choice" "$terminal_exec" <<'PY'
import json, os, sys
from pathlib import Path
ui = sys.argv[1]
saved_ui = "ask" if ui == "both" else ui
cfg_dir = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "herdr-launch"
cfg_dir.mkdir(parents=True, exist_ok=True)
cfg_file = cfg_dir / "config.json"
default_root = os.environ.get("PROJECTS_ROOT") or str(Path.home() / "Documents" / "GitHub")
data = {"projects_root": default_root, "projects_roots": [default_root], "favorites": [], "resume_last": False}
if cfg_file.is_file():
    data.update(json.loads(cfg_file.read_text(encoding="utf-8-sig")))
if sys.argv[2]:
    data["terminal_exec"] = sys.argv[2]
data.setdefault("launcher_mode", "auto")
data["ui_mode"] = saved_ui
cfg_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
  fi
fi

if [[ "$mode" == "launcher" ]]; then
  ln -sf "$skill_dst/scripts/herdr-launch" "$bin_dir/herdr-launch"
  if (( launcher_deps )); then
    python3 "$skill_dst/scripts/inbox_launcher.py" --install-ui
  fi
  if [[ "$(uname -s)" == "Darwin" ]]; then
    desktop_dir="$HOME/Desktop"
    mkdir -p "$desktop_dir"
    cmd_file="$desktop_dir/${launcher_name}.command"
    printf '#!/usr/bin/env bash\nexec %q --desktop\n' "$bin_dir/herdr-launch" > "$cmd_file"
    chmod +x "$cmd_file"
    printf '[install] macOS launcher -> %s\n' "$cmd_file"
  else
    desktop_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$desktop_dir"
    desktop_file="$desktop_dir/herdr-launcher.desktop"
    python3 - "$skill_dst/assets/Herdr-Launcher.desktop.template" "$desktop_file" \
      "$launcher_name" "$skill_dst/assets/agent-inbox-icon.png" "$bin_dir/herdr-launch" <<'PY'
from pathlib import Path
import sys
src, dst, name, icon, launch = sys.argv[1:]
launch = launch.replace("%", "%%")
for special in ('\\', '"', '$', chr(96)):
    launch = launch.replace(special, '\\' + special)
launch = launch.replace('\\', '\\\\')
text = Path(src).read_text()
text = (text
    .replace("{{LAUNCHER_NAME}}", name)
    .replace("{{ICON_PATH}}", icon)
    .replace("{{HERDR_LAUNCH_PATH}}", launch))
Path(dst).write_text(text)
PY
    chmod +x "$desktop_file"
    printf '[install] desktop launcher -> %s\n' "$desktop_file"
  fi
  printf '[install] check the picker with herdr-launch --print-mode\n'
fi

if [[ -n "$init_repo" ]]; then
  init_args=(--mode "$mode")
  (( non_interactive )) && init_args+=(--non-interactive)
  "$bin_dir/agent-inbox-init" "${init_args[@]}" "$init_repo"
fi

printf '\nDone! Next steps:\n'
printf '  - Guided setup:    agent-inbox-setup codex (or claude, gemini, cursor, print)\n'
printf '  - Inside any repo: agent-inbox-init\n'
printf '  - Verify setup:    agent-inbox-doctor\n'
printf '  - Check links:     agent-inbox-graph --validate\n'
if [[ "$mode" != "base" ]]; then
  printf '  - Open workspace:  herdr-project [--ui app|tui] <repo>\n'
fi
if [[ "$mode" == "launcher" ]]; then
  printf '  - Pick a project:  herdr-launch\n'
fi
