from app.models.share import DocumentShare
from app.models.user import User


def auth_headers(client, username):
    client.post("/auth/register", json={
        "username": username, "email": f"{username}@example.com", "password": "password123",
    })
    resp = client.post("/auth/login", json={"username": username, "password": "password123"})
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_create_document(client):
    headers = auth_headers(client, "alice")

    response = client.post("/documents", json={"title": "My Doc"}, headers=headers)

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "My Doc"
    assert body["content"] == {"type": "doc", "content": [{"type": "paragraph"}]}
    assert body["owner"]["username"] == "alice"


def test_create_document_defaults_title(client):
    headers = auth_headers(client, "alice")

    response = client.post("/documents", json={}, headers=headers)

    assert response.status_code == 201
    assert response.json()["title"] == "Untitled Document"


def test_list_documents_owned_only(client):
    headers = auth_headers(client, "alice")
    client.post("/documents", json={"title": "Doc 1"}, headers=headers)
    client.post("/documents", json={"title": "Doc 2"}, headers=headers)

    response = client.get("/documents", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert len(body["owned"]) == 2
    assert body["shared"] == []


def test_open_document_as_owner(client):
    headers = auth_headers(client, "alice")
    create_resp = client.post("/documents", json={"title": "Doc"}, headers=headers)
    doc_id = create_resp.json()["id"]

    response = client.get(f"/documents/{doc_id}", headers=headers)

    assert response.status_code == 200
    assert response.json()["id"] == doc_id


def test_open_document_no_access_returns_404(client):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    create_resp = client.post("/documents", json={"title": "Private"}, headers=alice_headers)
    doc_id = create_resp.json()["id"]

    response = client.get(f"/documents/{doc_id}", headers=bob_headers)

    assert response.status_code == 404


def test_open_document_shared_access_succeeds(client, db_session):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    create_resp = client.post("/documents", json={"title": "Shared Doc"}, headers=alice_headers)
    doc_id = create_resp.json()["id"]

    alice = db_session.query(User).filter(User.username == "alice").first()
    bob = db_session.query(User).filter(User.username == "bob").first()
    db_session.add(DocumentShare(document_id=doc_id, user_id=bob.id, shared_by=alice.id))
    db_session.commit()

    response = client.get(f"/documents/{doc_id}", headers=bob_headers)

    assert response.status_code == 200


def test_rename_document(client):
    headers = auth_headers(client, "alice")
    create_resp = client.post("/documents", json={"title": "Old Name"}, headers=headers)
    doc_id = create_resp.json()["id"]

    response = client.patch(f"/documents/{doc_id}", json={"title": "New Name"}, headers=headers)

    assert response.status_code == 200
    assert response.json()["title"] == "New Name"


def test_rename_document_empty_title_rejected(client):
    headers = auth_headers(client, "alice")
    create_resp = client.post("/documents", json={"title": "Doc"}, headers=headers)
    doc_id = create_resp.json()["id"]

    response = client.patch(f"/documents/{doc_id}", json={"title": "   "}, headers=headers)

    assert response.status_code == 422


def test_update_document_content(client):
    headers = auth_headers(client, "alice")
    create_resp = client.post("/documents", json={"title": "Doc"}, headers=headers)
    doc_id = create_resp.json()["id"]
    new_content = {"type": "doc", "content": [{"type": "paragraph", "content": [
        {"type": "text", "text": "Hello world"}
    ]}]}

    response = client.patch(f"/documents/{doc_id}", json={"content": new_content}, headers=headers)

    assert response.status_code == 200
    assert response.json()["content"] == new_content


def test_delete_document_as_owner(client):
    headers = auth_headers(client, "alice")
    create_resp = client.post("/documents", json={"title": "Doc"}, headers=headers)
    doc_id = create_resp.json()["id"]

    response = client.delete(f"/documents/{doc_id}", headers=headers)
    assert response.status_code == 204

    get_response = client.get(f"/documents/{doc_id}", headers=headers)
    assert get_response.status_code == 404


def test_delete_document_as_non_owner_forbidden(client, db_session):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    create_resp = client.post("/documents", json={"title": "Doc"}, headers=alice_headers)
    doc_id = create_resp.json()["id"]

    alice = db_session.query(User).filter(User.username == "alice").first()
    bob = db_session.query(User).filter(User.username == "bob").first()
    db_session.add(DocumentShare(document_id=doc_id, user_id=bob.id, shared_by=alice.id))
    db_session.commit()

    response = client.delete(f"/documents/{doc_id}", headers=bob_headers)
    assert response.status_code == 403


def test_document_routes_require_auth(client):
    response = client.get("/documents")
    assert response.status_code == 403  # no bearer token supplied


def test_upload_txt_creates_document(client):
    headers = auth_headers(client, "alice")
    file_bytes = b"First paragraph.\n\nSecond paragraph\nstill second paragraph."

    response = client.post(
        "/documents/upload",
        headers=headers,
        files={"file": ("notes.txt", file_bytes, "text/plain")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "notes"
    assert body["content"] == {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "First paragraph."}]},
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "Second paragraph still second paragraph."}],
            },
        ],
    }


