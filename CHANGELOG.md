# Changelog

All notable changes to this collection will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- CI: an `argument_specs drift check` job (`.github/scripts/check_argument_specs.py`, the same script as danmwallace.podman) fails when a `meta/argument_specs.yml` default differs from `defaults/main.yml`. Renovate now bumps the annotated pin in both files in the same PR, so its PRs pass the check.

### Fixed

- `argument_specs` defaults match `defaults/main.yml` again. They still said hermes-agent `v0.23.3` (`hermes`, `hermes_gateway`, `hermes_native`; the roles install `v1.0.8`), Claude Code `2.1.329` (`claude_code`; installs `2.1.353`), `nousresearch/hermes-agent` without `docker.io/` (`hermes`, `hermes_gateway`) and `proxy_network` for `hermes_traefik_network` (`hermes`; it is `systemd-proxy_network`). The READMEs had the same stale values; for version pins they now point to `defaults/main.yml`. Documentation only: no default changed, so hosts see no change.

## [1.20.0] - 2026-12-24

### Added

- CI: a `molecule` job runs the roles' molecule scenarios on every push to `main` and every PR, one matrix entry per `roles/<role>/molecule/<scenario>` with `fail-fast` off. A PR runs only the scenarios of roles it touches (and of roles that call a touched role by FQCN); changes to `galaxy.yml`, `plugins/`, `.config/molecule/`, the workflow or `.github/scripts/molecule_matrix.py` run them all. Podman runs rootful and without AppArmor confinement on the runner (the Fedora dev hosts have none either), since the Quadlet scenarios run Podman inside privileged systemd containers. Until now molecule only ran locally.
- `hermes`: `hermes_cron_jobs` declares Hermes cron jobs in the inventory (name, schedule, prompt, script, `no_agent`, deliver, skills, model, provider, workdir, enabled), and `hermes_cron_scripts` ships the scripts they run into `{{ hermes_data_dir }}/scripts/` (`hermes_uid:hermes_gid`, `0750`). Until now a job made by hand lived only in the data volume's `cron/jobs.json`, so rebuilding ai01 from an empty data directory would have dropped its Morning Briefing and Google auth watchdog. Jobs are matched by name: a missing one is created, a differing one is edited in place (id, run history and unmanaged fields kept), a matching one is left alone, so a second run reports no change. Writes go through `hermes cron create/edit/pause/resume/remove` run in the container as the `hermes` user (a root-run CLI would leave `jobs.json` root-owned); the current jobs are read from `cron/jobs.json`, since `hermes cron list` has no machine-readable output. Jobs not declared, such as ones made from chat, are left alone unless `hermes_cron_jobs_prune: true`. Fields the CLI can't set (`enabled_toolsets`) are not managed. The work is done by a new module, `danmwallace.hermes.hermes_cron`, which reads and writes below the agent-owned data directory only relative to open directories with `O_NOFOLLOW`, so a planted symlink can't redirect a root read or write.
- A new Molecule scenario, `upstream`, runs the real image (the role default, or `HERMES_UPSTREAM_TAG`) in the role's Quadlet unit on a fresh volume. It checks the gateway fix below, and creates, re-runs, edits, pauses and prunes cron jobs through the real CLI. It streams the 4 GB image from the owner's Podman store into the instance, so it is local only.

### Fixed

- `hermes` (quadlet mode): the gateway, and with it the API server and the cron scheduler, starts on the first boot of a fresh data volume. The image registers the gateway on an empty volume but leaves it down until the state it remembers in `gateway_state.json` says running, so a rebuilt host came up with the dashboard and no API (reproduced on hypr-test with v0.23.6: `prior_state=None action=registered`, `down (not started yet)`, nothing on 8642). v1.0.8 boots the same way, but its interactive `hermes` process happens to start the gateway a few seconds later. The unit now sets the image's `HERMES_GATEWAY_BOOTSTRAP_STATE=running` (`hermes_gateway_start_on_first_boot`, default `true`), which seeds that file only when it doesn't exist. A volume that already has one follows it: ai01's says `running`, and one gateway runs. A gateway stopped on purpose isn't started again by the reconciler. Verified on v0.23.6 and v1.0.8. With the setting off, the new scenario fails on v0.23.6. The unit change restarts hermes once on existing hosts.
- Molecule: `hermes_gateway` verify reads the expected `model.default` from `hermes_default_model` in the role defaults instead of asserting `claude-sonnet-4-6`, so changing the default model no longer breaks verify.
- Molecule: the `hermes_native` `profiles` scenario runs the `dependency` step, so it tests the working tree. Without it the collection under test was never installed into the scenario's `ANSIBLE_HOME`, and converge silently used whatever `danmwallace.hermes` was installed in `~/.ansible/collections` (1.14.0 on the dev host). CI, which has no such copy, failed to find the role.

## [1.19.1] - 2026-12-24

### Fixed

