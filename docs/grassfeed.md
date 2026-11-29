# Move Grassfeed from Fly to Titan

Grassfeed serves `/<username>/stars.rss` from GitHub's public stars API and
caches responses only in memory. The checked-in Fly configuration has no
volume. Check the **live** Fly inventory before assuming there is nothing to
transfer. Keep the Fly app running until Titan and its consumers are verified.

## 1. Inventory Fly and stage Titan

From an authenticated Fly CLI, confirm the app and its organization, then run:

```sh
fly status -a grassfeed
fly machine list -a grassfeed
fly volumes list -a grassfeed
fly certs list -a grassfeed
fly secrets list -a grassfeed
```

Check the Machine configurations for mounts and record any custom domains,
secret names (not values), and known subscribers, especially IFTTT. If any
unexpected persistent storage or external data dependency exists, stop before
retirement. Identify its owner, make an off-host backup, verify a test restore
and the migrated content, and get separate approval before deleting any data.
If no storage exists, record that no data transfer is needed; GitHub remains
the source of truth. Recover or replace `GITHUB_TOKEN` from the operator's
credential store; Fly lists secret names, not values. Use a credential scoped
to reading public repositories, not the CI or registry credential.

On Titan, use the [private operator SSH access](private-administration.md).
Build the approved Grassfeed source in a temporary directory on Titan from
an archive (`git archive` from the Grassfeed checkout; no Git credentials on
Titan). Use the same default Dockerfile target as Actions:

```sh
sudo podman build -t localhost/grassfeed:titan /path/to/extracted/grassfeed
sudo install -d -m 0755 /etc/skyhook
sudo sh -c 'umask 077; set -C; : > /etc/skyhook/grassfeed.env'
sudoedit /etc/skyhook/grassfeed.env
```

Use a `GITHUB_TOKEN=...` line in `/etc/skyhook/grassfeed.env` (`root:root`, mode
0600). Do not commit or log its contents. Confirm `127.0.0.1:3001` is free
and `10.208.54.0/24` does not overlap existing routes, networks or the tailnet.
If routed traffic is denied, stage [app-specific UFW egress rules](telecast.md#start-the-service-and-set-up-private-https)
using `grassfeed0` and `10.208.54.0/24` instead of Telecast's bridge and subnet:
allow TCP/443 outbound and TCP/UDP 53 only to Titan's actual upstream
resolvers on its uplink. Do not change Telecast's rules.

From the approved Skyhook checkout on Titan:

```sh
sudo ./host/skyhook grassfeed
sudo podman port systemd-grassfeed 8080/tcp
curl --fail-with-body http://127.0.0.1:3001/up
curl --fail-with-body http://127.0.0.1:3001/grassdog/stars.rss
```

Expect loopback-only `127.0.0.1:3001`, HTTP 200 on `/up`, and a valid feed with
items from GitHub. `/up` alone does not exercise DNS, HTTPS egress or the token.
Once the backend works, point `grassfeed.raygrasso.com` at Titan's verified
public IP using the [public HTTPS runbook](public-https.md). Apply
`sudo ./host/skyhook proxy` to load the separate Caddy site without restarting
Telecast. Check both hostnames over trusted public HTTPS from outside the
tailnet. Do not expose the Grassfeed backend port.

## 2. Enable digest deploys from `main`

The release workflow only deploys after tests pass on a push to
`grassdog/grassfeed` `main`. Provision these before the first approved app
push, following the [Telecast release pattern](telecast-release.md):

1. Run `sudo ./host/skyhook grassfeed-release`. Install a dedicated Ed25519
   deploy public key in `/var/lib/skyhook/grassfeed-deploy/.ssh/authorized_keys`,
   owned by root, mode 0644. Each deploy key line must start with
   `restrict,command="/usr/bin/sudo -n /usr/local/sbin/skyhook-grassfeed-release"`.
   Do not reuse the Telecast or operator key. The forced command accepts only
   a digest on stdin; manual `status` and `rollback` require operator access.
2. Set up a root-only Podman auth file `/etc/skyhook/grassfeed-registry.json`
   (mode 0600). Use a dedicated GHCR read-only credential allowed to pull
   `ghcr.io/grassdog/grassfeed`. Keep the package private and allow only trusted
   Grassfeed maintainers and the Grassfeed workflow to publish. If the package
   is new, confirm package read access once the workflow publishes the first
   image, then rerun the Titan job if needed. Leave Fly available throughout.
3. Create the `titan` Actions environment in Grassfeed, restricted to `main`.
   Use a Tailscale federated GitHub Actions credential restricted to
   `tag:grassfeed-ci`, with Auth Keys write permission. Get the current prefix
   with `gh api repos/grassdog/grassfeed/actions/oidc/customization/sub --jq .sub_claim_prefix`
   and append `:environment:titan` for the subject. At preparation time the
   API returned `repo:grassdog/grassfeed`, not Telecast's immutable subject.
   Grant the CI tag only Titan's private TCP/22. Check the effective policy,
   including broader grants, and verify a fresh operator login before closing
   the existing session.
4. Set environment variables `TAILSCALE_CLIENT_ID`, `TAILSCALE_AUDIENCE`,
   `TITAN_SSH_HOST` (Titan's private address), and `TITAN_SSH_KNOWN_HOSTS`
   (the host key for that exact address, verified out of band). Set the
   environment secret `TITAN_SSH_KEY` to the dedicated private deploy key.

After the approved push, check that CI succeeded, the digest from Actions
matches `sudo skyhook-grassfeed-release status`, and both `/up` and a real
public feed URL work. Verify rollback with `sudo skyhook-grassfeed-release rollback`
and `status`, then redeploy the approved image and recheck the feed. The
rollback image is retained locally; keep the `localhost/grassfeed:previous`
tag. Do not retire Fly on the strength of readiness or CI alone.

## 3. Switch feed readers and retire Fly

1. Compare Fly and Titan feeds for known usernames while both serve traffic.
   Compare item GUIDs and links, not the channel URL or generated timestamps;
   account for any intervening star changes. Confirm that a second existing
   GitHub user also works, an unknown user is a 404, and Telecast still serves
   its existing hostname. Re-run the primary feed after a restart or cache expiry.
2. Update known feed readers and IFTTT subscriptions to
   `https://grassfeed.raygrasso.com/<username>/stars.rss` and verify a poll
   with each production consumer. Fly's `grassfeed.fly.dev` address cannot
   redirect traffic after destruction. Keep Fly up if a subscriber still
   depends on it; switch subscribers back to Fly if Titan fails verification.
3. Record the verified feed comparison, data inventory (or verified restore
   if needed), deployed digest, and consumer check. Recheck the Fly app identity
   and live inventory immediately before retirement. Only after all gates are
   green and no deletion would include unapproved persistent data, destroy
   **only** `grassfeed` with `fly apps destroy grassfeed`. Remove its old GitHub
   `FLY_API_TOKEN` secret and revoke the Fly token only if confirmed dedicated
   to this app; do not change shared credentials or other Fly apps.
4. Verify the Fly app is no longer listed and its public URL no longer serves
   the feed, then recheck Titan's feed and the production consumers.
