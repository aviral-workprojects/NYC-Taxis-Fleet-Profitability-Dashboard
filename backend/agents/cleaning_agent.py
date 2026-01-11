"""
Cleaning Agent - Applies data cleaning rules to raw taxi data
"""
import pandas as pd
import numpy as np
from typing import Dict, Tuple
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class CleaningAgent:
    """Agent to clean and validate NYC taxi trip data"""
    
    def __init__(self, config: Dict = None):
        """
        Initialize cleaning agent with configuration
        
        Args:
            config: Dict with cleaning parameters
                - outlier_threshold: Percentile for outlier detection (default: 0.99)
                - null_strategy: How to handle nulls ('drop', 'fill', 'forward_fill')
                - duplicate_check: Whether to remove duplicates (default: True)
        """
        self.config = config or self._get_default_config()
        self.cleaning_report = {
            'records_removed': 0,
            'nulls_handled': 0,
            'duplicates_removed': 0,
            'outliers_removed': 0,
            'final_records': 0
        }
    
    def _get_default_config(self) -> Dict:
        """Default cleaning configuration"""
        return {
            'outlier_threshold': 0.99,
            'null_strategy': 'drop',
            'duplicate_check': True,
            'fare_min': 2.50,
            'fare_max': 500.0,
            'duration_min_minutes': 1,
            'duration_max_minutes': 480,  # 8 hours
            'distance_max_miles': 100
        }
    
    def clean_data(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict]:
        """
        Apply all cleaning steps to the dataframe
        
        Args:
            df: Raw taxi trip data
        
        Returns:
            Tuple of (cleaned_df, cleaning_report)
        """
        logger.info(f"Starting data cleaning: {len(df)} records")
        initial_count = len(df)
        
        # Step 1: Handle duplicates
        df = self._remove_duplicates(df)
        
        # Step 2: Handle missing values
        df = self._handle_missing_values(df)
        
        # Step 3: Remove outliers
        df = self._remove_outliers(df)
        
        # Step 4: Validate data types
        df = self._validate_data_types(df)
        
        # Step 5: Remove invalid trips
        df = self._remove_invalid_trips(df)
        
        # Update report
        self.cleaning_report['records_removed'] = initial_count - len(df)
        self.cleaning_report['final_records'] = len(df)
        
        logger.info(f"Cleaning complete: {len(df)} records remain ({self.cleaning_report['records_removed']} removed)")
        
        return df, self.cleaning_report
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate records"""
        initial_count = len(df)
        
        # Try to use trip_id if available
        if 'trip_id' in df.columns:
            df = df.drop_duplicates(subset=['trip_id'], keep='first')
        else:
            # Use combination of pickup time, location, and fare
            duplicate_cols = [col for col in ['pickup_datetime', 'pickup_longitude', 
                                              'pickup_latitude', 'fare_amount'] if col in df.columns]
            if duplicate_cols:
                df = df.drop_duplicates(subset=duplicate_cols, keep='first')
        
        removed = initial_count - len(df)
        self.cleaning_report['duplicates_removed'] = removed
        
        if removed > 0:
            logger.info(f"Removed {removed} duplicate records")
        
        return df
    
    def _handle_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle missing values based on strategy"""
        initial_nulls = df.isnull().sum().sum()
        
        # Critical columns that cannot be null
        critical_cols = ['pickup_datetime', 'dropoff_datetime', 'fare_amount']
        critical_cols = [col for col in critical_cols if col in df.columns]
        
        if critical_cols:
            # Drop rows with nulls in critical columns
            df = df.dropna(subset=critical_cols)
        
        # Handle nulls in other columns based on strategy
        if self.config['null_strategy'] == 'drop':
            df = df.dropna()
        elif self.config['null_strategy'] == 'forward_fill':
            # Forward fill for zone information
            zone_cols = [col for col in df.columns if 'zone' in col.lower()]
            if zone_cols:
                df[zone_cols] = df[zone_cols].fillna(method='ffill')
        elif self.config['null_strategy'] == 'fill':
            # Fill numeric with median, categorical with mode
            for col in df.columns:
                if df[col].isnull().any():
                    if df[col].dtype in ['float64', 'int64']:
                        df[col].fillna(df[col].median(), inplace=True)
                    else:
                        df[col].fillna(df[col].mode()[0] if len(df[col].mode()) > 0 else 'Unknown', inplace=True)
        
        nulls_handled = initial_nulls - df.isnull().sum().sum()
        self.cleaning_report['nulls_handled'] = nulls_handled
        
        logger.info(f"Handled {nulls_handled} null values")
        
        return df
    
    def _remove_outliers(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove statistical outliers"""
        initial_count = len(df)
        
        # Fare amount outliers
        if 'fare_amount' in df.columns:
            df = df[
                (df['fare_amount'] >= self.config['fare_min']) & 
                (df['fare_amount'] <= self.config['fare_max'])
            ]
        
        # Trip distance outliers
        if 'trip_distance' in df.columns:
            df = df[df['trip_distance'] <= self.config['distance_max_miles']]
            df = df[df['trip_distance'] > 0]  # Remove zero distance trips
        
        # Trip duration outliers
        if 'pickup_datetime' in df.columns and 'dropoff_datetime' in df.columns:
            df['trip_duration'] = (pd.to_datetime(df['dropoff_datetime']) - 
                                  pd.to_datetime(df['pickup_datetime'])).dt.total_seconds() / 60
            
            df = df[
                (df['trip_duration'] >= self.config['duration_min_minutes']) & 
                (df['trip_duration'] <= self.config['duration_max_minutes'])
            ]
        
        outliers_removed = initial_count - len(df)
        self.cleaning_report['outliers_removed'] = outliers_removed
        
        logger.info(f"Removed {outliers_removed} outlier records")
        
        return df
    
    def _validate_data_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """Ensure correct data types"""
        
        # Convert datetime columns
        datetime_cols = ['pickup_datetime', 'dropoff_datetime']
        for col in datetime_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        
        # Convert numeric columns
        numeric_cols = ['fare_amount', 'trip_distance', 'passenger_count', 
                       'tip_amount', 'tolls_amount', 'total_amount']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # Drop rows with coercion errors (NaT or NaN after conversion)
        df = df.dropna(subset=[col for col in datetime_cols if col in df.columns])
        
        return df
    
    def _remove_invalid_trips(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove logically invalid trips"""
        initial_count = len(df)
        
        # Remove trips where dropoff is before pickup
        if 'pickup_datetime' in df.columns and 'dropoff_datetime' in df.columns:
            df = df[df['dropoff_datetime'] > df['pickup_datetime']]
        
        # Remove trips with invalid passenger count
        if 'passenger_count' in df.columns:
            df = df[(df['passenger_count'] >= 1) & (df['passenger_count'] <= 6)]
        
        # Remove trips with negative amounts
        amount_cols = ['fare_amount', 'tip_amount', 'tolls_amount', 'total_amount']
        for col in amount_cols:
            if col in df.columns:
                df = df[df[col] >= 0]
        
        removed = initial_count - len(df)
        logger.info(f"Removed {removed} invalid trip records")
        
        return df
    
    def validate_schema(self, df: pd.DataFrame) -> bool:
        """
        Validate that dataframe has expected schema
        
        Returns:
            True if schema is valid, False otherwise
        """
        required_cols = ['pickup_datetime', 'dropoff_datetime', 'fare_amount']
        
        missing_cols = [col for col in required_cols if col not in df.columns]
        
        if missing_cols:
            logger.error(f"Missing required columns: {missing_cols}")
            return False
        
        logger.info("Schema validation passed")
        return True
    
    def get_data_quality_metrics(self, df: pd.DataFrame) -> Dict:
        """Calculate data quality metrics"""
        metrics = {
            'total_records': len(df),
            'null_percentage': (df.isnull().sum().sum() / (len(df) * len(df.columns))) * 100,
            'duplicate_percentage': (df.duplicated().sum() / len(df)) * 100 if len(df) > 0 else 0,
            'date_range': {
                'start': str(df['pickup_datetime'].min()) if 'pickup_datetime' in df.columns else None,
                'end': str(df['pickup_datetime'].max()) if 'pickup_datetime' in df.columns else None
            },
            'fare_stats': {
                'mean': float(df['fare_amount'].mean()) if 'fare_amount' in df.columns else None,
                'median': float(df['fare_amount'].median()) if 'fare_amount' in df.columns else None,
                'std': float(df['fare_amount'].std()) if 'fare_amount' in df.columns else None
            }
        }
        
        return metrics


# Standalone test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # Create synthetic data for testing
    np.random.seed(42)
    n_samples = 10000
    
    df = pd.DataFrame({
        'trip_id': range(n_samples),
        'pickup_datetime': pd.date_range('2025-01-01', periods=n_samples, freq='5min'),
        'dropoff_datetime': pd.date_range('2025-01-01 00:15:00', periods=n_samples, freq='5min'),
        'fare_amount': np.random.exponential(scale=15, size=n_samples),
        'trip_distance': np.random.exponential(scale=3, size=n_samples),
        'passenger_count': np.random.randint(1, 7, n_samples)
    })
    
    # Add some bad data
    df.loc[100:110, 'fare_amount'] = -5  # Negative fares
    df.loc[200:205, 'trip_distance'] = 150  # Too far
    df.loc[300:305, 'fare_amount'] = None  # Nulls
    df.loc[400:402, :] = df.loc[400:402, :]  # Duplicates
    
    # Clean data
    agent = CleaningAgent()
    cleaned_df, report = agent.clean_data(df)
    
    print("\n=== Cleaning Report ===")
    for key, value in report.items():
        print(f"{key}: {value}")
    
    print("\n=== Data Quality Metrics ===")
    quality = agent.get_data_quality_metrics(cleaned_df)
    print(f"Total records: {quality['total_records']}")
    print(f"Null percentage: {quality['null_percentage']:.2f}%")
    print(f"Mean fare: ${quality['fare_stats']['mean']:.2f}")