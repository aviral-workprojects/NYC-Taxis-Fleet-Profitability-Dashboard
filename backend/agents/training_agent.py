"""
Training Agent - Trains XGBoost, Random Forest, and LightGBM models on real taxi data
"""
import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict
import logging
from datetime import datetime
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier

logger = logging.getLogger(__name__)


class TrainingAgent:
    """Agent to train profitability prediction models on NYC taxi data"""

    def __init__(self, models_dir: str = "backend/models", random_state: int = 42):
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.random_state = random_state

    def train_models(self, df: pd.DataFrame) -> Dict:
        """
        Train XGBoost, RandomForest, and LightGBM on real data.

        Target: is_high_revenue (1 if fare_amount > median fare)

        Returns dict with accuracy for each model.
        """
        logger.info(f"Training models on {len(df):,} records...")

        X, y = self._build_features(df)
        if X is None or len(X) == 0:
            logger.error("Feature building failed – returning zeros")
            return {"xgboost_accuracy": 0, "random_forest_accuracy": 0, "lightgbm_accuracy": 0}

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=self.random_state, stratify=y
        )

        results = {}
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        models = {
            "xgboost": XGBClassifier(
                n_estimators=100, max_depth=6, learning_rate=0.1,
                random_state=self.random_state, n_jobs=-1,
                eval_metric="logloss", verbosity=0
            ),
            "random_forest": RandomForestClassifier(
                n_estimators=100, max_depth=12,
                random_state=self.random_state, n_jobs=-1
            ),
            "lightgbm": LGBMClassifier(
                n_estimators=100, max_depth=7, num_leaves=31,
                random_state=self.random_state, n_jobs=-1, verbose=-1
            ),
        }

        for name, model in models.items():
            try:
                model.fit(X_train, y_train)
                acc = accuracy_score(y_test, model.predict(X_test))
                results[f"{name}_accuracy"] = round(acc, 4)
                logger.info(f"{name} accuracy: {acc:.4f}")

                # Persist model
                out_path = self.models_dir / f"{name}_{timestamp}.pkl"
                joblib.dump(model, out_path)
                logger.info(f"Saved {name} → {out_path}")
            except Exception as e:
                logger.error(f"Error training {name}: {e}")
                results[f"{name}_accuracy"] = 0.0

        return results

    def _build_features(self, df: pd.DataFrame):
        """Build feature matrix and binary target from a cleaned dataframe."""
        try:
            required = ["fare_amount"]
            for col in required:
                if col not in df.columns:
                    logger.error(f"Missing required column: {col}")
                    return None, None

            feature_cols = []

            # Temporal features
            if "pickup_datetime" in df.columns:
                dt = pd.to_datetime(df["pickup_datetime"])
                df = df.copy()
                df["_hour"] = dt.dt.hour
                df["_dow"] = dt.dt.dayofweek
                df["_is_weekend"] = df["_dow"].isin([5, 6]).astype(int)
                feature_cols += ["_hour", "_dow", "_is_weekend"]

            # Trip features
            for col in ["trip_distance", "passenger_count", "PULocationID", "DOLocationID"]:
                if col in df.columns:
                    feature_cols.append(col)

            if "pickup_datetime" in df.columns and "dropoff_datetime" in df.columns:
                df["_duration"] = (
                    pd.to_datetime(df["dropoff_datetime"]) -
                    pd.to_datetime(df["pickup_datetime"])
                ).dt.total_seconds() / 60
                feature_cols.append("_duration")

            if not feature_cols:
                logger.error("No feature columns available")
                return None, None

            # Build X, y — drop rows with nulls in selected cols
            subset = df[feature_cols + ["fare_amount"]].dropna()
            X = subset[feature_cols].astype(float)
            median_fare = subset["fare_amount"].median()
            y = (subset["fare_amount"] > median_fare).astype(int)

            logger.info(
                f"Features: {feature_cols} | Samples: {len(X):,} | "
                f"Positive class: {y.mean():.2%}"
            )
            return X, y

        except Exception as e:
            logger.error(f"Error building features: {e}", exc_info=True)
            return None, None