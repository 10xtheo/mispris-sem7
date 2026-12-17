def test_local_access_rejects_unexpected_host_and_cross_origin_write(client):
    assert client.get("/health", headers={"Host": "unexpected.example"}).status_code == 400
    response = client.post("/api/items", headers={"Origin": "https://unexpected.example"}, json={})
    assert response.status_code == 403
    allowed = client.post("/api/items", headers={"Origin": "http://testserver"}, json={})
    assert allowed.status_code == 422
