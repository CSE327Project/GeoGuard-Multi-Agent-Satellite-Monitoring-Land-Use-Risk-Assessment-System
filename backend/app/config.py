import os
from dotenv import load_dotenv

load_dotenv()

FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")

# Browser origins allowed to call this API (CORS). Defaults cover:
#   5173 / 5174  - Vite dev server (React app, or the HTML UI served by Vite)
#   5500         - VS Code "Live Server" extension
# Add more in .env as a comma-separated list, e.g.
#   CORS_EXTRA_ORIGINS=http://localhost:3000,http://localhost:8080
_DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]
_extra_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_EXTRA_ORIGINS", "").split(",")
    if origin.strip()
]
# dict.fromkeys removes duplicates while keeping order.
CORS_ORIGINS = list(
    dict.fromkeys([FRONTEND_ORIGIN, *_DEFAULT_CORS_ORIGINS, *_extra_origins])
)

# Location search (OpenStreetMap Nominatim).
# Nominatim's usage policy asks every application to identify itself with a
# User-Agent, ideally with a contact address. Set GEOCODER_USER_AGENT in .env.
NOMINATIM_URL = os.getenv(
    "NOMINATIM_URL", "https://nominatim.openstreetmap.org/search"
)
GEOCODER_USER_AGENT = os.getenv(
    "GEOCODER_USER_AGENT", "GeoGuard-CSE327-StudentProject/1.0"
)
GEOCODER_TIMEOUT_SECONDS = float(os.getenv("GEOCODER_TIMEOUT_SECONDS", "8"))

# Satellite imagery download (Esri World Imagery tiles). {z}/{y}/{x} are filled in.
IMAGERY_TILE_URL = os.getenv(
    "IMAGERY_TILE_URL",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
)
IMAGERY_TIMEOUT_SECONDS = float(os.getenv("IMAGERY_TIMEOUT_SECONDS", "10"))
