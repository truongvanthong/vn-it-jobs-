import httpx

from src.ingestion.http_client import PoliteHttpClient


def test_polite_http_client_retries_on_503_and_sends_honest_user_agent() -> None:
    calls: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"ua": request.headers.get("User-Agent", ""), "url": str(request.url)})
        if len(calls) == 1:
            return httpx.Response(503, headers={"Retry-After": "0.01"})
        return httpx.Response(200, json={"ok": True})

    client = PoliteHttpClient(
        user_agent="VN-IT-Job-Market-Test/0.1",
        rate_limit_rps=0,
        max_retries=3,
        transport=httpx.MockTransport(handler),
    )

    with client:
        data = client.get_json("https://api.example.invalid/jobs")

    assert data == {"ok": True}
    assert len(calls) == 2
    assert all(c["ua"] == "VN-IT-Job-Market-Test/0.1" for c in calls)
