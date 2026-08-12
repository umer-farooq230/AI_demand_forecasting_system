import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from src.db  import create_schema, drop_all, DB_PATH
from src.etl import run_etl
from src.ml  import train_model, generate_forecasts


def main(fresh: bool = True):
    print("\n" + "█"*60)
    print(" DEMAND FORECASTING SYSTEM — FULL SETUP")
    print("█"*60)
    t_start = time.time()

    
    data_dir = os.path.join(os.path.dirname(__file__), "data")
    walmart_csv = os.path.join(data_dir, "Walmart.csv")
    imf_csv     = os.path.join(data_dir, "imf_cpi.csv")

    for f in [walmart_csv, imf_csv]:
        if not os.path.exists(f):
            print(f"\n❌  Missing: {f}")
            print("    Place Walmart.csv and imf_cpi.csv in the data/ folder.")
            sys.exit(1)
    print("\n✅  Data files found.")

    
    print("\n[Step 1/4] Creating database schema...")
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if fresh:
        drop_all()
    create_schema()

    
    print("\n[Step 2/4] Running ETL pipeline...")
    run_etl()

    
    print("\n[Step 3/4] Training LightGBM model...")
    artifact = train_model()
    m = artifact["metrics"]
    print(f"\n  ✅ Model trained:")
    print(f"     MAE:   ${m['mae']:,.0f}")
    print(f"     WAPE:  {m['wape']*100:.1f}%")
    print(f"     Improvement over baseline: {m['improvement_pct']:.1f}%")

    
    print("\n[Step 4/4] Generating 12-week forecasts for all stores...")
    generate_forecasts(weeks_ahead=12)

    elapsed = time.time() - t_start
    print("\n" + "═"*60)
    print(f" ✅  SETUP COMPLETE in {elapsed:.0f}s")
    print("═"*60)
    print("\n  Start the dashboard with:")
    print("    python -m uvicorn main:app --reload --port 8000")
    print("  Then open: http://localhost:8000\n")


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--no-fresh", action="store_true", help="Skip dropping tables")
    args = p.parse_args()
    main(fresh=not args.no_fresh)
