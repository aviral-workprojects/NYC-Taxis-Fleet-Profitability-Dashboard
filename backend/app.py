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
        
        # Start background task (in production, this would trigger Celery)
        asyncio.create_task(mock_pipeline_execution(task_id))
        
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

async def mock_pipeline_execution(task_id: str):
    """Mock pipeline execution for demonstration (replace with Celery in production)"""
    steps = [
        "Checking TLC Data Availability",
        "Downloading Latest Data",
        "Cleaning & Validation",
        "Feature Engineering",
        "Training Models",
        "Validating Performance",
        "Generating Insights",
        "Updating Dashboard Cache",
        "Notifying Fleet Managers"
    ]
    
    details = []
    
    try:
        for i, step in enumerate(steps, 1):
            # Update progress
            details.append(f"🔄 {step}...")
            
            await redis_client.hset(f"task:{task_id}", mapping={
                "status": "IN_PROGRESS",
                "current_step": step,
                "progress_current": i,
                "details": json.dumps(details)
            })
            
            # Simulate work
            await asyncio.sleep(3)
            
            # Mark as completed
            details[-1] = f"✓ {step}"
            await redis_client.hset(f"task:{task_id}", "details", json.dumps(details))
        
        # Mark as completed
        await redis_client.hset(f"task:{task_id}", mapping={
            "status": "COMPLETED",
            "current_step": "Completed",
            "progress_current": 9
        })
        
        # Update dashboard cache with new data
        new_dashboard_data = generate_mock_dashboard_data()
        new_dashboard_data["last_updated"] = datetime.now().isoformat()
        await redis_client.setex("dashboard:data", 3600, json.dumps(new_dashboard_data))
        
        logger.info(f"Task {task_id} completed successfully")
    
    except Exception as e:
        logger.error(f"Task {task_id} failed: {e}")
        await redis_client.hset(f"task:{task_id}", mapping={
            "status": "FAILED",
            "error": str(e)
        })

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)