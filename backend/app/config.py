import os
from dotenv import load_dotenv

load_dotenv()

FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")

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
