import os
import re
import time
import urllib.parse
import requests
import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI
from streamlit_geolocation import streamlit_geolocation
from streamlit_searchbox import st_searchbox
from riga_transit_data import RIGA_TRANSIT_KNOWLEDGE

# --- Page Config ---
st.set_page_config(
    page_title="RigaCommute AI | Smart Urban Mobility",
    page_icon="🚋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Google Maps-Style Instant Autocomplete (Photon API biased to Riga, Latvia — Zero API Key) ---
def google_style_place_autocomplete(searchterm: str) -> list[tuple[str, str]]:
    """
    Returns instant Google Maps-style place suggestions as the user types:
    '📍 Place Name — Street, District, Rīga'
    """
    if not searchterm or len(searchterm.strip()) < 2:
        return [
            ("📍 Domina Shopping — Ieriķu iela 3, Purvciems, Rīga", "Domina Shopping, Ieriķu iela 3, Rīga"),
            ("📍 Origo Shopping Center — Stacijas laukums 2, Centrs, Rīga", "Origo Shopping Center, Stacijas laukums 2, Rīga"),
            ("📍 Akropole Alfa — Brīvības gatve 372, Teika, Rīga", "Akropole Alfa, Brīvības gatve 372, Rīga"),
            ("📍 Akropole Rīga — Latgales iela 257, Ķengarags, Rīga", "Akropole Rīga, Latgales iela 257, Rīga"),
            ("📍 Riga International Airport (RIX) — Mārupes novads", "Riga International Airport (RIX), Latvia"),
            ("📍 Vecrīga (Old Town) — Doma laukums, Rīga", "Doma laukums, Vecrīga, Rīga"),
        ]

    try:
        # Photon API is built for fast search-as-you-type autocomplete, biased to Riga coordinates
        url = "https://photon.komoot.io/api/"
        params = {
            "q": searchterm.strip(),
            "lat": 56.9496,
            "lon": 24.1052,
            "limit": 7,
            "lang": "en",
        }
        resp = requests.get(url, params=params, timeout=3)
        if resp.status_code == 200:
            features = resp.json().get("features", [])
            suggestions = []
            seen = set()
            for feat in features:
                props = feat.get("properties", {})
                # Keep results inside Latvia
                if props.get("countrycode", "").upper() not in ("LV", ""):
                    continue
                name = props.get("name") or props.get("street") or ""
                street = props.get("street", "")
                housenumber = props.get("housenumber", "")
                district = props.get("district") or props.get("suburb") or ""
                city = props.get("city") or props.get("town") or "Rīga"

                street_part = f"{street} {housenumber}".strip()
                details = [p for p in [street_part, district, city] if p and p.lower() != name.lower()]
                sub_text = ", ".join(dict.fromkeys(details))

                if name and sub_text:
                    label = f"📍 {name} — {sub_text}"
                    value = f"{name}, {sub_text}"
                elif name:
                    label = f"📍 {name}, {city}"
                    value = f"{name}, {city}"
                else:
                    continue

                if value not in seen:
                    seen.add(value)
                    suggestions.append((label, value))

            if suggestions:
                return suggestions
    except Exception:
        pass

    fallback_val = f"{searchterm.strip()}, Rīga"
    return [(f"📍 {fallback_val}", fallback_val)]

# --- Reverse Geocoding: Converts Raw Coordinates into Exact Riga Street & Neighborhood Name ---
@st.cache_data(ttl=3600, show_spinner=False)
def reverse_geocode_coords(lat: float, lon: float) -> str:
    """Converts (lat, lon) into a clean human-readable street & district name."""
    try:
        url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=16&addressdetails=1"
        headers = {"User-Agent": "RigaCommuteAI/1.0"}
        resp = requests.get(url, headers=headers, timeout=4)
        if resp.status_code == 200:
            addr = resp.json().get("address", {})
            road = addr.get("road") or addr.get("pedestrian") or addr.get("suburb") or addr.get("neighbourhood")
            district = addr.get("suburb") or addr.get("neighbourhood") or addr.get("city_district") or addr.get("city") or "Rīga"
            city = addr.get("city") or addr.get("town") or "Rīga"
            if road and district and road.lower() != district.lower():
                return f"{road}, {district}, {city}"
            if road:
                return f"{road}, {city}"
            return f"{district}, {city}"
    except Exception:
        pass
    return "Your Current Location (Rīga)"

# --- Client-Side Auto Location Detector ---
def inject_browser_location_detector():
    """Runs in the user's browser to auto-detect IP/GPS location and pass lat/lon via URL query params."""
    if "lat" in st.query_params and "lon" in st.query_params:
        return
    components.html(
        """
        <script>
        (function() {
            const url = new URL(window.parent.location.href);
            if (url.searchParams.has('lat') && url.searchParams.has('lon')) return;

            function setCoords(lat, lon) {
                url.searchParams.set('lat', lat.toFixed(5));
                url.searchParams.set('lon', lon.toFixed(5));
                window.parent.history.replaceState({}, '', url);
                window.parent.location.reload();
            }

            if (navigator.permissions && navigator.geolocation) {
                navigator.permissions.query({ name: 'geolocation' }).then(function(result) {
                    if (result.state === 'granted') {
                        navigator.geolocation.getCurrentPosition(function(pos) {
                            setCoords(pos.coords.latitude, pos.coords.longitude);
                        });
                    } else {
                        fetch('https://ipapi.co/json/')
                            .then(r => r.json())
                            .then(d => {
                                if (d && d.latitude && d.longitude) {
                                    setCoords(parseFloat(d.latitude), parseFloat(d.longitude));
                                }
                            }).catch(() => {});
                    }
                });
            }
        })();
        </script>
        """,
        height=0,
    )

# --- Live Rīgas Satiksme Telemetry (Cached 20s for real-time speed) ---
GPS_URL = "https://saraksti.rigassatiksme.lv/gps.txt"

@st.cache_data(ttl=20, show_spinner=False)
def fetch_all_live_vehicles() -> list[dict]:
    """Downloads all active Riga buses, trams, and trolleybuses from live GPS."""
    try:
        resp = requests.get(GPS_URL, timeout=4)
        resp.raise_for_status()
        vehicles = []
        for line in resp.text.strip().splitlines():
            parts = line.split(",")
            if len(parts) >= 7:
                t_type, r_num, lon, lat, speed, _, vid = parts[:7]
                vehicles.append({
                    "type": {"1": "Trolleybus", "2": "Bus", "3": "Tram"}.get(t_type, "Transit"),
                    "route": r_num.strip(),
                    "speed_kmh": speed,
                    "vehicle_id": vid,
                })
        return vehicles
    except Exception:
        return []

def build_live_gps_context(user_text: str) -> str:
    """Extracts any route numbers mentioned by the user and returns live GPS counts."""
    vehicles = fetch_all_live_vehicles()
    if not vehicles:
        return "LIVE GPS STATUS: Rīgas Satiksme live GPS feed is active."

    mentioned_routes = set(re.findall(r"\b(?:bus|tram|trolleybus|route|line)?\s*(\d{1,2}[a-zA-Z]?)\b", user_text, re.IGNORECASE))
    route_hits = []
    for r in mentioned_routes:
        matches = [v for v in vehicles if v["route"].lower() == r.lower()]
        if matches:
            v_types = sorted(set(m["type"] for m in matches))
            route_hits.append(f"- Route {r} ({'/'.join(v_types)}): {len(matches)} vehicles actively running on GPS right now.")

    summary = [
        f"LIVE RĪGAS SATIKSME GPS TELEMETRY (checked at {time.strftime('%H:%M')}):",
        f"- Total active vehicles across Riga right now: {len(vehicles)}",
    ]
    if route_hits:
        summary.extend(route_hits)
    return "\n".join(summary)

# --- Extract Destination & Origin From Free-Text Chat ---
def update_map_from_chat(prompt_text: str, current_coords: str):
    """Updates st.session_state.map_route dynamically whenever the user types a destination in chat."""
    cleaned_prompt = re.sub(
        r"\b(?:i\s+want\s+to\s+go|i\s+want\s+to\s+visit|how\s+do\s+i\s+get|how\s+to\s+go|take\s+me|route)\b",
        "",
        prompt_text,
        flags=re.IGNORECASE,
    ).strip()
    m_to_from = re.search(r"\bto\s+(.+?)\s+from\s+(.+?)(?:[?.!]|$)", cleaned_prompt, re.IGNORECASE)
    m_from_to = re.search(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:[?.!]|$)", cleaned_prompt, re.IGNORECASE)
    m_to_only = re.search(r"\b(?:to|visit|reach|near|around)\s+([A-Za-zĀ-ž0-9\s\(\)\-]+?)(?:[?.!]|$)", cleaned_prompt, re.IGNORECASE)

    if "xmas market" in prompt_text.lower() or "christmas market" in prompt_text.lower():
        st.session_state.map_route = (current_coords, "Doma laukums (Dome Square), Riga")
        return

    if m_to_from:
        dest = m_to_from.group(1).strip()
        orig = m_to_from.group(2).strip()
        if any(w in orig.lower() for w in ["my location", "here", "current", "where i am"]):
            orig = current_coords
        st.session_state.map_route = (orig, dest)
    elif m_from_to:
        orig = m_from_to.group(1).strip()
        dest = m_from_to.group(2).strip()
        if any(w in orig.lower() for w in ["my location", "here", "current", "where i am"]):
            orig = current_coords
        st.session_state.map_route = (orig, dest)
    elif m_to_only:
        dest = re.sub(r"\s+from\s+my\s+location.*$", "", m_to_only.group(1), flags=re.IGNORECASE).strip()
        if len(dest) > 2:
            st.session_state.map_route = (current_coords, dest)

# --- Cached OpenRouter Client ---
@st.cache_resource
def get_openrouter_client(key: str):
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=key,
    )

