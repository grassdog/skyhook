# Run Telecast privately on Titan

Start from [a privately administered Debian 13 Titan](private-administration.md).
Use your named operator account over private SSH with `sudo`. Leave Fly running
and leave the provider firewall unchanged. This setup needs no database,
persistent volume, public DNS changes, or inbound public web ports.

## Stage the image and runtime configuration

On your workstation, from a trusted checkout of the
[Telecast repository](https://github.com/grassdog/telecast), archive the commit
you want to run. Copy that archive and Skyhook's `host` directory over private
SSH. The archive contains tracked source only; it needs no app secrets or GitHub
checkout credentials on Titan.

```sh
# From the Telecast checkout:
git rev-parse HEAD
git archive --format=tar HEAD -o "$HOME/telecast-source.tar"
scp "$HOME/telecast-source.tar" titan:
# From the Skyhook checkout:
scp -r host titan:
```

On Titan, install Podman and build Telecast's existing production image once.
Record the commit from `git rev-parse HEAD` for recovery. Do not rebuild the image
as part of a same-input Skyhook rerun.

```sh
sudo apt-get update
sudo apt-get install podman
build_dir=$(mktemp -d)
tar -xf "$HOME/telecast-source.tar" -C "$build_dir"
sudo podman build --target production -t localhost/telecast:titan "$build_dir"
rm -r -- "$build_dir"
rm -- "$HOME/telecast-source.tar"
```

Restore `/etc/skyhook/telecast.env` from your off-host copy, owned by `root:root`
with mode `0600`. For a first install, create it empty without replacing an
existing file, then edit it with `sudoedit`:

```sh
sudo install -d -m 0755 /etc/skyhook
sudo sh -c 'umask 077; set -C; : > /etc/skyhook/telecast.env'
sudoedit /etc/skyhook/telecast.env
```

Use one literal `NAME=value` per line, without `export`, surrounding quotes,
or shell interpolation. In particular, keep the `$` characters in the bcrypt
hash literal. Do not copy credentials into the source tree, build args, or shell
history. Use `sudoedit` only to restore or deliberately change settings, not on
a same-input rerun.

- Restore `PASSWORD_HASH` and `SECRET_KEY_BASE` for login and Rails sessions.
- Restore `GITHUB_TOKEN` with Contents read/write access to `grassdog/grizzlebit.com`.
  Keep `GITHUB_REPO=grassdog/grizzlebit.com` and `PUBLISH_TZ=Australia/Perth`.
- Restore `BLUESKY_HANDLE`, `BLUESKY_APP_PASSWORD`, `MASTODON_BASE_URL` (the HTTPS
  origin), and `MASTODON_ACCESS_TOKEN` from the existing production configuration.
- Set `WARM_INDEX_ON_BOOT=true` to match Fly. The public blog stays at
  `https://www.grizzlebit.com`, the default for `BLOG_BASE_URL`.

See Telecast's [credentials guide](https://github.com/grassdog/telecast/blob/main/docs/operations.md).

## Start the service and set up private HTTPS

Telecast uses a dedicated Podman bridge, `telecast0`, on `10.208.53.0/24`.
Check that this subnet does not overlap any local or tailnet routes before
installing it. Keep other apps off this bridge. Rails listens inside its own
network namespace; Podman publishes it only to `127.0.0.1:3000` on Titan.

On Titan with UFW active and routed traffic denied, stage the following
persistent egress rules **before** starting or restarting Telecast. Use the
actual public egress interface and reachable IPv4 upstream DNS servers if they
differ on a rebuilt host. These rules do not open any inbound ports.

```sh
sudo ufw route allow in on telecast0 out on enp1s0 proto tcp \
  from 10.208.53.0/24 to any port 443
for resolver in 108.61.10.10 108.61.115.10; do
  for protocol in udp tcp; do
    sudo ufw route allow in on telecast0 out on enp1s0 proto "$protocol" \
      from 10.208.53.0/24 to "$resolver" port 53
  done
done
```

Run `sudo ./host/skyhook telecast` to install the network and container Quadlets
and start Telecast. It does not rebuild or pull the image, rewrite the env file,
or restart an already-running service. When migrating an existing container to
`telecast0`, schedule a brief outage and run `sudo systemctl restart telecast.service`
once after applying Skyhook. With the same image still running, verify:

```sh
sudo podman inspect --format '{{json .NetworkSettings.Networks}}' systemd-telecast
sudo podman port systemd-telecast 3000/tcp
sudo podman exec systemd-telecast curl -q --noproxy '*' -fsS \
  --connect-timeout 5 --max-time 10 -o /dev/null \
  -w 'GitHub HTTP %{http_code}\n' https://api.github.com/
```

Expect network `telecast`, the loopback port mapping, and `GitHub HTTP 200`.
Check the signed-in dashboard and both configured HTTPS routes before removing
the temporary rules for the old container IP on `podman0`. Use `sudo ufw status
numbered` to identify only those old rules; re-list after each deletion because
the numbers change. Do not change the global routed policy. If migration fails,
reapply the prior Skyhook host files and restart Telecast; if reverting to
`podman0`, inspect the restored container's IP before reusing its temporary rules.

Use Tailscale **Serve**, not Funnel, to give the browser a trusted HTTPS origin
for Telecast's Secure session cookie. Enable MagicDNS and HTTPS certificates in
the tailnet first. Enabling certificates makes the node's full DNS name visible
in public certificate transparency logs, not the service itself. In a shared
tailnet, make sure the effective access policy allows Titan TCP/8443 only from
the intended operator devices before enabling the route. Confirm TCP/8443 is
unused by other Serve or Funnel routes with `sudo tailscale serve status` and
`sudo tailscale funnel status`.

```sh
sudo tailscale serve --bg --https=8443 http://127.0.0.1:3000
sudo tailscale serve status
```

Confirm the output says **tailnet only** for this route, and use the full HTTPS
URL printed by Serve. Background Serve configuration persists across reboot;
leave it in place on same-input Skyhook reruns.

## Verify from your devices

1. On an authorized tailnet device, append `/up` to the private URL and check
   for HTTP 200 without bypassing certificate validation. In a browser, sign in
   and confirm the dashboard loads and stays signed in after a refresh. Do not
   publish a real post for this check.
2. Confirm `curl -fsS http://127.0.0.1:3000/up` works on Titan and `sudo podman
   port systemd-telecast 3000/tcp` reports `127.0.0.1:3000`. From outside the
   tailnet, verify connections to TCP/3000
   and TCP/8443 fail on each of Titan's public IPv4 and IPv6 addresses. From
   the same device, request the private HTTPS URL directly: it must also fail.
   This checks for accidental Funnel exposure, which can bypass Titan's public
   addresses. The existing Fly URL is not part of this check.
3. While requesting `/up` repeatedly from the private device, record
   `systemctl show -p InvocationID telecast.service` and privately record the
   checksum (`sudo sha256sum /etc/skyhook/telecast.env`) and ownership/mode
   (`sudo stat -c '%U:%G %a' /etc/skyhook/telecast.env`). Rerun
   `sudo ./host/skyhook telecast`. Confirm the checks stay green, the ID and
   file metadata/checksum are unchanged, and your signed-in browser still works.
4. Reboot Titan during a planned maintenance window. After reconnecting, confirm
   `systemctl is-active telecast.service` reports `active` and repeat the private
   health and browser checks without running Skyhook or re-enabling Serve.

If startup fails, use `sudo journalctl -u telecast.service -b` and
`sudo tailscale serve status`; don't share raw output containing private values.
