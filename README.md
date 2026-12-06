# Skyhook

A toolchain for building out my cloud computer, Titan.

Start with [Titan's private administration runbook](docs/private-administration.md)
to bring a fresh VPS under Skyhook management. The runbook includes the cost
check, private SSH cutover, reboot checks, and console recovery.

Once private SSH works, [run Telecast privately on Titan](docs/telecast.md).
Then [serve Telecast over public HTTPS](docs/public-https.md) without retiring Fly.
See [Telecast releases](docs/telecast-release.md) for GitHub Actions deployment
and rollback, or [recover Telecast after losing Titan](docs/telecast-recovery.md).

[Grassfeed](docs/grassfeed.md) covers Titan deployment and how to verify the Fly cutover.
[Matter MCP](docs/matter-mcp.md) covers the private tunnel's Quadlet cutover, releases, and recovery.
