"""
ML-based anomaly detection using Isolation Forest.

Trains unsupervised models per component type on each machine's data
to detect anomalous behavior patterns.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import numpy as np

try:
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    import joblib
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False

from ..core.config import get_models_dir
from ..storage.db import Database
from ..features.builders import get_feature_vector, get_expected_feature_names


# Minimum samples required before training a model
MIN_TRAIN_SAMPLES = 200


@dataclass
class AnomalyResult:
    """Result from anomaly detection."""
    
    anomaly_score: Optional[float]  # 0-1, higher = more anomalous
    is_anomaly: bool
    top_features: list[tuple[str, float]]  # Feature name and z-score
    
    @classmethod
    def unavailable(cls) -> "AnomalyResult":
        """Create result when anomaly detection is unavailable."""
        return cls(
            anomaly_score=None,
            is_anomaly=False,
            top_features=[],
        )


class AnomalyDetector:
    """
    Anomaly detector using Isolation Forest.
    
    Trains per-component-type models and persists them for reuse.
    """
    
    def __init__(self, models_dir: Optional[Path] = None):
        """
        Initialize the anomaly detector.
        
        Args:
            models_dir: Directory to store/load models
        """
        self.models_dir = models_dir or get_models_dir()
        self.models_dir.mkdir(parents=True, exist_ok=True)
        
        self._models: dict[str, "IsolationForest"] = {}
        self._scalers: dict[str, "StandardScaler"] = {}
        self._feature_names: dict[str, list[str]] = {}
    
    def get_model_path(self, component_type: str) -> Path:
        """Get the path for a component type's model file."""
        return self.models_dir / f"anomaly_{component_type}.joblib"
    
    def get_scaler_path(self, component_type: str) -> Path:
        """Get the path for a component type's scaler file."""
        return self.models_dir / f"scaler_{component_type}.joblib"
    
    def has_model(self, component_type: str) -> bool:
        """Check if a model exists for a component type."""
        return (
            component_type in self._models 
            or self.get_model_path(component_type).exists()
        )
    
    def load_model(self, component_type: str) -> bool:
        """
        Load a model for a component type if it exists.
        
        Returns:
            True if model was loaded successfully
        """
        if not HAS_SKLEARN:
            return False
        
        model_path = self.get_model_path(component_type)
        scaler_path = self.get_scaler_path(component_type)
        
        if not model_path.exists():
            return False
        
        try:
            data = joblib.load(model_path)
            self._models[component_type] = data["model"]
            self._feature_names[component_type] = data.get("feature_names", [])
            
            if scaler_path.exists():
                self._scalers[component_type] = joblib.load(scaler_path)
            
            return True
        except Exception:
            return False
    
    def train_model(
        self,
        db: Database,
        machine_id: str,
        component_type: str,
        window: str = "1h",
    ) -> bool:
        """
        Train a model for a component type.
        
        Args:
            db: Database instance
            machine_id: Machine ID
            component_type: Component type to train for
            window: Time window for features
            
        Returns:
            True if training was successful
        """
        if not HAS_SKLEARN:
            return False
        
        # Get components of this type
        components = [c for c in db.get_components(machine_id) if c.type == component_type]
        if not components:
            return False
        
        # Collect feature vectors
        vectors = []
        for component in components:
            vector = get_feature_vector(
                db=db,
                machine_id=machine_id,
                component_id=component.component_id,
                component_type=component_type,
                window=window,
            )
            if any(v != 0 for v in vector):  # Only include non-zero vectors
                vectors.append(vector)
        
        if len(vectors) < MIN_TRAIN_SAMPLES:
            return False
        
        # Convert to numpy array
        X = np.array(vectors, dtype=np.float64)
        
        # Handle NaN/Inf values
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
        
        # Train scaler
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        
        # Train Isolation Forest
        model = IsolationForest(
            n_estimators=100,
            contamination=0.1,  # Assume 10% of data could be anomalous
            random_state=42,
            n_jobs=-1,
        )
        model.fit(X_scaled)
        
        # Store model and scaler
        self._models[component_type] = model
        self._scalers[component_type] = scaler
        self._feature_names[component_type] = get_expected_feature_names(component_type, window)
        
        # Persist to disk
        try:
            joblib.dump({
                "model": model,
                "feature_names": self._feature_names[component_type],
            }, self.get_model_path(component_type))
            
            joblib.dump(scaler, self.get_scaler_path(component_type))
        except Exception:
            pass
        
        return True
    
    def detect(
        self,
        component_type: str,
        feature_vector: list[float],
    ) -> AnomalyResult:
        """
        Detect if a feature vector is anomalous.
        
        Args:
            component_type: Type of component
            feature_vector: Feature values in expected order
            
        Returns:
            AnomalyResult with score and details
        """
        if not HAS_SKLEARN:
            return AnomalyResult.unavailable()
        
        # Load model if not cached
        if component_type not in self._models:
            if not self.load_model(component_type):
                return AnomalyResult.unavailable()
        
        model = self._models.get(component_type)
        scaler = self._scalers.get(component_type)
        feature_names = self._feature_names.get(component_type, [])
        
        if model is None:
            return AnomalyResult.unavailable()
        
        try:
            # Prepare input
            X = np.array([feature_vector], dtype=np.float64)
            X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
            
            # Scale if scaler exists
            if scaler is not None:
                X_scaled = scaler.transform(X)
            else:
                X_scaled = X
            
            # Get prediction (-1 = anomaly, 1 = normal)
            prediction = model.predict(X_scaled)[0]
            is_anomaly = prediction == -1
            
            # Get anomaly score (normalize to 0-1)
            # decision_function returns negative for anomalies
            raw_score = model.decision_function(X_scaled)[0]
            # Normalize: more negative = more anomalous
            # Typical range is roughly -0.5 to 0.5
            anomaly_score = max(0.0, min(1.0, 0.5 - raw_score))
            
            # Find top contributing features by z-score
            top_features = []
            if scaler is not None and len(feature_names) == len(feature_vector):
                means = scaler.mean_
                stds = scaler.scale_
                
                for i, (name, value) in enumerate(zip(feature_names, feature_vector)):
                    if stds[i] > 0:
                        z = abs((value - means[i]) / stds[i])
                        top_features.append((name, z))
                
                # Sort by z-score descending
                top_features.sort(key=lambda x: x[1], reverse=True)
                top_features = top_features[:5]  # Top 5
            
            return AnomalyResult(
                anomaly_score=anomaly_score,
                is_anomaly=is_anomaly,
                top_features=top_features,
            )
            
        except Exception:
            return AnomalyResult.unavailable()
    
    def detect_from_db(
        self,
        db: Database,
        machine_id: str,
        component_id: str,
        component_type: str,
        window: str = "1h",
    ) -> AnomalyResult:
        """
        Detect anomalies for a component using database features.
        
        Args:
            db: Database instance
            machine_id: Machine ID
            component_id: Component ID
            component_type: Component type
            window: Time window for features
            
        Returns:
            AnomalyResult with score and details
        """
        vector = get_feature_vector(
            db=db,
            machine_id=machine_id,
            component_id=component_id,
            component_type=component_type,
            window=window,
        )
        
        return self.detect(component_type, vector)
