import os
import tempfile
from unittest.mock import AsyncMock, patch
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Use an isolated SQLite DB for tests
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp_db.name}"
os.environ["ENVIRONMENT"] = "test"
os.environ["RESEND_API_KEY"] = "re_test_mock_key_12345"
os.environ["RESEND_WEBHOOK_SECRET"] = ""

from app.database.connection import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture(scope="module")
async def client():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.mark.asyncio
async def test_end_to_end_email_platform(client: AsyncClient):
    # 1. Health check
    h = await client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # 2. Register first admin user
    reg = await client.post(
        "/api/auth/register",
        json={
            "email": "admin@pulsemail.dev",
            "full_name": "Admin User",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Create Contact List
    lst = await client.post(
        "/api/lists",
        json={"name": "Product Launch", "description": "Beta subscribers"},
        headers=headers,
    )
    assert lst.status_code == 201
    list_id = lst.json()["id"]

    # 4. Create Automation Workflow (welcome email on contact_added)
    wf = await client.post(
        "/api/automations",
        json={
            "name": "Welcome Sequence",
            "trigger_type": "contact_added",
            "status": "active",
            "nodes": [
                {"id": "n1", "type": "trigger", "label": "Contact Added", "position": {"x": 100, "y": 50}, "config": {}},
                {
                    "id": "n2",
                    "type": "email",
                    "label": "Welcome Email",
                    "position": {"x": 100, "y": 180},
                    "config": {"subject": "Welcome {{name}}!", "html_body": "<p>Hi {{name}} from {{company}}</p>"},
                },
                {"id": "n3", "type": "end", "label": "Done", "position": {"x": 100, "y": 310}, "config": {}},
            ],
            "edges": [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
            ],
        },
        headers=headers,
    )
    assert wf.status_code == 201

    # 5. Add Contacts (mocking Resend send_email for the active automation)
    with patch("app.services.resend_service.ResendService.send_email", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = {"id": "re_auto_1"}
        c1 = await client.post(
            "/api/contacts",
            json={
                "email": "alice@acme.com",
                "first_name": "Alice",
                "last_name": "Smith",
                "company": "Acme Corp",
                "tags": ["vip"],
                "list_ids": [list_id],
            },
            headers=headers,
        )
        assert c1.status_code == 201
        assert mock_send.called

    # Add an unsubscribed contact to verify suppression
    c2 = await client.post(
        "/api/contacts",
        json={
            "email": "unsub@acme.com",
            "first_name": "Bob",
            "status": "unsubscribed",
            "list_ids": [list_id],
        },
        headers=headers,
    )
    assert c2.status_code == 201

    # 6. CSV Import
    csv_content = b"email,first_name,company,tags\ncarol@acme.com,Carol,Acme,beta\nbad-email,Invalid,Co,\n"
    imp = await client.post(
        f"/api/contacts/import?list_id={list_id}",
        files={"file": ("contacts.csv", csv_content, "text/csv")},
        headers=headers,
    )
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1
    assert imp.json()["invalid_count"] == 1

    # 7. Create Email Template
    tpl = await client.post(
        "/api/templates",
        json={
            "name": "Launch Announcement",
            "subject": "Introducing PulseMail for {{company}}",
            "html_body": "<h1>Hello {{name}}</h1><p>Welcome to {{company}}.</p>",
            "category": "announcement",
        },
        headers=headers,
    )
    assert tpl.status_code == 201
    assert "company" in tpl.json()["variables"]

    # 8. Create Campaign & Duplicate
    camp = await client.post(
        "/api/campaigns",
        json={
            "name": "Q4 Launch",
            "subject": "Introducing PulseMail for {{company}}",
            "html_body": "<h1>Hello {{name}}</h1><p>Welcome!</p>",
            "list_id": list_id,
        },
        headers=headers,
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]
    # Only subscribed contacts (Alice + Carol) should be counted; unsub@acme.com is skipped
    assert camp.json()["total_recipients"] == 2

    dup = await client.post(f"/api/campaigns/{camp_id}/duplicate", headers=headers)
    assert dup.status_code == 201
    assert dup.json()["name"] == "Q4 Launch (Copy)"

    # 9. Confirm guard on /send
    no_confirm = await client.post(
        f"/api/campaigns/{camp_id}/send",
        json={"confirm": False},
        headers=headers,
    )
    assert no_confirm.status_code == 400

    # 10. Send campaign (mocking Resend batch API)
    with patch("app.services.resend_service.ResendService.send_batch", new_callable=AsyncMock) as mock_batch:
        mock_batch.return_value = {"data": [{"id": "re_msg_alice"}, {"id": "re_msg_carol"}]}
        sent = await client.post(
            f"/api/campaigns/{camp_id}/send",
            json={"confirm": True},
            headers=headers,
        )
        assert sent.status_code == 200

    # Verify campaign updated to sent
    camp_after = await client.get(f"/api/campaigns/{camp_id}", headers=headers)
    assert camp_after.status_code == 200
    assert camp_after.json()["sent_count"] == 2

    # 11. Webhook processing + idempotency
    wh_delivered = await client.post(
        "/api/webhooks/resend",
        headers={"svix-id": "msg_svix_1"},
        json={"type": "email.delivered", "data": {"email_id": "re_msg_alice", "to": ["alice@acme.com"]}},
    )
    assert wh_delivered.status_code == 200
    assert wh_delivered.json()["status"] == "processed"

    # Duplicate svix-id must be ignored
    wh_dup = await client.post(
        "/api/webhooks/resend",
        headers={"svix-id": "msg_svix_1"},
        json={"type": "email.delivered", "data": {"email_id": "re_msg_alice", "to": ["alice@acme.com"]}},
    )
    assert wh_dup.status_code == 200
    assert wh_dup.json()["status"] == "duplicate_ignored"

    wh_opened = await client.post(
        "/api/webhooks/resend",
        headers={"svix-id": "msg_svix_2"},
        json={"type": "email.opened", "data": {"email_id": "re_msg_alice", "to": ["alice@acme.com"]}},
    )
    assert wh_opened.status_code == 200

    # 12. Analytics reflects real counts
    analytics = await client.get("/api/analytics", headers=headers)
    assert analytics.status_code == 200
    summary = analytics.json()["summary"]
    assert summary["total_sent"] == 2
    assert summary["total_delivered"] == 1
    assert summary["total_opened"] == 1

    # 13. Audit logs & Settings
    logs = await client.get("/api/logs/audit", headers=headers)
    assert logs.status_code == 200
    assert len(logs.json()) >= 3

    settings_res = await client.get("/api/settings", headers=headers)
    assert settings_res.status_code == 200
    assert settings_res.json()["resend_configured"] is True
