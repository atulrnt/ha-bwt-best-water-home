DOMAIN = "bwt_best_water_home"
NAME = "BWT Best Water Home"
APP_VERSION = "3.13.2"
GRAPHQL_URL = "https://api.aidu.solutions/api/graphql/homeapp/"
BWT_OAUTH_AUTHORITY = "https://account.bwt-group.com"
BWT_AUTHORIZATION_URL = f"{BWT_OAUTH_AUTHORITY}/connect/authorize"
BWT_TOKEN_URL = f"{BWT_OAUTH_AUTHORITY}/connect/token"
BWT_CLIENT_ID = "bwt-best-water-app-prod"
BWT_REDIRECT_URI = "com.bwt.home.app://signin"
BWT_SCOPE = "openid profile offline_access email aidu-api"
DEFAULT_TIME_ZONE = "UTC"
DEFAULT_SCAN_INTERVAL_MINUTES = 360
# Used by entries that never saved a schedule, all created before NEW_ENTRY_CRON_SCHEDULE.
DEFAULT_CRON_SCHEDULE = "0 2 * * *"
# Perla days are UTC and close at 01:00 UTC: 04:00 local time is late enough across Europe.
NEW_ENTRY_CRON_SCHEDULE = "0 4 * * *"
