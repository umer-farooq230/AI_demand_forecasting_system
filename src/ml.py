import os
import sys
import warnings
import numpy as np
import pandas as pd
import joblib
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

warnings.filterwarnings("ignore")

try:
    import lightgbm as lgb
    LGB_AVAILABLE = True
except ImportError:
    LGB_AVAILABLE = False
    print("[ML] LightGBM not available; using scikit-learn GradientBoosting fallback.")

from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.preprocessing import LabelEncoder

from src.db import get_connection, DB_PATH

MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models")
os.makedirs(MODELS_DIR, exist_ok=True)
MODEL_PATH = os.path.join(MODELS_DIR, "lgbm_pipeline.pkl")




def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["store_id", "date"]).reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])

    
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["quarter"] = df["date"].dt.quarter
    df["week_of_year"] = df["date"].dt.isocalendar().week.astype(int)
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["week_sin"] = np.sin(2 * np.pi * df["week_of_year"] / 52)
    df["week_cos"] = np.cos(2 * np.pi * df["week_of_year"] / 52)

    
    for lag in [1, 2, 4, 8, 12, 52]:
        df[f"lag_{lag}"] = df.groupby("store_id")["weekly_sales"].shift(lag)

    
    for window in [4, 8, 12]:
        df[f"roll_mean_{window}"] = (
            df.groupby("store_id")["weekly_sales"]
            .transform(lambda x: x.shift(1).rolling(window, min_periods=1).mean())
        )
        df[f"roll_std_{window}"] = (
            df.groupby("store_id")["weekly_sales"]
            .transform(lambda x: x.shift(1).rolling(window, min_periods=1).std())
        )

    
    df["momentum_4_12"] = df["roll_mean_4"] / (df["roll_mean_12"] + 1e-9)

    
    df["ema_8"] = (
        df.groupby("store_id")["weekly_sales"]
        .transform(lambda x: x.shift(1).ewm(span=8, min_periods=1).mean())
    )

    
    store_stats = df.groupby("store_id")["weekly_sales"].agg(
        sku_mean="mean", sku_median="median", sku_std="std"
    ).reset_index()
    store_stats["sku_cv"] = store_stats["sku_std"] / (store_stats["sku_mean"] + 1e-9)
    df = df.merge(store_stats[["store_id", "sku_mean", "sku_median", "sku_cv"]], on="store_id", how="left")

    
    df["holiday_x_temp"] = df["is_holiday"] * df["temperature_f"].fillna(60)

    
    df["lag_52_yoy_ratio"] = df["lag_1"] / (df["lag_52"] + 1e-9)

    return df


def get_feature_cols() -> list[str]:
    return [
        
        "lag_1", "lag_2", "lag_4", "lag_8", "lag_12", "lag_52",
        
        "roll_mean_4", "roll_mean_8", "roll_mean_12",
        "roll_std_4",  "roll_std_8",  "roll_std_12",
        "momentum_4_12", "ema_8",
        
        "sku_mean", "sku_median", "sku_cv",
        
        "month_sin", "month_cos", "week_sin", "week_cos",
        "year", "quarter", "week_of_year",
        
        "temperature_f", "fuel_price", "cpi", "unemployment_rate",
        
        "is_holiday", "holiday_x_temp",
        
        "lag_52_yoy_ratio",
        
        "store_id",
    ]




