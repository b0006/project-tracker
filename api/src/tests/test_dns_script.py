"""AUTH-PL-03 (deploy side): `deploy/scripts/dns.sh` record mode, run for real with no network.

A fake `curl` (and `dig`) goes first on PATH. It appends every request (method, URL, `--data`
body) as one JSON line to a log and answers canned Cloudflare JSON chosen by URL: the zone
lookup returns one zone, the record lookup returns the list the test configured, and a POST or
PUT succeeds. Any URL outside api.cloudflare.com is refused, so nothing real is ever reached.
HOME points into tmp_path, so the script can never fall back to a real key file.

- Record mode (D-16, A7, A8): a DKIM TXT named relative to the zone is created DNS-only in
  `planktonic.app`; a second run against Cloudflare's quoted copy of the same value writes nothing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

DNS = Path(__file__).resolve().parents[3] / "deploy" / "scripts" / "dns.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("python3") is None,
    reason="needs bash and python3",
)

FAKE_CURL = r"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
method, data, url, headers = "GET", None, None, []
i = 0
while i < len(args):
    a = args[i]
    if a == "-X":
        method = args[i + 1]; i += 2; continue
    if a == "--data":
        data = args[i + 1]; i += 2; continue
    if a == "-H":
        headers.append(args[i + 1]); i += 2; continue
    if not a.startswith("-"):
        url = a
    i += 1
state = os.environ["FAKE_CF_DIR"]
with open(os.path.join(state, "requests.log"), "a") as log:
    log.write(json.dumps({"method": method, "url": url, "data": data, "headers": headers}) + "\n")
if not (url or "").startswith("https://api.cloudflare.com/client/v4/"):
    sys.stderr.write("fake curl: refusing %r\n" % url)
    sys.exit(99)
path = url[len("https://api.cloudflare.com/client/v4"):]
if method == "GET" and path.startswith("/zones?"):
    reply = {"success": True, "result": [{"id": "zone123", "name": "planktonic.app"}]}
elif method == "GET" and "/dns_records?" in path:
    with open(os.path.join(state, "records.json")) as f:
        reply = {"success": True, "result": json.load(f)}
elif method in ("POST", "PUT"):
    reply = {"success": True, "result": {"id": "rec-new"}}
else:
    reply = {"success": False, "errors": [{"code": 0, "message": "fake: no route"}]}
sys.stdout.write(json.dumps(reply))
"""

FAKE_DIG = "#!/bin/sh\necho 104.21.0.1\n"


@dataclass
class FakeCloudflare:
    root: Path

    def records(self, records: list[dict]) -> None:
        (self.root / "records.json").write_text(json.dumps(records), encoding="utf-8")

    def requests(self) -> list[dict]:
        log = self.root / "requests.log"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def writes(self) -> list[dict]:
        return [r for r in self.requests() if r["method"] in ("POST", "PUT", "PATCH", "DELETE")]

    def run(self, *args: str) -> subprocess.CompletedProcess:
        (self.root / "requests.log").unlink(missing_ok=True)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("CLOUDFLARE_", "TRACKER_PUBLIC_HOST", "TRACKER_DEPLOY_IP"))
        }
        env.update(
            PATH=f"{self.root / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
            HOME=str(self.root / "home"),
            CLOUDFLARE_API_TOKEN="test-token",
            FAKE_CF_DIR=str(self.root),
        )
        return subprocess.run(
            ["bash", str(DNS), *args], capture_output=True, text=True, timeout=30, env=env
        )


@pytest.fixture
def fake_curl(tmp_path: Path) -> FakeCloudflare:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (tmp_path / "home").mkdir()
    for name, body in (("curl", FAKE_CURL), ("dig", FAKE_DIG)):
        tool = bin_dir / name
        tool.write_text(body, encoding="utf-8")
        tool.chmod(0o755)
    cf = FakeCloudflare(tmp_path)
    cf.records([])
    return cf


DKIM = ("--type", "TXT", "--name", "resend._domainkey.tracker", "--content", "p=ABC")


def test_bash_syntax():
    subprocess.run(["bash", "-n", str(DNS)], check=True)


