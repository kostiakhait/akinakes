# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""DS-U-01..08: Document Service unit tests."""


def test_ds_u01_create_document_returns_201(doc_client):
    resp = doc_client.post("/documents", json={"type": "article", "title": "Effect of Temperature"})
    assert resp.status_code == 201
    body = resp.json()
    assert "id" in body
    assert body["type"] == "article"
    assert body["title"] == "Effect of Temperature"
    assert body["sections"] == []


def test_ds_u02_create_document_without_title_returns_422(doc_client):
    resp = doc_client.post("/documents", json={"type": "article"})
    assert resp.status_code == 422


def test_ds_u03_get_document_returns_created(doc_client):
    created = doc_client.post("/documents", json={"type": "report", "title": "My Report"}).json()
    resp = doc_client.get(f"/documents/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["title"] == "My Report"


def test_ds_u04_get_nonexistent_document_returns_404(doc_client):
    resp = doc_client.get("/documents/nonexistent-id")
    assert resp.status_code == 404


def test_ds_u05_add_section_to_document(doc_client):
    doc = doc_client.post("/documents", json={"type": "article", "title": "T"}).json()
    resp = doc_client.post(
        f"/documents/{doc['id']}/sections",
        json={"title": "Introduction", "content": "", "order": 1},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Introduction"
    assert body["order"] == 1


def test_ds_u06_two_sections_preserve_order(doc_client):
    doc = doc_client.post("/documents", json={"type": "article", "title": "T"}).json()
    doc_client.post(f"/documents/{doc['id']}/sections",
                    json={"title": "Introduction", "content": "", "order": 1})
    doc_client.post(f"/documents/{doc['id']}/sections",
                    json={"title": "Methods", "content": "", "order": 2})
    fetched = doc_client.get(f"/documents/{doc['id']}").json()
    orders = [s["order"] for s in fetched["sections"]]
    assert orders == sorted(orders)
    assert len(fetched["sections"]) == 2


def test_ds_u07_patch_section_updates_content(doc_client):
    doc = doc_client.post("/documents", json={"type": "article", "title": "T"}).json()
    section = doc_client.post(
        f"/documents/{doc['id']}/sections",
        json={"title": "Introduction", "content": "old", "order": 1},
    ).json()
    resp = doc_client.patch(
        f"/documents/{doc['id']}/sections/{section['id']}",
        json={"content": "new content"},
    )
    assert resp.status_code == 200
    assert resp.json()["content"] == "new content"


def test_ds_u08_patch_nonexistent_section_returns_404(doc_client):
    doc = doc_client.post("/documents", json={"type": "article", "title": "T"}).json()
    resp = doc_client.patch(
        f"/documents/{doc['id']}/sections/nonexistent",
        json={"content": "x"},
    )
    assert resp.status_code == 404
