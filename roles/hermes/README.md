# danmwallace.hermes.hermes

Deploys [Hermes Agent](https://hermes-agent.nousresearch.com/) as a Docker Compose stack under `/opt/hermes`. The role renders `docker-compose.yml` (with all environment variables inline) and a separate `data/.env` (for secrets the agent reads from disk), then brings the stack up via `community.docker.docker_compose_v2`. When Traefik integration is enabled (the default), the role emits router and service labels so the Hermes dashboard and OpenAI-compatible API server are reachable by hostname through the external `proxy_network`.

The dashboard is accessible at `hermes-<inventory_hostname>.<hermes_domain>` and the API server at `hermes-api-<inventory_hostname>.<hermes_domain>`, both over the `websecure` (443) entrypoint with a Cloudflare TLS cert resolver.

## Requirements

- Ansible >= 2.16
- `community.docker` collection on the controller
- Target host with Docker installed and the Docker daemon running
- An `ansible` user and a `docker` group on the target host — the role chowns all files to `ansible:docker`
- When `hermes_traefik_enabled: true` (the default): an external Docker network named by `hermes_traefik_network` (default `systemd-proxy_network`) and a running Traefik instance with a `cloudflare` cert resolver (e.g. from `danmwallace.docker.traefik`)

## Role Variables

| Variable | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `hermes_image` | str | no | `docker.io/nousresearch/hermes-agent` | Hermes Agent Docker image name. |
| `hermes_image_tag` | str | no | see [`defaults/main.yml`](defaults/main.yml) | Image tag, pinned to an upstream release. Set it in inventory to stay on a version across collection upgrades. |
| `hermes_container_name` | str | no | `hermes` | Name of the running container. Must match `hermes_gateway` role if both are applied to the same host. |
| `hermes_deploy_dir` | str | no | `/opt/hermes` | Host directory for `docker-compose.yml`. |
| `hermes_data_dir` | str | no | `/opt/hermes/data` | Host path mounted as `/opt/data` inside the container (persistent agent storage). |
| `hermes_uid` | int | no | `10000` | UID the container process runs as (PUID). |
| `hermes_gid` | int | no | `10000` | GID the container process runs as (PGID). |
| `hermes_memory_limit` | str | no | `4G` | Docker memory limit (e.g. `4G`). |
| `hermes_cpu_limit` | str | no | `2.0` | Docker CPU limit (e.g. `2.0`). |
| `hermes_browser_tools_enabled` | bool | no | `false` | When true, sets `shm_size` on the container for Playwright/Chromium support. |
| `hermes_shm_size` | str | no | `1g` | Shared memory size when `hermes_browser_tools_enabled` is true. |
| `hermes_dashboard_enabled` | bool | no | `true` | Enable the Hermes web dashboard (`HERMES_DASHBOARD=1`). |
| `hermes_dashboard_host` | str | no | `0.0.0.0` | Address the dashboard binds to inside the container. Must not be `127.0.0.1`; see **Notes**. |
| `hermes_dashboard_port` | int | no | `9119` | Container port the dashboard binds to. |
| `hermes_dashboard_basic_auth_username` | str | no | `hermes` | Username for dashboard basic auth. |
| `hermes_dashboard_basic_auth_password` | str | yes* | `""` | Password for dashboard basic auth. Required when `hermes_dashboard_enabled`. **Supply from vault.** |
| `hermes_api_server_enabled` | bool | no | `true` | Enable the OpenAI-compatible API server. |
| `hermes_api_server_host` | str | no | `0.0.0.0` | Address the API server binds to inside the container. Must not be `127.0.0.1`; see **Notes**. |
| `hermes_api_server_port` | int | no | `8642` | Container port the API server binds to. |
| `hermes_api_server_key` | str | yes* | `""` | API authentication key (minimum 8 characters). Required when `hermes_api_server_enabled`. **Supply from vault.** |
| `hermes_api_server_cors_origins` | str | no | `""` | Comma-separated CORS allowed origins. Empty disables CORS. |
| `hermes_traefik_enabled` | bool | no | `true` | When true, emits Traefik labels and joins `hermes_traefik_network`. |
| `hermes_traefik_network` | str | no | `systemd-proxy_network` | External Docker network Traefik listens on. |
| `hermes_domain` | str | yes* | `""` | Base domain for Traefik host rules (e.g. `lab.example.com`). Required when `hermes_traefik_enabled`. |
| `hermes_anthropic_api_key` | str | no | `""` | Anthropic API key passed as `ANTHROPIC_API_KEY` to the container. **Supply from vault.** |
| `hermes_openai_api_key` | str | no | `""` | OpenAI API key passed as `OPENAI_API_KEY` to the container. **Supply from vault.** |
| `hermes_terminal_env` | str | no | *(unset)* | Written to `data/.env` as `TERMINAL_ENV`, the terminal backend the Hermes setup wizard records there (e.g. `local`). Unset or empty leaves the line out. See **Notes**. |
| `hermes_discord_bot_token` | str | no | `""` | Discord bot token passed as `DISCORD_BOT_TOKEN`; makes this container the bot's gateway connection. Empty disables Discord here. See **Notes**. **Supply from vault.** |
| `hermes_discord_allowed_users` | list | yes* | `[]` | Discord user IDs allowed to talk to the bot. Required when `hermes_discord_bot_token` is set. |
| `hermes_discord_allowed_channels` | list | no | `[]` | Discord channel IDs the bot responds in. Empty means every channel the bot can see. |
| `hermes_default_model` | dict | no | `{}` | Global model merged into the live `config.yaml` as `model.provider` and `model.default` (plus `base_url` and `api_key` when `base_url` is set). Accepts `provider`, `model`, and optionally `base_url` and `api_key`. Empty leaves `model` alone. See **config.yaml**. |
| `hermes_config_extra` | dict | no | `{}` | Dict merged recursively into the live `config.yaml` after `hermes_default_model`. Removing a key here does not remove it from the host. See **config.yaml**. |
| `hermes_gateway_start_on_first_boot` | bool | no | `true` | `quadlet` mode only. Start the gateway (API server, cron scheduler) on the first boot of a fresh data volume. See **Gateway on a fresh volume**. |
| `hermes_cron_jobs` | list | no | `[]` | Cron jobs, matched by name and written with `hermes cron` inside the container. See **Cron jobs**. |
| `hermes_cron_jobs_prune` | bool | no | `false` | Remove cron jobs that are not in `hermes_cron_jobs`, including jobs made from chat. |
| `hermes_cron_scripts` | list | no | `[]` | Scripts for those jobs, kept in `{{ hermes_data_dir }}/scripts/` (`hermes_uid:hermes_gid`). Each: `name`, `content`, `mode` (default `"0750"`). |
| `hermes_cron_cli_retries` | int | no | `24` | How many 5-second waits for the `hermes` CLI to answer in a just-started container before the cron task fails. |
| `hermes_pull_policy` | str | no | `missing` | Image pull policy for `docker_compose_v2` (`always`, `missing`, `never`, `build`). |
| `hermes_skip_compose` | bool | no | `false` | Skip the `docker_compose_v2` deploy task and its handler. Set `true` in Molecule/CI environments without Docker access. |
| `hermes_network_fence_enabled` | bool | no | `false` | `quadlet` mode only. Put hermes on its own network and load host nftables rules so it can start connections only to public addresses (see **Network fence**). |
| `hermes_network_subnet` | str | no | `10.89.10.0/24` | Subnet of `hermes.network`. |
| `hermes_network_gateway` | str | no | `10.89.10.1` | Gateway of `hermes.network`, where Podman's DNS answers. |
| `hermes_network_ip` | str | no | `10.89.10.2` | Fixed address of the container on `hermes.network`; the fence rules match it. |
| `hermes_network_interface` | str | no | `hermes0` | Bridge name of `hermes.network`; the fence rules match it. |
| `hermes_network_fence_log` | bool | no | `true` | Log dropped packets, at most 10 a minute per rule, with the prefix `hermes-fence: `. |
| `hermes_network_fence_blocked` | list | no | private, link-local, CGNAT, loopback, documentation, multicast, reserved | IPv4 ranges hermes may not start connections to. Ranges must not overlap. IPv6 is dropped outright. |

*Required conditionally — see description.

## Dependencies

None declared in `meta/main.yml`. In practice the target host needs Docker installed. When `hermes_traefik_enabled: true` (the default), `danmwallace.docker.traefik` or equivalent must have created the external network named by `hermes_traefik_network`.

## Example Playbook

```yaml
- hosts: ai_servers
  become: true
  roles:
    - role: danmwallace.hermes.hermes
      vars:
        hermes_domain: lab.example.com
        hermes_dashboard_basic_auth_password: "{{ vault_hermes_dashboard_basic_auth_password }}"
        hermes_api_server_key: "{{ vault_hermes_api_server_key }}"
        hermes_anthropic_api_key: "{{ vault_hermes_anthropic_api_key }}"
```

## What the Role Does

1. Asserts `hermes_dashboard_basic_auth_password` is non-empty when `hermes_dashboard_enabled` (prevents a locked-out dashboard on first deploy).
2. Asserts `hermes_api_server_key` is non-empty when `hermes_api_server_enabled`.
3. Asserts `hermes_discord_allowed_users` is non-empty when `hermes_discord_bot_token` is set.
4. Ensures `/opt/hermes` and `/opt/hermes/data` exist (`ansible:docker`, 0755).
5. Renders `data/.env` from `env.j2` (`ansible:docker`, 0600, `no_log`).
6. `docker` mode: renders `docker-compose.yml` from `docker-compose.yml.j2` (`ansible:docker`, 0600, `no_log`). `quadlet` mode: removes a `docker-compose.yml` left by older versions, since nothing reads it there and it holds every secret.
7. Merges `hermes_default_model` and `hermes_config_extra` into the live `data/config.yaml` and writes it only when the result differs (see **config.yaml**).
8. Brings the stack up via `community.docker.docker_compose_v2` (skipped when `hermes_skip_compose: true`).
9. `quadlet` mode: creates a Podman secret for each enabled credential (`hermes-dashboard-password`, `hermes-api-server-key`, `hermes-anthropic-api-key`, `hermes-openai-api-key`, `hermes-discord-bot-token`; `no_log`) and writes `hermes.container`, which references them as `Secret=<name>,type=env,target=<VAR>`. The unit and the service systemd generates from it are world-readable, so no secret value is written into them. `podman_secret` compares the stored value and recreates a secret only when it changed, which notifies `Restart hermes`. A secret whose variable is later emptied is left in Podman's store, unreferenced; remove it with `podman secret rm`.
10. When `hermes_cron_jobs`, `hermes_cron_scripts` or `hermes_cron_jobs_prune` is set: waits for the `hermes` CLI to answer in the container, then writes the scripts and creates, edits, pauses, resumes or (with pruning) removes jobs so they match (see **Cron jobs**).

A change to `data/.env`, `config.yaml` or (in `quadlet` mode) the Quadlet unit notifies `Restart hermes`, which restarts hermes once at the end of the play however many of them changed: `systemctl restart hermes.service` in `quadlet` mode, a compose restart in `docker` mode (skipped when `hermes_skip_compose: true`). Hermes reads `data/.env` only at start, so without the restart a changed value would sit on disk unused. A `docker-compose.yml` change restarts only the compose project, since nothing else reads it. In `quadlet` mode the restart is skipped when `hermes.service` wasn't running before the run (first deploy, or it had stopped): the role's start already picked up every change.

The `quadlet` Molecule scenario (`molecule test -s quadlet`; needs Podman that can run a privileged container booting systemd, rootless works) runs the unit for real and checks that a no-op run doesn't restart hermes and that each kind of change restarts it exactly once with the new value. It also checks that no secret value appears in the unit or the generated service, that `API_SERVER_KEY` (held only by its Podman secret) reaches the process and that rotating it restarts hermes once, and that a stale `docker-compose.yml` is removed.

## Network fence

For an agent that reads untrusted input (email, web pages), `hermes_network_fence_enabled: true` keeps what a prompt injection can reach to the container itself plus the public internet. In `quadlet` mode the role then:

1. Renders `hermes.network` (`hermes_network_subnet`, bridge `hermes_network_interface`, IPv4 only, route metric 1000) and puts the container on it at `hermes_network_ip`, with IPv6 switched off inside the container.
2. Loads `/etc/nftables/hermes-fence.nft` (validated with `nft -c`) through `hermes-fence.service`, which `hermes.service` requires: no fence, no hermes. Two tables of its own:
   - `inet hermes_fence`: hermes may not start connections to `hermes_network_fence_blocked` or any IPv6 address (forward), nor to the host itself except DNS to the gateway (input). This covers the host's LAN address and its published ports.
   - `bridge hermes_fence`: inside the bridge, hermes may not open TCP connections or send UDP to the other members. Without it, hermes could connect straight to Traefik and have it proxy to any routed site.
3. Starts `hermes-fence-check.timer`, which stops hermes within a minute if either table disappears (`nft flush ruleset`, an `nftables.service` restart) while the fence unit still counts as active.

A changed blocked list reloads the tables in one transaction without restarting hermes. The tables are separate from firewalld's and netavark's, and a drop in any table is final, so a firewalld zone that trusts Podman subnets can't undo it.

Traefik has to join `hermes.network` to reach the dashboard and API: with `danmwallace.podman.traefik`, set `traefik_extra_networks: [hermes.network]`. Order matters, because Traefik's unit naming a network that doesn't exist stops Traefik from starting:

- **Enabling:** apply this role first (it creates the network and moves hermes), then Traefik. The dashboard and API are unreachable in between.
- **Disabling:** remove the network from Traefik's list and apply Traefik first, then this role with the fence off. It moves hermes back, removes the fence units and tables, then `hermes.network` and the `systemd-hermes` network.

The fence is about addresses, not names. A public address that leads back into your network (a router port-forward with hairpin NAT, a tunnel to an internal service) is reachable through it.

The `fence` Molecule scenario runs the real units in the same instance as `quadlet`, with a Traefik stand-in on the bridge and a fake LAN host behind a veth pair. It checks that the stand-in reaches every target and hermes reaches none but DNS. It also checks that stopping the fence stops hermes, that the watchdog stops hermes when a table goes, that a blocked-list change reloads without a restart, and that turning the fence off removes all of it.

## Gateway on a fresh volume

The image runs the gateway, and with it the API server on `hermes_api_server_port` and the cron scheduler, as an s6 service that starts only when the state Hermes keeps in `data/gateway_state.json` says it was running. On an empty data volume there is no such file, so the gateway is registered but left down: `logs/container-boot.log` says `profile=default prior_state=None action=registered` and `s6-svstat /run/hermes-service/gateway-default` says `down (not started yet)`. The dashboard comes up, the API never does, and no cron job fires. Reproduced on hypr-test with v0.23.6, the version ai01 pins. v1.0.8 behaves the same at boot, but its interactive `hermes` process (the image's default command) happens to start the gateway a few seconds later.

`hermes_gateway_start_on_first_boot` (default `true`) adds `Environment=HERMES_GATEWAY_BOOTSTRAP_STATE=running` to the unit. The image's entrypoint then writes `gateway_state.json` as `running`, but only when the file doesn't exist, before the boot reconciler reads it. So:

- a fresh volume gets the gateway, the API and the scheduler on the first boot (`prior_state=running action=started`);
- a volume that already has the file follows what it says. ai01's remembers `running` and is unaffected, apart from the one restart the unit change causes;
- a gateway stopped on purpose (`hermes gateway stop`, or from the dashboard) is not restarted by the boot reconciler (`prior_state=stopped action=registered`). On v0.23.6 it stays down. v1.0.8's interactive `hermes` process starts it again a few seconds later, with or without this setting; that is the image's behaviour, not the role's.

The other fix, `Exec=gateway run` (what the compose template does), doesn't start a second gateway on v0.23.6 either: in the s6 image that command hands the gateway to the same supervised slot. But it starts the gateway on every boot, overriding a deliberate stop, and replaces the image's default command. The variable is the image's own contract for this case. Compose mode is unchanged, since it already runs `gateway run`.

The `upstream` Molecule scenario runs the real image in the role's unit on a fresh volume and checks that the first boot starts exactly one gateway and the API answers, that a restart keeps exactly one, and that the reconciler leaves a stopped gateway stopped. With the setting off on v0.23.6 its first check fails: `prior_state=None action=registered`, gateway down, nothing on 8642.

## Cron jobs

Hermes keeps its cron jobs in `data/cron/jobs.json`, inside the volume, so a host rebuilt from an empty data directory loses every job made by hand. `hermes_cron_jobs` declares them in the inventory:

```yaml
hermes_cron_scripts:
  - name: disk_check.sh
    content: |
      #!/usr/bin/env bash
      df -h / | awk 'NR==2 && $5+0 > 90 {print "Disk at " $5}'
hermes_cron_jobs:
  - name: Morning briefing
    schedule: "0 12 * * *"
    prompt: |
      Summarise my calendar and unread mail.
    deliver: discord:123456789012345678
    model: claude-sonnet-4-6
    provider: anthropic
  - name: Disk watchdog
    schedule: "*/30 * * * *"
    script: disk_check.sh
    no_agent: true
    deliver: discord:123456789012345678
```

| Key | Required | Default | Description |
| --- | --- | --- | --- |
| `name` | yes | — | The key jobs are matched by. Unique. |
| `schedule` | yes | — | A cron expression (recommended) or another form Hermes accepts. Interval forms are stored normalised (`every 2h` becomes `every 120m`); write them the way Hermes stores them, or the module warns that the job changes on every run. |
| `prompt` | no | unmanaged | The prompt the agent runs. Compared without leading and trailing whitespace. |
| `script` | no | unmanaged | File name in `scripts/` (Hermes refuses paths). With `no_agent` the script is the job; otherwise its stdout is added to the prompt. |
| `no_agent` | no | `false` | Run the script without the LLM and deliver its stdout as is. |
| `deliver` | no | unmanaged | Delivery target, such as `local` or `discord:<channel id>`. Use an explicit target: `origin` means nothing when the CLI makes the job. |
| `skills` | no | unmanaged | Skills loaded before the prompt, in order. |
| `model`, `provider` | no | unmanaged | Model (and its provider) pinned to the job. |
| `workdir` | no | unmanaged | Absolute path inside the container the job runs from. |
| `enabled` | no | `true` | `false` pauses the job, `true` resumes it. |

How it works (`danmwallace.hermes.hermes_cron`, run as root on the host):

- **Writes go through the CLI.** `hermes cron create`, `edit`, `pause`, `resume` and `remove` run in the container with `podman exec --user hermes` (`docker exec` in compose mode), as the user the scheduler runs as. A root-run CLI would leave `jobs.json` owned by root, and the scheduler could no longer save run state.
- **Reads come from the store.** `hermes cron list` has no machine-readable output, so the module reads `cron/jobs.json` read-only to compare.
- **Idempotent.** A job that is missing is created. One whose managed fields differ is edited in place: it keeps its id, run history, `origin` and the fields the role doesn't manage. One that matches is left alone, and the run reports no change. After writing, the module reads the store back and warns if a field still differs.
- **Unmanaged fields.** `name`, `schedule`, `no_agent` and `enabled` are always managed. The other keys are managed only when set: leave one out to keep what the job has, and set it to `""` (or `skills: []`) to clear it.
- **Jobs you didn't declare are left alone**, including the ones made from chat. `hermes_cron_jobs_prune: true` removes every job whose name isn't declared.
- **Not managed:** fields the CLI can't set, such as `enabled_toolsets`. A job the role creates gets Hermes' default tool set; one it edits keeps its own.
- **Scripts** in `hermes_cron_scripts` are written before any job, since the CLI refuses a job whose script doesn't exist. Scripts not listed are left alone. The data directory belongs to the agent, so every read and write below it is made relative to an open directory with `O_NOFOLLOW`, and a script is written to a temporary name and renamed into place. A symlink planted at `scripts/` or at a script can't redirect a root write. Don't put secrets in a script; read them from the environment.
- The CLI needs the container running. On a first deploy the role waits for it to answer (`hermes_cron_cli_retries`). In check mode it only reads the store and reports what it would do.

The `upstream` Molecule scenario covers creating the jobs and a script, a re-run with no change (Molecule's idempotence step), editing a job's schedule and prompt and pausing another (ids kept), a re-run of that with no change, a hand-made job surviving, pruning it, and check mode.

## config.yaml

Hermes writes `data/config.yaml` itself: `_config_version` after a migration, `gateway.multiplex_profiles`, `model.options` and settings changed from chat or the dashboard. So the role doesn't template it. It reads the live file, merges its keys in recursively, and writes the result (`hermes_uid:hermes_gid`, 0640, `no_log`) only when the merged mapping differs from what's on disk. Reformatting by Hermes is not a change. A debug task names the top-level keys that change, since `no_log` hides the diff. A write notifies the restart handler for the deploy mode.

- `hermes_default_model` sets `model.provider` and `model.default`, and removes the legacy `model.model` key, which Hermes reads in preference to `model.default`.
- `hermes_config_extra` is then merged on top. Keys Hermes wrote beside yours, at any depth, are kept.
- Removing a key from either variable leaves it on the host. Delete it from the file by hand.
- With both variables empty (the default) the file is never written.
- The role reads the file as root, so it refuses to run if `config.yaml` is a symlink or anything other than a regular file. The agent can write to the data directory, and a planted link would otherwise merge a root-only file into one the agent can read. The check and the read are a single `O_NOFOLLOW` open (`files/read_regular_file.py`), so there's no window to swap a link in between them.

This is the merge `hermes_gateway` used to do, with the same variable names, so inventories that set them for that role work unchanged. Running both roles with the same values is harmless: the second merge finds nothing to change. Unlike `hermes_gateway`, this role doesn't write `gateway.platforms.discord`; Discord is configured through `hermes_discord_bot_token` and the container environment.

## Notes

- The `hermes_gateway` role (retired) in this same collection configures agent profiles, Discord gateways, and per-profile `SOUL.md` identity files. This role now does its `config.yaml` merge, so a host that used `hermes_gateway` only for that can drop it. If you still apply it, do so after this role on the same host. Both roles share `hermes_container_name` and `hermes_data_dir` — keep the values consistent.
- **One process per Discord bot token.** Discord delivers every message to every connection that logs in with a token, so two processes holding the same token both answer. Set the token in exactly one place per bot: `hermes_discord_bot_token` here, a `gateways` entry in `hermes_gateway`'s `hermes_profiles`, or `hermes_native_discord_bot_token`. Prefer this role when the container also owns scheduled jobs: cron delivery to Discord is blocked ("no gateway credentials configured") unless the process that runs the job holds the token, and this container is the one with persistent state under `hermes_data_dir`.
- **`data/.env` is rendered whole.** Any line the role doesn't template is removed on the next run, which also restarts Hermes. The setup wizard (`hermes setup`) writes `TERMINAL_ENV` there; on a host where it did, set `hermes_terminal_env` to the same value (check with `sudo grep ^TERMINAL_ENV= /opt/hermes/data/.env`).
- No host ports are published. Traffic reaches the dashboard and API server exclusively through Traefik. If you set `hermes_traefik_enabled: false`, you are responsible for exposing the ports.
- **Bind addresses are inside the container.** `hermes_dashboard_host` and `hermes_api_server_host` default to `0.0.0.0`. Setting them to `127.0.0.1` binds the container's own loopback, which Traefik (a separate container) cannot reach, so both endpoints return 502. Because no host ports are published, `0.0.0.0` is reachable only over the Podman network, and upstream requires auth on any non-loopback bind. A running container keeps its old values until it restarts, so a wrong value can stay hidden for weeks.
- `hermes_image_tag` defaults to a pinned upstream release (see `defaults/main.yml`), and the default moves when the collection is updated. Set it in inventory if a collection upgrade must not also upgrade the container.

## License

MIT
