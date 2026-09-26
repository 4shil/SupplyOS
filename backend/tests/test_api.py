def test_api_endpoints_end_to_end(client):
    assert client.get("/api/health").status_code == 200

    dash = client.get("/api/dashboard/overview")
    assert dash.status_code == 200
    data = dash.json()
    assert data["kpis"]["total_inventory_units"] > 0
    assert data["is_demo_dataset"] is True

    scene = client.get("/api/warehouses/scene")
    assert scene.status_code == 200
    sites = scene.json()["sites"]
    assert len(sites) == 3
    colors = {r["rack_color"] for s in sites for r in s["racks"]}
    assert {"green", "yellow", "red", "blue", "grey"}.issubset(colors)

    inv = client.get("/api/inventory")
    assert inv.status_code == 200
    assert len(inv.json()) >= 50

    orders = client.get("/api/orders")
    assert orders.status_code == 200
