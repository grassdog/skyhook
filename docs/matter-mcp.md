# Run Matter MCP on Titan

Matter MCP uses the existing owner-only OpenAI Secure MCP Tunnel. One container
runs `tunnel-client`, which starts Matter MCP as a stdio child with writes enabled,
matching the native service. It publishes no port and needs no Caddy, Tailscale
Serve, public DNS, or inbound firewall changes. Never run two clients for the
same tunnel ID, even briefly.

## Stage before the approved maintenance window

Use [private operator SSH](private-administration.md). Keep `/opt/matter-mcp`,
the native client, and all native config under `/etc/matter-mcp` intact. Pause
any Matter deployment jobs and coordinate with other operators before cutover
or native fallback. Do not stop or restart Telecast or Grassfeed.

1. Record the native unit's `FragmentPath`, active/boot state and the client
   and Node child PIDs. This procedure assumes the original unit is
   `/etc/systemd/system/matter-mcp.service` and there are no drop-ins. If the
   unit or its overrides differ, account for them before proceeding. Confirm
   the owner can still read the Matter queue through ChatGPT.
2. Pull the approved `linux/amd64` digest from the private
   `ghcr.io/grassdog/matter-mcp` package and tag it locally. `DIGEST` is the
   approved `sha256:…` value, not the commit SHA. For the first approved
   publication, set the Matter MCP repository variable `TITAN_PUBLISH_ENABLED`
   to `true` but leave `TITAN_DEPLOY_ENABLED` unset or `false`. This lets CI
   publish without attempting activation. Use a dedicated package reader
   and the root-only auth file `/etc/skyhook/matter-mcp-registry.json` (mode
   `0600`); follow the [Telecast registry setup](telecast-release.md) with
   Matter-specific credentials and paths.

   ```sh
   sudo podman pull --authfile /etc/skyhook/matter-mcp-registry.json "ghcr.io/grassdog/matter-mcp@$DIGEST"
   sudo podman tag "ghcr.io/grassdog/matter-mcp@$DIGEST" localhost/matter-mcp:titan
   ```

   Before the first GHCR publication, an approved, checksum-verified source
   archive can instead be built on Titan with Podman as `localhost/matter-mcp:titan`.
   Record the source revision and local image ID; don't enable CI to bootstrap.

3. Copy only the `CONTROL_PLANE_TUNNEL_ID` setting from the existing
   `/etc/matter-mcp/tunnel.env` into a regular root-owned `0600` file at
   `/etc/skyhook/matter-mcp.env`. Create rootful Podman file secrets from
   the existing credential files, without printing their contents:

   ```sh
   sudo podman secret create matter-token /etc/matter-mcp/matter-token
   sudo podman secret create tunnel-key /etc/matter-mcp/tunnel-key
   ```

   If either secret name already exists, stop and confirm its ownership and
   provenance before reusing or replacing it. The container reads the two
   `/run/secrets/` files as UID/GID `1000:1000`, mode `0400`. Do not change the
   original files' permissions, regenerate the Matter token, or give runtime
   credentials to CI.
