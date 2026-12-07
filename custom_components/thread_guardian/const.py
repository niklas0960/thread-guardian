"""Constants for Thread Monitor."""

DOMAIN = "thread_guardian"
STORAGE_KEY = f"{DOMAIN}_stats"
STORAGE_VERSION = 1

CONF_AUTO_HEAL = "auto_heal"
CONF_OFFLINE_WAIT = "offline_wait_minutes"
CONF_STAGE2_WAIT = "stage2_wait_minutes"
CONF_OTBR_WAIT = "otbr_wait_minutes"
CONF_COOLDOWN = "cooldown_minutes"
CONF_OTBR_ENABLED = "otbr_enabled"
CONF_OTBR_SLUG = "otbr_slug"
CONF_BATTERY_THRESHOLD = "battery_threshold"
CONF_ZOMBIE_HOURS = "zombie_hours"
CONF_NOTIFY_SERVICE = "notify_service"

DEFAULT_AUTO_HEAL = True
DEFAULT_OFFLINE_WAIT = 15
DEFAULT_STAGE2_WAIT = 15
DEFAULT_OTBR_WAIT = 25
DEFAULT_COOLDOWN = 45
DEFAULT_OTBR_ENABLED = True
DEFAULT_OTBR_SLUG = "core_openthread_border_router"
DEFAULT_BATTERY_THRESHOLD = 20
DEFAULT_ZOMBIE_HOURS = 12
DEFAULT_NOTIFY_SERVICE = ""
