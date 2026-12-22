# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.


"""What servers and CI trust: the release key, image signatures, pinned actions and locked packages."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
WORKFLOWS = ROOT / ".github" / "workflows"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import check_action_pins  # noqa: E402

RELEASE_KEY = "F920545F4D322CD95D01A0E766BE10D892319828"
GITHUB_KEY = "968479A1AFF927E37D1A566BB5690EEEBB952194"
COMMIT = "a" * 40
DIGESTS = {"api": "sha256:" + "1" * 64, "web": "sha256:" + "2" * 64}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def bash(script: str, env: dict | None = None, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", "set -euo pipefail\n" + script], capture_output=True, text=True,
        env={"PATH": os.environ["PATH"], **(env or {})}, **kw,
    )


def write_exec(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


class ReleaseKeyTests(unittest.TestCase):
    def test_every_copy_pins_the_same_key(self) -> None:
        for name in ("release-tag.sh", "install-vps.sh"):
            self.assertIn(f"\nRELEASE_KEY_FINGERPRINT={RELEASE_KEY}\n", read(SCRIPTS / name), name)
            self.assertIn(f"\nRETIRED_KEY_FINGERPRINT={GITHUB_KEY}\n", read(SCRIPTS / name), name)
        for name in ("SELF_HOSTING.md", "RELEASE_PROCESS.md"):
            self.assertIn(RELEASE_KEY, read(ROOT / "docs" / name), name)

        def block(name: str) -> str:
            text = read(SCRIPTS / name)
            return text[text.index("# >>> release verification"):text.index("# <<< release verification")]

        self.assertEqual(block("install-vps.sh"), block("release-tag.sh"))
        self.assertIn(read(SCRIPTS / "release-signing-key.asc").strip(), read(SCRIPTS / "install-vps.sh"))

    @unittest.skipUnless(shutil.which("gpg"), "Requires gpg")
    def test_bundled_key_is_the_release_key_and_public_only(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            out = subprocess.run(
                ["gpg", "--batch", "--show-keys", "--with-colons", str(SCRIPTS / "release-signing-key.asc")],
                capture_output=True, text=True, env={"PATH": os.environ["PATH"], "GNUPGHOME": home}, check=True,
            ).stdout
        self.assertEqual(re.findall(r"^fpr:+([0-9A-F]+):", out, re.M), [RELEASE_KEY])
        self.assertNotRegex(out, r"(?m)^(sec|ssb):")

    def test_only_a_single_valid_signature_by_the_pinned_primary_key_counts(self) -> None:
        def ok(status: str, code: int = 0) -> bool:
            git = f"git() {{ cat <<'EOF' >&2\n{status}\nEOF\nreturn {code}; }}\n"
            return bash(f'. "{SCRIPTS}/release-tag.sh"\n{git}release_signature_ok commit x').returncode == 0

        valid = "[GNUPG:] VALIDSIG {0} 2026-12-21 1 0 4 0 22 8 00 {1}"
        subkey = "B" * 40
        self.assertTrue(ok(valid.format(RELEASE_KEY, RELEASE_KEY)))
        self.assertTrue(ok(valid.format(subkey, RELEASE_KEY)))
        self.assertFalse(ok(valid.format(RELEASE_KEY, subkey)))
        self.assertFalse(ok(valid.format(GITHUB_KEY, GITHUB_KEY)))
        self.assertFalse(ok(valid.format(RELEASE_KEY, RELEASE_KEY), code=1))
        self.assertFalse(ok(valid.format(RELEASE_KEY, RELEASE_KEY) + "\n" + valid.format(GITHUB_KEY, GITHUB_KEY)))
        self.assertFalse(ok(f"gpg: VALIDSIG {RELEASE_KEY}"))
        self.assertFalse(ok(""))


@unittest.skipUnless(shutil.which("git") and shutil.which("gpg"), "Requires git and gpg")
class InstallerCheckoutTests(unittest.TestCase):
    """install-vps.sh's repository step, against a scratch repository and throwaway keys."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="dh", dir="/tmp"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "gnupg").mkdir(mode=0o700)
        self.env = {
            "PATH": os.environ["PATH"], "HOME": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1",
            "GNUPGHOME": str(self.tmp / "gnupg"),
        }
        self.addCleanup(subprocess.run, ["gpgconf", "--kill", "gpg-agent"], env=dict(self.env), capture_output=True)
        out = self.run_cmd(
            "gpg", "--batch", "--pinentry-mode", "loopback", "--passphrase", "", "--status-fd", "1",
            "--quick-generate-key", "release <release@example.org>", "ed25519", "sign", "never",
        )
        self.key = re.search(r"KEY_CREATED \w ([0-9A-F]{40})", out)[1]
        self.origin, self.install = self.tmp / "origin", self.tmp / "install"
        self.origin.mkdir()
        self.git("init", "-q", "-b", "main")
        for name, value in (("user.name", "T"), ("user.email", "t@example.org"), ("commit.gpgsign", "false"), ("user.signingkey", self.key)):
            self.git("config", name, value)
        self.commit("one")

    def run_cmd(self, *cmd: str, cwd: Path | None = None) -> str:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=self.env, cwd=cwd)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.strip()

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return self.run_cmd("git", *args, cwd=cwd or self.origin)

    def commit(self, name: str) -> str:
        self.git("commit", "-q", "--allow-empty", "-m", name)
        return self.git("rev-parse", "HEAD")

    def sync(self, **env: str) -> subprocess.CompletedProcess:
        text = read(SCRIPTS / "install-vps.sh")
        functions = text[text.index("# >>> release verification"):text.index('echo "==> Installing system packages')]
        step = text[text.index('INSTALL_BRANCH="'):text.index('if [ -n "$DOMAIN" ]; then\n  export COOKIE_SECURE')]
        script = functions + step
        old_key = script[script.index("-----BEGIN PGP"):script.index("\nKEY\n")]
        new_key = self.run_cmd("gpg", "--batch", "--armor", "--export", self.key)
        script = script.replace(old_key, new_key).replace(RELEASE_KEY, self.key).replace("/etc/civicdesk", f"{self.tmp}/etc")
        return bash(script, {**self.env, "INSTALL_DIR": str(self.install), "REPO_URL": str(self.origin), **env})

    def installed(self) -> str:
        return self.git("rev-parse", "HEAD", cwd=self.install)

    def test_new_install_uses_the_newest_signed_release(self) -> None:
        release = self.commit("two")
        self.git("tag", "-s", "v1.1.0", "-m", "1.1.0")
        self.commit("three")
        self.git("tag", "v1.2.0")
        proc = self.sync()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.installed(), release)
        self.assertEqual(self.git("status", "--porcelain", cwd=self.install), "")
        self.assertEqual(self.git("branch", "--show-current", cwd=self.install), "main")

        # Running it again moves forward, and stays put when nothing newer is signed.
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(self.installed(), release)
        self.git("tag", "-s", "v1.3.0", "-m", "1.3.0")
        self.assertEqual(self.sync().returncode, 0)
        self.assertEqual(self.installed(), self.git("rev-parse", "HEAD"))

    def test_nothing_is_installed_without_a_signed_release(self) -> None:
        proc = self.sync()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Nothing was installed", proc.stderr)
        self.assertEqual(sorted(p.name for p in self.tmp.glob("install*")), [])
        self.assertEqual(self.sync(CIVICDESK_VERIFY_GIT_SIG="false").returncode, 0)
        self.assertEqual(self.installed(), self.git("rev-parse", "HEAD"))


