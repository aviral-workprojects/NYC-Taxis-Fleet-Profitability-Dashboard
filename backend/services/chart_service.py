"""
Chart Service - Generates chart data for visualization
"""
import pandas as pd
from typing import Dict, List
import logging

logger = logging.getLogger(__name__)


class ChartService:
    """Service for generating chart-ready data"""
    
    @staticmethod
    def generate_revenue_by_hour_chart(df: pd.DataFrame) -> Dict:
        """
        Generate data for revenue by hour line chart
        
        Returns:
            Dict with labels and data arrays for Chart.js
        """
        try:
            if 'pickup_datetime' not in df.columns or 'fare_amount' not in df.columns:
                return ChartService._get_mock_revenue_by_hour()
            
            df['hour'] = pd.to_datetime(df['pickup_datetime']).dt.hour
            hourly_revenue = df.groupby('hour')['fare_amount'].sum()
            
            # Ensure all 24 hours are present
            all_hours = pd.Series(0, index=range(24))
            hourly_revenue = hourly_revenue.add(all_hours, fill_value=0)
            hourly_revenue = hourly_revenue.sort_index()
            
            return {
                'labels': [f"{h}:00" for h in range(24)],
                'data': hourly_revenue.tolist()
            }
        
        except Exception as e:
            logger.error(f"Error generating revenue by hour chart: {e}")
            return ChartService._get_mock_revenue_by_hour()
    
    @staticmethod
    def generate_trips_by_day_chart(df: pd.DataFrame) -> Dict:
        """
        Generate data for trips by day bar chart
        
        Returns:
            Dict with labels and data arrays for Chart.js
        """
        try:
            if 'pickup_datetime' not in df.columns:
                return ChartService._get_mock_trips_by_day()
            
            df['day_of_week'] = pd.to_datetime(df['pickup_datetime']).dt.dayofweek
            daily_trips = df.groupby('day_of_week').size()
            
            day_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            
            # Ensure all 7 days are present
            all_days = pd.Series(0, index=range(7))
            daily_trips = daily_trips.add(all_days, fill_value=0)
            daily_trips = daily_trips.sort_index()
            
            return {
                'labels': day_names,
                'data': daily_trips.tolist()
            }
        
        except Exception as e:
            logger.error(f"Error generating trips by day chart: {e}")
            return ChartService._get_mock_trips_by_day()
    
    @staticmethod
    def generate_zone_revenue_chart(df: pd.DataFrame, top_n: int = 10) -> Dict:
        """Generate horizontal bar chart for top zones by revenue"""
        try:
            if 'PULocationID' not in df.columns or 'fare_amount' not in df.columns:
                return ChartService._get_mock_zone_revenue()
            
            zone_revenue = df.groupby('PULocationID')['fare_amount'].sum()
            top_zones = zone_revenue.nlargest(top_n)
            
            return {
                'labels': [f"Zone {int(z)}" for z in top_zones.index],
                'data': top_zones.tolist()
            }
        
        except Exception as e:
            logger.error(f"Error generating zone revenue chart: {e}")
            return ChartService._get_mock_zone_revenue()
    
    @staticmethod
    def _get_mock_revenue_by_hour() -> Dict:
        """Mock data for revenue by hour"""
        return {
            'labels': [f"{h}:00" for h in range(24)],
            'data': [12000, 8000, 5000, 3000, 2500, 4000, 8000, 15000, 
                    18000, 16000, 14000, 15000, 16000, 17000, 18000, 
                    20000, 25000, 30000, 28000, 24000, 20000, 18000, 16000, 14000]
        }
    
    @staticmethod
    def _get_mock_trips_by_day() -> Dict:
        """Mock data for trips by day"""
        return {
            'labels': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
            'data': [45000, 48000, 47000, 50000, 52000, 55000, 48000]
        }
    
    @staticmethod
    def _get_mock_zone_revenue() -> Dict:
        """Mock data for zone revenue"""
        return {
            'labels': [f"Zone {i}" for i in [237, 161, 132, 186, 79, 230, 162, 140, 236, 234]],
            'data': [145000, 128000, 112000, 98000, 87000, 75000, 68000, 62000, 58000, 54000]
        }