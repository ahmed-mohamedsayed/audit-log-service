def test_record_and_read_an_event(client):
    created = client.post(
        "/events",
        json={"actor": "sara", "action": "invoice.create", "target": "invoice:1", "metadata": {"amount": 120}},
    )
    assert created.status_code == 201
    event = created.json()
    assert event["seq"] == 1
    assert event["metadata"] == {"amount": 120}

    read = client.get(f"/events/{event['seq']}")
    assert read.status_code == 200
    assert read.json()["hash"] == event["hash"]


def test_pagination_returns_a_cursor(client):
    for index in range(5):
        client.post("/events", json={"actor": "bot", "action": "tick", "target": f"job:{index}"})

    page = client.get("/events", params={"limit": 2}).json()
    assert page["count"] == 2
    assert page["next_cursor"] == 2

    page = client.get("/events", params={"after": page["next_cursor"], "limit": 2}).json()
    assert [event["seq"] for event in page["events"]] == [3, 4]


def test_verify_reports_a_clean_chain(client):
    client.post("/events", json={"actor": "sara", "action": "a", "target": "x"})
    body = client.get("/verify").json()
    assert body["ok"] is True
    assert body["checked"] == 1


def test_missing_event_is_404(client):
    assert client.get("/events/42").status_code == 404


def test_no_update_or_delete_routes(client):
    client.post("/events", json={"actor": "sara", "action": "a", "target": "x"})
    assert client.delete("/events/1").status_code == 405
    assert client.put("/events/1", json={}).status_code == 405


def test_validation_rejects_empty_fields(client):
    assert client.post("/events", json={"actor": "", "action": "a", "target": "x"}).status_code == 422