class ImageSignatureTests(unittest.TestCase):
    """The image and deploy steps of deploy.sh with stub docker and cosign commands."""

    def deploy(self, good_signature: bool = True, **env: str) -> tuple[subprocess.CompletedProcess, str]:
        deploy = read(SCRIPTS / "deploy.sh")
        images = deploy[deploy.index("# 3. Images"):deploy.index("# 4. Deploy")]
        rollout = deploy[deploy.index('echo "==> Deploying stack'):]
        with tempfile.TemporaryDirectory() as tmp:
            write_exec(Path(tmp) / "docker", f"""#!/usr/bin/env bash
echo "docker $*" >> "{tmp}/calls"
case "$*" in
  "pull "*api*) echo "Digest: {DIGESTS['api']}" ;;
  "pull "*web*) echo "Digest: {DIGESTS['web']}" ;;
  "stack deploy --help") echo "--detach" ;;
  "stack deploy "*) f=(${{@:1}}); for x in "${{f[@]}}"; do case "$x" in /*) cat "$x" >> "{tmp}/calls" ;; esac; done ;;
esac
""")
            write_exec(Path(tmp) / "cosign", f'#!/bin/sh\necho "cosign HOME=$HOME $*" >> "{tmp}/calls"\nexit {0 if good_signature else 1}\n')
            proc = bash(images + rollout, {
                "PATH": f"{tmp}:{os.environ['PATH']}", "STACK_NAME": "civicdesk", "CIVICDESK_PORT": "8080",
                "CIVICDESK_REGISTRY": "ghcr.io/dockethall/", "CIVICDESK_TAG": f"sha-{COMMIT}", "CIVICDESK_PULL_ONLY": "true", **env,
            }, cwd=ROOT)
            return proc, read(Path(tmp) / "calls")

    def test_official_images_are_checked_and_deployed_by_digest(self) -> None:
        proc, calls = self.deploy()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(calls.count("docker pull"), 2)
        for name, digest in DIGESTS.items():
            self.assertRegex(calls, rf"cosign HOME=/root verify .*ghcr\.io/dockethall/civicdesk-{name}@{digest}\n")
            image = f"ghcr.io/dockethall/civicdesk-{name}:sha-{COMMIT}@{digest}"
            self.assertIn(f'image: "{image}"', calls)
            self.assertIn(f"--image {image} civicdesk_{name}", calls)
        self.assertIn(f"--certificate-github-workflow-sha {COMMIT}", calls)
        # upgrade.sh recognises the new containers by this part of the image name.
        self.assertIn('*":sha-${FULL_COMMIT}"*', read(SCRIPTS / "upgrade.sh"))

    def test_nothing_is_deployed_without_a_signature(self) -> None:
        proc, calls = self.deploy(good_signature=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("CIVICDESK_VERIFY_IMAGE_SIG=false", proc.stderr)
        self.assertNotIn("docker stack deploy", calls)
        self.assertNotIn("service update", calls)

    def test_when_signatures_are_checked(self) -> None:
        other = "registry.example.org/"
        for env, checked in (
            ({"CIVICDESK_VERIFY_IMAGE_SIG": "false"}, False),
            ({"CIVICDESK_REGISTRY": other}, False),
            ({"CIVICDESK_REGISTRY": other, "CIVICDESK_VERIFY_IMAGE_SIG": "true"}, True),
            ({"CIVICDESK_REGISTRY": "", "CIVICDESK_PULL_ONLY": "false"}, False),
        ):
            proc, calls = self.deploy(**env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual("cosign" in calls, checked, env)
        self.assertIn("docker stack deploy --detach=true -c docker-stack.yml civicdesk\n", calls)

    def test_only_the_release_workflow_on_main_or_a_version_tag_is_accepted(self) -> None:
        pattern = re.search(r"^RELEASE_IDENTITY_REGEXP='(.+)'$", read(SCRIPTS / "image-signature.sh"), re.M)[1]
        base = "https://github.com/DocketHall/DocketHall/.github/workflows/"
        for identity, accepted in (
            ("release.yml@refs/heads/main", True),
            ("release.yml@refs/tags/v1.2.3", True),
            ("release.yml@refs/heads/main2", False),
            ("release.yml@refs/heads/feat/v1", False),
            ("release.yml@refs/tags/nightly", False),
            ("ci.yml@refs/heads/main", False),
            ("releaseXyml@refs/heads/main", False),
        ):
            self.assertEqual(bool(re.search(pattern, base + identity)), accepted, identity)

    def test_cosign_download_must_match_its_checksum(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("bash", "sed", "mkdir", "mktemp", "rm", "chmod", "mv", "sh"):
                os.symlink(shutil.which(name), Path(tmp) / name)
            write_exec(Path(tmp) / "uname", '#!/bin/sh\n[ "$1" = "-s" ] && echo Linux || echo x86_64\n')
            write_exec(Path(tmp) / "curl", '#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\necho tampered > "$2"\n')
            write_exec(Path(tmp) / "sha256sum", "#!/bin/sh\nexit 1\n")
            env = {"PATH": tmp, "CIVICDESK_COSIGN_DIR": f"{tmp}/cosign-dir"}
            proc = subprocess.run(
                [shutil.which("bash"), "-c", f'. "{SCRIPTS}/image-signature.sh"; ensure_cosign'],
                capture_output=True, text=True, env=env,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("pinned checksum", proc.stderr)
            self.assertEqual(list((Path(tmp) / "cosign-dir").iterdir()), [])

    def test_ci_signs_with_the_version_servers_verify_with(self) -> None:
        version = re.search(r"^COSIGN_VERSION=(\S+)$", read(SCRIPTS / "image-signature.sh"), re.M)[1]
        self.assertIn(f"cosign-release: v{version}", read(WORKFLOWS / "release.yml"))


class FirewallTests(unittest.TestCase):
    def test_rules_match_the_original_port_and_replace_the_old_rule(self) -> None:
        installer = read(SCRIPTS / "install-vps.sh")
        body = installer.split("cat >/usr/local/sbin/dockethall-firewall.sh <<EOF\n", 1)[1].split("\nEOF\n", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "firewall.sh"
            proc = bash(f'cat > "{script}" <<EOF\n{body}\nEOF', {"CIVICDESK_PORT": "9000"})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            # Keeps the rules of one chain list per command, in the form `iptables -S` prints them.
            stub = f"""#!/usr/bin/env bash
R="{tmp}/$(basename "$0").rules"; touch "$R"
op="$1"; shift
case "$op" in
  -L) exit 0 ;;
  -S) grep -- "^-A $1 " "$R" || true; exit 0 ;;
esac
chain="$1"; shift; [ "${{1:-}}" = "1" ] && shift
rule="-A $chain $*"; rule="${{rule/-p tcp --dport/-p tcp -m tcp --dport}}"
case "$op" in
  -C) grep -qxF -- "$rule" "$R" ;;
  -I) echo "$rule" >> "$R" ;;
  -D) grep -vxF -- "$rule" "$R" > "$R.new"; mv "$R.new" "$R" ;;
esac
"""
            for name in ("iptables", "ip6tables"):
                write_exec(Path(tmp) / name, stub)
                (Path(tmp) / f"{name}.rules").write_text(
                    "-A DOCKER-USER ! -i lo -p tcp -m tcp --dport 9000 -j DROP\n"
                    "-A DOCKER-USER ! -i lo -p tcp -m tcp --dport 8500 -j DROP\n"
                    "-A DOCKER-USER -s 192.0.2.1/32 -j DROP\n", encoding="utf-8",
                )
            for _ in range(2):
                proc = subprocess.run(
                    ["bash", str(script)], capture_output=True, text=True, env={"PATH": f"{tmp}:{os.environ['PATH']}"},
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
            for name in ("iptables", "ip6tables"):
                self.assertEqual(read(Path(tmp) / f"{name}.rules").splitlines(), [
                    "-A DOCKER-USER -s 192.0.2.1/32 -j DROP",
                    "-A DOCKER-USER ! -i lo -p tcp -m conntrack --ctorigdstport 9000 -j DROP",
                    "-A INPUT ! -i lo -p tcp -m tcp --dport 9000 -j DROP",
                ])


class ActionPinTests(unittest.TestCase):
    TAGS = {"v1": f"{COMMIT}\trefs/tags/v1\n", "v2": f"{'c' * 40}\trefs/tags/v2\n{COMMIT}\trefs/tags/v2^{{}}\n"}

    def problems(self, line: str) -> list[str]:
        return check_action_pins.check(line, lookup=lambda repo, tag: self.TAGS.get(tag, ""))

    def test_pins_must_match_their_comment(self) -> None:
        self.assertEqual(self.problems(f"      - uses: a/b@{COMMIT} # v1"), [])
        self.assertEqual(self.problems(f"        uses: a/b/sub/dir@{COMMIT} # v2"), [], "annotated tag")
        self.assertEqual(self.problems("      - uses: ./.github/actions/local"), [])
        for line in (
            f"- uses: a/b@{'b' * 40} # v1", f"- uses: a/b@{'c' * 40} # v2", f"- uses: a/b@{COMMIT} # v3",
            f"- uses: a/b@{COMMIT}", "- uses: a/b@v1 # v1", f"- uses: a/b@{COMMIT[:7]} # v1",
        ):
            self.assertEqual(len(self.problems(line)), 1, line)

    def test_workflows_run_the_check_and_carry_the_corrected_pin(self) -> None:
        self.assertIn("python scripts/check_action_pins.py", read(WORKFLOWS / "ci.yml"))
        self.assertIn(
            "sigstore/cosign-installer@3454372f43399081ed03b604cb2d021dabca52bb # v3.8.2", read(WORKFLOWS / "release.yml")
        )


class ReleaseWorkflowTests(unittest.TestCase):
    def test_tags_are_verified_first_and_only_release_refs_publish(self) -> None:
        wf = read(WORKFLOWS / "release.yml")
        verify, publish = wf.split("\n  publish:\n", 1)
        self.assertLess(verify.index("release_tag_ok"), verify.index("pip install"))
        self.assertIn("if: github.ref == 'refs/heads/main' || startsWith(github.ref, 'refs/tags/v')", publish)
        self.assertLess(publish.index("Smoke-test"), publish.index("docker/login-action"))

    def test_postgres_images_match_the_deployed_digest(self) -> None:
        image = re.search(r"postgres:16-alpine@sha256:[0-9a-f]{64}", read(ROOT / "docker-stack.yml"))[0]
        for name in ("ci.yml", "release.yml"):
            found = re.findall(r"postgres:16-alpine\S*", read(WORKFLOWS / name))
            self.assertEqual(set(found), {image}, name)


class LockedRequirementsTests(unittest.TestCase):
    @staticmethod
    def pins(name: str) -> dict[str, str]:
        text = read(ROOT / "api" / f"{name}.txt")
        blocks = re.findall(r"^([A-Za-z0-9._-]+)==(\S+)((?: \\\n    --hash=sha256:[0-9a-f]{64})+)$", text, re.M)
        lines = [ln for ln in text.splitlines() if ln and not ln.startswith((" ", "#"))]
        assert len(blocks) == len(lines), f"{name}.txt has an entry without a hash"
        return {re.sub(r"[-_.]+", "-", n).lower(): version for n, version, _ in blocks}

    def test_locks_cover_the_declared_ranges(self) -> None:
        prod, dev = self.pins("requirements"), self.pins("requirements-dev")
        self.assertLessEqual(prod.items(), dev.items(), "run scripts/lock-requirements.sh")
        for name, lock in (("requirements", prod), ("requirements-dev", dev)):
            for line in read(ROOT / "api" / f"{name}.in").splitlines():
                if not line or line.startswith(("#", "-")):
                    continue
                package, spec = re.match(r"([A-Za-z0-9._-]+)(?:\[[^]]*\])?(.*)", line).groups()
                version = lock[re.sub(r"[-_.]+", "-", package).lower()]
                try:
                    from packaging.specifiers import SpecifierSet
                except ImportError:
                    continue
                self.assertIn(version, SpecifierSet(spec), f"{package}: run scripts/lock-requirements.sh")

    def test_everything_installs_from_the_locks(self) -> None:
        for path in (ROOT / "api" / "Dockerfile", WORKFLOWS / "ci.yml", WORKFLOWS / "release.yml"):
            installs = re.findall(r"^.*\bpip install\b.*$", read(path), re.M)
            self.assertTrue(installs, path.name)
            for line in installs:
                self.assertIn("--require-hashes", line, path.name)

    def test_ignored_pillow_advisory_does_not_apply(self) -> None:
        # CI ignores CVE-2026-137940 because nothing here uses ImageMath.
        for path in (ROOT / "api" / "app").rglob("*.py"):
            self.assertNotIn("ImageMath", read(path), path.name)


class SmallHardeningTests(unittest.TestCase):
    def test_generated_admin_passwords_are_ignored_for_every_stack(self) -> None:
        self.assertIn("\n.*_initial-admin-password\n", read(ROOT / ".gitignore"))

    def test_demo_fallback_location_sends_security_headers(self) -> None:
        block = read(ROOT / "web" / "nginx.demo.conf").split("    location / {", 1)[1].split("}", 1)[0]
        self.assertIn("include /etc/nginx/security_headers.conf;", block)

    def test_docs_do_not_pipe_a_download_into_a_shell(self) -> None:
        for path in (ROOT / "README.md", ROOT / "docs" / "SELF_HOSTING.md", SCRIPTS / "install-vps.sh", SCRIPTS / "cloud-init.yaml"):
            self.assertNotRegex(read(path), r"install-vps\.sh[^\n]*\|\s*(sudo|bash|sh)\b", path.name)


if __name__ == "__main__":
    unittest.main()