- `hermes`: the data directory (`hermes_data_dir`, `/opt/hermes/data`) is declared `0700`, not `0750`. The image's entrypoint chmods it to `0700` on every container start (ai01: `700 10000:10000`), so every run after a restart reported a change, the same flip `hermes_native` fixed for its profile directories in 1.10.1. The quadlet stand-in now chowns and chmods its data directory on start as the entrypoint does, so the `quadlet` and `fence` idempotence steps catch a mismatch; the `default` scenario expects `0700`.

## [1.19.0] - 2026-12-23

### Added

- `hermes` (quadlet mode): `hermes_network_fence_enabled` (default `false`) fences the container off from the LAN. It gets its own network (`hermes.network`, shared only with Traefik, fixed address, IPv6 off), and host nftables tables of its own (`inet` and `bridge` `hermes_fence`) let it start connections only to public IPv4 addresses and to DNS on the network gateway. That rules out the host's own ports and any private, link-local, CGNAT or metadata address, and rules out connecting to Traefik directly to reach other routed sites. `hermes-fence.service` loads the rules and `hermes.service` requires it; `hermes-fence-check.timer` stops hermes within a minute if a table disappears. Turning it off moves hermes back and removes the units, tables and network. Traefik joins with `traefik_extra_networks` in danmwallace.podman 0.9.0. The new `fence` scenario tests the rules from inside the real units, with a Traefik stand-in and a fake LAN host.
- The quadlet stand-in also answers on the API port, so the fence scenario can probe it.

## [1.18.1] - 2026-12-23

### Security

- `hermes` (quadlet mode): the dashboard password, API server key, Anthropic and OpenAI keys and Discord bot token reach the container as Podman secrets (`Secret=<name>,type=env,target=<VAR>`, created with `containers.podman.podman_secret`, `no_log`) instead of `Environment=` lines. `/etc/containers/systemd/hermes.container` is mode 0644 and systemd's generated service under `/run/systemd/generator/` is world-readable too, so every local user could read them (seen on ai01, 2026-11-06). A changed value recreates its secret and restarts hermes once. `docker-compose.yml` is no longer rendered in quadlet mode, and one left by an older version is removed: nothing reads it there and it held every secret. The `quadlet` scenario checks that no secret value is in the unit or the generated service, that `API_SERVER_KEY` (held only by its secret) reaches the process, that rotating it restarts hermes exactly once, and that a stale compose file is removed. Its stand-in image now builds with `TMPDIR` on the storage volume, since nested Podman can't mount buildah's context overlay on the instance's overlay root.
- `hermes_gateway` (quadlet mode): the same for the gateway unit (`hermes-gateway-anthropic-api-key`, `hermes-gateway-api-server-key`, `hermes-gateway-discord-bot-token`); `hermes_gateway_container_state: absent` removes them. The `default` scenario renders the unit with the role's defaults and checks it holds no secret value.

## [1.18.0] - 2026-12-23

### Added

