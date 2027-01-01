# Quick Capture

Fast, frictionless capture for Logseq daily notes.

Project site: <https://midtown-technology-group.github.io/quick-capture/>

## Installation

```bash
pip install quick-capture
```

## Usage

```bash
# Quick note, task, or idea
qc q "Review [[Q2 Proposal]] with Sarah"
qc task "Fix server issue #urgent"
qc idea "New feature for bifrost"

# Explicit capture types
qc capture "Learned about Kerberos cloud trust" --type note
qc capture "8:00-8:30 Email triage" --type log

# Check the destination and list today's captures
qc config
qc list
```

## Configuration

Shares config with `work-context-sync`. Add to `~/.work-context-sync/config.yaml`:

```yaml
vault_path: "~/Knowledge"
qcapture:
  aliases:
    bifrost: "[[projects/bifrost]]"
    sarah: "@Sarah"
```

Quick Capture reads `~/.quick-capture/config.yaml` only if the shared file is
absent. Environment variables take priority over the working directory's `.env`,
which takes priority over YAML. For example, `VAULT_PATH` overrides `vault_path`.
With no vault setting, captures go to `~/Knowledge/daily`.

Keep `vault_path` at the top level. If a shared file includes keys beyond
`vault_path`, `timezone`, and `qcapture`, set the vault explicitly in YAML,
`.env`, or the environment. This prevents a misspelled vault setting from
sending a capture to the default graph. Invalid or unreadable YAML, malformed
`.env` entries, and blank vault paths stop capture before a journal is opened.

## License

AGPL-3.0-or-later

## Windows MSI

Tagged releases build a per-machine Windows MSI that installs `quick-capture.exe` under `Program Files` and adds that install directory to the system PATH. Installing or uninstalling the MSI requires an elevated prompt.
