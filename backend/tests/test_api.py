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
    assert len(orders.json()) >= 12

    ml_overview = client.get("/api/ml/overview")
    assert ml_overview.status_code == 200
    assert ml_overview.json()["dataset"]["total_products"] == 50

    # Copilot local grounded fallback works without external API key
    cp = client.post("/api/copilot/query", json={"question": "Which products will run out next week?"})
    assert cp.status_code == 200
    assert cp.json()["mode"] == "local_grounded_fallback"
    assert "Stockout" in cp.json()["answer"] or "Shortage" in cp.json()["answer"]

    # Plain-language Home & System endpoints
    assert "actionable_recommendations" in data
    assert "upcoming_deliveries" in data
    assert "rack_health_counts" in data

    sys_status = client.get("/api/system/status")
    assert sys_status.status_code == 200
    assert sys_status.json()["initialized"] is True

    diag = client.get("/api/system/diagnostics")
    assert diag.status_code == 200
    assert diag.json()["database"]["products"] == 50
