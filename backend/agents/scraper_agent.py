"""
Scraper Agent - Checks TLC website for latest taxi data availability
"""
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import logging
import re

logger = logging.getLogger(__name__)


class ScraperAgent:
    """Agent to scrape NYC TLC website for latest trip data"""
    
    BASE_URL = "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page"
    DATA_URL_PATTERN = "https://d37ci6vzurychx.cloudfront.net/trip-data/"
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
    
    def check_data_availability(self) -> Dict:
        """
        Check if new TLC data is available
        
        Returns:
            Dict with status, latest month, and available data types
        """
        try:
            logger.info(f"Checking TLC data availability at {self.BASE_URL}")
            
            # Try to fetch the page
            response = self.session.get(self.BASE_URL, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for data links
            available_months = self._extract_available_months(soup)
            
            if not available_months:
                # Fallback to hardcoded last known date
                logger.warning("Could not parse website, using fallback dates")
                return self._get_fallback_data()
            
            latest_month = max(available_months)
            
            result = {
                "status": "available",
                "month": latest_month.strftime("%B %Y"),
                "types": ["yellow", "green"],
                "available_months": [m.strftime("%Y-%m") for m in available_months[:3]],
                "source": "scraped"
            }
            
            logger.info(f"Latest data available: {result['month']}")
            return result
        
        except requests.RequestException as e:
            logger.error(f"Network error checking TLC data: {e}")
            return self._get_fallback_data()
        
        except Exception as e:
            logger.error(f"Error checking TLC data: {e}")
            return self._get_fallback_data()
    
    def _extract_available_months(self, soup: BeautifulSoup) -> List[datetime]:
        """Extract available months from page content"""
        months = []
        
        # Look for links to parquet files
        links = soup.find_all('a', href=re.compile(r'yellow_tripdata_\d{4}-\d{2}\.parquet'))
        
        for link in links:
            href = link.get('href', '')
            match = re.search(r'(\d{4})-(\d{2})', href)
            if match:
                year, month = int(match.group(1)), int(match.group(2))
                months.append(datetime(year, month, 1))
        
        # If no links found, generate last 3 months
        if not months:
            current = datetime.now()
            for i in range(3):
                month_date = current - timedelta(days=30 * (i + 1))
                months.append(datetime(month_date.year, month_date.month, 1))
        
        return sorted(set(months), reverse=True)
    
    def _get_fallback_data(self) -> Dict:
        """Fallback data if scraping fails"""
        # Use previous month as fallback
        last_month = datetime.now() - timedelta(days=30)
        
        return {
            "status": "fallback",
            "month": last_month.strftime("%B %Y"),
            "types": ["yellow", "green"],
            "available_months": [last_month.strftime("%Y-%m")],
            "source": "fallback"
        }
    
    def get_download_urls(self, year_month: str) -> Dict[str, str]:
        """
        Get download URLs for a specific month
        
        Args:
            year_month: Format "YYYY-MM" (e.g., "2025-11")
        
        Returns:
            Dict mapping data type to download URL
        """
        base_url = self.DATA_URL_PATTERN
        
        urls = {
            "yellow": f"{base_url}yellow_tripdata_{year_month}.parquet",
            "green": f"{base_url}green_tripdata_{year_month}.parquet",
            "fhv": f"{base_url}fhv_tripdata_{year_month}.parquet",
        }
        
        logger.info(f"Generated download URLs for {year_month}")
        return urls
    
    def verify_url_exists(self, url: str) -> bool:
        """Verify if a URL exists without downloading"""
        try:
            response = self.session.head(url, timeout=5)
            exists = response.status_code == 200
            logger.info(f"URL {url}: {'exists' if exists else 'not found'}")
            return exists
        except Exception as e:
            logger.error(f"Error verifying URL {url}: {e}")
            return False


# Standalone test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    agent = ScraperAgent()
    result = agent.check_data_availability()
    print(f"Data availability: {result}")
    
    if result['status'] == 'available':
        latest_month = result['available_months'][0]
        urls = agent.get_download_urls(latest_month)
        print(f"\nDownload URLs for {latest_month}:")
        for data_type, url in urls.items():
            print(f"  {data_type}: {url}")