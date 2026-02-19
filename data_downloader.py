"""
Real Data Downloader - Downloads actual NYC TLC taxi data
"""
import requests
import pandas as pd
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def download_sample_data(output_dir: str = "backend/data/raw"):
    """
    Download a sample of NYC taxi data for testing
    
    Note: Full files are 500MB+, this downloads a small sample
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # NYC TLC data URL (using 2023 data as example)
    url = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2023-01.parquet"
    
    output_file = output_path / "yellow_tripdata_sample.parquet"
    
    try:
        logger.info(f"Downloading NYC taxi data sample from {url}")
        logger.info("This may take a few minutes (file is ~45MB)...")
        
        response = requests.get(url, stream=True, timeout=300)
        response.raise_for_status()
        
        with open(output_file, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        logger.info(f"✓ Downloaded to {output_file}")
        
        # Load and create a smaller sample
        logger.info("Loading data and creating sample...")
        df = pd.read_parquet(output_file)
        
        # Take first 100,000 records for faster processing
        sample_df = df.head(100000)
        
        sample_file = output_path / "sample_100k.parquet"
        sample_df.to_parquet(sample_file)
        
        logger.info(f"✓ Created sample with {len(sample_df)} records at {sample_file}")
        logger.info(f"Columns: {list(sample_df.columns)}")
        logger.info(f"Date range: {sample_df['tpep_pickup_datetime'].min()} to {sample_df['tpep_pickup_datetime'].max()}")
        
        return str(sample_file)
        
    except Exception as e:
        logger.error(f"Error downloading data: {e}")
        return None


def process_downloaded_data(file_path: str):
    """Process the downloaded data and create cleaned version"""
    from backend.agents.cleaning_agent import CleaningAgent
    from backend.agents.feature_agent import FeatureEngineeringAgent
    
    try:
        logger.info(f"Loading data from {file_path}")
        df = pd.read_parquet(file_path)
        
        # Clean data
        logger.info("Cleaning data...")
        cleaner = CleaningAgent()
        cleaned_df, cleaning_report = cleaner.clean_data(df)
        
        logger.info(f"Cleaning complete: {cleaning_report}")
        
        # Save cleaned data
        cleaned_path = Path("backend/data/processed/cleaned_data.pkl")
        cleaned_path.parent.mkdir(parents=True, exist_ok=True)
        cleaned_df.to_pickle(cleaned_path)
        
        logger.info(f"✓ Saved cleaned data to {cleaned_path}")
        
        # Engineer features
        logger.info("Engineering features...")
        engineer = FeatureEngineeringAgent()
        featured_df, feature_report = engineer.engineer_features(cleaned_df)
        
        logger.info(f"Feature engineering complete: {feature_report}")
        
        # Save featured data
        featured_path = Path("backend/data/processed/featured_data.pkl")
        featured_df.to_pickle(featured_path)
        
        logger.info(f"✓ Saved featured data to {featured_path}")
        
        return str(featured_path)
        
    except Exception as e:
        logger.error(f"Error processing data: {e}")
        return None


def train_models_on_real_data(data_path: str):
    """Train ML models on real data"""
    from backend.agents.training_agent import TrainingAgent
    
    try:
        logger.info(f"Loading featured data from {data_path}")
        df = pd.read_pickle(data_path)
        
        logger.info("Training models...")
        trainer = TrainingAgent()
        
        X_train, X_test, y_train, y_test = trainer.prepare_data(df)
        results = trainer.train_models_parallel(X_train, y_train, X_test, y_test)
        
        logger.info(f"Training complete: {results}")
        logger.info(f"Models trained: {results['models_trained']}")
        logger.info(f"Best model: {results.get('best_model', 'N/A')}")
        logger.info(f"Best accuracy: {results.get('best_accuracy', 0):.4f}")
        
        return results
        
    except Exception as e:
        logger.error(f"Error training models: {e}")
        return None


if __name__ == "__main__":
    print("=" * 60)
    print("NYC TAXI DATA DOWNLOADER & PROCESSOR")
    print("=" * 60)
    print()
    
    # Step 1: Download data
    print("Step 1: Downloading sample data...")
    sample_file = download_sample_data()
    
    if sample_file:
        print()
        print("Step 2: Processing and cleaning data...")
        featured_file = process_downloaded_data(sample_file)
        
        if featured_file:
            print()
            print("Step 3: Training ML models...")
            results = train_models_on_real_data(featured_file)
            
            if results:
                print()
                print("=" * 60)
                print("✓ COMPLETE! All steps finished successfully")
                print("=" * 60)
                print(f"Models trained: {results['models_trained']}")
                print(f"Best accuracy: {results.get('best_accuracy', 0):.4f}")
                print()
                print("You can now:")
                print("1. Restart your Docker containers")
                print("2. The dashboard will use the real trained models")
            else:
                print("✗ Model training failed")
        else:
            print("✗ Data processing failed")
    else:
        print("✗ Data download failed")
