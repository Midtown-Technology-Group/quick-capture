# Secret checks before publication

Before publishing the **current PR branch**, commit the complete candidate and
run the local secret gate against the fetched, intended PR base, followed by this
repository's normal validation. Push exactly the scanned HEAD.
A change to any outgoing commit requires a fresh scan. This gate scans committed
history; it does not certify uncommitted files. It performs no push or PR write.

```sh
python3 -I scripts/secret_gate.py
# Explicit non-default PR target or destination tip (fetch it first):
python3 -I scripts/secret_gate.py --base refs/remotes/origin/release
# Initial publication, empty remote or orphan history, explicitly:
python3 -I scripts/secret_gate.py --all-history
# Offline gate regression checks:
python3 -I scripts/test_secret_gate.py -q
```

On native Windows, invoke the approved absolute interpreter with PowerShell:
`& "$env:MTG_SECRET_GATE_PYTHON" -I scripts/secret_gate.py --base refs/remotes/origin/main`. Python 3.11+, Git 2.31 or newer, and
Gitleaks **8.30.1** on absolute PATH are required. Use the approved external
tool installation. The scanner runs locally with bundled detection rules and
requires no API credentials or quota. Default-base lookup can still use Git's
configured remote. With an explicit, already-fetched base, the scan is offline.

By default the gate queries the configured `origin` remote's **current default
HEAD**, resolves that commit locally, and scans `base..HEAD`. It does not assume
`main`/`master`, use a feature branch's already-pushed upstream as the PR base,
or infer a base from `HEAD~1`. Use `--remote NAME` for a different configured
remote. If the remote tip isn't available locally, fetch it and rerun. A missing
base, failed remote lookup, grafted history or shallow clone blocks; fetch complete history first.
An explicit `--base` trusts the selected locally available ref; fetch it before use.

A PR scan certifies only commits outside its selected base that are reachable
from the current HEAD. It does not certify other branches or tags. Before pushing
other refs, multiple refs, or rewritten history, use `--pre-push` with the complete
Git update stream, normally through a composed pre-push hook. If the intended
publication is not covered by the scan, stop; do not reuse its clean result.

`--pre-push` reads Git's standard four-column ref updates from stdin, validates
all updates, then scans each `old..new` range. Force pushes include all commits
unique to the new tip. A new ref scans **all reachable history**, including root
commits. Multiple updates and lightweight commit tags are supported. Annotated tags are
blocked with exit 20 because commit-range scanning does not cover annotation
text. Rerunning this gate still exits 20, even after an external annotation scan.
This gate does not offer a bypass. Unknown tips and non-commit tags block. Deletes have no content.
No hooks or Git configuration are installed automatically; compose existing hooks
rather than replacing them. Agent instructions require the gate even without hooks.

