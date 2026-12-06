import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DIGEST = "sha256:" + "a" * 64
BAD_DIGEST = "sha256:" + "b" * 64

# Keep the real release control flow; fake only the commands that affect the host.
HOST = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

state_file = Path(os.environ['TEST_STATE'])
state = json.loads(state_file.read_text())
app = os.environ['TEST_APP']
command = Path(sys.argv[0]).name
args = sys.argv[1:]
active = f'localhost/{app}:titan'
container = f'systemd-{app}'

if command == 'systemctl':
    assert args[-1] == f'{app}.service', args
    if args[0] == 'restart':
        state['running'] = state['images'][active]
        state['restarts'] += 1
    else:
        assert args[0] == 'reset-failed', args
elif command == 'curl':
    assert app != 'matter-mcp', args
    port = {'telecast': 3000, 'grassfeed': 3001}[app]
    assert args[-1] == f'http://127.0.0.1:{port}/up', args
    print('503' if state['running'] == 'unready' else '200')
elif command == 'podman':
    if args[0] == 'exec':
        assert app == 'matter-mcp', args
        assert args[1:] == [container, 'node', '/app/deploy/healthcheck.js'], args
        sys.exit(1 if state['running'] == 'unready' else 0)
    if args[:2] == ['container', 'inspect']:
        assert args[-1] == container, args
        print(state['running'])
    elif args[:2] == ['image', 'inspect']:
        image = state['images'].get(args[-1], args[-1])
        if image not in state['images'].values():
            sys.exit(1)
        print(image)
    elif args[:2] == ['image', 'exists']:
        sys.exit(0 if args[-1] in state['images'] else 1)
    elif args[0] == 'pull':
        assert args[1:4] == ['--quiet', '--authfile', f'/etc/skyhook/{app}-registry.json'], args
        ref = args[-1]
        assert ref.startswith(f'ghcr.io/grassdog/{app}@sha256:'), args
        state['images'][ref] = {'a': 'candidate', 'b': 'unready'}[ref[-1]]
    elif args[0] == 'tag':
        state['images'][args[2]] = args[1]
    else:
        raise AssertionError(args)
else:
    assert command == 'sleep', command
state_file.write_text(json.dumps(state))
"""


class HostRelease(unittest.TestCase):
    def fixture(self, app):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        fake = root / "fake-host"
        fake.write_text(HOST)
        fake.chmod(0o755)
        for name in ("curl", "podman", "sleep", "systemctl"):
            (root / name).symlink_to(fake)

        helper = root / f"skyhook-{app}-release"
        helper.write_text(
            (ROOT / "host/release").read_text()
            .replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin", f'export PATH="{root}:$PATH"')
            .replace("/run/lock/", f"{root}/")
        )
        helper.chmod(0o755)
        state = root / "state.json"
        active = f"localhost/{app}:titan"
        previous = f"localhost/{app}:previous"
        state.write_text(json.dumps({
            "images": {active: "initial"}, "running": "initial", "restarts": 0,
        }))

        def invoke(*args, digest=""):
            return subprocess.run(
                [str(helper), *args], input=digest + "\n", text=True, capture_output=True,
                env={**os.environ, "TEST_APP": app, "TEST_STATE": str(state)}, timeout=20,
            )

        return invoke, lambda: json.loads(state.read_text()), active, previous

    def test_digest_release_recovers_from_unready_image(self):
        for app in ("matter-mcp", "telecast", "grassfeed"):
            with self.subTest(app=app):
                release, state, active, previous = self.fixture(app)
                result = release(digest=DIGEST)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(state()["running"], "candidate")
                self.assertEqual(state()["images"][previous], "initial")

                result = release(digest=BAD_DIGEST)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Restored", result.stderr)
                self.assertEqual(state()["running"], "candidate")
                self.assertEqual(state()["images"][active], "candidate")
                self.assertEqual(state()["images"][previous], "initial")

                result = release("rollback")
                self.assertEqual(result.returncode, 0, result.stderr)
                result = release("status")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), "initial")

if __name__ == "__main__":
    unittest.main()