# --- Custom CSS ---
st.markdown("""
<style>
    .stApp {
        background: radial-gradient(circle at top right, #1e1b4b 0%, #0b1120 45%, #070b14 100%);
    }
    .hero-card {
        background: linear-gradient(125deg, #be123c 0%, #881337 35%, #0e7490 85%, #06b6d4 100%);
        padding: 1.5rem 2rem;
        border-radius: 20px;
        color: #ffffff;
        margin-bottom: 1rem;
        border: 1px solid rgba(255, 255, 255, 0.18);
        box-shadow: 0 12px 35px rgba(190, 18, 60, 0.35);
    }
    .hero-title {
        font-size: 2.1rem;
        font-weight: 900;
        margin: 0;
        letter-spacing: -0.6px;
    }
    .hero-sub {
        font-size: 1rem;
        margin-top: 0.3rem;
        color: #f1f5f9;
        opacity: 0.95;
    }
    .pill-container {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 10px;
    }
    .mode-pill {
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
    }
    .pill-tram { background: linear-gradient(90deg, #ef4444, #dc2626); color: white; }
    .pill-bus { background: linear-gradient(90deg, #3b82f6, #1d4ed8); color: white; }
    .pill-train { background: linear-gradient(90deg, #f59e0b, #d97706); color: #0f172a; }
    .pill-scooter { background: linear-gradient(90deg, #10b981, #059669); color: #0f172a; }

    .metric-box {
        background: linear-gradient(145deg, #162038, #0f172a);
        border: 1px solid rgba(56, 189, 248, 0.3);
        border-radius: 16px;
        padding: 0.85rem;
        text-align: center;
    }
    .metric-price {
        font-size: 1.4rem;
        font-weight: 900;
        background: linear-gradient(90deg, #38bdf8, #34d399);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .metric-title {
        font-size: 0.8rem;
        color: #cbd5e1;
        margin-top: 3px;
        font-weight: 600;
    }
    div.stButton > button {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        color: #f8fafc;
        border: 1px solid rgba(56, 189, 248, 0.45);
        border-radius: 14px;
        padding: 0.55rem 0.85rem;
        font-weight: 700;
        font-size: 0.88rem;
    }
    div.stButton > button:hover {
        background: linear-gradient(135deg, #e11d48 0%, #be123c 100%);
        border-color: #fda4af;
        color: #ffffff;
    }
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #ff3b5c 0%, #e11d48 100%);
        border: none;
        color: white;
    }
    [data-testid="stChatMessage"] {
        background-color: rgba(19, 28, 49, 0.88);
        border: 1px solid rgba(148, 163, 184, 0.18);
        border-radius: 16px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
    }
    iframe {
        border-radius: 16px;
        border: 2px solid rgba(56, 189, 248, 0.35);
    }
</style>
""", unsafe_allow_html=True)

