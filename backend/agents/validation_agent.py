"""
Validation Agent - Compares model performance and approves/rejects deployments
"""
import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, Optional
import logging
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score

logger = logging.getLogger(__name__)


class ValidationAgent:
    """Agent to validate model performance and make deployment decisions"""
    
    def __init__(self, models_dir: str = "backend/models", threshold: float = 0.05):
        """
        Initialize validation agent
        
        Args:
            models_dir: Directory containing trained models
            threshold: Acceptable accuracy drop threshold (e.g., 0.05 = 5%)
        """
        self.models_dir = Path(models_dir)
        self.threshold = threshold
        self.validation_history = []
    
    def validate_models(self, current_metrics: Dict, X_test=None, y_test=None) -> Dict:
        """
        Validate new models against previous versions
        
        Args:
            current_metrics: Dict with metrics from newly trained models
            X_test: Test features (optional, for ensemble validation)
            y_test: Test labels (optional, for ensemble validation)
        
        Returns:
            Dict with validation decision and details
        """
        logger.info("Starting model validation...")
        
        # Load previous model metrics if available
        previous_metrics = self._load_previous_metrics()
        
        # Compare performance
        comparison = self._compare_metrics(current_metrics, previous_metrics)
        
        # Make deployment decision
        decision = self._make_decision(comparison)
        
        # Validate ensemble if test data provided
        if X_test is not None and y_test is not None:
            ensemble_metrics = self._validate_ensemble(X_test, y_test)
            decision['ensemble_metrics'] = ensemble_metrics
        
        # Save validation results
        self._save_validation_results(decision)
        
        logger.info(f"Validation complete: {decision['status']}")
        return decision
    
    def _load_previous_metrics(self) -> Optional[Dict]:
        """Load metrics from previous model version"""
        metrics_file = self.models_dir / 'latest_metrics.json'
        
        if not metrics_file.exists():
            logger.info("No previous metrics found - first training run")
            return None
        
        try:
            import json
            with open(metrics_file, 'r') as f:
                metrics = json.load(f)
            logger.info("Loaded previous model metrics")
            return metrics
        except Exception as e:
            logger.error(f"Error loading previous metrics: {e}")
            return None
    
    def _compare_metrics(self, current: Dict, previous: Optional[Dict]) -> Dict:
        """Compare current metrics with previous version"""
        
        if previous is None:
            return {
                'is_first_run': True,
                'comparison': 'N/A - first training run'
            }
        
        comparison = {
            'is_first_run': False,
            'models': {}
        }
        
        # Compare each model
        for model_name in ['xgboost', 'random_forest', 'lightgbm']:
            current_acc = current.get(f'{model_name}_accuracy', 0)
            previous_acc = previous.get(f'{model_name}_accuracy', 0)
            
            if previous_acc > 0:
                diff = current_acc - previous_acc
                diff_pct = (diff / previous_acc) * 100
                
                comparison['models'][model_name] = {
                    'current_accuracy': current_acc,
                    'previous_accuracy': previous_acc,
                    'difference': diff,
                    'difference_pct': diff_pct,
                    'improved': diff > 0,
                    'acceptable': diff >= -self.threshold
                }
        
        # Overall comparison
        if comparison['models']:
            avg_current = np.mean([m['current_accuracy'] for m in comparison['models'].values()])
            avg_previous = np.mean([m['previous_accuracy'] for m in comparison['models'].values()])
            comparison['average_improvement'] = avg_current - avg_previous
            comparison['average_improvement_pct'] = ((avg_current - avg_previous) / avg_previous) * 100
        
        return comparison
    
    def _make_decision(self, comparison: Dict) -> Dict:
        """Make deployment decision based on comparison"""
        
        # First run - always approve
        if comparison.get('is_first_run'):
            return {
                'status': 'APPROVED',
                'reason': 'First model training - no previous baseline',
                'deployment_approved': True,
                'comparison': comparison
            }
        
        # Check if any model significantly degraded
        models = comparison.get('models', {})
        
        degraded_models = [
            name for name, metrics in models.items() 
            if not metrics['acceptable']
        ]
        
        if degraded_models:
            return {
                'status': 'REJECTED',
                'reason': f"Models degraded beyond threshold: {', '.join(degraded_models)}",
                'deployment_approved': False,
                'keep_previous': True,
                'degraded_models': degraded_models,
                'comparison': comparison
            }
        
        # Check overall improvement
        avg_improvement = comparison.get('average_improvement_pct', 0)
        
        if avg_improvement > 0:
            return {
                'status': 'APPROVED',
                'reason': f"Models improved by {avg_improvement:.2f}%",
                'deployment_approved': True,
                'improvement': f"+{avg_improvement:.2f}%",
                'comparison': comparison
            }
        else:
            return {
                'status': 'APPROVED',
                'reason': f"Models maintained performance (change: {avg_improvement:.2f}%)",
                'deployment_approved': True,
                'improvement': f"{avg_improvement:.2f}%",
                'comparison': comparison
            }
    
    def _validate_ensemble(self, X_test, y_test) -> Dict:
        """Validate ensemble of models"""
        logger.info("Validating model ensemble...")
        
        try:
            # Load latest models
            models = self._load_latest_models()
            
            if not models:
                logger.warning("No models found for ensemble validation")
                return {}
            
            # Get predictions from each model
            predictions = {}
            for name, model in models.items():
                pred_proba = model.predict_proba(X_test)[:, 1]
                predictions[name] = pred_proba
            
            # Ensemble: simple average
            ensemble_proba = np.mean(list(predictions.values()), axis=0)
            ensemble_pred = (ensemble_proba > 0.5).astype(int)
            
            # Calculate ensemble metrics
            metrics = {
                'accuracy': accuracy_score(y_test, ensemble_pred),
                'precision': precision_score(y_test, ensemble_pred),
                'recall': recall_score(y_test, ensemble_pred),
                'f1': f1_score(y_test, ensemble_pred),
                'auc_roc': roc_auc_score(y_test, ensemble_proba)
            }
            
            logger.info(f"Ensemble accuracy: {metrics['accuracy']:.4f}")
            return metrics
        
        except Exception as e:
            logger.error(f"Error in ensemble validation: {e}")
            return {}
    
    def _load_latest_models(self) -> Dict:
        """Load the most recent trained models"""
        models = {}
        
        for model_name in ['xgboost', 'random_forest', 'lightgbm']:
            model_files = list(self.models_dir.glob(f"{model_name}_*.pkl"))
            
            if model_files:
                # Sort by modification time, get latest
                latest_file = max(model_files, key=lambda p: p.stat().st_mtime)
                
                try:
                    models[model_name] = joblib.load(latest_file)
                    logger.info(f"Loaded {model_name} from {latest_file.name}")
                except Exception as e:
                    logger.error(f"Error loading {model_name}: {e}")
        
        return models
    
    def _save_validation_results(self, decision: Dict):
        """Save validation results for tracking"""
        import json
        from datetime import datetime
        
        # Add timestamp
        decision['timestamp'] = datetime.now().isoformat()
        
        # Save current metrics as latest
        if decision['deployment_approved']:
            metrics_file = self.models_dir / 'latest_metrics.json'
            
            # Extract current metrics from comparison
            current_metrics = {}
            if 'comparison' in decision and 'models' in decision['comparison']:
                for name, metrics in decision['comparison']['models'].items():
                    current_metrics[f'{name}_accuracy'] = metrics['current_accuracy']
            
            with open(metrics_file, 'w') as f:
                json.dump(current_metrics, f, indent=2)
        
        # Save validation history
        history_file = self.models_dir / 'validation_history.jsonl'
        with open(history_file, 'a') as f:
            f.write(json.dumps(decision) + '\n')
        
        logger.info("Validation results saved")
    
    def get_validation_history(self, limit: int = 10) -> list:
        """Get recent validation history"""
        import json
        
        history_file = self.models_dir / 'validation_history.jsonl'
        
        if not history_file.exists():
            return []
        
        history = []
        with open(history_file, 'r') as f:
            for line in f:
                history.append(json.loads(line))
        
        # Return most recent first
        return history[-limit:][::-1]
    
    def generate_validation_report(self, decision: Dict) -> str:
        """Generate human-readable validation report"""
        report = []
        report.append("=" * 60)
        report.append("MODEL VALIDATION REPORT")
        report.append("=" * 60)
        report.append(f"Status: {decision['status']}")
        report.append(f"Deployment Approved: {decision['deployment_approved']}")
        report.append(f"Reason: {decision['reason']}")
        
        if 'comparison' in decision and 'models' in decision.get('comparison', {}):
            report.append("\nModel Performance Comparison:")
            report.append("-" * 60)
            
            for name, metrics in decision['comparison']['models'].items():
                report.append(f"\n{name.upper()}:")
                report.append(f"  Current Accuracy:  {metrics['current_accuracy']:.4f}")
                report.append(f"  Previous Accuracy: {metrics['previous_accuracy']:.4f}")
                report.append(f"  Change: {metrics['difference']:+.4f} ({metrics['difference_pct']:+.2f}%)")
                report.append(f"  Status: {'✓ IMPROVED' if metrics['improved'] else '○ MAINTAINED'}")
        
        if 'ensemble_metrics' in decision and decision['ensemble_metrics']:
            report.append("\nEnsemble Performance:")
            report.append("-" * 60)
            for metric, value in decision['ensemble_metrics'].items():
                report.append(f"  {metric.upper()}: {value:.4f}")
        
        report.append("\n" + "=" * 60)
        
        return "\n".join(report)


# Standalone test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # Mock current metrics
    current_metrics = {
        'xgboost_accuracy': 0.945,
        'random_forest_accuracy': 0.938,
        'lightgbm_accuracy': 0.942
    }
    
    # Test validation
    agent = ValidationAgent(threshold=0.05)
    decision = agent.validate_models(current_metrics)
    
    # Print report
    report = agent.generate_validation_report(decision)
    print(report)