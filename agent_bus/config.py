# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import os
DB_PATH = os.getenv("DB_PATH", "agent_bus.db")
DEFAULT_TTL_SECONDS = 600
CLEANUP_INTERVAL_SECONDS = 60
MAX_POLL_LIMIT = 100
DEBUG_DELIVERIES_LIMIT = 100
LONG_POLL_TICK_SECONDS = 0.5