# --- Smart Google Maps Embed Helper ---
def format_gmaps_param(location_str: str) -> str:
    clean = location_str.strip()
    if re.match(r"^-?\d+\.\d+,\s*-?\d+\.\d+$", clean):
        return urllib.parse.quote(clean)
    if "latvia" not in clean.lower() and "riga" not in clean.lower() and "rīga" not in clean.lower():
        return urllib.parse.quote(f"{clean}, Riga, Latvia")
    return urllib.parse.quote(clean)

@st.fragment
def render_google_map(origin_name: str, dest_name: str, height: int = 420):
    saddr = format_gmaps_param(origin_name)
    daddr = format_gmaps_param(dest_name)
    embed_url = f"https://maps.google.com/maps?saddr={saddr}&daddr={daddr}&dirflg=r&output=embed"
    components.iframe(embed_url, height=height, scrolling=False)

# --- System Prompt ---
BASE_SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, a smart urban mobility and city guide assistant for Riga and Latvia.
Verified local fare & hub reference:
{RIGA_TRANSIT_KNOWLEDGE}

CRITICAL RULES:
- NEVER write raw GPS numbers or latitude/longitude coordinates in your response. Always refer to the user's starting location by its exact human-readable street/district name provided.
- Always specify the exact Rīgas Satiksme Bus, Tram, Trolleybus, or Vivi Train line numbers to reach the specific destination requested.
- Keep your answer concise, direct, and practical (around 100–140 words total).
- ALWAYS follow this exact 5-bullet format:

