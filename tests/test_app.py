import pytest
from app import create_app


@pytest.fixture
def client():
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "TESTING": True,
                      "RATELIMIT_ENABLED": False})
    return app.test_client()


def test_shorten_redirect_and_stats(client):
    code = client.post("/api/shorten", json={"url": "https://example.com"}).json["code"]
    res = client.get(f"/{code}")
    assert res.status_code == 302 and res.location == "https://example.com"
    assert client.get(f"/api/stats/{code}").json["total_clicks"] == 1


@pytest.mark.parametrize("body", [{"url": "javascript:alert(1)"}, {},
                                  {"url": "https://a.com", "alias": "a b"},
                                  {"url": "https://a.com", "expires_in_days": -1}])
def test_bad_input(client, body):
    assert client.post("/api/shorten", json=body).status_code == 400


def test_duplicate_alias(client):
    body = {"url": "https://example.com", "alias": "mine"}
    first = client.post("/api/shorten", json=body)
    second = client.post("/api/shorten", json=body)
    assert first.status_code == 201 and first.json["code"] == "mine"
    assert second.status_code == 201
    assert second.json["code"].startswith("mine-")


def test_unknown_code(client):
    assert client.get("/nothing").status_code == 404
