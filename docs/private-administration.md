# Bring Titan under private administration

Skyhook supports a fresh **Debian 13** VPS with stock OpenSSH (`ssh.service`, TCP/22).
Tailscale provides the private path; OpenSSH still authenticates your Unix user
with your SSH key. This setup does not deploy any apps or open web ports.

## Before choosing a VPS

Prefer an Australian region if it fits the workload and budget. Record the
normal monthly costs (not introductory rates) in your own notes:

| Item | A$/month including applicable tax |
| --- | ---: |
| VPS compute (record provider, plan, region and date) | |
| Persistent storage (if included, record A$0) | |
| Public IPs, expected bandwidth/overage and other provider fees | |
| Paid backups, monitoring, Tailscale or other extras (if any) | |
| **Total — must be less than A$15/month** | |

For a foreign-currency bill, record the exchange rate and include any conversion
fees. Budget some headroom for variable charges and exchange rates.

## Bootstrap and cut over

1. Provision the VPS with an SSH public key and a sudo-capable login. Use a fresh
   image with key-only SSH, no custom SSH listeners or service overrides, and no
   other remote administration services. Restrict
   temporary provider ingress for TCP/22 to your bootstrap IPs, for both address
   families your VPS exposes. Before changing access, test a provider console
   login with sudo or test the provider's rescue mode and confirm you can mount
   the VPS disk. If the console requires a password, set a local console password
   without enabling SSH password or keyboard-interactive authentication. Verify
   the VPS's SSH host key fingerprint out of band (for example, run
   `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the console).
2. From your Skyhook checkout, copy the host files and log in over bootstrap SSH.
   Replace `operator@PUBLIC_IP` with your actual target (bracket a literal IPv6
   address for `scp`). Before cutover, verify that the off-tailnet probe source
   can reach TCP/22 on each assigned public address through the temporary rules.

   ```sh
   scp -r host operator@PUBLIC_IP:
   ssh operator@PUBLIC_IP
   ```

   On the VPS, run bootstrap and enroll it interactively:

   ```sh
   sudo ./host/skyhook bootstrap
   sudo tailscale up --hostname=titan --accept-dns=false --ssh=false
   tailscale ip -4
   ```

   Open Tailscale's sign-in URL yourself; do not share it or put a reusable auth
   key in Skyhook. Use an operator-only tailnet or restrict the tailnet policy so
   only operator devices can reach Titan on TCP/22. Approve devices if your
   tailnet requires it. Check Titan's node-key expiry and plan reauthorization
   before it expires (or use your tailnet's policy for long-lived servers).
3. From your authorized device, open a **new** SSH connection directly to the
   Tailscale IPv4 address from step 2. Verify the same SSH host key fingerprint,
   then confirm you can use sudo. Run `lock` in that private session only:

   ```sh
   ssh -o ControlPath=none operator@TAILSCALE_IPV4
   sudo -v
   sudo ./host/skyhook lock "$SSH_CONNECTION"
   ```

   `lock` refuses a public SSH connection. It replaces only Skyhook's own
   firewall table and does not restart SSH. SSH applies the same rule before it
   starts on boot. Keep the first private session open and verify that a second
   new private SSH login and sudo work.
4. From **outside the tailnet**, test TCP/22 on every public IPv4 and IPv6
   address. Use the same source that reached public SSH before cutover, with the
   source-restricted provider rule unchanged. For example, use
   `ssh -F /dev/null -o ConnectTimeout=5 -o BatchMode=yes operator@PUBLIC_IP`.
   The TCP connection must time out or be refused. A host key prompt, SSH banner
   or authentication failure means public SSH is still reachable. Keep the narrow
   probe exceptions only for the duration of the rerun and reboot checks below.

## Verify rerun and reboot

- From a private SSH session, rerun `sudo ./host/skyhook bootstrap` and
  `sudo ./host/skyhook lock "$SSH_CONNECTION"`. Enrollment is one-time; do not
  rerun `tailscale up` if Titan is still joined. The existing private session and
  a new private login with sudo must work; public TCP/22 must still fail.
- When you're ready for downtime, reboot from that private session with
  `sudo systemctl reboot`. Wait for the host, open a new private SSH session, and
  confirm sudo works and the boot ID (`cat /proc/sys/kernel/random/boot_id`) has
  changed. Check public TCP/22 again on every assigned family. Record results
  alongside the monthly cost calculation.
- Remove all temporary provider TCP/22 rules after validation, then confirm you
  can still log in privately. Private access needs no inbound public TCP/22 rule.

## Recover through the provider console

If private SSH stops working, first check `systemctl status tailscaled ssh` and
`tailscale status` at the console. Fix tailnet policy, enrollment, or the service
if possible. For a break-glass public login, restrict provider TCP/22 to your
current public IP(s) before removing the Skyhook rule. At the console:

```sh
sudo rm -f /etc/systemd/system/ssh.service.d/skyhook.conf
sudo systemctl daemon-reload
sudo /usr/sbin/nft delete table inet skyhook
sudo systemctl start ssh.service
```

If the table is already absent, continue with `systemctl start`. Reapply `lock`
from a working private session and remove temporary provider rules once recovered.
If you only have rescue mode, delete the drop-in on the mounted VPS disk and
reboot into the normal image; the live nftables rule does not survive reboot
without the drop-in.
Do not run a global `nft flush ruleset` or reload a firewall configuration that
does so: it can remove Skyhook and Tailscale rules. Keep provider TCP/22 closed
independently of the host firewall during normal operation.

## Using an Amp orb

`.agents/setup` installs the clients and local firewall verification tools; run
it manually if the current orb predates this change. To check the scripts and
load the rule twice in an isolated network namespace (not the orb's firewall):

```sh
shellcheck .agents/setup host/skyhook
unshare -Urn bash -ec '/usr/sbin/nft -f host/ssh-guard.nft; /usr/sbin/nft -f host/ssh-guard.nft'
```

An orb outside the tailnet can act as a public probe if its IP is allowed by the
temporary provider rule. Do private login and sudo checks from your authorized
device; the orb setup does not enroll the orb in your tailnet.
