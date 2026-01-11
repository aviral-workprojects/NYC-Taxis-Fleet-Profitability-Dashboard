"""
Celery Configuration
"""
import os
from celery import Celery

# Redis connection
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# Initialize Celery
app = Celery(
    'taxi_fleet',
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=['backend.tasks.pipeline']
)

# Celery Configuration
app.conf.update(
    # Task settings
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='America/New_York',
    enable_utc=True,
    
    # Task execution settings
    task_track_started=True,
    task_time_limit=1800,  # 30 minutes hard limit
    task_soft_time_limit=1500,  # 25 minutes soft limit
    
    # Worker settings
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
    
    # Result backend settings
    result_expires=3600,  # Results expire after 1 hour
    result_persistent=True,
    
    # Broker settings
    broker_connection_retry_on_startup=True,
    broker_connection_retry=True,
    broker_connection_max_retries=10,
    
    # Task routing (optional)
    task_routes={
        'backend.tasks.pipeline.model_update_pipeline': {'queue': 'model_updates'},
    },
    
    # Beat schedule (for periodic tasks - optional)
    beat_schedule={
        'auto-update-weekly': {
            'task': 'backend.tasks.pipeline.model_update_pipeline',
            'schedule': 604800.0,  # Every 7 days
            'args': ('auto_weekly',)
        },
    },
)

# Task annotations
app.conf.task_annotations = {
    'backend.tasks.pipeline.model_update_pipeline': {
        'rate_limit': '1/h',  # Max 1 update per hour
    }
}

if __name__ == '__main__':
    app.start()