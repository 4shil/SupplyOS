from datetime import date, timedelta
from pathlib import Path

from app.models import DemandHistory, ForecastPoint, Product, Warehouse
from app.schemas import ProductCreate
from app.services.forecaster import train_product_model
from app.services.gpu_forecaster import get_compute_hardware_status, train_products_gpu_batch
from app.services.inventory_service import create_product_with_location
from app.services.risk_engine import evaluate_inventory_risks


def test_prophet_chronological_training_and_persistence(test_db):
    db, _ = test_db
    prod = db.query(Product).order_by(Product.id.asc()).first()

    run = train_product_model(db, prod.id)
    assert run.status == "trained"
    assert run.train_rows > 300
    assert run.test_rows == 30
    assert run.train_end_date < run.test_start_date  # Chronological split prevents leakage
    assert run.mae is not None and run.mae >= 0
    assert run.rmse is not None and run.rmse >= 0
    assert run.wape is not None and run.wape >= 0
    assert run.baseline_wape is not None
    assert Path(run.artifact_path).exists()

    forecast_pts = db.query(ForecastPoint).filter_by(run_id=run.id, kind="forecast").all()
    eval_pts = db.query(ForecastPoint).filter_by(run_id=run.id, kind="test_eval").all()
    assert len(forecast_pts) == 30
    assert len(eval_pts) == 30

    # Verify risk engine switches calculation basis to trained_ml_prophet
    risks = evaluate_inventory_risks(db)
    match = next(r for r in risks if r["product_id"] == prod.id)
    assert match["calculation_basis"] == "trained_ml_prophet"
    assert match["forecast_30d_demand"] > 0


def test_insufficient_data_produces_warning_not_fake_metrics(test_db):
    db, _ = test_db
    wh = db.query(Warehouse).first()
    sparse_prod = create_product_with_location(
        db,
        ProductCreate(
            sku="SPARSE-001",
            name="Sparse Data Item",
            category="industrial",
            warehouse_id=wh.id,
            aisle="D",
            rack=4,
            level=2,
            bin=4,
            initial_quantity=50,
        ),
    )
    # Add only 10 days (< 30 minimum)
    for i in range(10):
        db.add(DemandHistory(warehouse_id=wh.id, product_id=sparse_prod.id, date=date.today() - timedelta(days=10 - i), quantity=5))
    db.commit()

    run = train_product_model(db, sparse_prod.id)
    assert run.status == "insufficient_data"
    assert run.mae is None
    assert "30 days" in (run.warning_message or "")


def test_gpu_pytorch_forecaster_chronological_training(test_db):
    db, _ = test_db
    hw = get_compute_hardware_status()
    if not hw.get("python_exe"):
        return
    prods = db.query(Product).order_by(Product.id.asc()).limit(3).all()
    worker_out, runs = train_products_gpu_batch(db, [p.id for p in prods])
    assert len(runs) == 3
    for r in runs:
        assert r.model_type == "pytorch_gpu"
        assert r.status == "trained"
        assert r.train_end_date < r.test_start_date
        assert Path(r.artifact_path).exists()
    assert worker_out["device_info"]["gpu_available"] in (True, False)
