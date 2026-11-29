# Release and roll back Telecast on Titan

[Telecast's GitHub Actions workflow][workflow] builds its production container
after checks pass on a push to `main`. It publishes the image to private GHCR
and sends only its digest to Titan. Fly remains a separate, unchanged job.
Expect a brief Telecast interruption when Titan restarts the container. The
proxy, other apps, and `/etc/skyhook/telecast.env` are not changed by a release.

## Prepare Titan before enabling the workflow

1. Start with healthy [Telecast](telecast.md) and [public HTTPS](public-https.md).
   Follow the [dedicated bridge setup or migration](telecast.md#start-the-service-and-set-up-private-https)
   first, including staging the UFW rules before starting or restarting the
   container. Then, as `ray` over private SSH, install the release helper:

   ```sh
   sudo ./host/skyhook telecast-release
   ```

   Verify outbound GitHub HTTPS and the signed-in dashboard as well as public and private `/up`;
   `/up` alone does not exercise GitHub. Confirm `sudo skyhook-telecast-release
   status` reports the healthy baseline before enabling deploys. Keep public
   TCP/22 and TCP/3000 closed.
2. Generate a dedicated Ed25519 key for Actions, separate from `ray`'s key.
   With `sudoedit`, create `/var/lib/skyhook/telecast-deploy/.ssh/authorized_keys`
   as a root-owned `0644` file. Make the only line the following, replacing the
   placeholder with the deploy key's complete public line:

   ```text
   restrict,command="/usr/bin/sudo -n /usr/local/sbin/skyhook-telecast-release" <deploy public key>
   ```

   Do not grant this account a password, other SSH keys, or group memberships.
   The forced command ignores a requested remote command; sudo permits only
   the root-owned helper with no arguments. No other image source, service,
   shell, forwarding, or rollback operation is delegated to Actions. A release
   is trusted to run application code with Telecast's own runtime credentials;
   keep write access to the image package limited to trusted Telecast maintainers
   and its workflow.
3. Give Titan a dedicated GHCR read credential for the private
   `grassdog/telecast` package: a classic PAT with `read:packages` only, from a
   principal granted read access to the package. Don't reuse the blog token or
   give this token to Actions. Set a root-only persistent Podman auth file:

   ```sh
   sudo sh -c 'umask 077; podman login --authfile /etc/skyhook/telecast-registry.json ghcr.io'
   sudo chmod 0600 /etc/skyhook/telecast-registry.json
   ```

   Enter the GHCR username and token at the prompts. Confirm the package is
   private and permits `grassdog/telecast` Actions to publish. If the package
   does not yet exist, grant reader access and confirm Titan can pull after its
   first publish, then rerun the failed Titan job. Keep Fly available throughout.

## Configure Telecast Actions

Create a `titan` environment in `grassdog/telecast` restricted to `main`. Use a
[Tailscale federated identity][wif] with the GitHub Actions issuer
(`https://token.actions.githubusercontent.com`), the Auth Keys write scope, and
only `tag:telecast-ci`. Telecast uses GitHub's immutable OIDC subject format.
Set the exact subject below. The legacy subject without the IDs was rejected
with HTTP 403.

```text
repo:grassdog@74987/telecast@1327721443:environment:titan
```

If the repository changes, verify its `sub_claim_prefix` before configuring
trust. For the current repository, run:

```sh
gh api repos/grassdog/telecast/actions/oidc/customization/sub --jq .sub_claim_prefix
```

In the tailnet policy, grant that tag access only to Titan on TCP/22; verify
it does not inherit a broader grant. Do not change `ray`'s private access or
permit public SSH.

| Environment setting | Value |
| --- | --- |
| Variable `TAILSCALE_CLIENT_ID` | Tailscale federated identity client ID |
| Variable `TAILSCALE_AUDIENCE` | Audience configured for that identity |
| Variable `TITAN_SSH_HOST` | Titan's private Tailscale IPv4 address or MagicDNS name |
| Variable `TITAN_SSH_KNOWN_HOSTS` | One known_hosts line for that exact host; verify the host key out of band using the private admin runbook |
| Secret `TITAN_SSH_KEY` | The dedicated deploy private key, not an operator key |

## Verify a release and roll back

1. Push a release to Telecast `main` after provisioning. Check the Titan job
   succeeds and its image digest matches `sudo skyhook-telecast-release status`
   on Titan via `ssh titan` as `ray`. Confirm private Serve and public HTTPS
   `/up` both return 200 and the signed-in dashboard loads. Confirm Fly is
   still reachable. Do not publish a post.
2. Verify the deploy identity denies a shell, forwarding, and any sudo
   command besides the argument-free release helper. For a non-disruptive
   failure check, run the job against a nonexistent digest in a controlled
   version of the invocation; GHCR should reject the pull, the job must be red,
   and `status` should still show the same image. Exercise an unhealthy-image
   failure and automatic recovery in a controlled environment, not by pushing
   a broken app to `main` (which also deploys to Fly).
3. To restore the previous healthy image, stop any queued Titan deployments
   and run from your private operator session:

   ```sh
   sudo skyhook-telecast-release rollback
   sudo skyhook-telecast-release status
   ```

   Compare the running image to the earlier release, then check private and
   public `/up`. The first rollback point is the original local image, which
   may have no GHCR digest; record its image ID before releasing. Rollback uses
   the retained `localhost/telecast:previous` image and does not contact GHCR.
   Keep that tag and `localhost/telecast:titan` when cleaning up old images.
   Repeating rollback does not flip back. The next successful release advances
   the rollback point.

If a candidate does not become healthy, the helper attempts to restore the
prior image and still returns a failure to GitHub Actions. Run `status` and
check `sudo journalctl -u telecast.service` if restoration fails. If a job or
host was abruptly stopped during a restart, inspect the running image and
health instead of assuming activation or recovery completed. If necessary, use
the retained rollback image from the private operator session. Host-loss
recovery, monitoring, and Fly cutover are separate work.

[workflow]: https://github.com/grassdog/telecast/blob/main/.github/workflows/ci.yml
[wif]: https://tailscale.com/kb/1581/workload-identity-federation
