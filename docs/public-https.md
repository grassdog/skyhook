# Serve Telecast over public HTTPS

Start with [Telecast working privately on Titan](telecast.md). This adds
`https://telecast.raygrasso.com` through Caddy without changing Fly,
`https://www.grizzlebit.com`, or the existing Telecast container and secrets.
Keep the private Tailscale Serve URL on TCP/8443 and use `ray` over private SSH
with `sudo` to administer Titan. Leave direct root SSH disabled.

## Bring up the public route

1. Keep public TCP/80 and 443 closed at the provider firewall while installing
   Caddy. Confirm no other service owns those ports on Titan and that no
   existing Caddy configuration needs to be retained. The Debian package can
   start with a default web page before Skyhook applies the actual routes.
2. Copy the Skyhook `host` directory to Titan over private SSH and run
   `sudo ./host/skyhook proxy`. It installs and boot-enables Caddy, validates and
   installs `host/Caddyfile`, and loads it without restarting the Telecast
   service. `host/Caddyfile` owns the full proxy configuration: make route
   changes there, not in `/etc/caddy/Caddyfile` on Titan. Repeat the same
   command to reapply it.
3. If Titan's host firewall denies inbound traffic by default, also allow
   TCP/80 and 443 there. On Titan with active UFW, use the rules below. Use the
   actual public interface and address if they differ on a rebuilt host.
   Keep UFW enabled and leave private access rules intact.

   ```sh
   sudo ufw allow in on enp1s0 proto tcp from 0.0.0.0/0 to 149.28.177.121 port 80
   sudo ufw allow in on enp1s0 proto tcp from 0.0.0.0/0 to 149.28.177.121 port 443
   sudo ufw status
   ```

   These rules allow only IPv4 web traffic. If Caddy works locally but public
   requests and ACME challenges time out, check the host firewall as well as
   the provider firewall.
4. Allow inbound TCP/80 and 443 in the provider firewall on the public IP
   families you intend to use. Point an `A` record for `telecast.raygrasso.com`
   at Titan's public IPv4 address. Only add an `AAAA` record if public IPv6
   routes to Titan and both firewalls allow the same web ports. If the DNS provider
   offers proxying, use DNS-only records so browsers reach Caddy directly.
   Caddy obtains and renews the public certificate, redirects HTTP to HTTPS,
   and forwards to the loopback backend at `127.0.0.1:3000`. Leave public
   TCP/22, 3000, 8443, and Caddy's local admin port 2019 closed. Do not use
   Tailscale Funnel.

## Verify without cutting over

1. From off the tailnet, request `https://telecast.raygrasso.com/up` and expect
   HTTP 200 without bypassing certificate validation. Request the HTTP URL
   and check that it redirects to HTTPS. Repeat with each IP family published
   in DNS. In a browser, sign in on the public hostname and refresh to confirm
   the session survives. Do not publish a real post yet.
2. From off the tailnet, verify TCP/22, 3000, 8443, and 2019 cannot be reached
   at each of Titan's public IPv4 and IPv6 addresses (if present). Request the
   private Serve URL from off the tailnet as well; it must still fail. On the
   tailnet, confirm the private Serve `/up` URL and a fresh `ray` SSH login with
   `sudo` still work.
3. While requesting public `/up` repeatedly, reapply `sudo ./host/skyhook proxy`
   with unchanged inputs. Check that the requests stay green and that
   Telecast's systemd `InvocationID` and env file checksum remain unchanged.
   Compare the checksum privately; do not share it in logs or issue comments.
4. After an approved maintenance reboot, check that the public `/up` URL works
   again without manually starting Caddy or Telecast. Check the private URL and
   SSH too. For troubleshooting, use
   `sudo journalctl -u caddy.service -u telecast.service -b` on Titan.

If the first public route needs to be withdrawn, close public TCP/80 and 443
at the provider firewall, remove any host firewall rules added for this route,
and remove the new DNS records. This doesn't change private Serve or Fly.
Once the proxy hosts more apps, remove only the affected hostname from the
Caddyfile and reapply it instead of closing the shared ports.

Keep Fly running. The [cutover and recovery ticket][cutover] owns the real
publish check, host-loss recovery, and any decision to retire Fly.

## Add and release another app independently

Give the new app its own image, Quadlet, systemd service, and env file. Follow
the [Telecast Quadlet][quadlet] pattern with a different loopback port (for
example `127.0.0.1:3001`), no public backend port, and its own root-owned
`0600` env file restored from an off-host copy. Start it and check its health
on Titan before adding a public hostname. Let the app enforce its own sign-in.

Add its hostname as a separate block in `host/Caddyfile`, preserving Telecast's
block. Point the new hostname's DNS to Titan and reapply `skyhook proxy` for a
graceful reload. Check both apps through their own HTTPS URLs. For subsequent
releases that don't change routing, stage the new image under that app's image
tag, then restart **only** its systemd service and check its health. Do not
restart Telecast or reload Caddy for an image-only release of another app.

[cutover]: https://github.com/grassdog/skyhook/issues/7
[quadlet]: ../host/telecast.container
