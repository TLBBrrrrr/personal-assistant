"""运动领域：Garmin Personal API 客户端与同步编排（官方 API，无账号密码）。"""

from .client import DEFAULT_BASE_URL, GarminAPIError, PersonalAPIClient, load_api_key
from .scheduler import beijing_today, get_status, run_sync, start_scheduler, trigger_sync
from .sync import FETCHERS, SyncReport, sync

__all__ = [
    "DEFAULT_BASE_URL",
    "GarminAPIError",
    "PersonalAPIClient",
    "load_api_key",
    "FETCHERS",
    "SyncReport",
    "sync",
    "beijing_today",
    "get_status",
    "run_sync",
    "start_scheduler",
    "trigger_sync",
]
