import hashlib
from io import BytesIO

import httpx
import pytest
from PIL import Image

from inky_pi_agent.config import AgentSettings
from inky_contract import ArtifactDescriptor, JobEvent
from inky_pi_agent.spool import AgentSpool
from inky_pi_agent.transport import HostClient


def rgb_png():
    image = Image.new("RGB", (800, 480), (255, 0, 0))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@pytest.mark.parametrize("cloudflare", [False, True])
def test_host_client_uses_documented_pull_endpoints(tmp_path, cloudflare):
    payload = rgb_png()
    digest = hashlib.sha256(payload).hexdigest()
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.path == "/api/v1/displays/inky-main/desired":
            return httpx.Response(
                200,
                json={
                    "api_version": "v1",
                    "display_id": "inky-main",
                    "job_id": "job-1",
                    "revision": 1,
                    "artifact": {
                        "url": f"/api/v1/artifacts/{digest}",
                        "sha256": digest,
                        "width": 800,
                        "height": 480,
                        "format": "rgb-png",
                        "media_type": "image/png",
                        "palette": ["black", "white", "red", "yellow", "blue", "green", "orange"],
                        "renderer_version": "1.1.0",
                    },
                    "not_before": None,
                    "expires_at": None,
                },
            )
        if request.url.path == f"/api/v1/artifacts/{digest}":
            return httpx.Response(200, content=payload)
        return httpx.Response(204)

    settings = AgentSettings(
        server_url="https://inky-host" if cloudflare else "http://inky-host",
        cf_access_client_id="test-client-id" if cloudflare else "",
        cf_access_client_secret="test-client-secret" if cloudflare else "",
        display_id="inky-main",
        device_token="secret",
        data_dir=tmp_path / "state",
        poll_interval_seconds=5,
        heartbeat_interval_seconds=5,
    )
    client = HostClient(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    spool = AgentSpool(settings.data_dir)

    desired = client.desired_state(0)
    path = client.download_artifact(desired.artifact, spool)
    client.heartbeat(0, None)
    client.acknowledge("job-1", JobEvent.COMPLETED, revision=1)
    client.close()

    assert path.is_file()
    assert requests[0].url.params["current_revision"] == "0"
    assert all(request.headers["Authorization"] == "Bearer secret" for request in requests)
    for request in requests:
        assert request.headers.get("CF-Access-Client-Id") == ("test-client-id" if cloudflare else None)
        assert request.headers.get("CF-Access-Client-Secret") == ("test-client-secret" if cloudflare else None)
    assert [request.url.path for request in requests] == [
        "/api/v1/displays/inky-main/desired",
        f"/api/v1/artifacts/{digest}",
        "/api/v1/displays/inky-main/heartbeat",
        "/api/v1/displays/inky-main/jobs/job-1/completed",
    ]


def test_cloudflare_settings_from_env_file(tmp_path, monkeypatch):
    for name in ("SERVER_URL", "CF_ACCESS_CLIENT_ID", "CF_ACCESS_CLIENT_SECRET"):
        monkeypatch.delenv("INKY_AGENT_" + name, raising=False)
    env_file = tmp_path / "config.env"
    env_file.write_text(
        "INKY_AGENT_SERVER_URL=https://inky.example\n"
        "INKY_AGENT_CF_ACCESS_CLIENT_ID=test-client-id\n"
        "INKY_AGENT_CF_ACCESS_CLIENT_SECRET=test-client-secret\n",
        encoding="utf-8",
    )
    settings = AgentSettings.from_env(env_file)
    assert settings.cf_access_client_id == "test-client-id"
    assert settings.cf_access_client_secret == "test-client-secret"
    assert "test-client-secret" not in repr(settings)


@pytest.mark.parametrize(
    "server_url,client_id,client_secret,message",
    [
        ("https://inky.example", "id", "", "Both INKY_AGENT"),
        ("https://inky.example", "", "secret", "Both INKY_AGENT"),
        ("http://inky.example", "id", "secret", "HTTPS"),
    ],
)
def test_cloudflare_settings_require_both_credentials_and_https(server_url, client_id, client_secret, message):
    settings = AgentSettings(
        server_url=server_url,
        cf_access_client_id=client_id,
        cf_access_client_secret=client_secret,
    )
    with pytest.raises(ValueError, match=message):
        settings.validate()


@pytest.mark.parametrize("url", [
    "https://other.example/api/v1/artifacts/test",
    "http://inky.example/api/v1/artifacts/test",
    "https://inky.example:444/api/v1/artifacts/test",
    "//other.example/api/v1/artifacts/test",
])
def test_host_client_rejects_cross_origin_urls(url):
    settings = AgentSettings(
        server_url="https://inky.example",
        cf_access_client_id="test-client-id",
        cf_access_client_secret="test-client-secret",
    )
    with httpx.Client() as http_client:
        client = HostClient(settings, http_client)
        with pytest.raises(ValueError, match="Cross-origin"):
            client._url(url)
        assert client._url("/api/v1/artifacts/test") == "https://inky.example/api/v1/artifacts/test"


def test_cloudflare_credentials_are_not_forwarded_on_redirect():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(302, headers={"Location": "https://other.example/"})

    settings = AgentSettings(
        server_url="https://inky.example",
        cf_access_client_id="test-client-id",
        cf_access_client_secret="test-client-secret",
    )
    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as http_client:
        client = HostClient(settings, http_client)
        with pytest.raises(httpx.HTTPStatusError):
            client.desired_state(0)
    assert len(requests) == 1
    assert requests[0].url.host == "inky.example"