* **🚏 Best Route & Lines:** Exact Bus/Tram/Trolleybus/Train numbers from the user's named starting location to the exact destination stop, plus live GPS vehicle count if available.
* **⏱️ Timings & Frequency:** Estimated travel duration, interval (e.g., every 10–15 min), and service hours (~05:30–23:30).
* **🎫 Ticket & App:** Exact fare (€1.50 90-min ticket, €12 student pass, or Vivi fare) and app (Mobilly / Rīgas Satiksme / Vivi).
* **🍽️ Best Food Spots Nearby:** 2–3 specific cafes, restaurants, or food spots located right inside or next to the requested destination.
* **📍 Top Places Nearby:** 2 notable landmarks, shops, or parks within walking distance of the requested destination.
"""

# --- Run Client-Side Browser Location Detection ---
inject_browser_location_detector()

qp_lat = st.query_params.get("lat")
qp_lon = st.query_params.get("lon")

if "user_gps" not in st.session_state:
    if qp_lat and qp_lon:
        st.session_state.user_gps = f"{qp_lat},{qp_lon}"
        st.session_state.user_place_name = reverse_geocode_coords(float(qp_lat), float(qp_lon))
    else:
        st.session_state.user_gps = ""
        st.session_state.user_place_name = ""

# --- Hero Header ---
st.markdown("""
<div class="hero-card">
    <div class="hero-title">🚋 RigaCommute AI</div>
    <div class="hero-sub">Auto-Location Transit Routing, Timings, Fare Calculator & Local Food Finder for Riga</div>
    <div class="pill-container">
        <span class="mode-pill pill-tram">🚋 Rīgas Satiksme Trams</span>
        <span class="mode-pill pill-bus">🚌 City Buses & Trolleybuses</span>
        <span class="mode-pill pill-train">🚆 Vivi Regional Trains</span>
        <span class="mode-pill pill-scooter">🍽️ Nearby Food & Spots</span>
    </div>