def test_a_dkim_txt_record_is_created_dns_only_in_the_zone(fake_curl: FakeCloudflare):
    r = fake_curl.run(*DKIM, "--zone", "planktonic.app")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: created TXT resend._domainkey.tracker.planktonic.app (DNS only)\n"

    reqs = fake_curl.requests()
    assert reqs[0]["url"].endswith("/zones?name=planktonic.app&status=active")
    assert reqs[1]["url"].endswith(
        "/zones/zone123/dns_records?type=TXT&name=resend._domainkey.tracker.planktonic.app"
    )
    (post,) = fake_curl.writes()
    assert post["method"] == "POST" and post["url"].endswith("/zones/zone123/dns_records")
    body = json.loads(post["data"])
    assert body["type"] == "TXT"
    assert body["name"] == "resend._domainkey.tracker.planktonic.app"
    assert body["content"] == "p=ABC"
    assert body["ttl"] == 1
    assert "proxied" not in body


def test_a_second_run_against_the_quoted_copy_is_unchanged_and_writes_nothing(
    fake_curl: FakeCloudflare,
):
    # Cloudflare stores TXT content quoted (RESEARCH Pitfall 8).
    fake_curl.records(
        [
            {
                "id": "rec1",
                "type": "TXT",
                "name": "resend._domainkey.tracker.planktonic.app",
                "content": '"p=ABC"',
            }
        ]
    )
    r = fake_curl.run(*DKIM, "--zone", "planktonic.app")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: unchanged TXT resend._domainkey.tracker.planktonic.app\n"
    assert fake_curl.writes() == []


