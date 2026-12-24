# Ansible Collection — danmwallace.hermes

Deploys and configures [Hermes Agent](https://hermes-agent.nousresearch.com/) on Docker hosts. The collection provides two complementary roles: one that runs the agent as a Docker Compose stack behind Traefik, and one that configures its agent profiles, gateway connections (Discord), and per-profile identity files. The two roles are designed to run together on the same host but can be applied independently — the gateway role is re-runnable on its own to update agent config without redeploying the container.

## Requirements

- Ansible >= 2.16
- Collection dependencies (resolved automatically by `ansible-galaxy`):
  - `community.docker >= 3.0.0`

## Installation

```bash
ansible-galaxy collection install danmwallace.hermes
```

Or pin it in `requirements.yml`:

```yaml
collections:
  - name: danmwallace.hermes
    version: ">=1.0.0"
```

## Roles

| Role | Description |
| --- | --- |
| [`danmwallace.hermes.hermes`](roles/hermes/README.md) | Deploy Hermes Agent Docker Compose stack behind Traefik. |
| [`danmwallace.hermes.hermes_gateway`](roles/hermes_gateway/README.md) | Configure Hermes Agent profiles, gateways, and identity files. |
| [`danmwallace.hermes.mcp_servers`](roles/mcp_servers/README.md) | Per-machine MCP servers for Claude Code (or atomic-hyprland's registry), with secrets as `systemd-creds --user` credentials. |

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

    - role: danmwallace.hermes.hermes_gateway
      vars:
        hermes_profiles:
          - name: assistant
            soul: |
              You are a helpful assistant.
            gateways:
              - type: discord
                bot_token: "{{ vault_hermes_discord_bot_token }}"
                allowed_users:
                  - "123456789012345678"
                admin_users:
                  - "123456789012345678"
```

## Modules

| Module | Description |
| --- | --- |
| `danmwallace.hermes.hermes_cron` | Declare Hermes cron jobs (matched by name, written with the `hermes cron` CLI) and the scripts they run. Used by the `hermes` role's `hermes_cron_jobs`. |

## Testing

The Molecule scenarios under `roles/*/molecule/` use fake credentials on purpose; each one is marked `# molecule-test-only`.
Never put a real secret in a fixture. Real secrets always come from Ansible Vault, as in the example above.

## License

MIT