def load_training_data() -> pd.DataFrame:
    conn = get_connection()
    query = """
    SELECT
        ds.store_id,
        dd.full_date          AS date,
        dd.year,
        dd.month,
        dd.quarter,
        dd.week_of_year,
        dd.is_holiday,
        dd.season,
        fs.weekly_sales,
        fs.is_holiday         AS holiday_flag,
        dw.temperature_f,
        dw.fuel_price,
        de.cpi,
        de.unemployment_rate
    FROM fact_sales fs
    JOIN dim_date     dd ON fs.date_key    = dd.date_key
    JOIN dim_store    ds ON fs.store_key   = ds.store_key
    LEFT JOIN dim_weather  dw ON fs.weather_key = dw.weather_key
    LEFT JOIN dim_economics de ON fs.econ_key   = de.econ_key
    ORDER BY ds.store_id, dd.full_date
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    df["date"] = pd.to_datetime(df["date"])

    
    for col in ["temperature_f", "fuel_price", "cpi", "unemployment_rate"]:
        df[col] = df[col].fillna(df[col].median())

    print(f"[ML] Loaded {len(df)} rows from data warehouse | "
          f"{df['store_id'].nunique()} stores | "
          f"{df['date'].min().date()} to {df['date'].max().date()}")
    return df




def wape(y_true, y_pred) -> float:
    return np.sum(np.abs(y_true - y_pred)) / (np.sum(np.abs(y_true)) + 1e-9)


def train_model():
    print("\n[ML] Starting model training...")

    
    raw = load_training_data()
    df  = build_features(raw)
    df.dropna(subset=["lag_1", "lag_4"], inplace=True)   

    feature_cols = get_feature_cols()
    
    feature_cols = [c for c in feature_cols if c in df.columns]

    X = df[feature_cols].copy()
    y = df["weekly_sales"].copy()

    
    cutoff = df["date"].quantile(0.80)
    train_mask = df["date"] <= cutoff
    test_mask  = ~train_mask

    X_train, y_train = X[train_mask], y[train_mask]
    X_test,  y_test  = X[test_mask],  y[test_mask]

    print(f"  → Train: {train_mask.sum()} rows | Test: {test_mask.sum()} rows | "
          f"Test cutoff: {cutoff.date()}")

    
    if LGB_AVAILABLE:
        params = {
            "objective":     "regression_l1",   
            "metric":        "mae",
            "learning_rate": 0.05,
            "num_leaves":    63,
            "min_data_in_leaf": 20,
            "feature_fraction": 0.8,
            "bagging_fraction": 0.8,
            "bagging_freq":   5,
            "lambda_l2":      0.1,
            "verbose":       -1,
            "n_estimators":   500,
        }
        cat_features = ["store_id"]
        for c in cat_features:
            if c in X_train.columns:
                X_train[c] = X_train[c].astype("category")
                X_test[c]  = X_test[c].astype("category")

        model = lgb.LGBMRegressor(**params)
        model.fit(
            X_train, y_train,
            eval_set=[(X_test, y_test)],
            callbacks=[lgb.early_stopping(50, verbose=False),
                       lgb.log_evaluation(period=-1)],
        )
        feature_importance = pd.Series(
            model.feature_importances_, index=feature_cols
        ).sort_values(ascending=False)

    else:
        
        model = GradientBoostingRegressor(
            n_estimators=200, learning_rate=0.05, max_depth=5,
            min_samples_leaf=20, subsample=0.8, random_state=42
        )
        model.fit(X_train, y_train)
        feature_importance = pd.Series(
            model.feature_importances_, index=feature_cols
        ).sort_values(ascending=False)

    
    preds_test = model.predict(X_test)
    preds_test = np.maximum(preds_test, 0)

    mae       = mean_absolute_error(y_test, preds_test)
    rmse      = np.sqrt(mean_squared_error(y_test, preds_test))
    wape_val  = wape(y_test.values, preds_test)
    baseline_wape = wape(y_test.values, np.full_like(preds_test, y_train.mean()))
    improvement   = (baseline_wape - wape_val) / baseline_wape * 100

    print(f"\n  ── Test Metrics ──────────────────────────")
    print(f"  MAE:             ${mae:,.0f}")
    print(f"  RMSE:            ${rmse:,.0f}")
    print(f"  WAPE:            {wape_val:.3f} ({wape_val*100:.1f}%)")
    print(f"  Baseline WAPE:   {baseline_wape:.3f} ({baseline_wape*100:.1f}%)")
    print(f"  Improvement:     {improvement:.1f}% over baseline")

    
    artifact = {
        "model":           model,
        "feature_cols":    feature_cols,
        "feature_importance": feature_importance,
        "metrics": {
            "mae":    mae,
            "rmse":   rmse,
            "wape":   wape_val,
            "baseline_wape": baseline_wape,
            "improvement_pct": improvement,
            "train_rows": int(train_mask.sum()),
            "test_rows":  int(test_mask.sum()),
            "cutoff":     str(cutoff.date()),
        },
        "trained_at": datetime.utcnow().isoformat(),
    }
    joblib.dump(artifact, MODEL_PATH)
    print(f"\n  Saved → {MODEL_PATH}")

    
    _save_eval_to_db(df[test_mask].copy(), preds_test, feature_importance)

    return artifact


def _save_eval_to_db(test_df, preds, feature_importance):
    conn = get_connection()

    
    top5 = feature_importance.head(5).to_dict()
    msg = "Top features: " + ", ".join([f"{k}({v:.0f})" for k, v in top5.items()])
    conn.execute(
        "INSERT INTO etl_log (stage,rows_processed,status,message,run_at) VALUES (?,?,?,?,?)",
        ("model_training", len(test_df), "SUCCESS", msg, datetime.utcnow().isoformat())
    )
    conn.commit()
    conn.close()




def generate_forecasts(weeks_ahead: int = 12):
    if not os.path.exists(MODEL_PATH):
        print("[ML] No trained model found. Run train_model() first.")
        return

    artifact     = joblib.load(MODEL_PATH)
    model        = artifact["model"]
    feature_cols = artifact["feature_cols"]
    metrics      = artifact["metrics"]

    raw = load_training_data()
    df  = build_features(raw)
    df.dropna(subset=["lag_1"], inplace=True)

    last_date = df["date"].max()
    stores    = df["store_id"].unique()

    conn = get_connection()
    conn.execute("DELETE FROM forecasts")  
    conn.commit()

    forecast_rows = []
    for store_id in sorted(stores):
        store_df = df[df["store_id"] == store_id].sort_values("date").copy()
        if len(store_df) < 4:
            continue

        
        trailing_std = store_df["weekly_sales"].tail(12).std()

        for week in range(1, weeks_ahead + 1):
            forecast_date = last_date + timedelta(weeks=week)
            feature_row = _build_forecast_row(store_df, forecast_date, store_id, df)
            if feature_row is None:
                continue

            feat_df = pd.DataFrame([feature_row])
            for c in feature_cols:
                if c not in feat_df.columns:
                    feat_df[c] = 0
            if LGB_AVAILABLE and "store_id" in feat_df.columns:
                feat_df["store_id"] = feat_df["store_id"].astype("category")

            pred = float(model.predict(feat_df[feature_cols])[0])
            pred = max(pred, 0)

            forecast_rows.append((
                store_id,
                forecast_date.strftime("%Y-%m-%d"),
                round(pred, 2),
                round(max(pred - 1.96 * trailing_std, 0), 2),
                round(pred + 1.96 * trailing_std, 2),
                "lgbm_v1",
                datetime.utcnow().isoformat(),
            ))

            
            new_row = store_df.iloc[-1:].copy()
            new_row["date"]         = forecast_date
            new_row["weekly_sales"] = pred
            store_df = pd.concat([store_df, new_row], ignore_index=True)

    conn.executemany(
        """INSERT OR REPLACE INTO forecasts
           (store_id, forecast_date, predicted_sales, lower_bound, upper_bound,
            model_version, created_at)
           VALUES (?,?,?,?,?,?,?)""",
        forecast_rows
    )
    conn.commit()
    conn.close()
    print(f"[ML] Generated {len(forecast_rows)} forecast rows ({weeks_ahead} weeks × {len(stores)} stores)")


def _build_forecast_row(store_df, forecast_date, store_id, full_df):
    if len(store_df) < 52:
        return None

    row = {
        "store_id":       store_id,
        "date":           forecast_date,
        "year":           forecast_date.year,
        "month":          forecast_date.month,
        "quarter":        (forecast_date.month - 1) // 3 + 1,
        "week_of_year":   forecast_date.isocalendar().week,
        "is_holiday":     0,
        "month_sin":      np.sin(2 * np.pi * forecast_date.month / 12),
        "month_cos":      np.cos(2 * np.pi * forecast_date.month / 12),
        "week_sin":       np.sin(2 * np.pi * forecast_date.isocalendar().week / 52),
        "week_cos":       np.cos(2 * np.pi * forecast_date.isocalendar().week / 52),
    }

    sales_series = store_df["weekly_sales"].values
    for lag in [1, 2, 4, 8, 12, 52]:
        row[f"lag_{lag}"] = float(sales_series[-lag]) if len(sales_series) >= lag else float(sales_series[-1])

    for window in [4, 8, 12]:
        n = min(window, len(sales_series))
        row[f"roll_mean_{window}"] = float(sales_series[-n:].mean())
        row[f"roll_std_{window}"]  = float(sales_series[-n:].std()) if n > 1 else 0.0

    row["momentum_4_12"]   = row["roll_mean_4"] / (row["roll_mean_12"] + 1e-9)
    row["ema_8"]           = float(pd.Series(sales_series).ewm(span=8).mean().iloc[-1])
    row["lag_52_yoy_ratio"] = row["lag_1"] / (row["lag_52"] + 1e-9)

    
    s = full_df.loc[full_df["store_id"] == store_id, "weekly_sales"]
    row["sku_mean"]   = float(s.mean())
    row["sku_median"] = float(s.median())
    row["sku_cv"]     = float(s.std() / (s.mean() + 1e-9))

    
    last = store_df.iloc[-1]
    row["temperature_f"]    = float(last.get("temperature_f", 65))
    row["fuel_price"]       = float(last.get("fuel_price", 3.5))
    row["cpi"]              = float(last.get("cpi", 200))
    row["unemployment_rate"] = float(last.get("unemployment_rate", 8.0))
    row["holiday_x_temp"]  = row["is_holiday"] * row["temperature_f"]

    return row


def load_model():
    if not os.path.exists(MODEL_PATH):
        return None
    return joblib.load(MODEL_PATH)
