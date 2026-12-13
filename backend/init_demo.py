"""Initialize SupplyOS SQLite demo database and optionally pre-train Prophet models."""
import argparse
import time

from app.database import Base, SessionLocal, engine, ensure_schema_migrations
from app.models import Product
from app.seed import seed_demo_database
from app.services.forecaster import train_product_model
from app.services.gpu_forecaster import get_compute_hardware_status, train_products_gpu_batch
from app.services.supply_brain import run_anomaly_detection, train_lightgbm_risk_model
from app.services.workflow_engine import ensure_prebuilt_workflows


def main():
    parser = argparse.ArgumentParser(description="Initialize SupplyOS demo database")
    parser.add_argument("--reset", action="store_true", help="Drop and re-seed demo records")
    parser.add_argument("--train-ml", action="store_true", help="Pre-train forecasting models for all products")
    parser.add_argument("--model", choices=["prophet", "pytorch_gpu", "both"], default="prophet", help="Forecasting engine to train")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()
    db = SessionLocal()
    try:
        res = seed_demo_database(db, force_reset=args.reset)
        ensure_prebuilt_workflows(db)
        print("Seed result:", res)

        if args.train_ml:
            products = db.query(Product).order_by(Product.id.asc()).all()
            pids = [p.id for p in products]

            if args.model in ("prophet", "both"):
                start = time.time()
                trained = 0
                for idx, prod in enumerate(products, start=1):
                    run = train_product_model(db, prod.id)
                    if run.status == "trained":
                        trained += 1
                    if idx % 10 == 0 or idx == len(products):
                        print(f"[Prophet CPU] Trained {idx}/{len(products)} models ({time.time() - start:.1f}s)")
                print(f"[Prophet CPU] Done: {trained}/{len(products)} models trained in {time.time() - start:.1f}s")

            if args.model in ("pytorch_gpu", "both"):
                hw = get_compute_hardware_status()
                print(f"[PyTorch GPU] Detected device: {hw['device_name']} (cuda={hw['gpu_available']})")
                worker_out, runs = train_products_gpu_batch(db, pids)
                trained = sum(1 for r in runs if r.status == "trained")
                print(f"[PyTorch GPU] Done: {trained}/{len(products)} models trained on {worker_out['device_info']['device_name']} in {worker_out['elapsed_sec']}s")

            risk_run = train_lightgbm_risk_model(db)
            print(f"[SupplyBrain LightGBM] Status={risk_run.status}, F1={risk_run.f1}, PR-AUC={risk_run.pr_auc}")
            anom_res = run_anomaly_detection(db)
            print(f"[SupplyBrain IsolationForest] Evaluated={anom_res['samples_evaluated']}, Flagged={anom_res['anomalies_flagged']}, F1={anom_res['benchmark_f1']}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
