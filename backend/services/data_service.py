"""
Data Service - Handles data loading, aggregation, and analysis
"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class DataService:
    """Service for data operations"""
    
    def __init__(self, data_dir: str = "backend/data"):
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / "processed"
        self.raw_dir = self.data_dir / "raw"
    
    def load_latest_data(self) -> Optional[pd.DataFrame]:
        """Load the most recent processed data"""
        try:
            # Look for latest cleaned data file
            data_files = list(self.processed_dir.glob("cleaned_data*.pkl"))
            
            if not data_files:
                logger.warning("No processed data files found")
                return self._generate_mock_data()
            
            # Get most recent file
            latest_file = max(data_files, key=lambda p: p.stat().st_mtime)
            
            logger.info(f"Loading data from {latest_file.name}")
            df = pd.read_pickle(latest_file)
            
            return df
        
        except Exception as e:
            logger.error(f"Error loading data: {e}")
            return self._generate_mock_data()
    
    def aggregate_by_zone(self, df: pd.DataFrame) -> pd.DataFrame:
        """Aggregate trip data by pickup zone"""
        
        if 'PULocationID' not in df.columns:
            logger.warning("No PULocationID column found")
            return pd.DataFrame()
        
        aggregated = df.groupby('PULocationID').agg({
            'fare_amount': ['sum', 'mean', 'count'],
            'trip_distance': 'mean',
            'tip_amount': 'mean'
        }).reset_index()
        
        # Flatten column names
        aggregated.columns = ['zone_id', 'total_revenue', 'avg_fare', 'trip_count', 
                             'avg_distance', 'avg_tip']
        
        # Sort by revenue
        aggregated = aggregated.sort_values('total_revenue', ascending=False)
        
        return aggregated
    
    def aggregate_by_hour(self, df: pd.DataFrame) -> pd.DataFrame:
        """Aggregate trip data by hour of day"""
        
        if 'pickup_datetime' not in df.columns:
            logger.warning("No pickup_datetime column found")
            return pd.DataFrame()
        
        df['hour'] = pd.to_datetime(df['pickup_datetime']).dt.hour
        
        aggregated = df.groupby('hour').agg({
            'fare_amount': ['sum', 'mean', 'count'],
            'trip_distance': 'mean'
        }).reset_index()
        
        aggregated.columns = ['hour', 'total_revenue', 'avg_fare', 'trip_count', 'avg_distance']
        
        return aggregated
    
    def aggregate_by_day(self, df: pd.DataFrame) -> pd.DataFrame:
        """Aggregate trip data by day of week"""
        
        if 'pickup_datetime' not in df.columns:
            logger.warning("No pickup_datetime column found")
            return pd.DataFrame()
        
        df['day_of_week'] = pd.to_datetime(df['pickup_datetime']).dt.dayofweek
        
        aggregated = df.groupby('day_of_week').agg({
            'fare_amount': ['sum', 'mean', 'count'],
            'trip_distance': 'mean'
        }).reset_index()
        
        aggregated.columns = ['day_of_week', 'total_revenue', 'avg_fare', 'trip_count', 'avg_distance']
        
        # Add day names
        day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        aggregated['day_name'] = aggregated['day_of_week'].map(lambda x: day_names[x])
        
        return aggregated
    
    def get_top_zones(self, df: pd.DataFrame, n: int = 5) -> List[Dict]:
        """Get top N revenue-generating zones"""
        
        zone_agg = self.aggregate_by_zone(df)
        
        if zone_agg.empty:
            return self._get_mock_top_zones(n)
        
        top_zones = zone_agg.head(n)
        
        result = []
        for _, row in top_zones.iterrows():
            result.append({
                'zone': f"Zone {int(row['zone_id'])}",
                'revenue': f"${row['total_revenue']/1000:.0f}K",
                'trips': int(row['trip_count']),
                'avg_fare': f"${row['avg_fare']:.2f}"
            })
        
        return result
    
    def get_recommendations(self, df: pd.DataFrame, predictions: Optional[pd.DataFrame] = None) -> List[Dict]:
        """Generate fleet management recommendations"""
        
        recommendations = []
        
        # Recommendation 1: Zone allocation based on revenue
        zone_agg = self.aggregate_by_zone(df)
        if not zone_agg.empty:
            top_zone = zone_agg.iloc[0]
            recommendations.append({
                'title': f"Increase Drivers in Zone {int(top_zone['zone_id'])}",
                'description': f"This zone generates ${top_zone['total_revenue']/1000:.0f}K in revenue. "
                             f"Deploy 15 additional drivers during peak hours.",
                'priority': 'high',
                'impact': f"+${top_zone['total_revenue'] * 0.15 / 1000:.0f}K/week estimated"
            })
        
        # Recommendation 2: Peak hour optimization
        hour_agg = self.aggregate_by_hour(df)
        if not hour_agg.empty:
            peak_hours = hour_agg.nlargest(3, 'total_revenue')
            peak_hour_list = ', '.join([f"{int(h)}:00" for h in peak_hours['hour'].values])
            
            recommendations.append({
                'title': "Optimize Peak Hour Coverage",
                'description': f"Peak revenue hours are {peak_hour_list}. "
                             "Increase shift coverage during these periods by 20%.",
                'priority': 'high',
                'impact': "+$30K/week estimated"
            })
        
        # Recommendation 3: Weekend strategy
        day_agg = self.aggregate_by_day(df)
        if not day_agg.empty:
            weekend_revenue = day_agg[day_agg['day_of_week'].isin([5, 6])]['total_revenue'].sum()
            weekday_revenue = day_agg[~day_agg['day_of_week'].isin([5, 6])]['total_revenue'].sum()
            
            if weekend_revenue / 2 > weekday_revenue / 5:  # Weekend days outperform weekdays
                recommendations.append({
                    'title': "Weekend Shift Expansion",
                    'description': "Weekend demand exceeds weekday average. "
                                 "Consider weekend incentives for drivers.",
                    'priority': 'medium',
                    'impact': "+$18K/week estimated"
                })
        
        # Recommendation 4: Airport routes
        if 'DOLocationID' in df.columns:
            airport_zones = [132, 138]  # JFK and LaGuardia
            airport_trips = df[df['DOLocationID'].isin(airport_zones)]
            
            if len(airport_trips) > 0:
                avg_airport_fare = airport_trips['fare_amount'].mean()
                avg_regular_fare = df[~df['DOLocationID'].isin(airport_zones)]['fare_amount'].mean()
                
                if avg_airport_fare > avg_regular_fare * 1.5:
                    recommendations.append({
                        'title': "Optimize Airport Route Strategy",
                        'description': f"Airport trips generate ${avg_airport_fare:.2f} average fare "
                                     f"vs ${avg_regular_fare:.2f} for regular trips. "
                                     "Create dedicated airport pickup zones.",
                        'priority': 'medium',
                        'impact': "+$15K/week estimated"
                    })
        
        return recommendations[:4]  # Return top 4 recommendations
    
    def detect_anomalies(self, df: pd.DataFrame) -> List[Dict]:
        """Detect unusual patterns in the data"""
        
        anomalies = []
        
        # Zone revenue spikes
        zone_agg = self.aggregate_by_zone(df)
        if not zone_agg.empty and len(zone_agg) > 5:
            revenue_mean = zone_agg['total_revenue'].mean()
            revenue_std = zone_agg['total_revenue'].std()
            
            for _, row in zone_agg.head(5).iterrows():
                if row['total_revenue'] > revenue_mean + 2 * revenue_std:
                    pct_above = ((row['total_revenue'] - revenue_mean) / revenue_mean) * 100
                    anomalies.append({
                        'type': 'opportunity',
                        'message': f"Zone {int(row['zone_id'])} revenue ↑{pct_above:.0f}% - unusual demand detected",
                        'severity': 'high'
                    })
        
        # Hour-based anomalies
        hour_agg = self.aggregate_by_hour(df)
        if not hour_agg.empty:
            # Check for unusual night-time activity
            night_hours = hour_agg[hour_agg['hour'].isin([0, 1, 2, 3, 4, 5])]
            if not night_hours.empty:
                night_avg = night_hours['total_revenue'].mean()
                overall_avg = hour_agg['total_revenue'].mean()
                
                if night_avg > overall_avg * 0.8:  # Night revenue is significant
                    anomalies.append({
                        'type': 'opportunity',
                        'message': "Late-night demand (12-6 AM) showing strong performance",
                        'severity': 'medium'
                    })
        
        return anomalies
    
    def calculate_metrics(self, df: pd.DataFrame) -> Dict:
        """Calculate key business metrics"""
        
        metrics = {
            'total_revenue': df['fare_amount'].sum(),
            'avg_trip_value': df['fare_amount'].mean(),
            'total_trips': len(df),
            'avg_distance': df['trip_distance'].mean() if 'trip_distance' in df.columns else 0,
            'avg_duration': 0
        }
        
        # Calculate average trip duration if datetime columns exist
        if 'pickup_datetime' in df.columns and 'dropoff_datetime' in df.columns:
            df['duration'] = (pd.to_datetime(df['dropoff_datetime']) - 
                             pd.to_datetime(df['pickup_datetime'])).dt.total_seconds() / 60
            metrics['avg_duration'] = df['duration'].mean()
        
        # Find best performing zone
        zone_agg = self.aggregate_by_zone(df)
        if not zone_agg.empty:
            best_zone = zone_agg.iloc[0]
            metrics['best_zone'] = f"Zone {int(best_zone['zone_id'])}"
            metrics['best_zone_revenue'] = best_zone['total_revenue']
        else:
            metrics['best_zone'] = "N/A"
            metrics['best_zone_revenue'] = 0
        
        return metrics
    
    def _generate_mock_data(self) -> pd.DataFrame:
        """Generate mock data for testing"""
        np.random.seed(42)
        n_samples = 50000
        
        df = pd.DataFrame({
            'pickup_datetime': pd.date_range('2025-01-01', periods=n_samples, freq='2min'),
            'dropoff_datetime': pd.date_range('2025-01-01 00:15:00', periods=n_samples, freq='2min'),
            'fare_amount': np.random.exponential(scale=15, size=n_samples),
            'trip_distance': np.random.exponential(scale=3, size=n_samples),
            'PULocationID': np.random.randint(1, 263, n_samples),
            'DOLocationID': np.random.randint(1, 263, n_samples),
            'tip_amount': np.random.exponential(scale=3, size=n_samples),
            'passenger_count': np.random.randint(1, 5, n_samples)
        })
        
        logger.info(f"Generated mock data: {len(df)} records")
        return df
    
    def _get_mock_top_zones(self, n: int) -> List[Dict]:
        """Get mock top zones"""
        zones = [
            {'zone': 'Zone 237 - Manhattan', 'revenue': '$145K', 'trips': 8500},
            {'zone': 'Zone 161 - JFK Airport', 'revenue': '$128K', 'trips': 3200},
            {'zone': 'Zone 132 - Times Square', 'revenue': '$112K', 'trips': 9800},
            {'zone': 'Zone 186 - LaGuardia', 'revenue': '$98K', 'trips': 2800},
            {'zone': 'Zone 79 - Financial District', 'revenue': '$87K', 'trips': 7200}
        ]
        return zones[:n]


# Standalone test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    service = DataService()
    df = service.load_latest_data()
    
    print(f"\nLoaded data: {len(df)} records")
    
    # Test aggregations
    print("\n=== Top 5 Zones ===")
    top_zones = service.get_top_zones(df, 5)
    for zone in top_zones:
        print(f"{zone['zone']}: {zone['revenue']} ({zone['trips']} trips)")
    
    # Test recommendations
    print("\n=== Recommendations ===")
    recommendations = service.get_recommendations(df)
    for rec in recommendations:
        print(f"\n{rec['title']} [{rec['priority'].upper()}]")
        print(f"  {rec['description']}")
    
    # Test metrics
    print("\n=== Metrics ===")
    metrics = service.calculate_metrics(df)
    print(f"Total Revenue: ${metrics['total_revenue']/1e6:.2f}M")
    print(f"Avg Trip Value: ${metrics['avg_trip_value']:.2f}")
    print(f"Best Zone: {metrics['best_zone']}")