Gitleaks scans Git patches for the selected range, including merged side
history, merge-resolution changes and content subsequently removed. Git renders
patches as text even when candidate attributes mark a path as binary. There is
no hook commit-count cap. Gitleaks detection limits still apply. See
[Gitleaks Git scanning](https://github.com/gitleaks/gitleaks#git).

Only exit **0 / CLEAN** means a successful scanner run. Other outcomes block:

| Exit | Outcome                                                                                                     |
| ---- | ----------------------------------------------------------------------------------------------------------- |
| 1    | Findings; remediate before publication                                                                      |
| 2    | Invalid gate arguments                                                                                      |
| 4    | Scan/transport/server/timeout error, or HEAD/base changed between initial resolution and final verification |
| 10   | Skipped: empty range or deletion-only input; no clean scan claimed                                          |
| 20   | Invalid/unavailable base, Git operation, history or hook input                                              |
| 21   | Required executable unavailable                                                                             |

The gate uses the pinned scanner's bundled rules with a temporary configuration
and empty ignore file. It ignores repository and environment scanner settings,
baselines, and inline allow comments. Raw findings and diagnostics stay private.
The gate checks the pinned scanner's private diagnostics for Git subprocess
failures, even if the scanner itself exits zero.
Inspect findings locally in an approved terminal.

For an exit 1, use the logged SHA range in a private terminal with the approved
Gitleaks installation. Run `gitleaks git --redact=100 --platform none
--ignore-gitleaks-allow --log-opts '<range> --diff-merges=separate --text'`.
Keep the redacted result private and use the commit, file, line and rule ID to
locate the finding. Repository ignore rules may affect this diagnostic command.

GitGuardian App/server-side checks, CI secret scans, branch protection,
and existing approval controls remain required and unchanged. Local scanning adds
an earlier gate; it does not replace them. Existing offline CI entry points remain
offline; agent guidance requires this additional gate. Use the local wrapper where
one is documented; otherwise invoke the Python command explicitly.

Tool executables must resolve outside the checkout through absolute PATH entries.
The gate rejects checkout-owned tools and Windows implicit current-directory
lookup; use an approved user-managed tool environment outside the repository.
Follow this repository's higher Python minimum when applicable.

Always invoke the gate with Python isolated mode (`-I`); an unisolated CLI
returns exit 21 before importing the rest of the gate. Ambient Git location
overrides and Python import/home overrides are removed. Scanner processes run
from a temporary directory with Git explicitly pinned to the intended worktree.
Tool lookup excludes this repository and its linked worktrees, while approved
external installations may be Git-managed. Standard `.git`, submodule and linked-worktree
layouts are supported; unsupported metadata layouts block with exit 20.
For an unsupported ref spelling, resolve and pass its full commit SHA.

For submodules, tool lookup also excludes the enclosing checkout that owns its
Git metadata. The scan remains pinned to the submodule worktree and commits.

Metadata reads are bounded and confined to Git administrative directories;
symlinks escaping those directories block. PR mode rechecks its selected base
after scanning. This narrows the race window; rerun against the exact current
destination before publication, with server checks as the backstop.

Inherited `GIT_EXEC_PATH` is removed from Git and scanner children so it cannot
select a checkout-owned transport helper. Native `pre-push` targets, where
present, consume the complete four-column Git ref-update stream on standard
input. No input returns SKIPPED (exit 10) and blocks publication.

Relative worktree registration pointers resolve against their own directory.
Tool exclusion includes linked worktrees of the enclosing metadata owner for
submodules. Metadata symlink loops return BASE_ERROR (exit 20). Git and scanner
children discard GIT_EXEC_PATH, GIT_SSH and GIT_SSH_COMMAND overrides and Python
startup variables; native SSH agent/config authentication is retained.

Explicit `--base` accepts only a fully qualified ref (for example,
`refs/remotes/origin/main`) or a full commit SHA. Short names such as
`origin/main` block with exit 20 because a local branch can shadow them.
Unsupported metadata path encodings also block with BASE_ERROR (exit 20).

Git and scanner subprocesses do not receive GitGuardian credentials or Gitleaks
configuration variables. The scanner runs from a private temporary directory so
Gitleaks cannot load a candidate checkout's ignore file.
The scanner receives only the approved Git executable's directory on PATH.
Git transport is disabled during local history reads, including lazy fetching
from partial clones. Fetch missing objects explicitly before retrying.
Git trace and executable proxy overrides are removed. Existing native Git
configuration and credential helpers remain trusted prerequisites. Explicit
global/system config selectors must resolve to approved absolute paths outside
this checkout and its related worktrees; unsafe selectors block without falling
back to another credential context. This gate is not an operating-system sandbox.

Metadata reads reject non-regular records, NUL path bytes and missing registered
worktree pointers. The opener is nonblocking where supported and validates its
descriptor. Grafts symlinks are confined to Git metadata. An empty explicit base
blocks rather than selecting a different destination.

Askpass selectors follow the same external absolute-path rule as explicit Git
configuration selectors; unsafe values block without changing authentication
contexts. Native approved external askpass programs remain available. Git metadata
symlinks, malformed registrations and unreadable registries block. Metadata opens
use O_NOFOLLOW where supported; platforms without it retain pre-open confinement
and descriptor checks. Concurrent replacement of parent directories is outside
the gate isolation guarantee.

The Python interpreter is a trusted bootstrap prerequisite. Use an approved
installation outside all repository checkouts. On Windows, use its absolute path
for direct invocations (for example, `& "$env:MTG_SECRET_GATE_PYTHON" -I scripts/secret_gate.py --base refs/remotes/origin/main`).
Set that variable to the existing approved installation; it is not a credential.

Tool association follows commondir for both Git-file and directory metadata.
Inaccessible PATH candidates are excluded using explicit lstat calls, including
on Python versions whose type predicates suppress permission errors.

Approved installation trust boundary: tool ownership checks do not establish
executable provenance. Supply approved external installations through the trusted
caller PATH, never checkout-provided environment values. If both a checkout
marker and its registration are removed or rewritten, the gate cannot reconstruct
that former ownership from an ordinary directory. Tampering with approved tool
installations or their caller environment is outside this gate guarantee.
Obsolete shared worktree registrations are left untouched.

An explicitly empty GIT_ASKPASS is preserved as native Git's helper-disable
value; it is never removed to select a different credential context. An empty
SSH_ASKPASS still blocks with exit 20 under this gate's explicit SSH-selector
contract. Other explicit selectors require approved external absolute
paths. Do not alter authentication selectors merely to obtain a clean scan.