def test_mx_sends_its_priority_and_no_proxied_field(fake_curl: FakeCloudflare):
    r = fake_curl.run(
        "--type", "MX", "--name", "send.tracker", "--zone", "planktonic.app",
        "--content", "feedback-smtp.eu-west-1.amazonses.com", "--priority", "10",
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: created MX send.tracker.planktonic.app (DNS only)\n"
    (post,) = fake_curl.writes()
    body = json.loads(post["data"])
    assert body["type"] == "MX" and body["name"] == "send.tracker.planktonic.app"
    assert body["content"] == "feedback-smtp.eu-west-1.amazonses.com"
    assert body["priority"] == 10
    assert "proxied" not in body


def test_mx_priority_defaults_to_10(fake_curl: FakeCloudflare):
    r = fake_curl.run("--type", "MX", "--name", "send.tracker", "--content", "mx.example")
    assert r.returncode == 0, r.stderr
    (post,) = fake_curl.writes()
    assert json.loads(post["data"])["priority"] == 10


def test_an_mx_with_another_priority_is_updated(fake_curl: FakeCloudflare):
    fake_curl.records(
        [
            {
                "id": "mx1",
                "type": "MX",
                "name": "send.tracker.planktonic.app",
                "content": "mx.example",
                "priority": 20,
            }
        ]
    )
    r = fake_curl.run("--type", "MX", "--name", "send.tracker", "--content", "mx.example")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: updated MX send.tracker.planktonic.app (DNS only)\n"
    (put,) = fake_curl.writes()
    assert put["method"] == "PUT" and put["url"].endswith("/dns_records/mx1")


def test_cname_is_sent_with_proxied_false(fake_curl: FakeCloudflare):
    r = fake_curl.run("--type", "CNAME", "--name", "x", "--content", "y.example")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: created CNAME x.planktonic.app (DNS only)\n"
    (post,) = fake_curl.writes()
    body = json.loads(post["data"])
    assert body["type"] == "CNAME" and body["name"] == "x.planktonic.app"
    assert body["proxied"] is False


def test_the_zone_defaults_to_the_last_two_labels(fake_curl: FakeCloudflare):
    r = fake_curl.run(*DKIM)
    assert r.returncode == 0, r.stderr
    assert fake_curl.requests()[0]["url"].endswith("/zones?name=planktonic.app&status=active")
    (post,) = fake_curl.writes()
    assert json.loads(post["data"])["name"] == "resend._domainkey.tracker.planktonic.app"


def test_record_mode_uses_the_zone_given_not_the_a_host_zone(fake_curl: FakeCloudflare):
    """2026-11-30: `--zone planktonic.app` was overwritten by the then default A host's zone
    (soadap.com), and Cloudflare stored the records as `<name>.planktonic.app.soadap.com`. The
    default host is in planktonic.app now, so a zone other than the default's shows it."""
    r = fake_curl.run(
        "--type", "TXT", "--name", "resend._domainkey.tracker", "--zone", "example.org",
        "--content", "p=ABC",
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert fake_curl.requests()[0]["url"].endswith("/zones?name=example.org&status=active")
    (post,) = fake_curl.writes()
    assert json.loads(post["data"])["name"] == "resend._domainkey.tracker.example.org"


def test_an_absolute_name_is_not_doubled(fake_curl: FakeCloudflare):
    r = fake_curl.run(
        "--type", "TXT", "--name", "send.tracker.planktonic.app", "--zone", "planktonic.app",
        "--content", "v=spf1 include:amazonses.com ~all",
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert "type=TXT&name=send.tracker.planktonic.app" in fake_curl.requests()[1]["url"]
    (post,) = fake_curl.writes()
    assert json.loads(post["data"])["name"] == "send.tracker.planktonic.app"


def test_a_different_txt_value_on_the_single_record_is_updated(fake_curl: FakeCloudflare):
    fake_curl.records(
        [
            {
                "id": "rec1",
                "type": "TXT",
                "name": "resend._domainkey.tracker.planktonic.app",
                "content": '"p=OLD"',
            }
        ]
    )
    r = fake_curl.run(*DKIM, "--zone", "planktonic.app")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: updated TXT resend._domainkey.tracker.planktonic.app (DNS only)\n"
    (put,) = fake_curl.writes()
    assert put["method"] == "PUT" and put["url"].endswith("/zones/zone123/dns_records/rec1")
    body = json.loads(put["data"])
    assert body["content"] == "p=ABC" and "proxied" not in body


def test_two_matching_records_are_refused_and_nothing_is_written(fake_curl: FakeCloudflare):
    fake_curl.records(
        [
            {"id": "rec1", "type": "TXT", "content": '"p=ABC"'},
            {"id": "rec2", "type": "TXT", "content": '"v=something-else"'},
        ]
    )
    r = fake_curl.run(*DKIM, "--zone", "planktonic.app")
    assert r.returncode == 1
    assert (
        "dns: more than one TXT record named resend._domainkey.tracker.planktonic.app; refusing to guess"
        in r.stderr
    )
    assert fake_curl.writes() == []


def test_the_content_is_never_printed(fake_curl: FakeCloudflare):
    secretish = "p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDexample"
    for records in (
        [],
        [
            {
                "id": "rec1",
                "type": "TXT",
                "name": "resend._domainkey.tracker.planktonic.app",
                "content": '"p=OLD"',
            }
        ],
    ):
        fake_curl.records(records)
        r = fake_curl.run(
            "--type", "TXT", "--name", "resend._domainkey.tracker", "--content", secretish
        )
        assert r.returncode == 0, r.stderr
        assert secretish not in r.stdout + r.stderr


# ── WR-04: names are validated and the queries encoded ─────────────────────────


@pytest.mark.parametrize(
    "args",
    [
        ("--name", "foo.planktonic.app&type=a&name=tracker.planktonic.app"),
        ("--name", "send ulbi"),
        ("--name", "a?b"),
        ("--name", "x#y"),
        ("--name", "x..y"),
        ("--name", "x", "--zone", "planktonic.app&status=any"),
        ("--name", "x", "--zone", "localhost"),
    ],
)
def test_a_name_or_zone_that_is_not_a_dns_name_exits_2_before_any_request(
    fake_curl: FakeCloudflare, args
):
    r = fake_curl.run("--type", "TXT", "--content", "v=spf1 -all", *args)
    assert r.returncode == 2, r.stderr
    assert "usage:" in r.stderr
    assert fake_curl.requests() == []


def test_a_record_of_another_name_or_type_from_cloudflare_is_refused(fake_curl: FakeCloudflare):
    for wrong in (
        {
            "id": "a1",
            "type": "A",
            "name": "resend._domainkey.tracker.planktonic.app",
            "content": "1",
        },
        {"id": "a1", "type": "TXT", "name": "tracker.planktonic.app", "content": '"p=OLD"'},
    ):
        fake_curl.records([wrong])
        r = fake_curl.run(*DKIM)
        assert r.returncode == 1
        assert "refusing to touch it" in r.stderr
        assert fake_curl.writes() == []


# ── WR-05: a TXT of another owner is never overwritten silently ────────────────


SPF = ("--type", "TXT", "--name", "send.tracker", "--content", "v=spf1 include:amazonses.com ~all")


def test_a_foreign_txt_on_the_name_is_refused_and_nothing_is_written(fake_curl: FakeCloudflare):
    token = "google-site-verification=abc123"
    fake_curl.records(
        [
            {
                "id": "rec9",
                "type": "TXT",
                "name": "send.tracker.planktonic.app",
                "content": f'"{token}"',
            }
        ]
    )
    r = fake_curl.run(*SPF)
    assert r.returncode == 1
    assert "dns: the TXT record named send.tracker.planktonic.app is of another kind" in r.stderr
    assert "--replace" in r.stderr
    assert token not in r.stdout + r.stderr and "amazonses" not in r.stdout + r.stderr
    assert fake_curl.writes() == []

    r = fake_curl.run(*SPF, "--replace")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "dns: updated TXT send.tracker.planktonic.app (DNS only)\n"
    (put,) = fake_curl.writes()
    assert put["method"] == "PUT" and put["url"].endswith("/dns_records/rec9")


def test_an_spf_record_with_another_value_is_updated(fake_curl: FakeCloudflare):
    fake_curl.records(
        [
            {
                "id": "s1",
                "type": "TXT",
                "name": "send.tracker.planktonic.app",
                "content": '"v=spf1 -all"',
            }
        ]
    )
    r = fake_curl.run(*SPF)
    assert r.returncode == 0, r.stderr
    (put,) = fake_curl.writes()
    assert put["url"].endswith("/dns_records/s1")


def test_replace_needs_record_mode(fake_curl: FakeCloudflare):
    r = fake_curl.run("--replace")
    assert r.returncode == 2
    assert fake_curl.requests() == []


@pytest.mark.parametrize(
    "args",
    [
        ("--type", "A", "--name", "x", "--content", "1.2.3.4"),
        ("--type", "AAAA", "--name", "x", "--content", "::1"),
        ("--type", "TXT", "--name", "x"),
        ("--type", "TXT", "--content", "v=1"),
        ("--type", "MX", "--name", "x", "--content", "mx.example", "--priority", "ten"),
        ("--type", "TXT", "--name", "x", "--content", "v=1", "--priority", "10"),
    ],
)
def test_bad_record_arguments_exit_2_before_any_request(fake_curl: FakeCloudflare, args):
    r = fake_curl.run(*args)
    assert r.returncode == 2
    assert "usage:" in r.stderr
    assert fake_curl.requests() == []


def test_a_mode_without_type_creates_the_proxied_a_record_as_before(fake_curl: FakeCloudflare):
    r = fake_curl.run("--host", "tracker.planktonic.app", "--ip", "1.2.3.4")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [
        "dns: created A tracker.planktonic.app -> 1.2.3.4 (proxied)",
        "dns: resolves to: 104.21.0.1 (Cloudflare proxy addresses are expected)",
    ]
    reqs = fake_curl.requests()
    assert reqs[0]["url"].endswith("/zones?name=planktonic.app&status=active")
    assert reqs[1]["url"].endswith("/dns_records?type=A&name=tracker.planktonic.app")
    (post,) = fake_curl.writes()
    assert json.loads(post["data"]) == {
        "type": "A",
        "name": "tracker.planktonic.app",
        "content": "1.2.3.4",
        "proxied": True,
        "ttl": 1,
        "comment": "project tracker (ulbi-tracker) on the shared edge",
    }


def test_a_mode_defaults_to_the_planktonic_vps(fake_curl: FakeCloudflare):
    """Since 2026-11-30 the tracker lives only at tracker.planktonic.app on 77.216.159.10."""
    r = fake_curl.run()
    assert r.returncode == 0, r.stderr
    assert (
        r.stdout.splitlines()[0]
        == "dns: created A tracker.planktonic.app -> 77.216.159.10 (proxied)"
    )
    reqs = fake_curl.requests()
    assert reqs[0]["url"].endswith("/zones?name=planktonic.app&status=active")
    (post,) = fake_curl.writes()
    body = json.loads(post["data"])
    assert (body["name"], body["content"]) == ("tracker.planktonic.app", "77.216.159.10")


def test_a_mode_updates_an_existing_a_record_as_before(fake_curl: FakeCloudflare):
    fake_curl.records([{"id": "a1", "type": "A", "content": "9.9.9.9"}])
    r = fake_curl.run("--host", "tracker.planktonic.app", "--ip", "1.2.3.4")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[0] == "dns: updated A tracker.planktonic.app -> 1.2.3.4 (proxied)"
    (put,) = fake_curl.writes()
    assert put["method"] == "PUT" and put["url"].endswith("/zones/zone123/dns_records/a1")
    assert json.loads(put["data"])["proxied"] is True


def test_no_dmarc_record_is_written_by_the_script():
    code = [
        line for line in DNS.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    ]
    assert not any("_dmarc" in line for line in code)