4. Confirm `10.208.55.0/24` does not overlap Titan's routes, Podman networks,
   or the tailnet. Stage persistent [bridge-scoped UFW rules](telecast.md#start-the-service-and-set-up-private-https):
   use `matter-mcp0`, `10.208.55.0/24`, the actual uplink and TCP/443, and allow
   TCP/UDP 53 only to the actual upstream resolvers. Do not change global
   forwarding policy. To verify egress before cutover, install **only**
   `host/matter-mcp.network` to `/etc/containers/systemd/`, reload systemd and
   start `matter-mcp-network.service`. Run a disposable container on that
   bridge with the image entrypoint overridden to `node`, **without** the env
   file or secrets, and verify DNS/TLS to `api.openai.com` and
   `api.getmatter.com`. Unauthenticated HTTP error responses are fine for
   this check; no production polling or Matter write is needed.

## Cut over and verify

1. Stop and disable the native unit. Confirm it is inactive and its client
   and Node child are gone. `pgrep -a -u matter-mcp` should report no processes
   (exit `1`, not a lookup error). If anything is still running, stop here.

   ```sh
   sudo systemctl disable --now matter-mcp.service
   sudo systemctl is-active matter-mcp.service
   sudo pgrep -a -u matter-mcp
   ```

2. Move the original service file out of the systemd search path. Ensure the
   backup path does not already exist. Merely disabling the native unit leaves
   it in place to shadow the generated unit of the same name.

   ```sh
   sudo mv /etc/systemd/system/matter-mcp.service /etc/matter-mcp/matter-mcp.service.native
   sudo ./host/skyhook matter-mcp
   sudo systemctl show -p FragmentPath -p SourcePath -p UnitFileState matter-mcp.service
   ```

   Expect a fragment in `/run/systemd/generator/` with `SourcePath` set to
   `/etc/containers/systemd/matter-mcp.container`. Quadlet's `[Install]`
   enables it at boot; don't run `systemctl enable` on the generated unit.
   Verify the native unit and its processes are gone before running the
   installer. The temporary guards used for the initial cutover are gone.
3. Check the running image against the approved digest, confirm `podman port`
   lists no mappings, and check the identity and file modes without reading
   secrets. Probe `/readyz` from inside the container via the image's script:

   ```sh
   sudo podman container inspect --format '{{.Image}} {{.ImageDigest}}' systemd-matter-mcp
   sudo podman port systemd-matter-mcp
   sudo podman exec systemd-matter-mcp id
   sudo podman exec systemd-matter-mcp stat -c '%u:%g %a %n' /run/secrets/matter-token /run/secrets/tunnel-key
   sudo podman exec systemd-matter-mcp node /app/deploy/healthcheck.js
   ```

   Readiness is not a Matter API check. Confirm successful polling from
   tunnel-client diagnostics (`/health/control-plane` on container loopback
   port `8080`; inspect the JSON, not just its HTTP status). Then ask the owner
   to list five queue items through the existing ChatGPT plugin. Do not test
   writes without separate approval. If any gate fails, use native fallback.

### Matter's AppArmor profile

Keep Debian's AppArmor service enabled. Skyhook loads the dedicated enforcing
`skyhook-matter-mcp` profile and installs it under `/etc/apparmor.d/` for boot.
The profile keeps the Podman 0.62.2 default rules under a Matter-only name,
adding only `exists`, `kill`, `term`, and `urg` for the exact stacked peer
`crun//&skyhook-matter-mcp`. No other app uses this profile. Do not disable
AppArmor, no-new-privileges, the default seccomp filter, or capability dropping.

With the stock profile on Titan, a same-UID signal failed with `EACCES`, the
combined offline smoke suite failed, and production logged `SIGURG` denials.
This is the [crun profile-stacking mismatch](https://github.com/podman-container-tools/container-libs/issues/805).
The dedicated profile passed all three offline cases with the actual image and
mock tunnel; cross-profile signals, `SIGUSR1` within Matter's stack, and writes
to a writable bind mounted under `/sys/devices` remained denied. The same bind
was writable under `/tmp`. Recheck this profile against the vendor defaults
after runtime upgrades; remove the override only after verifying a vendor fix.

For policy rollback, restore the previous Matter Quadlet file (with its stock
AppArmor profile selection), reload systemd and restart only `matter-mcp.service`.
Do not unload the dedicated profile until the container using it has stopped.
The stock profile stays enforcing, but its original signal denials will return.

Production checks are separate: readiness, successful OpenAI polling, and
a read-only Matter queue request over local stdio passed. `systemctl stop`
removed both the client and Node child before a fresh pair started. None of
these checks substitutes for the combined smoke suite or an owner ChatGPT read.

## Release and roll back images

Once the container has a healthy baseline, install the app-scoped helper with
`sudo ./host/skyhook matter-mcp-release`. This installs an account, helper, and
sudo rule; it does not add an authorized SSH key or activate a workflow.

```sh
sudo -v
printf '%s\n' "$DIGEST" | sudo -n /usr/local/sbin/skyhook-matter-mcp-release
sudo skyhook-matter-mcp-release status
sudo skyhook-matter-mcp-release rollback  # only when reverting the current image
```

The helper requires a healthy running baseline for deploy, pulls only the
Matter package by digest, and restarts the same Quadlet. It checks the
running image ID and executes the container-local readiness probe with a
timeout. If activation fails, it attempts to restore the old image and still
returns failure. Manual rollback uses the local `:previous` tag; repeating
it does not flip forward. Keep both `:titan` and `:previous`. Verify polling
and the ChatGPT read separately after a release or rollback.

Keep activation manual until cutover and recovery are exercised. For a later
approved Actions activation, follow the [Telecast release pattern](telecast-release.md#configure-telecast-actions)
with the Matter repo's `titan` environment, a separate Tailscale OIDC identity
for `tag:matter-mcp-ci` scoped to Titan TCP/22, a verified SSH host key, and a
dedicated key for `matter-mcp-deploy` with
`restrict,command="/usr/bin/sudo -n /usr/local/sbin/skyhook-matter-mcp-release"`.
Verify the current Matter repo OIDC subject rather than reusing Telecast's.
Set `TITAN_DEPLOY_ENABLED` to `true` only after approval and provisioning.
The deploy job also requires a digest from the publish job.
Only trusted Matter maintainers and its workflow should publish to the package:
the released code can read Matter's runtime secrets.

If credentials need rotation later, coordinate a maintenance window and maintain
the native rollback files if that fallback is still supported. Replace the
corresponding Podman secret with `podman secret create --replace` from the
protected replacement file, restart the Quadlet, and recheck polling and reads.
Existing containers don't pick up replaced secrets. Matter allows only one
active token; generating a replacement immediately invalidates the old one.

## Native fallback

If the cutover fails or container recovery is not viable, pause releases and
first confirm `SourcePath` so you know which unit currently owns the name.
Stop the Quadlet and verify that `systemd-matter-mcp` is no longer running
before allowing native to start. If stop fails, resolve that first. Move the
`.container` file out of Quadlet's search path and reload so it cannot start at
boot. Leave the network, image and secrets staged for a later attempt.

```sh
sudo systemctl stop matter-mcp.service
sudo podman ps --filter name=systemd-matter-mcp
sudo mv /etc/containers/systemd/matter-mcp.container /etc/matter-mcp/matter-mcp.container.disabled
sudo systemctl daemon-reload
```

Only once the container is stopped and the generated unit is gone, restore
the original service file (don't overwrite an unexpected file) and reload it:

```sh
sudo mv /etc/matter-mcp/matter-mcp.service.native /etc/systemd/system/matter-mcp.service
sudo systemctl daemon-reload
sudo systemctl reset-failed matter-mcp.service
sudo systemctl enable --now matter-mcp.service
```

Confirm the native fragment, active/boot state and one client, then repeat
the ChatGPT queue read. If cutover failed before the native file was moved or
before the `.container` file was installed, skip those moves as appropriate.
Keep the native files until an approved boot and rollback check; their removal
is separate work.