- `hermes_native`: `hermes_native_history_enabled` (default off) keeps a git history of the agent's memory and skills. A root-run `hermes-history.timer` (every 15 minutes, `hermes_native_history_on_calendar`) copies `memories/` and `skills/` of the default profile and every profile on disk into a root-owned scratch tree and commits that into `hermes_native_history_dir` (`/var/lib/hermes-history`, root 0700). git never runs over the agent's own files, and the copy leaves out every `.git`, so a repository the agent makes inside `skills/` can neither hide its files behind a commit id nor have its config read by a root git (an empty one would otherwise have stopped every snapshot). The agent can't read or rewrite the history. Paths go in with `--force` so an ignore file the agent plants can't hide one; symlinks stay links and a symlinked profile folder is skipped; lock files, `__pycache__`, `skills/.usage.json` (rewritten on every skill use) and `skills/.curator_backups/` (the curator's own tarballs) are left out. The unit keeps only `CAP_DAC_READ_SEARCH`, with `ProtectSystem=strict` and only the repository writable. `tar` joins the role's packages. The `profiles` Molecule scenario covers the first snapshot, an unchanged run adding no commit, a change and a removal landing as one commit, the planted symlink, ignore file and nested repository (its files recorded, its config's hook never run), and the agent being unable to list the repository; it also gains a `check` step, which caught the timer task failing on a first `--check`.

## [1.17.1] - 2026-12-22

### Fixed

- `hermes_native`: strips `API_SERVER_*` lines from the hermes user's `~/.env`. Hermes loads that file too and its values win over `/etc/hermes-agent/env`, so on ai-master (2026-11-14) a stale `API_SERVER_KEY` there kept the old key working after a rotation, without any sign. The rest of `~/.env` is kept; the edit runs as the hermes user (a planted symlink can't redirect a root write) and restarts the agent when it changes. The `profiles` Molecule scenario plants stale lines and checks they're gone.

### Changed

- hermes-agent v1.0.5 → v1.0.8 (#81): `hermes_native_repo_version`, `hermes_image_tag` and `hermes_gateway_image_tag`. Verified in `hermes_native` on hypr-test (Fedora 45) together with the fix above: both services active, the API answers the configured key and refuses a stale one, and a second run changes nothing. The container roles were not run against v1.0.8.
- `claude_code`: Claude Code 2.1.348 → 2.1.353 (#80).
- CI: `actions/setup-python` v7 (#74).

## [1.17.0] - 2026-12-21

### Changed

- hermes-agent v0.23.3 → v1.0.5, its first major release (#69, #70, #71, #77). `hermes_native_repo_version`, `hermes_image_tag` and `hermes_gateway_image_tag` now default to `v1.0.5`. v1.0.1 fixes a High dashboard advisory (GHSA-jhq9-2fj9-wjvq). `requires-python` is unchanged (`>=3.11,<3.15`), so `hermes_native_python_version` stays `3.14`. Upstream now runs dashboard and `hermes serve` chats in the profile's gateway by default (`dashboard.sessions: gateway`; `legacy` restores the old mode). Verified in `hermes_native` on hypr-test (Fedora 45): both services started and the dashboard answered once its first-start web UI build finished. The container roles (`hermes`, `hermes_gateway`) were not run against v1.0.5 before this release.
- `claude_code`: Claude Code 2.1.337 → 2.1.348 (#66, #76).
- CI and the release workflow run on Python 3.15 (#72), and the Molecule scenarios use Fedora 45 (#78).

### Fixed

- `hermes_native`: rebuilds the venv when its interpreter no longer exists, not only when `pyvenv.cfg` names a different Python. Fedora 45 (atomic-hyprland, 2026-12-21) removed the system `python3.14` the venvs were built on, which left `venv/bin/python` dangling while `pyvenv.cfg` still said 3.14, so `hermes-agent` and `hermes-dashboard` failed to exec (203/EXEC) and the role kept the broken venv. The rebuilt venv uses a uv-managed CPython 3.14 in the hermes user's home, so later OS Python changes don't break it. Verified on hypr-test: the venv was rebuilt, both services came up, and a second run reported no changes.

## [1.16.1] - 2026-11-30

### Fixed

- `hermes`: a change to `data/.env` now restarts hermes in `quadlet` mode (#63). It notified only the compose handler, so on a Quadlet host such as ai01 a rotated key or a new `hermes_terminal_env` was written but hermes kept running with the old environment. `data/.env`, `config.yaml` and the Quadlet unit now notify one `Restart hermes` topic, served by the compose handler in `docker` mode and `systemctl restart hermes.service` in `quadlet` mode, so a run that changes several of them restarts hermes once. A new `quadlet` Molecule scenario runs the unit under systemd and checks this.
- `hermes`: in `quadlet` mode the first deploy no longer starts hermes twice. The restart handler is skipped when the enable-and-start task has just started the service, since that start already read every file the run wrote.

## [1.16.0] - 2026-11-27

### Added

- `hermes`: `hermes_terminal_env` writes `TERMINAL_ENV` to `data/.env` (#57). The setup wizard records the terminal backend there, and the role renders the whole file, so on ai01 a real run would have stripped the line and restarted Hermes. Unset, the default, leaves the line out, so the file is unchanged on hosts that don't set it.
- `hermes`: merges `hermes_default_model` and `hermes_config_extra` into the live `config.yaml` and restarts Hermes when that changes (#58). This is `hermes_gateway`'s merge with the same variable names and semantics: a recursive merge that keeps every key Hermes wrote, drops the legacy `model.model` key, and writes the file only when the merged mapping differs. ai01's host_vars work unchanged, so `hermes_gateway` can be dropped from its playbook. Both default to `{}`, which leaves the file alone; `hermes_gateway` defaulted `hermes_default_model` to `claude-sonnet-4-6`, so a host that relied on that default must now set it. The Discord keys `hermes_gateway` wrote under `gateway.platforms.discord` are not ported; this role configures Discord through the container environment.

### Fixed

- `hermes`: the `Restart hermes service` handler runs only in `quadlet` mode, so tasks shared by both modes can notify it.

### Changed

- `hermes_gateway` (retired): `hermes_gateway_image_tag` `v0.23.0` → `v0.23.3`, so it matches `hermes` (#23).
- `hermes`: `hermes_image_tag` `v0.23.0` → `v0.23.3`, the latest upstream release and the current Docker Hub `stable` tag (#23). v0.23.2 fixes GHSA-p22p-9ph6-gmrh (CVE-2026-130164).
- `hermes_native`: `hermes_native_repo_version` `v0.23.1` → `v0.23.3`, the latest upstream release (#24). `requires-python` (`>=3.11,<3.15`, 3.14 only) and the `all`/`discord` extras are unchanged since v0.23.1, so `hermes_native_python_version` and `hermes_native_uv_extras` stay as they are.
- `claude_code`: `claude_code_version` `2.1.259` → `2.1.329`, the current npm release (#24). The README table, which said the default was `latest`, is corrected.

## [1.15.0] - 2026-11-20

### Added

- `hermes_native`: `hermes_native_git_signing_key` turns on SSH commit and tag signing for the hermes user (`gpg.format ssh`, `user.signingkey`, `commit.gpgsign`, `tag.gpgsign`). Empty, the default, leaves signing off; clearing it unsets the keys.

### Fixed

- `hermes_native`: after `gh` logs in with `hermes_native_gh_token`, every other github.com account it holds is logged out. Logging in with a token for a different account (moving the agent from a personal token to a machine account) used to leave the old token in `hosts.yml` as an inactive account the agent could switch back to.

### Changed

- `hermes_native`: `hermes_native_gh_token` is documented as any GitHub token, not only a fine-grained PAT. A machine account needs a classic PAT, because fine-grained tokens can't target repos owned by another personal account.

## [1.14.0] - 2026-11-16

### Fixed

- `hermes_gateway`: `config.yaml` is merged into the live file instead of rendered from a template, as `hermes_native` already does.
  - The template threw away every key Hermes writes itself on each run. On ai01 that meant `_config_version` (which makes Hermes re-run every config migration on the next start) and `gateway.multiplex_profiles`.
  - The role now owns `model`, `gateway.platforms.discord` (when a profile has a Discord gateway) and `hermes_config_extra`, and keeps everything else.
  - The file is written only when the merged mapping differs from what's on disk. A debug task names the top-level keys that change, because `no_log` hides the diff.
  - `model` is written as `model.default`. The legacy `model.model` key the template wrote is removed, because Hermes reads it in preference to `model.default`.
  - The Discord token, `extra.allow_from` and `extra.allow_admin_from` are fully Ansible-owned. They're stripped from the live file before the merge, so emptying `allowed_users` or `admin_users`, or removing the Discord gateway from every profile, takes them off the host. A recursive merge on its own would leave a revoked user's access in place. Other keys Hermes writes under `gateway.platforms.discord`, such as a home channel, are kept.
- `hermes_gateway`: the profile directories and `SOUL.md` are owned by the container's `hermes_uid:hermes_gid` (new defaults, 10000, matching the `hermes` role), not `ansible:<hermes_gateway_deploy_group>`. The container's entrypoint chowns them back on every start, so every run reported a change, and the agent couldn't write to its profile folder until the next restart.

### Changed

- `hermes_gateway`: `hermes_gateway_deploy_group` is no longer used. It's kept so existing inventories still validate. `templates/config.yaml.j2` is removed.

## [1.13.0] - 2026-11-16

### Changed

- `hermes_native`: `hermes_native_approvals_mode` now defaults to `smart` (was `manual`). The guardian model approves low-risk flagged commands and escalates the rest. A host that wants every flagged command asked about sets `manual`.
- `hermes_native`: `hermes_native_repo_version` now defaults to `v0.23.1` (was `v0.23.0`). Same Python (3.14) and extras. v0.23.0 silently falls back to the plugin catalog it shipped with, so installs miss newer plugins and removals.
- `hermes_native`: `hermes_native_dashboard_insecure` now defaults to `false`. `--insecure` has been a no-op since Hermes' June 2026 hardening: a non-loopback bind always requires auth.

### Added

- `hermes_native`: the role refuses any approvals setting that Hermes would silently misread. It checks the role vars, `approvals` in `hermes_native_config_extra`, and each profile's `config.approvals`.
  - `mode` must be the string `manual`, `smart` or `off`. A bare YAML `off` is boolean false, which Hermes reads as off without warning; four hand-made profiles once ran with approvals off that way.
  - `cron_mode` must be `deny`, `approve` or `allow`. Hermes reads anything else, such as `auto`, as `deny`.
  - Only the mode values are collected, so a failure can't print a profile key.
- `hermes_native`: `argument_specs` entries for `hermes_native_approvals_mode` and `hermes_native_approvals_cron_mode`, with choices.

### Security

- `hermes_native`: the Discord `token`, `extra.allow_from` and `extra.allow_admin_from` in `config.yaml` are now owned outright by Ansible. They're stripped from the live file before the merge.
  - Before this, clearing `hermes_native_discord_bot_token` skipped the Discord block entirely, so the old token and allow lists stayed on the host and revoking access failed open.
  - Other keys Hermes writes under `gateway.platforms.discord`, such as the `/sethome` channel, are kept.
  - Same fix as `hermes_gateway` in #50.

### Fixed

- `hermes_native` README: `cron_mode` no longer lists `auto` as a valid value.

## [1.12.1] - 2026-11-16

### Fixed

- `mcp_servers`: after a registry change, the role starts `hypr-mcp-sync.service` as the user (`--no-block`, once per role run). The path unit's trigger could be lost while an earlier sync ran, which left a new server unregistered, and its ask rules unwritten, until the next login (#47).

## [1.12.0] - 2026-11-16

### Added

- `mcp_servers`: `ask_every_time`, the registry's `askEveryTime` (needs atomic-hyprland with that key): tools that need approval on every call, never "always allow". The list is written root-owned to `/etc/atomic-hyprland/mcp.d/<name>.json` (a list-only machine-layer file), not to the user's entry, so the user account can't drop it; it's removed when the field goes. Refused on `claude_cli` hosts, and alongside `read_only_tools` for the same tool.

## [1.11.1] - 2026-11-15

### Security

- `hermes_native` profiles: the profile folder and `config.yaml` tasks now run as `hermes_native_user`, as the `.env` task already did.
  - Before, root created and chowned `~/profiles/<name>`. If the agent had replaced that folder with a symlink to a root-owned folder, the next play run handed that folder to the agent.
  - Molecule plants such a symlink. Before the fix the folder became `hermes`-owned; now it's untouched.

### Changed

- README: how to revoke a profile key (removing `api_server_key` from the inventory leaves the line in place) and what rotation does to existing runs.

## [1.11.0] - 2026-11-15

### Added

- `hermes_native`: `hermes_native_profiles[].api_server_key`, a profile's own API key.
  - It's written as the `API_SERVER_KEY` line of `~/profiles/<name>/.env` (mode 0600, `no_log`). Other lines in that file are kept.
  - Hermes v0.23 accepts the key only on `/p/<name>/`, so a client can hold a dedicated, revocable key for one profile.
  - Keys under 16 characters are refused, without showing the key.
  - The `.env` is written as `hermes_native_user`, not root, so a symlink the agent plants there can't send a root write (and a chown) to another file. The other profile loops never see the key.
  - `hermes_native_profiles` is now declared in `argument_specs.yml`.
  - New molecule scenario `profiles`.

## [1.10.1] - 2026-11-14

### Fixed

- `mcp_servers`: plain `headers` whose name usually carries a credential
  (`Authorization`, `Proxy-Authorization`, `Cookie`, or one containing `token`, `secret`,
  `key`, `auth` or `pass`) are refused with a pointer to `header_secrets`. Before, such a
  value was written to the registry file at 0644 and synced into `~/.claude.json`.
- `hermes_native`: profile directories are declared `0700`, the mode Hermes itself
  sets on every start; with `0750` the task reported changed on each run.

## [1.10.0] - 2026-11-14

### Added

- `mcp_servers`: `url` servers (with `type`, `headers` and `header_secrets`) in
  registry mode. Each header secret is stored as the credential
  `<name>-hdr-<header>` and referenced as `{"credential": ...}`, which
  atomic-hyprland's `hypr-mcp headers` resolves at connect time, so no client
  config holds it. Needs an atomic-hyprland image with `hypr-mcp headers`.
- `mcp_servers`: `deny_tools` and `tool_notes`, written as the registry's
  `denyTools` and `toolNotes`. `url` servers and `deny_tools` are refused on a
  `claude_cli` host, before anything is written.
- `mcp_servers`: `github_release: {repo, version, asset, sha256, member}`
  installs `command` (in `/usr/local/bin`; `/var/usrlocal` on bootc) from a
  release asset checked against its sha256. Downloads are kept by server,
  version and sha256, so a new pin always unpacks fresh. New variables
  `mcp_servers_github_url` and `mcp_servers_download_dir`.
- `mcp_servers`: `uv_tool: {source, version}` runs `uv tool install` from a
  pinned git ref as the user, again only when the ref changes or the script is
  missing. New variable `mcp_servers_uv_bin`.
- `mcp_servers`: `meta/argument_specs.yml`, and one check per rule with its own
  message (exactly one of command or url; url-only keys; header names; no tool
  both read-only and denied; a 64-hex sha256 and a `/usr/local/bin` command for
  `github_release`). The molecule scenario covers each refusal, a local
  release (including a wrong sha256 and a re-pin under the same tag), and a
  local uv tool; it now needs network.

## [1.9.0] - 2026-11-12

### Added

- `mcp_servers`: per-machine MCP servers from one `mcp_servers_list`. On
  atomic-hyprland (`/run/ostree-booted` and `hypr-mcp` present) each server is
  a drop-in in `~/.config/atomic-hyprland/mcp.d/`; anywhere else it is
  registered with `claude mcp add-json -s user` behind a generated launcher.
  Secrets are stored only as `systemd-creds --user` credentials, encrypted and
  checked as the user (never as root; a symlink at the credential path is
  refused) and rewritten only when the value changes. A host that moves to
  atomic-hyprland needs only the play run again: the `claude_cli` registration
  and launcher are retired. Works in check mode on a fresh host; no secret
  reaches the output at any verbosity (`tests/check-verbose-log.sh`). Covered
  by a molecule scenario.

## [1.8.3] - 2026-11-12

### Fixed

- `hermes_native`: the SELinux relabel step no longer fails on a fresh host
  whose venv uses the system Python: `~/.local/share/uv/python` exists only when
  uv downloaded its own Python, so it is relabelled only if present (found on the
  ThinkPad T430, atomic-hyprland, 2026-11-12).

## [1.8.2] - 2026-11-07

### Added

- `hermes_native`: `hermes_native_uv_extras` (default `[all, discord]`), the extras
  passed to `uv sync`. The synced list is recorded in `venv/.ansible-uv-extras`
  and a change re-runs the sync.
- `hermes_native`: `libatomic` in the system packages; the node that Hermes'
  runtime manager (pm, v0.23.0+) stages under `~/tools` links it and the agent
  otherwise tries `sudo dnf install libatomic` on every start.

### Fixed

- `hermes_native`: hermes-agent v0.23.0 dropped the messaging platforms from the
  `all` extra, so `uv sync --extra all` removed `discord.py` and the Discord
  adapter failed with "requirements not met" after the upgrade.

## [1.8.1] - 2026-11-07

### Added

- `hermes_native`: `hermes_native_python_version` (default `"3.14"`), the Python the
  venv is built with.

### Fixed

- `hermes_native`: the venv was pinned to Python 3.11 and never revisited, so
  upgrading to v0.23.0 (whose `uv.lock` only supports Python 3.14) failed in
  `uv sync --frozen` with "The current Python platform is not compatible with the
  lockfile's supported environments". The role now reads the venv's `pyvenv.cfg`,
  removes and recreates the venv when its Python differs from
  `hermes_native_python_version`, and runs `uv sync` whenever the venv was
  (re)created, not only when the source changed.

## [1.8.0] - 2026-11-07

### Added

- `hermes_native`: `hermes_native_config_extra`, a mapping merged on top of the
  role-managed `config.yaml` keys (for a `moa` preset, `max_concurrent_sessions`
  and the like), mirroring `hermes_config_extra` in `hermes_gateway`.

### Changed

- `hermes_native`: `~/config.yaml` and the `~/profiles/<name>/config.yaml` files
  are no longer rendered from templates. The role reads the live file, merges
  the Ansible-owned keys into it (`model`, `approvals`, `platforms.api_server`,
  `gateway.platforms.discord`, `hermes_native_config_extra`; the declared
  mapping for profiles) and writes it back only when the merged mapping
  differs. Keys Hermes writes itself (`_config_version`, the `/sethome`
  channel, `model.options`, onboarding flags) therefore survive a play run,
  and a run after Hermes reformatted the file reports no change. The model is
  written as `model.default` (the key Hermes writes) and the legacy
  `model.model` key is dropped on the first run, since Hermes prefers it and it
  would otherwise pin the old model. `approvals.mode` is now quoted, so `off`
  reaches Hermes as the string it expects rather than YAML `false`.
- `hermes_native`: `hermes-agent.service` sets `TimeoutStopSec=90` so Hermes
  can drain cron and chat turns on stop (it warned about the 45s default).

### Fixed

- `hermes_native`: check mode no longer fails in the SELinux tasks; the
  read-only `readlink` command now runs in check mode so the facts it feeds
  exist.

## [1.7.0] - 2026-11-06

### Added

- `hermes_native`: `hermes_native_api_server_traefik_enabled` and
  `hermes_native_api_server_traefik_hostname` write a Traefik file-provider
  route (`conf.d/hermes-api.yml`) for the native agent's OpenAI-compatible API
  server, the same way the dashboard route works. The role asserts that
  `hermes_native_api_server_host` is not loopback, since Traefik reaches the
  host process through `host.containers.internal`.
- `hermes_gateway`: `hermes_gateway_container_state` (`present`/`absent`,
  quadlet mode only). `absent` stops and removes the `hermes-gateway`
  container and its Quadlet unit while still rendering `config.yaml`,
  profiles and `SOUL.md` for the `hermes` role's container, so a host can
  retire the gateway container once another process owns Discord and the
  API.

### Changed

- `hermes_gateway`: in quadlet mode a change to `config.yaml` or any
  `SOUL.md` now also restarts `<hermes_container_name>.service`, so the
  `hermes` role's container picks up the new config. Hosts without that unit
  are tolerated.

## [1.6.0] - 2026-11-06

### Changed

- Default Hermes versions moved to upstream `v0.23.0`: `hermes_image_tag` and
  `hermes_gateway_image_tag` (were `v2026.7.1`) and
  `hermes_native_repo_version` (was `v2026.8.31`). Upstream switched from
  date-based to semver tags after `v2026.9.24`; the old tags still exist.
  **Upgrade note:** a host that does not set these variables will pull the new
  image, or check out and rebuild the native agent, on its next run. Set them
  in inventory first to stay on the current version.

### Fixed

- `argument_specs` and READMEs stated `latest` (and `main`) as the defaults
  for the three version variables while `defaults/main.yml` pinned a release;
  all three now agree.

## [1.5.0] - 2026-11-06

### Added

- `hermes`: optional Discord ownership for the main container via
  `hermes_discord_bot_token`, `hermes_discord_allowed_users` and
  `hermes_discord_allowed_channels` (rendered as `DISCORD_*` environment
  variables in both the Quadlet unit and the compose file). The role asserts
  an allowlist whenever a token is set. Use this instead of a `hermes_gateway`
  Discord gateway when the main container owns scheduled jobs: since
  v2026.9.x a cron job that delivers to Discord is blocked ("no gateway
  credentials configured") unless the process running it holds the token.

### Changed

- READMEs: document that a Discord bot token must be given to exactly one
  process. Two processes with the same token both receive and answer every
  message.

## [1.4.3] - 2026-10-04

### Fixed

- `hermes_native`: the SELinux labelling now follows `hermes_native_install_dir`
  instead of a hardcoded `~/hermes-agent`, so an overridden install directory
  no longer reintroduces the `203/EXEC` failure.

## [1.4.2] - 2026-10-04

### Fixed

- `hermes_native`: the `restorecon` task reported changed on every run because
  `restorecon -v` also lists files it leaves alone ("customized by admin");
  it now reports changed only when a file was actually relabeled.

## [1.4.1] - 2026-10-04

### Fixed

- `hermes_native`: the agent and dashboard units failed with `203/EXEC` under
  SELinux enforcing because systemd (`init_t`) may not execute `user_home_t`
  files. The role now sets `bin_t` file contexts for the venv entry points and
  uv's Python (resolving `/home` to its real path for bootc hosts) and runs
  `restorecon`. Previously only hosts labelled by hand worked.
- `hermes_native`: `uv sync --frozen` so the lockfile is never rewritten; the
  clone (`force: true`) and the sync no longer report changed on every run.

## [1.4.0] - 2026-10-04

### Added

- `hermes_native` and `claude_code` skip their dnf and yum-repo tasks on
  bootc/rpm-ostree hosts (`/run/ostree-booted`), where `/usr` is read-only and
  the image carries the packages. New molecule scenario `ostree` for
  `hermes_native` proves nothing is installed in that mode.

## [1.3.3] - 2026-09-12

### Fixed

- Removed two internal session-note files under `.superpowers/` that were committed by
  mistake with 1.3.2. They held no credentials. The directory is now in `.gitignore`.
- `build_ignore` excludes local-only paths (`.ansible`, `.claude`, `.superpowers`, `.venv`,
  `dist`, `*.tar.gz`), so a manual build from a working checkout cannot ship them.
- 1.3.2 was tagged but never published to Galaxy: its release run failed on a stale
  `GALAXY_API_KEY`. 1.3.3 carries the same bind-address fix without the stray files.

## [1.3.2] - 2026-09-12

### Fixed

- `hermes`, `hermes_gateway`: bind the dashboard and API server to `0.0.0.0` inside the
  container again. 1.3.0 changed these defaults (`hermes_dashboard_host`,
  `hermes_api_server_host`, `hermes_gateway_api_server_host`) to `127.0.0.1`, which is
  the container's own loopback: Traefik, a separate container on the Podman network,
  got connection refused and served 502. Running containers kept their old settings
  until their next restart, so the break surfaced later (ai-master gateway on
  2026-09-04, ai01 dashboard and API on 2026-09-12). No host ports are published, and
  upstream requires auth on any non-loopback bind. `hermes_native` keeps its
  `127.0.0.1` defaults, which are correct for a process on the host.

## [1.2.7] - 2026-07-29

### Added

- `hermes_gateway`: `hermes_gateway_discord_allowed_users`,
  `hermes_gateway_discord_allowed_channels`, and `hermes_gateway_discord_admin_users`
  variables — passed as `DISCORD_ALLOWED_USERS`, `DISCORD_ALLOWED_CHANNELS`, and
  `DISCORD_ADMIN_USERS` env vars to the gateway container (same env-var-first approach
  used by `hermes_native` since v1.2.3 to avoid config.yaml translation bugs).

### Fixed

- `hermes_gateway`: removed hardcoded `GATEWAY_ALLOW_ALL_USERS=true` from the Quadlet
  container unit — replaced with scoped Discord env vars derived from `hermes_profiles`
  gateway dict and the new `hermes_gateway_discord_*` variables.
- `hermes_gateway`: `argument_specs.yml` `hermes_gateway_port` default corrected from
  `3000` to `8642` to match `defaults/main.yml`.

## [1.2.6] - 2026-07-02

### Fixed

- `claude_code`: add missing `README.md` (Galaxy import requirement)

## [1.2.5] - 2026-07-02

### Changed

- `hermes`: pin `hermes_image_tag` from `latest` to `v2026.7.1` (date-based versioning)
- `hermes_gateway`: pin `hermes_gateway_image_tag` from `latest` to `v2026.7.1`

## [1.2.4] - 2026-06-30

### Added

- `claude_code`: new role — installs Claude Code CLI for the `hermes` user and
  writes a `settings.json` scoping it to Hermes orchestration context.
- `hermes_native`: profile provisioning support (`tasks/profiles.yml`,
  `templates/profile_config.yaml.j2`) — idempotently renders per-profile
  `config.yaml` files under `HERMES_HOME`.

## [1.2.3] - 2026-06-30

### Added

- `hermes_native`: Discord gateway support — `DISCORD_BOT_TOKEN` and
  `DISCORD_ALLOWED_USERS` written to the systemd env file when
  `hermes_native_discord_bot_token` is set (direct env-var approach bypasses
  a YAML-to-env translation bug in the gateway's `_apply_yaml_config` hook).
- `hermes_native`: `gateway.platforms.discord` block written to `config.yaml`
  with `token`, `require_mention`, and YAML-list `allow_from` / `allow_admin_from`.
- `hermes_native`: `hermes_native_discord_bot_token`, `hermes_native_discord_allowed_users`,
  `hermes_native_discord_admin_users`, and `hermes_native_discord_require_mention`
  variables (default: `require_mention: true`).
- `hermes_native`: `hermes_native_nopasswd_sudo` — writes `/etc/sudoers.d/hermes`
  with `NOPASSWD: ALL` when `true`, removes the file when `false`. Validated via
  `visudo -cf` before applying.
- `hermes_native`: `hermes_native_model` (default: `claude-sonnet-4-6`) and
  `hermes_native_model_provider` (default: `anthropic`) — written to `config.yaml`
  as `model.model` / `model.provider`, preventing the gateway from falling back to
  `claude-fable-5` which is unavailable on standard Anthropic API keys.

## [1.2.2] - 2026-06-21

### Added

- `hermes_native`: `hermes_native_approvals_mode` variable (default: `"manual"`) written
  to `config.yaml` as `approvals.mode`; set to `"off"` to disable all approval prompts.

## [1.2.1] - 2026-06-21

### Fixed

- `hermes`: restore `hermes_google_client_id`, `hermes_google_client_secret`,
  `hermes_gmail_refresh_token`, and `hermes_gcal_refresh_token` defaults (empty
  strings) that were accidentally removed in v1.2.0; `env.j2` references them in a
  conditional block so their absence caused an undefined-variable error on every run.

## [1.2.0] - 2026-06-21

### Added

- `hermes_native`: `hermes-dashboard.service` — separate systemd unit that runs
  `hermes dashboard` so the web UI is available on the native install (Docker's
  s6-rc supervision is not available outside the container).
- `hermes_native`: `config.yaml.j2` template — manages `/home/hermes/config.yaml`
  for `approvals.cron_mode` and `platforms.api_server.enabled`, making both
  settings idempotent under Ansible.
- `hermes_native`: Traefik file-provider route template
  (`hermes-dashboard.traefik.yml.j2`) — exposes the native dashboard over HTTPS
  via Traefik's `conf.d/` directory when
  `hermes_native_dashboard_traefik_enabled: true`.
- `hermes_native`: `hermes_native_api_server_model_name` variable (default:
  `hermes-agent`) written to the systemd env file as `API_SERVER_MODEL_NAME`.
- `hermes`: `hermes_api_server_model_name` variable (default: `hermes-agent`)
  rendered as `API_SERVER_MODEL_NAME` in the Quadlet container unit.
- `hermes`: `API_SERVER_PORT` rendered in the Quadlet container unit from
  `hermes_api_server_port` (was present in defaults but missing from the unit).

### Fixed

- `hermes_native`: `force: true` added to the `ansible.builtin.git` task to
  prevent idempotency failures caused by npm modifying `package-lock.json`
  during the dashboard build step.
- `hermes_native`: replaced SSH deploy key with HTTPS gh credential helper for
  simpler repository access.
- `hermes_native`: corrected `ExecStart` to use `hermes gateway run` instead of
  bare `hermes`.

## [1.1.0] - 2026-06-14

### Added

- `hermes_native` role — install NousResearch hermes-agent natively on Fedora Server
  as a systemd service with dedicated `hermes` OS user, SSH deploy key, gh CLI auth,
  and git tooling for coding-agent workflows (code review, PR submission).

## [1.0.2] - 2026-06-14

### Fixed

- `galaxy.yml`: add required Galaxy taxonomy tags (`linux`, `infrastructure`)
- `meta/runtime.yml`: add patch segment to `requires_ansible` (`>=2.16.0`)

## [1.0.1] - 2026-06-14

### Fixed

- Corrected `galaxy.yml` description and tags to reflect Podman Quadlet deployment (not Docker Compose)
- Updated collection dependencies from `community.docker` to `containers.podman`, `ansible.posix`, `community.general`

## [1.0.0] - 2026-06-14

### Added

- `danmwallace.hermes.hermes` role — deploy Hermes AI agent as a Podman Quadlet on Fedora
- `danmwallace.hermes.hermes_gateway` role — deploy Hermes Gateway (TUI gateway with Traefik routing) as a Podman Quadlet on Fedora
