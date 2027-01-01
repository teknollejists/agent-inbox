# Contributing to Agent Inbox

## Before the first commit

From the repository root, check `git config --get core.hooksPath` and look for
an existing `.git/hooks/pre-commit`. If you have no custom hooks, enable this
checkout's hook once.

```sh
git config --local core.hooksPath .githooks
```

If you already use hooks, call `python3 -B tools/check_docs.py --staged` from
your pre-commit hook and propagate its exit code. Cloning a repo does not
enable its hooks. CI runs the same validation on checked-out files without
opening a graphical session.

## Documentation checklist

1. Review the change from a user's perspective. Check install instructions
   and defaults. Update the README and affected references alongside the code.
   Check the skill instructions and templates used by new projects.
2. Follow [Docsmith](skills/docsmith/SKILL.md) for substantive changes. Keep
   evidence, visual records and plans under `.docsmith/`. Reproduce the
   examples in a clean environment and have an independent reader check the
   success and recovery paths. Update the applicable publication reviews.
   A script cannot supply a reader's observations.
3. For a visible change, follow [Refresh the screenshots](#refresh-the-screenshots).
   Keep personal sessions and discussion exports out of the repository.
4. After review, record what you verified. For an internal change, explain
   why the guides still apply. For example, after testing a new graph flag,
   run the following from a clean working tree containing only the intended
   updates.

   ```sh
   python3 -B tools/check_docs.py --record "Verified graph help and the revised card example"
   ```

5. Inspect `.docsmith/coverage.json`. Stage it alongside the reviewed changes
   and run the checks below. If the working tree has other changes to covered
   files, record the review from a checkout containing only the proposed work.
   A difference between the index and working files can cause the hook to
   reject an otherwise valid review.

```sh
git diff --cached --check
python3 -B tools/check_docs.py --staged
```

A pass requires valid Docsmith records and a clean 5/5 prose audit for each
maintained guide. The check covers the root guides, assistance notes, setup
skill and Agent Inbox operator documentation. It checks local links and
heading targets. The review covers the Agent Inbox installers, templates,
assets and scripts. Screenshots have separate source and image fingerprints.
A missing file or mismatched fingerprint stops the commit. The hook checks
the staged snapshot without rewriting guides or staging corrections. For
example, if you change a launcher default, update the [picker instructions](skills/agent-inbox/INSTALL.md#choose-a-workspace)
and the [README](README.md#workspace-launcher) before recording the review.
Stage both guides with the implementation and the updated review record.
Run the checks again if you edit a covered file after recording.

## Refresh the screenshots

Plan the views in `.docsmith/visuals/` before capturing. Use a Linux host with
Herdr Desktop (`herdr-app`, `hc` and `herdr-core`) on `PATH`. Install Git,
Python 3.9+, Xvfb with `xvfb-run`, `xauth`, `dbus-run-session`, `xdotool` and
FFmpeg. The capture uses software rendering. A software Vulkan driver such
as Mesa Lavapipe may be necessary.

On a supported host, a stale Desktop layout, theme, mod, graph input or
capture script triggers an automatic preview from the staged files. The
hook prints the temporary directory and stops for inspection. Reuse that
directory or generate a fresh set before staging.

```sh
preview=$(mktemp -d)/desktop
python3 -B tools/capture_desktop.py "$preview"
```

The tool starts a separate Herdr instance in a disposable home on a virtual
display. The Parcel cards and terminal messages are fixtures. It uses the
real host meters and may read NVIDIA counters on the host display. It never
starts a coding agent. The fixed window and button positions were tested
with Herdr Desktop 0.1.21. If the Graph dialog fails to open, inspect
`session.log` and `herdr.log` in the output directory. Recheck the layout
before adjusting capture coordinates.

Open every PNG. Verify the project name and card counts with the drawer
open and closed. Check that the last meter fits. Confirm the map shows
API-014 with its linked cards. Have a human inspect legibility and privacy.
Record the build and findings. Keep the original PNGs with `capture.json`
until import. With `preview` set to the reviewed directory, run this command.

```sh
python3 -B tools/check_docs.py --desktop "$preview" --record "Reviewed Parcel board, lanes, meters and map"
```

Import copies the four PNGs into `assets/`. A changed input or image invalidates
the capture. Stage only the reviewed files and records. Keep the logs and
temporary capture directory outside Git. On other platforms use the same
procedure on a Linux development machine with matching sources.

For the terminal HUD, capture a separate sample TUI session when its appearance
changes. Replace `assets/herdr-hud-preview.png`, inspect it and pass `--terminal`
with `--record`. If a change leaves the terminal image accurate, document why
in the review note. Desktop hardware meters do not appear in that image.

## Verify the build

On a minimal Ubuntu host, install the [Qt runtime libraries](skills/agent-inbox/INSTALL.md#qt-on-minimal-ubuntu-installations)
for offscreen tests. CI installs them before testing the pickers.
In a Python virtual environment, run
`python3 -m pip install "PySide6-Essentials>=6.5,<7" "textual>=6,<9"`
to include the GUI and terminal interaction tests. The Qt test uses an
offscreen window. The terminal test runs inside Textual's test harness.

Use Bash, Python and Node.js 22. Run from the project root.

```sh
python3 -B tools/check_docs.py
python3 -B -m unittest discover -s tools -p 'test_*.py'
python3 -B -m unittest discover -s skills/agent-inbox/tests -p 'test_*.py'
python3 -B -m unittest discover -s skills/docsmith/tests -q
node --test skills/agent-inbox/tests/*.test.cjs
bash skills/agent-inbox/tests/no-project-leaks.test.sh
bash build.sh
```

The build writes skill archives under `dist/`. Inspect the staged diff for
sensitive information and unrelated files before publishing.