def test_upload_markdown_parses_headings_and_lists(client):
    headers = auth_headers(client, "alice")
    file_bytes = b"# Title\n\nSome **bold** text.\n\n- one\n- two\n\n1. first\n2. second"

    response = client.post(
        "/documents/upload",
        headers=headers,
        files={"file": ("project-plan.md", file_bytes, "text/markdown")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "project plan"
    content = body["content"]["content"]
    assert content[0] == {
        "type": "heading",
        "attrs": {"level": 1},
        "content": [{"type": "text", "text": "Title"}],
    }
    assert content[1]["content"][0]["marks"] == [{"type": "bold"}]
    assert content[2]["type"] == "bulletList"
    assert len(content[2]["content"]) == 2
    assert content[3]["type"] == "orderedList"
    assert len(content[3]["content"]) == 2


def test_upload_unsupported_extension_rejected(client):
    headers = auth_headers(client, "alice")

    response = client.post(
        "/documents/upload",
        headers=headers,
        files={"file": ("image.png", b"\x89PNG\r\n", "image/png")},
    )

    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_upload_requires_auth(client):
    response = client.post(
        "/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 403


def test_share_document_by_username(client):
    alice_headers = auth_headers(client, "alice")
    auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]

    response = client.post(
        f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers
    )

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["username"] == "bob"
    assert body["shared_by"]["username"] == "alice"


def test_share_document_by_email(client):
    alice_headers = auth_headers(client, "alice")
    auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]

    response = client.post(
        f"/documents/{doc_id}/share",
        json={"username_or_email": "bob@example.com"},
        headers=alice_headers,
    )

    assert response.status_code == 201
    assert response.json()["user"]["username"] == "bob"


def test_shared_document_appears_in_bobs_shared_list(client):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]
    client.post(f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers)

    response = client.get("/documents", headers=bob_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["owned"] == []
    assert len(body["shared"]) == 1
    assert body["shared"][0]["id"] == doc_id


def test_share_nonexistent_user_returns_404(client):
    alice_headers = auth_headers(client, "alice")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]

    response = client.post(
        f"/documents/{doc_id}/share", json={"username_or_email": "nobody"}, headers=alice_headers
    )

    assert response.status_code == 404


def test_share_duplicate_returns_409(client):
    alice_headers = auth_headers(client, "alice")
    auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]
    client.post(f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers)

    response = client.post(
        f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers
    )

    assert response.status_code == 409


def test_share_as_non_owner_forbidden(client):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    auth_headers(client, "carol")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]
    client.post(f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers)

    response = client.post(
        f"/documents/{doc_id}/share", json={"username_or_email": "carol"}, headers=bob_headers
    )

    assert response.status_code == 403


def test_list_shares(client):
    alice_headers = auth_headers(client, "alice")
    auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]
    client.post(f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers)

    response = client.get(f"/documents/{doc_id}/shares", headers=alice_headers)

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["user"]["username"] == "bob"


def test_revoke_share(client):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]
    share_body = client.post(
        f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers
    ).json()
    bob_id = share_body["user"]["id"]

    revoke_response = client.delete(f"/documents/{doc_id}/share/{bob_id}", headers=alice_headers)
    assert revoke_response.status_code == 204

    # Bob should no longer be able to open the document.
    open_response = client.get(f"/documents/{doc_id}", headers=bob_headers)
    assert open_response.status_code == 404


def test_revoke_share_as_non_owner_forbidden(client):
    alice_headers = auth_headers(client, "alice")
    bob_headers = auth_headers(client, "bob")
    doc_id = client.post("/documents", json={"title": "Doc"}, headers=alice_headers).json()["id"]
    share_body = client.post(
        f"/documents/{doc_id}/share", json={"username_or_email": "bob"}, headers=alice_headers
    ).json()
    bob_id = share_body["user"]["id"]

    response = client.delete(f"/documents/{doc_id}/share/{bob_id}", headers=bob_headers)

    assert response.status_code == 403
