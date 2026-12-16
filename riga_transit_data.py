RIGA_TRANSIT_KNOWLEDGE = """
=== RIGA & LATVIA TRANSIT KNOWLEDGE BASE ===

1. TICKETS & FARES (Rīgas Satiksme - Buses, Trams, Trolleybuses):
- Single 90-Minute Time Ticket: €1.50 (allows unlimited transfers within 90 minutes; must re-validate on every transfer).
- 24-Hour Ticket: €5.00.
- 3-Day Ticket: €8.00.
- 5-Day Ticket: €10.00.
- Standard 1-Month Pass (all routes, every day): €30.00.
- Student Monthly Pass (higher education students in Riga): €12.00 (60% discount).
- Where to buy: Rīgas Satiksme app, Mobilly app, or Narvesen kiosks (Code Ticket / E-talons).

2. REGIONAL TRAINS (Vivi / Pasažieru vilciens):
- Key Hubs: Rīgas Pasažieru stacija (Central Station).
- Popular Routes & Zones:
  * Riga -> Majori / Dubulti (Jūrmala, Zone B): ~30–35 mins, ~€2.00–€2.50.
  * Riga -> Sigulda (Zone C): ~1 hour, ~€3.00–€3.50.
  * Riga -> Jelgava (Zone B): ~45 mins, ~€2.50.
- Where to buy: Vivi Latvija app or Mobilly app (buying in-app gives a 5–10% discount vs. buying from the conductor).
- Rule: Rīgas Satiksme €1.50 city tickets are NOT valid on Vivi trains.

3. KEY RIGA TRANSIT CONNECTIONS:
- Riga Airport (RIX) <-> City Center (Stacijas laukums / Centrāltirgus):
  * Bus 22: Direct route every 10–15 mins, ~30 mins travel time. Ticket: €1.50 (90-min ticket).
- Central Station (Rīgas Pasažieru stacija) <-> Old Town (Vecrīga):
  * Walkable in 8–10 mins, or Tram 1 / Bus 3 (1–2 stops, ~5–13 mins).
- Central Station <-> Jugla:
  * Tram 1: Direct route along Brīvības iela (~30–35 mins).
- Central Station <-> Imanta:
  * Tram 1: Direct route across Akmens tilts (~25–30 mins).
- Micro-mobility: Bolt and Tuul e-scooters available across central Riga via their respective apps.
"""
# --- KEEP YOUR EXISTING RIGA_TRANSIT_KNOWLEDGE ABOVE THIS LINE ---

import time
import requests
import streamlit as st
from google.transit import gtfs_realtime_pb2

GPS_URL = "https://saraksti.rigassatiksme.lv/gps.txt"
TRIP_UPDATES_URL = "https://saraksti.rigassatiksme.lv/trip_updates.pb"

@st.cache_data(ttl=20, show_spinner=False)
def get_live_vehicle_positions(route_filter: str = "") -> list[dict]:
    """Fetches real-time GPS positions of Riga buses, trams, and trolleybuses."""
    try:
        resp = requests.get(GPS_URL, timeout=5)
        resp.raise_for_status()
        vehicles = []
        for line in resp.text.strip().splitlines():
            parts = line.split(",")
            if len(parts) >= 7:
                t_type, route_num, lon, lat = parts[0], parts[1], parts[2], parts[3]
                if route_filter and route_filter.strip() != route_num.strip():
                    continue
                vehicles.append({
                    "type": {"1": "Trolleybus", "2": "Bus", "3": "Tram"}.get(t_type, "Transit"),
                    "route": route_num,
                    "lat": int(lat) / 1_000_000,
                    "lon": int(lon) / 1_000_000,
                    "vehicle_id": parts[6]
                })
        return vehicles
    except Exception:
        return []

@st.cache_data(ttl=20, show_spinner=False)
def get_live_route_status(route_number: str) -> dict:
    """Fetches real-time trip delays and active vehicle count for the LLM."""
    try:
        vehicles = get_live_vehicle_positions(route_filter=route_number)
        resp = requests.get(TRIP_UPDATES_URL, timeout=5)
        resp.raise_for_status()
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.ParseFromString(resp.content)

        delays = []
        for entity in feed.entity:
            if entity.HasField("trip_update"):
                trip = entity.trip_update.trip
                if route_number.lower() in trip.route_id.lower():
                    for stu in entity.trip_update.stop_time_update:
                        if stu.HasField("arrival") and stu.arrival.HasField("delay"):
                            delays.append(stu.arrival.delay)

        avg_delay_min = round((sum(delays) / len(delays)) / 60, 1) if delays else 0
        return {
            "status": "live",
            "timestamp_unix": int(time.time()),
            "route": route_number,
            "active_vehicles_on_map": len(vehicles),
            "average_delay_minutes": avg_delay_min,
            "sample_vehicles": vehicles[:5]
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
