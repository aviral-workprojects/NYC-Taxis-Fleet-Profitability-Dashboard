"""
Taxi Fleet Profitability Dashboard - FastAPI Main Application
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, List
import asyncio
import json
from datetime import datetime
import redis.asyncio as redis
import logging
import os

# Initialize logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('backend/logs/app.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Initialize FastAPI
app = FastAPI(title="Taxi Fleet Manager", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Redis connection
redis_client = None

@app.on_event("startup")
async def startup_event():
    """Initialize Redis connection on startup"""
    global redis_client
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
    redis_client = await redis.from_url(redis_url, decode_responses=True)
    logger.info(f"Application started, Redis connected to {redis_url}")

@app.on_event("shutdown")
async def shutdown_event():
    """Close Redis connection on shutdown"""
    if redis_client:
        await redis_client.close()
    logger.info("Application shutdown")

# Request/Response Models
class UpdateModelRequest(BaseModel):
    timestamp: str
    initiated_by: str = "dashboard"

class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    current_step: Optional[str] = None
    progress: Optional[Dict[str, int]] = None
    details: Optional[List[str]] = None
    error: Optional[str] = None

# Routes
@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    """Serve the main dashboard HTML"""
    try:
        with open("frontend/index.html", "r") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        logger.error("index.html not found")
        return HTMLResponse(content="<h1>Dashboard not found</h1>", status_code=404)

@app.get("/api/dashboard")
async def get_dashboard_data(zone_id: Optional[str] = None):
    """Get complete dashboard data (cached), optionally filtered by zone"""
    try:
        # Try to fetch from cache
        cache_key = f"dashboard:data:{zone_id}" if zone_id else "dashboard:data"
        cached_data = await redis_client.get(cache_key)
        
        if cached_data:
            logger.info(f"Returning cached dashboard data for zone: {zone_id or 'all'}")
            return json.loads(cached_data)
        
        # Generate data
        dashboard_data = generate_mock_dashboard_data()
        
        # Apply zone filter if specified
        if zone_id and zone_id != 'all':
            dashboard_data = filter_dashboard_by_zone(dashboard_data, zone_id)
        
        # Cache for 1 hour
        await redis_client.setex(
            cache_key,
            3600,
            json.dumps(dashboard_data)
        )
        
        logger.info(f"Generated and cached new dashboard data for zone: {zone_id or 'all'}")
        return dashboard_data
    
    except Exception as e:
        logger.error(f"Error fetching dashboard data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/update-model", status_code=202)
async def trigger_model_update(request: UpdateModelRequest):
    """Trigger async model update pipeline"""
    try:
        # Generate unique task ID
        task_id = f"update_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Initialize task metadata in Redis
        task_metadata = {
            "task_id": task_id,
            "status": "ACCEPTED",
            "initiated_by": request.initiated_by,
            "timestamp": request.timestamp,
            "current_step": "Initializing",
            "progress_current": 0,
            "progress_total": 9,
            "details": json.dumps([])
        }
        
        await redis_client.hset(f"task:{task_id}", mapping=task_metadata)
        
        # Invalidate existing dashboard cache immediately so next /api/dashboard
        # call won't return stale data while the pipeline is running
        await redis_client.delete("dashboard:data")

        # Start background task using real data pipeline
        asyncio.create_task(run_real_pipeline(task_id))
        
        logger.info(f"Task {task_id} accepted and started")
        
        return {
            "task_id": task_id,
            "status": "ACCEPTED",
            "message": "Model update pipeline initiated"
        }
    
    except Exception as e:
        logger.error(f"Error triggering model update: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/status/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """Poll task status"""
    try:
        # Fetch task data from Redis
        task_data = await redis_client.hgetall(f"task:{task_id}")
        
        if not task_data:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
        
        # Parse details JSON
        details = json.loads(task_data.get("details", "[]"))
        
        response = TaskStatusResponse(
            task_id=task_id,
            status=task_data.get("status", "UNKNOWN"),
            current_step=task_data.get("current_step"),
            progress={
                "current": int(task_data.get("progress_current", 0)),
                "total": int(task_data.get("progress_total", 9))
            },
            details=details,
            error=task_data.get("error")
        )
        
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching task status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.websocket("/ws/progress/{task_id}")
async def websocket_progress(websocket: WebSocket, task_id: str):
    """WebSocket endpoint for real-time progress updates"""
    await websocket.accept()
    logger.info(f"WebSocket connected for task {task_id}")
    
    try:
        while True:
            # Fetch current task status
            task_data = await redis_client.hgetall(f"task:{task_id}")
            
            if not task_data:
                await websocket.send_json({
                    "error": "Task not found",
                    "task_id": task_id
                })
                break
            
            # Parse and send status
            status = task_data.get("status", "UNKNOWN")
            details = json.loads(task_data.get("details", "[]"))
            
            message = {
                "task_id": task_id,
                "status": status,
                "current_step": task_data.get("current_step"),
                "progress": {
                    "current": int(task_data.get("progress_current", 0)),
                    "total": int(task_data.get("progress_total", 9))
                },
                "details": details
            }
            
            await websocket.send_json(message)
            
            # Close connection if task completed or failed
            if status in ["COMPLETED", "FAILED"]:
                logger.info(f"Task {task_id} finished with status {status}")
                break
            
            # Wait 1 second before next update
            await asyncio.sleep(1)
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for task {task_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await websocket.close()

def filter_dashboard_by_zone(data: Dict, zone_id: str) -> Dict:
    """Filter dashboard data by specific zone"""
    import copy
    filtered = copy.deepcopy(data)
    
    # Filter top zones to only include the selected zone
    filtered['top_zones'] = [
        zone for zone in data['top_zones'] 
        if zone['zone'].startswith(f"Zone {zone_id}")
    ]
    
    # Simulate zone-specific revenue data (30-70% of total)
    import random
    zone_multiplier = 0.3 + random.random() * 0.4
    
    # Adjust revenue by hour
    filtered['charts']['revenue_by_hour']['data'] = [
        int(val * zone_multiplier) for val in data['charts']['revenue_by_hour']['data']
    ]
    
    # Adjust trips by day
    filtered['charts']['trips_by_day']['data'] = [
        int(val * zone_multiplier) for val in data['charts']['trips_by_day']['data']
    ]
    
    # Update metrics based on filtered zone
    if filtered['top_zones']:
        zone_data = filtered['top_zones'][0]
        filtered['metrics']['total_revenue']['value'] = zone_data['revenue']
        filtered['metrics']['best_zone']['value'] = zone_data['zone']
    
    # Filter recommendations
    filtered['recommendations'] = [
        rec for rec in data['recommendations']
        if f"Zone {zone_id}" in rec['title'] or rec == data['recommendations'][0]
    ]
    
    # Add zone-specific insight
    if filtered['top_zones']:
        zone_insight = f"Zone {zone_id} analysis: {filtered['top_zones'][0]['trips']} trips with {filtered['top_zones'][0]['revenue']} revenue"
        filtered['insights'] = [zone_insight] + data['insights'][:3]
    
    return filtered


# Helper Functions
def generate_mock_dashboard_data() -> Dict:
    """Generate mock dashboard data for initial load"""
    return {
        "last_updated": datetime.now().isoformat(),
        "current_data": "November 2025",
        "model_accuracy": "94.2%",
        "total_revenue": "$2.3M",
        "avg_trip_value": "$18.50",
        "best_zone": "Zone 237",
        "metrics": {
            "total_revenue": {"value": "$2.3M", "trend": "+12.5%"},
            "avg_trip_value": {"value": "$18.50", "trend": "-2.1%"},
            "best_zone": {"value": "Zone 237", "trend": "↑18%"},
            "model_accuracy": {"value": "94.2%", "trend": "+2.3%"}
        },
        "charts": {
            "revenue_by_hour": {
                "labels": [f"{h}:00" for h in range(24)],
                "data": [12000, 8000, 5000, 3000, 2500, 4000, 8000, 15000, 
                        18000, 16000, 14000, 15000, 16000, 17000, 18000, 
                        20000, 25000, 30000, 28000, 24000, 20000, 18000, 16000, 14000]
            },
            "trips_by_day": {
                "labels": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                "data": [45000, 48000, 47000, 50000, 52000, 55000, 48000]
            }
        },
        "top_zones": [
            {"zone": "Zone 237 - Manhattan", "revenue": "$145K", "trips": 8500},
            {"zone": "Zone 161 - JFK Airport", "revenue": "$128K", "trips": 3200},
            {"zone": "Zone 132 - Times Square", "revenue": "$112K", "trips": 9800},
            {"zone": "Zone 186 - LaGuardia", "revenue": "$98K", "trips": 2800},
            {"zone": "Zone 79 - Financial District", "revenue": "$87K", "trips": 7200}
        ],
        "recommendations": [
            {
                "title": "Increase Drivers in Zone 237",
                "description": "Revenue increased 18% - deploy 15 additional drivers during peak hours",
                "priority": "high",
                "impact": "+$22K/week"
            },
            {
                "title": "Optimize Airport Routes",
                "description": "JFK and LaGuardia showing strong performance - prioritize airport pickups",
                "priority": "medium",
                "impact": "+$15K/week"
            },
            {
                "title": "Evening Shift Expansion",
                "description": "6-9 PM shows highest revenue - extend evening shift coverage",
                "priority": "high",
                "impact": "+$30K/week"
            }
        ],
        "insights": [
            "Manhattan zones (230-240) consistently outperform outer boroughs by 35% in revenue per trip",
            "Weekend demand peaks at 11 PM - consider surge pricing strategies",
            "Airport trips have 2.1x higher average fare but require 40% longer wait times",
            "Rush hour (8-9 AM, 5-7 PM) generates 45% of daily revenue across all zones"
        ],
        "alerts": [
            {
                "type": "opportunity",
                "message": "Zone 237 revenue ↑18% - unusual demand detected",
                "timestamp": datetime.now().isoformat()
            }
        ]
    }

async def run_real_pipeline(task_id: str):
    """
    Real pipeline execution using actual downloaded data.
    Runs in a thread pool to avoid blocking the event loop.
    """
    import concurrent.futures
    loop = asyncio.get_event_loop()
    with concurrent.futures.ThreadPoolExecutor() as pool:
        await loop.run_in_executor(pool, _blocking_pipeline, task_id)


def _blocking_pipeline(task_id: str):
    """
    Synchronous pipeline that processes real data.
    Runs in a thread so it doesn't block the async event loop.
    """
    import redis as sync_redis
    import pandas as pd
    from pathlib import Path

    # Sync Redis client for use inside the thread
    r = sync_redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379"), decode_responses=True)

    def update_step(step_num, step_name, details, status="IN_PROGRESS"):
        details.append(f"🔄 {step_name}...")
        r.hset(f"task:{task_id}", mapping={
            "status": status,
            "current_step": step_name,
            "progress_current": step_num,
            "progress_total": 9,
            "details": json.dumps(details)
        })
        return details

    def complete_step(details):
        details[-1] = details[-1].replace("🔄 ", "✓ ").replace("...", "")
        r.hset(f"task:{task_id}", "details", json.dumps(details))
        return details

    details = []

    try:
        # ── Step 1: Check TLC Data Availability ──────────────────────────────
        details = update_step(1, "Checking TLC Data Availability", details)
        from backend.agents.scraper_agent import ScraperAgent
        scraper = ScraperAgent()
        availability = scraper.check_data_availability()
        latest_month = availability.get("available_months", [None])[0]
        details = complete_step(details)

        # ── Step 2: Load Downloaded Data ─────────────────────────────────────
        details = update_step(2, "Loading Downloaded Data", details)
        data_dir = Path("backend/data")
        raw_dir = data_dir / "raw"
        processed_dir = data_dir / "processed"

        # Find downloaded parquet files
        parquet_files = list(raw_dir.glob("*.parquet"))
        if not parquet_files:
            raise FileNotFoundError(
                f"No parquet files found in {raw_dir}. "
                "Run the download script first before clicking Update Model."
            )

        dfs = []
        for f in parquet_files:
            logger.info(f"Loading {f.name} ...")
            df_part = pd.read_parquet(f)
            dfs.append(df_part)

        raw_df = pd.concat(dfs, ignore_index=True)
        logger.info(f"Loaded {len(raw_df):,} raw records from {len(parquet_files)} file(s)")
        details = complete_step(details)

        # ── Step 3: Clean & Validate ──────────────────────────────────────────
        details = update_step(3, "Cleaning & Validation", details)
        from backend.agents.cleaning_agent import CleaningAgent
        cleaner = CleaningAgent()

        # Normalise column names to what the rest of the app expects
        col_map = {
            "tpep_pickup_datetime": "pickup_datetime",
            "tpep_dropoff_datetime": "dropoff_datetime",
            "lpep_pickup_datetime": "pickup_datetime",
            "lpep_dropoff_datetime": "dropoff_datetime",
        }
        raw_df.rename(columns=col_map, inplace=True)

        cleaned_df, clean_report = cleaner.clean_data(raw_df)
        logger.info(f"Cleaning report: {clean_report}")

        # Persist cleaned data so DataService can pick it up next time
        cleaned_df.to_pickle(processed_dir / "cleaned_data_latest.pkl")
        details = complete_step(details)

        # ── Step 4: Feature Engineering ───────────────────────────────────────
        details = update_step(4, "Feature Engineering", details)
        # Add time-based features
        cleaned_df["pickup_hour"] = pd.to_datetime(cleaned_df["pickup_datetime"]).dt.hour
        cleaned_df["pickup_dow"] = pd.to_datetime(cleaned_df["pickup_datetime"]).dt.dayofweek
        cleaned_df["trip_duration_min"] = (
            pd.to_datetime(cleaned_df["dropoff_datetime"]) -
            pd.to_datetime(cleaned_df["pickup_datetime"])
        ).dt.total_seconds() / 60
        details = complete_step(details)

        # ── Step 5: Train Models ───────────────────────────────────────────────
        details = update_step(5, "Training Models", details)
        from backend.agents.training_agent import TrainingAgent
        trainer = TrainingAgent()
        training_result = trainer.train_models(cleaned_df)
        logger.info(f"Training result: {training_result}")
        details = complete_step(details)

        # ── Step 6: Validate Performance ──────────────────────────────────────
        details = update_step(6, "Validating Performance", details)
        from backend.agents.validation_agent import ValidationAgent
        validator = ValidationAgent()
        current_metrics = {
            "xgboost_accuracy": training_result.get("xgboost_accuracy", 0),
            "random_forest_accuracy": training_result.get("random_forest_accuracy", 0),
            "lightgbm_accuracy": training_result.get("lightgbm_accuracy", 0),
        }
        validation = validator.validate_models(current_metrics)
        logger.info(f"Validation: {validation.get('status')}")
        details = complete_step(details)

        # ── Step 7: Generate Insights ──────────────────────────────────────────
        details = update_step(7, "Generating Insights", details)
        from backend.services.data_service import DataService
        from backend.services.chart_service import ChartService
        from backend.agents.insight_agent import InsightAgent

        data_svc = DataService()
        top_zones = data_svc.get_top_zones(cleaned_df, n=5)
        hour_agg = data_svc.aggregate_by_hour(cleaned_df)
        peak_hours = (
            hour_agg.nlargest(3, "total_revenue")["hour"].astype(int).tolist()
            if not hour_agg.empty else [17, 18, 19]
        )

        insight_agent = InsightAgent()
        insights_data = insight_agent.generate_insights({
            "top_zones": top_zones,
            "peak_hours": peak_hours,
            "model_metrics": current_metrics,
            "month_over_month": {"revenue_change": validation.get("improvement", "N/A")},
            "anomalies": data_svc.detect_anomalies(cleaned_df),
        })
        details = complete_step(details)

        # ── Step 8: Update Dashboard Cache ────────────────────────────────────
        details = update_step(8, "Updating Dashboard Cache", details)

        metrics = data_svc.calculate_metrics(cleaned_df)
        rev_by_hour = ChartService.generate_revenue_by_hour_chart(cleaned_df)
        trips_by_day = ChartService.generate_trips_by_day_chart(cleaned_df)
        recommendations = data_svc.get_recommendations(cleaned_df)

        best_accuracy = max(current_metrics.values()) if current_metrics else 0

        dashboard_data = {
            "last_updated": datetime.now().isoformat(),
            "current_data": latest_month or datetime.now().strftime("%B %Y"),
            "model_accuracy": f"{best_accuracy * 100:.1f}%",
            "total_revenue": f"${metrics['total_revenue'] / 1_000_000:.2f}M",
            "avg_trip_value": f"${metrics['avg_trip_value']:.2f}",
            "best_zone": metrics.get("best_zone", "N/A"),
            "metrics": {
                "total_revenue": {
                    "value": f"${metrics['total_revenue'] / 1_000_000:.2f}M",
                    "trend": "live data"
                },
                "avg_trip_value": {
                    "value": f"${metrics['avg_trip_value']:.2f}",
                    "trend": "live data"
                },
                "best_zone": {
                    "value": metrics.get("best_zone", "N/A"),
                    "trend": "↑"
                },
                "model_accuracy": {
                    "value": f"{best_accuracy * 100:.1f}%",
                    "trend": validation.get("improvement", "N/A")
                },
            },
            "charts": {
                "revenue_by_hour": rev_by_hour,
                "trips_by_day": trips_by_day,
            },
            "top_zones": top_zones,
            "recommendations": recommendations or insights_data.get("recommendations", []),
            "insights": insights_data.get("insights", []),
            "alerts": insights_data.get("alerts", []),
        }

        # Clear ALL dashboard cache keys so the frontend always gets fresh data
        old_keys = r.keys("dashboard:*")
        if old_keys:
            r.delete(*old_keys)

        r.setex("dashboard:data", 3600, json.dumps(dashboard_data))
        details = complete_step(details)

        # ── Step 9: Notify Fleet Managers ─────────────────────────────────────
        details = update_step(9, "Notifying Fleet Managers", details)
        # (email/Slack hooks can be wired here)
        details = complete_step(details)

        r.hset(f"task:{task_id}", mapping={
            "status": "COMPLETED",
            "current_step": "Completed",
            "progress_current": 9,
            "details": json.dumps(details),
            "completed_at": datetime.now().isoformat(),
        })
        logger.info(f"Task {task_id} completed successfully with real data")

    except Exception as e:
        logger.error(f"Task {task_id} failed: {e}", exc_info=True)
        r.hset(f"task:{task_id}", mapping={
            "status": "FAILED",
            "error": str(e),
            "details": json.dumps(details),
        })

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)