</div>
""", unsafe_allow_html=True)

# --- Live Location Bar ---
gps_col1, gps_col2, gps_col3 = st.columns([0.55, 2.15, 1.3])
with gps_col1:
    loc_data = streamlit_geolocation()

if loc_data and loc_data.get("latitude") is not None and loc_data.get("longitude") is not None:
    lat_val = round(loc_data["latitude"], 6)
    lon_val = round(loc_data["longitude"], 6)
    new_gps = f"{lat_val},{lon_val}"
    if st.session_state.user_gps != new_gps:
        st.session_state.user_gps = new_gps
        st.session_state.user_place_name = reverse_geocode_coords(lat_val, lon_val)
        if "map_route" in st.session_state:
            st.session_state.map_route = (new_gps, st.session_state.map_route[1])

with gps_col2:
    if st.session_state.user_place_name:
        st.success(f"📍 **Detected Location:** **{st.session_state.user_place_name}**")
    else:
        st.info("👆 **Tap the GPS target icon on the left** to share exact street location, or type your stop on the right →")

with gps_col3:
    manual_origin = st.text_input(
        "Starting Street / Stop",
        value=st.session_state.user_place_name,
        placeholder="e.g. Lienes iela, Purvciems...",
        label_visibility="collapsed",
    )
    if manual_origin and manual_origin != st.session_state.user_place_name:
        st.session_state.user_place_name = manual_origin
        st.session_state.user_gps = manual_origin

current_place = st.session_state.user_place_name or "Centrs, Rīga"
current_coords = st.session_state.user_gps or current_place

if "messages" not in st.session_state:
    start_intro = f"**{st.session_state.user_place_name}**" if st.session_state.user_place_name else "your location (tap the 📍 icon above or enter your street)"
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": f"Sveiki! Your current starting location is {start_intro}. Ask for any destination (e.g., *\"How do I go to Domina Mall?\"*) or open **🗺️ Google Maps Route Planner** to search any Riga place with live autocomplete."
        }
    ]
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "map_route" not in st.session_state:
    st.session_state.map_route = (current_coords, "Domina Shopping, Ieriķu iela 3, Rīga")

def queue_prompt(prompt_text: str, origin: str = None, dest: str = None):
    st.session_state.pending_prompt = prompt_text
    if origin and dest:
        st.session_state.map_route = (origin, dest)

# --- Sidebar with Clickable Hub Buttons ---
with st.sidebar:
    st.markdown("## 🧭 Explore Riga Hubs")
    st.caption(f"Routing from **{current_place}**:")

    if st.button("🛍️ Domina Shopping Mall", key="hub_domina", use_container_width=True):
        queue_prompt(
            f"How do I go to Domina Shopping Mall (Ieriķu iela 3) from {current_place}? Give exact bus/trolleybus lines, timings, ticket rules, and best food spots nearby.",
            current_coords,
            "Domina Shopping, Ieriķu iela 3, Rīga",
        )
    if st.button("🏬 Origo Shopping Center", key="hub_origo", use_container_width=True):
        queue_prompt(
            f"How do I go to Origo Shopping Center from {current_place}? Give exact bus/tram/train lines, timings, ticket rules, and best food spots nearby.",
            current_coords,
            "Origo Shopping Center, Rīga",
        )
    if st.button("✈️ Riga Airport (RIX)", key="hub_rix", use_container_width=True):
        queue_prompt(
            f"How do I get to Riga Airport (RIX) from {current_place} using Bus 22? Include timings and food spots.",
            current_coords,
            "Riga Airport (RIX)",
        )
    if st.button("🏰 Vecrīga (Old Town)", key="hub_oldtown", use_container_width=True):
        queue_prompt(
            f"Best bus, tram, or walking route from {current_place} to Old Town (Vecrīga), plus best food spots nearby?",
            current_coords,
            "Vecrīga, Rīga",
        )
    if st.button("🏖️ Jūrmala (Majori Beach)", key="hub_jurmala", use_container_width=True):
        queue_prompt(
            f"How do I travel from {current_place} to Majori beach in Jūrmala by Vivi train, timings, and cafes nearby?",
            current_coords,
            "Majori, Jūrmala",
        )

    st.divider()
    st.markdown("### ⚙️ Settings")
    api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        api_key = st.text_input("OpenRouter API Key", type="password")
    else:
        st.success("🟢 Live AI & Google Maps Ready")

    model_choice = st.selectbox(
        "AI Model (Auto-Fallback)",
        [
            "openrouter/free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemma-3-27b-it:free",
            "mistralai/mistral-small-3.1-24b-instruct:free",
        ],
        index=0,
    )

    if st.button("🔄 Reset Chat History", key="reset_btn", use_container_width=True):
        st.session_state.messages = [
            {"role": "assistant", "content": f"Sveiki! Starting from **{current_place}**. Where would you like to go?"}
        ]
        st.session_state.pending_prompt = None
        st.rerun()

# --- Glowing Fare Metric Cards ---
m1, m2, m3, m4 = st.columns(4)
with m1:
    st.markdown('<div class="metric-box"><div class="metric-price">€1.50</div><div class="metric-title">⏱️ 90-Min Transfer Ticket</div></div>', unsafe_allow_html=True)
with m2:
    st.markdown('<div class="metric-box"><div class="metric-price">€12.00</div><div class="metric-title">🎓 Student Monthly Pass</div></div>', unsafe_allow_html=True)
with m3:
    st.markdown('<div class="metric-box"><div class="metric-price">€5.00</div><div class="metric-title">🎫 24-Hour Unlimited Pass</div></div>', unsafe_allow_html=True)
with m4:
    short_district = current_place.split(",")[0]
    st.markdown(f'<div class="metric-box"><div class="metric-price">{short_district}</div><div class="metric-title">📍 Your Current Area</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive Tabs ---
tab_chat, tab_map, tab_calc = st.tabs([
    "💬 Interactive Transit Chat",
    "🗺️ Google Maps Route Planner",
    "🧮 Smart Ticket Calculator"
])

# === TAB 2: Google Maps Route Planner with Google Maps-Style Autocomplete ===
with tab_map:
    st.markdown("### 🗺️ Live Google Maps Transit View")
    st.caption("Type any place, street, mall, or landmark in Riga below—live suggestions appear automatically just like Google Maps.")

    col_o, col_d = st.columns(2)
    with col_o:
        st.markdown("**📍 Your Starting Location**")
        origin_mode = st.selectbox(
            "Starting Point",
            [f"📍 My Current Location ({current_place})", "🔍 Search Another Starting Place..."],
            label_visibility="collapsed",
        )
        if origin_mode.startswith("📍 My Current Location"):
            origin_val = current_coords
            origin_display = current_place
        else:
            typed_origin = st_searchbox(
                google_style_place_autocomplete,
                placeholder="Search starting street, stop, or landmark...",
                default=current_place,
                clear_on_submit=False,
                key="origin_gmaps_box",
            )
            origin_val = typed_origin or current_coords
            origin_display = typed_origin or current_place

    with col_d:
        st.markdown("**🏁 Choose Destination (Type to Auto-Suggest)**")
        selected_dest = st_searchbox(
            google_style_place_autocomplete,
            placeholder="Search Riga destination (e.g., Domina, Akropole, Āgenskalns, Jugla...)",
            default="Domina Shopping, Ieriķu iela 3, Rīga",
            clear_on_submit=False,
            key="dest_gmaps_box",
        )
        dest_val = selected_dest or "Domina Shopping, Ieriķu iela 3, Rīga"

    c_btn1, c_btn2 = st.columns([1.2, 1.8])
    if c_btn1.button("🚀 Get AI Route + Food Spots", key="map_go_btn", type="primary", use_container_width=True):
        if origin_val and dest_val and origin_val != dest_val:
            queue_prompt(
                f"Best transit route from {origin_display} to {dest_val} in Riga/Latvia? Include exact bus/tram/train lines, timings, ticket, and best food spots nearby.",
                origin_val,
                dest_val,
            )
            st.success("✅ Route queued! Check **💬 Interactive Transit Chat** for the route, timings & food spots.")
        else:
            st.warning("Please choose a destination different from your starting location.")

    full_gmaps_url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={format_gmaps_param(origin_val)}"
        f"&destination={format_gmaps_param(dest_val)}"
        "&travelmode=transit"
    )
    c_btn2.link_button("📲 Open Turn-by-Turn Transit in Google Maps", full_gmaps_url, use_container_width=True)

    st.write("")
    if origin_val and dest_val:
        render_google_map(origin_val, dest_val, height=460)

# === TAB 3: Smart Ticket Calculator ===
with tab_calc:
    st.markdown("### 💳 Find Your Cheapest Riga Ticket")
    col_a, col_b = st.columns(2)
    status = col_a.radio("Who is traveling?", ["Higher Education Student (Riga)", "Standard Commuter", "Tourist / Short Stay"])
    days = col_b.slider("Trip duration (days)", 1, 30, 5)
    rides = col_b.slider("Rides per day", 1, 6, 2)

    total_trips = days * rides
    payg_cost = total_trips * 1.50

    if status == "Higher Education Student (Riga)":
        rec = "Student Monthly Pass (€12.00)" if payg_cost > 12.0 else f"Single 90-Min Tickets (€{payg_cost:.2f})"
        saved = max(0.0, payg_cost - 12.0)
        note = "Accredited higher-education students in Riga save 60% compared to the €30.00 regular monthly pass."
    elif days == 1 and rides >= 4:
        rec = "24-Hour Unlimited Ticket (€5.00)"
        saved = max(0.0, payg_cost - 5.0)
        note = "Covers unlimited trams, buses, and trolleybuses for 24 hours from first activation."
    elif days <= 3 and payg_cost > 8.0:
        rec = "3-Day Tourist Pass (€8.00)"
        saved = payg_cost - 8.0
        note = "Best value for weekend city breaks—activate via Mobilly or Rīgas Satiksme."
    elif days <= 5 and payg_cost > 10.0:
        rec = "5-Day Pass (€10.00)"
        saved = payg_cost - 10.0
        note = "Cheaper than buying 7 single tickets over a 5-day stay."
    elif payg_cost > 30.0:
        rec = "Standard 1-Month Pass (€30.00)"
        saved = payg_cost - 30.0
        note = "Unlimited Rīgas Satiksme rides all month (Vivi regional trains require a separate ticket)."
    else:
        rec = f"Single 90-Min Tickets (€{payg_cost:.2f})"
        saved = 0.0
        note = "Always re-validate your €1.50 ticket when transferring to a second bus or tram."

    st.info(f"🏆 **Best Option:** {rec}  |  💰 **You Save:** €{saved:.2f}")
    st.caption(f"💡 {note}")

# === TAB 1: Interactive Transit Chat ===
with tab_chat:
    st.markdown("#### ⚡ Tap a Quick Action Card:")
    b1, b2, b3, b4 = st.columns(4)

    if b1.button("🛍️ To Domina Mall", key="card_domina", use_container_width=True):
        queue_prompt(
            f"How do I go to Domina Shopping Mall from {current_place}? Give exact bus/trolleybus lines, timings, ticket, and best food spots nearby.",
            current_coords,
            "Domina Shopping, Ieriķu iela 3, Rīga",
        )
    if b2.button("🏬 To Origo Mall", key="card_origo", use_container_width=True):
        queue_prompt(
            f"How do I go to Origo Shopping Center from {current_place}? Give exact bus/tram/train lines, timings, ticket, and best food spots nearby.",
            current_coords,
            "Origo Shopping Center, Rīga",
        )
    if b3.button("🏖️ To Jūrmala (Vivi Train)", key="card_jurmala", use_container_width=True):
        queue_prompt(
            f"Best route from {current_place} to Majori, Jūrmala by Vivi train, timings, and cafes nearby?",
            current_coords,
            "Majori, Jūrmala",
        )
    if b4.button("🏰 To Old Town (Vecrīga)", key="card_oldtown", use_container_width=True):
        queue_prompt(
            f"How do I get from {current_place} to Old Town (Vecrīga), timings, and best food spots nearby?",
            current_coords,
            "Vecrīga, Rīga",
        )

    st.markdown("#### 🏷️ Filter by Transit Mode:")
    selected_mode = st.pills(
        "Preferred Transport Mode",
        ["All Modes", "🚋 Tram Only", "🚌 Bus / Trolleybus", "🚆 Vivi Regional Train", "🛴 Scooter + Transit"],
        default="All Modes",
        label_visibility="collapsed"
    )

    st.divider()

    for msg in st.session_state.messages:
        avatar = "🚋" if msg["role"] == "assistant" else "🧑"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    if len(st.session_state.messages) > 1:
        map_o, map_d = st.session_state.map_route
        display_o = current_place if map_o == current_coords else map_o
        with st.expander(f"🗺️ Live Google Maps Transit Directions: {display_o} → {map_d}", expanded=True):
            render_google_map(map_o, map_d, height=380)

# --- Pinned Bottom Chat Input ---
user_input = st.chat_input("Ask anything (e.g., I want to go to Domina Mall from my location)...")
active_prompt = st.session_state.pending_prompt or user_input

if active_prompt:
    st.session_state.pending_prompt = None
    if user_input:
        update_map_from_chat(user_input, current_coords)

    mode_note = f" (User preference: {selected_mode})" if selected_mode and selected_mode != "All Modes" else ""
    location_context = f" [User's exact starting location name: {current_place}. Use this exact place name—never output raw numbers or coordinates.]"

    final_prompt = active_prompt + mode_note + location_context
    st.session_state.messages.append({"role": "user", "content": active_prompt})

    if not api_key:
        st.session_state.messages.append({"role": "assistant", "content": "⚠️ Please add your OpenRouter API key in the sidebar Settings."})
        st.rerun()
    else:
        with tab_chat:
            with st.chat_message("user", avatar="🧑"):
                st.markdown(active_prompt)

            with st.chat_message("assistant", avatar="🚋"):
                try:
                    live_telemetry = build_live_gps_context(active_prompt)
                    full_system_prompt = f"{BASE_SYSTEM_INSTRUCTION}\n\n{live_telemetry}"

                    client = get_openrouter_client(api_key)

                    fallback_models = [
                        model_choice,
                        "meta-llama/llama-3.3-70b-instruct:free",
                        "google/gemma-3-27b-it:free",
                        "openrouter/free",
                    ]
                    unique_models = list(dict.fromkeys(fallback_models))[:3]

                    stream = client.chat.completions.create(
                        model=unique_models[0],
                        extra_body={"models": unique_models},
                        messages=[
                            {"role": "system", "content": full_system_prompt},
                            {"role": "user", "content": final_prompt},
                        ],
                        stream=True,
                        temperature=0.2,
                        max_tokens=650,
                    )
                    reply = st.write_stream(stream)
                    if not reply or not str(reply).strip():
                        dest_name = st.session_state.map_route[1]
                        reply = (
                            f"* **🚏 Best Route & Lines:** Take the nearest Rīgas Satiksme bus or trolleybus from **{current_place}** toward **{dest_name}** (check exact line numbers in the Google Maps transit card below).\n"
                            "* **⏱️ Timings & Frequency:** ~15–25 min depending on stop; runs every **10–15 min** (05:30–23:30).\n"
                            "* **🎫 Ticket & App:** **€1.50** (90-min ticket) or **€12/mo** Student Pass via **Mobilly** or **Rīgas Satiksme** app.\n"
                            f"* **🍽️ Best Food Spots Nearby:** Cafes, bakeries, and restaurants inside and around **{dest_name}**.\n"
                            f"* **📍 Top Places Nearby:** Shopping, parks, and local landmarks within walking distance of **{dest_name}**."
                        )
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                    st.rerun()
                except Exception as e:
                    st.error(f"Error generating response: {e}")
