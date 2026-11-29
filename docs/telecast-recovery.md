# Recover Telecast after losing Titan

Use this runbook when the VPS is gone or cannot be recovered through the
[provider console](private-administration.md#recover-through-the-provider-console).
For a bad release on a working host, use [manual rollback](telecast-release.md#verify-a-release-and-roll-back)
instead. Telecast has no persistent volume: published content is in
`grassdog/grizzlebit.com`. A replacement needs configuration, credentials, and
a runnable image, not a copy of the old disk. Use the existing Fly URL as the
publishing fallback until Titan passes the checks below, if Fly is still available.

## Keep these recoverable off-host

- A known-good Skyhook revision and Telecast GHCR image digest, plus its source
  commit as a fallback. Record these after verifying the dashboard, not just `/up`.
  Confirm the pinned image is still retained in GHCR. The local `:previous`
  image tag does not survive host loss.
- A secure copy of Telecast's [runtime configuration](telecast.md#stage-the-image-and-runtime-configuration)
  and a way to restore or reissue the separate GHCR read credential and Actions
  deploy key. The operator SSH key is separate from both. GitHub Actions secrets
  cannot be read back: if the deploy key is unavailable or the old VPS may have
  been compromised, rotate credentials as appropriate before restoring access.
- Access to the provider console, tailnet, DNS, the Telecast GitHub repository
  and private GHCR package. Record the current public DNS records and TTLs and
  the intended operator and CI tailnet grants. Store no secret values in this repo.

## Rebuild privately first

1. Provision a fresh Debian 13 VPS. Check the recurring cost before choosing a
   plan; the current Titan budget exception does not automatically apply to a
   replacement. If the old host might still exist, use a distinct tailnet name
   while preparing the replacement and leave the production DNS and Actions
   target unchanged. Test console or rescue access and verify the replacement
   SSH host key out of band.
2. Follow [private administration](private-administration.md#restore-non-root-operator-access-after-a-rebuild):
   recreate `ray` with the operator's public key, run Skyhook `bootstrap`, join
   the tailnet, and apply `lock` from a private session. With a privileged
   session and console access available, verify a fresh private `ray` login and
   sudo before disabling direct root SSH. Verify a fresh `ray` login and sudo
   again and confirm direct root SSH is denied. Remove temporary provider SSH
   rules and confirm public TCP/22 is closed.
3. Install Podman and restore `/etc/skyhook/telecast.env` as `root:root` mode
   `0600`. Follow the [dedicated bridge instructions](telecast.md#start-the-service-and-set-up-private-https)
   to stage persistent outbound HTTPS and DNS forwarding before starting the
   container. Check the replacement's actual interface, upstream resolvers, and
   bridge subnet overlap; do not reuse Titan's addresses blindly or open the
   app's backend publicly.
4. Restore [the root-only GHCR auth file](telecast-release.md#prepare-titan-before-enabling-the-workflow).
   Pull and tag the recorded production digest locally: the Actions release
   helper refuses to deploy without a healthy running baseline. As `ray`, with
   the known-good Skyhook `host/` files on the replacement:

   ```sh
   ref='ghcr.io/grassdog/telecast@sha256:<recorded-digest>'
   sudo podman pull --authfile /etc/skyhook/telecast-registry.json "$ref" &&
   sudo podman tag "$ref" localhost/telecast:titan &&
   sudo ./host/skyhook telecast
   ```

   Replace `<recorded-digest>` with the recorded 64 hexadecimal characters
   before running the commands. If the image is unavailable, build from the
   recorded source commit using the [Telecast setup runbook](telecast.md#stage-the-image-and-runtime-configuration).
   Restore tailnet-only Serve and confirm `/up`, the signed-in dashboard, and
   GitHub egress privately. Do not publish a post just to test recovery.

## Restore production only when authorized

1. Install the [release helper and forced deploy key](telecast-release.md#prepare-titan-before-enabling-the-workflow).
   Restore the CI tag's TCP/22 grant to the replacement and update `TITAN_SSH_HOST`
   and `TITAN_SSH_KNOWN_HOSTS` with the console-verified key for that exact host.
   If replacing a deploy key, update `TITAN_SSH_KEY` as well. Coordinate with
   pushes to Telecast `main` so an automatic deploy cannot arrive partway through
   retargeting. Once ready, use the next approved release to verify the reported
   image digest matches the running image.
2. Set up [Caddy and public HTTPS](public-https.md#bring-up-the-public-route),
   using the replacement IP and interface in the firewall rules. Change only
   the Telecast hostname's DNS records; remove any stale `AAAA` record if IPv6
   is not ready. Verify trusted public HTTPS and sign-in from outside the tailnet
   after DNS and certificate issuance settle. Do not change the blog's DNS.
3. Verify public and private `/up`, the signed-in dashboard, and private `ray`
   access; check that Caddy and Telecast return without intervention after an
   approved reboot. If the handover fails, use Fly if available. Restore old
   Titan DNS or Actions targeting only if the old host is known healthy and
   trusted; pointing back to a lost host is not a rollback.

For a tabletop, confirm who can access the prerequisites and walk the sequence
without copying secrets into notes, provisioning a VPS, changing DNS or Actions,
or publishing. A live recovery drill and Fly retirement are separate decisions.
