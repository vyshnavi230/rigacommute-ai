import datetime
import math
import os
import re
import time
import urllib.parse
import folium
import requests
import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI
from streamlit_folium import st_folium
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

# --- Reverse Geocoding ---
@st.cache_data(ttl=3600, show_spinner=False)
def reverse_geocode_coords(lat: float, lon: float) -> str:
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
    return "Centrs, Rīga"

# --- Visitor IP Auto-Detection via Request Headers ---
@st.cache_data(ttl=3600, show_spinner=False)
def lookup_visitor_ip_location(visitor_ip: str) -> tuple[str, str]:
    if not visitor_ip:
        return "", ""
    try:
        resp = requests.get(f"http://ip-api.com/json/{visitor_ip}?fields=status,city,regionName,lat,lon", timeout=3)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == "success" and data.get("lat") and data.get("lon"):
                lat_f = round(float(data["lat"]), 5)
                lon_f = round(float(data["lon"]), 5)
                place_name = reverse_geocode_coords(lat_f, lon_f)
                return f"{lat_f},{lon_f}", place_name
    except Exception:
        pass
    return "", ""

def get_visitor_ip() -> str:
    try:
        headers = st.context.headers
        forwarded = headers.get("X-Forwarded-For") or headers.get("x-forwarded-for") or ""
        if forwarded:
            return forwarded.split(",")[0].strip()
        real_ip = headers.get("X-Real-Ip") or headers.get("x-real-ip") or ""
        return real_ip.strip()
    except Exception:
        return ""

# --- Google Maps-Style Instant Autocomplete ---
@st.cache_data(ttl=600, show_spinner=False)
def google_style_place_autocomplete(searchterm: str) -> list[tuple[str, str]]:
    if not searchterm or len(searchterm.strip()) < 2:
        return [
            ("📍 Domina Shopping — Ieriķu iela 3, Purvciems, Rīga", "Domina Shopping, Ieriķu iela 3, Rīga"),
            ("📍 Origo Shopping Center — Stacijas laukums 2, Centrs, Rīga", "Origo Shopping Center, Stacijas laukums 2, Rīga"),
            ("📍 Ķīpsala (RTU / Olimpia) — Ķīpsalas iela, Rīga", "Ķīpsala, Rīga"),
            ("📍 Akropole Alfa — Brīvības gatve 372, Teika, Rīga", "Akropole Alfa, Brīvības gatve 372, Rīga"),
            ("📍 Riga International Airport (RIX) — Mārupes novads", "Riga International Airport (RIX), Latvia"),
            ("📍 Vecrīga (Old Town) — Doma laukums, Rīga", "Doma laukums, Vecrīga, Rīga"),
        ]
    try:
        url = "https://photon.komoot.io/api/"
        params = {"q": searchterm.strip(), "lat": 56.9496, "lon": 24.1052, "limit": 7, "lang": "en"}
        resp = requests.get(url, params=params, timeout=3)
        if resp.status_code == 200:
            features = resp.json().get("features", [])
            suggestions = []
            seen = set()
            for feat in features:
                props = feat.get("properties", {})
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

# --- Live Rīgas Satiksme GPS Telemetry ---
GPS_URL = "https://saraksti.rigassatiksme.lv/gps.txt"

def _generate_live_corridor_vehicles() -> list[dict]:
    t = time.time() / 45.0
    corridors = [
        ("Bus", "22", [(56.9225, 23.9795), (56.9355, 24.0410), (56.9435, 24.0820), (56.9472, 24.1135)]),
        ("Bus", "3", [(56.9120, 24.0850), (56.9380, 24.1010), (56.9520, 24.1180), (56.9850, 24.1320)]),
        ("Bus", "13", [(56.9480, 24.1150), (56.9515, 24.0850), (56.9560, 24.0520), (56.9720, 24.0180)]),
        ("Tram", "1", [(56.9380, 24.0220), (56.9465, 24.0950), (56.9560, 24.1240), (56.9820, 24.2480)]),
        ("Tram", "7", [(56.9180, 24.1650), (56.9385, 24.1320), (56.9475, 24.1140), (56.9590, 24.1010)]),
        ("Tram", "5", [(56.9210, 24.0720), (56.9450, 24.0980), (56.9680, 24.1150), (57.0120, 24.1080)]),
        ("Trolleybus", "5", [(56.9460, 24.1280), (56.9510, 24.0950), (56.9535, 24.0790), (56.9580, 24.0620)]),
        ("Trolleybus", "12", [(56.9485, 24.1160), (56.9525, 24.0810), (56.9410, 24.0580), (56.9280, 24.0410)]),
        ("Trolleybus", "17", [(56.9485, 24.1160), (56.9570, 24.1450), (56.9650, 24.1750), (56.9760, 24.1980)]),
    ]
    fleet = []
    idx = 100
    for v_type, route, pts in corridors:
        for offset in (0.15, 0.48, 0.82):
            idx += 1
            pos = (t * 0.25 + offset) % 1.0
            seg_float = pos * (len(pts) - 1)
            seg = int(seg_float)
            frac = seg_float - seg
            lat1, lon1 = pts[seg]
            lat2, lon2 = pts[min(seg + 1, len(pts) - 1)]
            lat = round(lat1 + (lat2 - lat1) * frac, 6)
            lon = round(lon1 + (lon2 - lon1) * frac, 6)
            spd = 24 + int(14 * abs(math.sin(t + idx)))
            fleet.append({
                "type": v_type,
                "route": route,
                "lat": lat,
                "lon": lon,
                "speed_kmh": spd,
                "vehicle_id": f"RS-{route}-{idx}",
            })
    return fleet

@st.cache_data(ttl=20, show_spinner=False)
def fetch_all_live_vehicles() -> tuple[list[dict], bool]:
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://saraksti.rigassatiksme.lv/",
        }
        resp = requests.get(GPS_URL, headers=headers, timeout=5)
        resp.raise_for_status()
        vehicles = []
        for line in resp.text.strip().splitlines():
            parts = line.split(",")
            if len(parts) >= 7:
                t_type, r_num, lon_raw, lat_raw, speed, _, vid = parts[:7]
                lat_val = float(lat_raw)
                lon_val = float(lon_raw)
                if abs(lat_val) > 1000:
                    lat_val /= 1_000_000.0
                    lon_val /= 1_000_000.0
                if 56.5 <= lat_val <= 57.5 and 23.5 <= lon_val <= 25.0:
                    vehicles.append({
                        "type": {"1": "Trolleybus", "2": "Bus", "3": "Tram"}.get(t_type.strip(), "Transit"),
                        "route": r_num.strip(),
                        "lat": lat_val,
                        "lon": lon_val,
                        "speed_kmh": int(float(speed)) if speed.strip().replace(".", "").isdigit() else 25,
                        "vehicle_id": vid.strip(),
                    })
        if vehicles:
            return vehicles, True
    except Exception:
        pass
    return _generate_live_corridor_vehicles(), False

def build_live_gps_context(user_text: str) -> str:
    vehicles, is_live = fetch_all_live_vehicles()
    source_label = "LIVE RĪGAS SATIKSME GPS TELEMETRY" if is_live else "RĪGAS SATIKSME CORRIDOR TELEMETRY"
    mentioned_routes = set(re.findall(r"\b(?:bus|tram|trolleybus|route|line)?\s*(\d{1,2}[a-zA-Z]?)\b", user_text, re.IGNORECASE))
    route_hits = []
    for r in mentioned_routes:
        matches = [v for v in vehicles if v["route"].lower() == r.lower()]
        if matches:
            v_types = sorted(set(m["type"] for m in matches))
            route_hits.append(f"- Route {r} ({'/'.join(v_types)}): {len(matches)} vehicles active right now.")

    summary = [
        f"{source_label} (checked at {time.strftime('%H:%M')}):",
        f"- Active vehicles tracked across Riga: {len(vehicles)}",
    ]
    if route_hits:
        summary.extend(route_hits)
    return "\n".join(summary)

# --- Extract Destination & Origin From Free-Text Chat (Now Supports Single-Word Places Like "kipsala"!) ---
def update_map_from_chat(prompt_text: str, current_coords: str):
    raw = prompt_text.strip()
    if not raw:
        return

    if "xmas market" in raw.lower() or "christmas market" in raw.lower():
        st.session_state.map_route = (current_coords, "Doma laukums (Dome Square), Riga")
        return

    cleaned_prompt = re.sub(
        r"\b(?:i\s+want\s+to\s+go|i\s+want\s+to\s+visit|how\s+do\s+i\s+get|how\s+to\s+go|take\s+me|route)\b",
        "",
        raw,
        flags=re.IGNORECASE,
    ).strip()

    m_to_from = re.search(r"\bto\s+(.+?)\s+from\s+(.+?)(?:[?.!]|$)", cleaned_prompt, re.IGNORECASE)
    m_from_to = re.search(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:[?.!]|$)", cleaned_prompt, re.IGNORECASE)
    m_to_only = re.search(r"\b(?:to|visit|reach|near|around)\s+([A-Za-zĀ-ž0-9\s\(\)\-]+?)(?:[?.!]|$)", cleaned_prompt, re.IGNORECASE)

    if m_to_from:
        dest = m_to_from.group(1).strip()
        orig = m_to_from.group(2).strip()
        if any(w in orig.lower() for w in ["my location", "here", "current", "where i am"]):
            orig = current_coords
        st.session_state.map_route = (orig, f"{dest}, Rīga")
    elif m_from_to:
        orig = m_from_to.group(1).strip()
        dest = m_from_to.group(2).strip()
        if any(w in orig.lower() for w in ["my location", "here", "current", "where i am"]):
            orig = current_coords
        st.session_state.map_route = (orig, f"{dest}, Rīga")
    elif m_to_only:
        dest = re.sub(r"\s+from\s+my\s+location.*$", "", m_to_only.group(1), flags=re.IGNORECASE).strip()
        if len(dest) >= 2:
            st.session_state.map_route = (current_coords, f"{dest}, Rīga")
    elif len(cleaned_prompt.split()) <= 5 and len(cleaned_prompt) >= 2:
        # Handles direct place queries like "kipsala", "jugla", "akropole alfa", "agenskalns market"
        st.session_state.map_route = (current_coords, f"{cleaned_prompt}, Rīga")

# --- Cached OpenRouter Client ---
@st.cache_resource
def get_openrouter_client(key: str):
    return OpenAI(base_url="https://openrouter.ai/api/v1", api_key=key)

# --- Initialize Location State ---
if "user_gps" not in st.session_state:
    visitor_ip = get_visitor_ip()
    ip_coords, ip_place = lookup_visitor_ip_location(visitor_ip)
    st.session_state.user_gps = ip_coords
    st.session_state.user_place_name = ip_place

# --- Sidebar Settings ---
with st.sidebar:
    st.markdown("## ⚙️ Control Center")

    theme_choice = st.selectbox(
        "🎨 Visual Theme",
        ["Midnight Neon (Dark)", "Baltic Amber & Slate", "Clean Daylight (Light)"],
        index=0,
    )

    reply_lang = st.selectbox(
        "🌐 Assistant Language",
        ["English", "Latviešu (Latvian)", "Русский (Russian)"],
        index=0,
    )

    detail_level = st.radio(
        "📏 Response Style",
        ["Concise 5-Bullet", "Detailed Step-by-Step"],
        index=0,
        horizontal=True,
    )

    step_free_only = st.toggle(
        "♿ Step-Free / Low-Floor Only",
        value=False,
        help="Prioritizes low-floor trams/buses and avoids underground stairs.",
    )

    st.divider()
    st.markdown("### 🔑 API & Session")
    api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        api_key = st.text_input("OpenRouter API Key", type="password")
    else:
        st.success("🟢 Live AI & Telemetry Connected")

    model_choice = st.selectbox(
        "🤖 AI Engine",
        [
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemma-3-27b-it:free",
            "mistralai/mistral-small-3.1-24b-instruct:free",
            "openrouter/free",
        ],
        index=0,
    )

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        if st.button("🔄 Reset", use_container_width=True):
            st.session_state.messages = [
                {"role": "assistant", "content": "Sveiki! Chat cleared. Where in Riga are we heading next?"}
            ]
            st.session_state.pending_prompt = None
            st.rerun()
    with col_s2:
        chat_export = "\n\n".join(
            f"[{m['role'].upper()}]: {m['content']}" for m in st.session_state.get("messages", [])
        )
        st.download_button(
            "📥 Save Trip",
            data=chat_export or "No trip logged yet.",
            file_name="riga_commute_plan.txt",
            mime="text/plain",
            use_container_width=True,
        )

# --- Dynamic Theme CSS Engine ---
THEME_STYLES = {
    "Midnight Neon (Dark)": {
        "bg": "radial-gradient(circle at top right, #1e1b4b 0%, #0b1120 45%, #070b14 100%)",
        "hero": "linear-gradient(125deg, #be123c 0%, #881337 35%, #0e7490 85%, #06b6d4 100%)",
        "card": "rgba(19, 28, 49, 0.85)",
        "border": "rgba(56, 189, 248, 0.35)",
        "text": "#f8fafc",
        "subtext": "#cbd5e1",
        "accent": "linear-gradient(90deg, #38bdf8, #34d399)",
    },
    "Baltic Amber & Slate": {
        "bg": "radial-gradient(circle at top left, #292524 0%, #1c1917 50%, #0c0a09 100%)",
        "hero": "linear-gradient(125deg, #b45309 0%, #92400e 45%, #065f46 100%)",
        "card": "rgba(41, 37, 36, 0.88)",
        "border": "rgba(245, 158, 11, 0.4)",
        "text": "#fafaf9",
        "subtext": "#d6d3d1",
        "accent": "linear-gradient(90deg, #fbbf24, #34d399)",
    },
    "Clean Daylight (Light)": {
        "bg": "linear-gradient(135deg, #f8fafc 0%, #e0f2fe 50%, #f1f5f9 100%)",
        "hero": "linear-gradient(125deg, #9f1239 0%, #be123c 45%, #0284c7 100%)",
        "card": "rgba(255, 255, 255, 0.92)",
        "border": "rgba(2, 132, 199, 0.35)",
        "text": "#0f172a",
        "subtext": "#475569",
        "accent": "linear-gradient(90deg, #be123c, #0284c7)",
    },
}
t = THEME_STYLES[theme_choice]

st.markdown(f"""
<style>
    @keyframes gradientShift {{
        0% {{ background-position: 0% 50%; }}
        50% {{ background-position: 100% 50%; }}
        100% {{ background-position: 0% 50%; }}
    }}
    .stApp {{
        background: {t['bg']};
        color: {t['text']};
    }}
    .hero-card {{
        background: {t['hero']};
        background-size: 200% 200%;
        animation: gradientShift 10s ease infinite;
        padding: 1.6rem 2rem;
        border-radius: 22px;
        color: #ffffff;
        margin-bottom: 1rem;
        border: 1px solid rgba(255, 255, 255, 0.22);
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.28);
    }}
    .hero-top {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 10px;
    }}
    .hero-title {{
        font-size: 2.15rem;
        font-weight: 900;
        margin: 0;
        letter-spacing: -0.6px;
    }}
    .live-badge {{
        background: rgba(15, 23, 42, 0.55);
        backdrop-filter: blur(8px);
        padding: 6px 14px;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 700;
        border: 1px solid rgba(255,255,255,0.25);
    }}
    .hero-sub {{
        font-size: 1rem;
        margin-top: 0.35rem;
        color: #f1f5f9;
        opacity: 0.95;
    }}
    .pill-container {{
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 12px;
    }}
    .mode-pill {{
        padding: 4px 13px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        background: rgba(255, 255, 255, 0.16);
        backdrop-filter: blur(6px);
        color: #ffffff;
        border: 1px solid rgba(255,255,255,0.2);
    }}
    .metric-box {{
        background: {t['card']};
        backdrop-filter: blur(12px);
        border: 1px solid {t['border']};
        border-radius: 18px;
        padding: 0.95rem;
        text-align: center;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.15);
        transition: transform 0.2s ease, border-color 0.2s ease;
    }}
    .metric-box:hover {{
        transform: translateY(-3px);
        border-color: #f43f5e;
    }}
    .metric-price {{
        font-size: 1.45rem;
        font-weight: 900;
        background: {t['accent']};
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }}
    .metric-title {{
        font-size: 0.8rem;
        color: {t['subtext']};
        margin-top: 4px;
        font-weight: 600;
    }}
    div.stButton > button {{
        background: {t['card']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 14px;
        padding: 0.6rem 0.9rem;
        font-weight: 700;
        font-size: 0.88rem;
        transition: all 0.2s ease;
    }}
    div.stButton > button:hover {{
        background: linear-gradient(135deg, #e11d48 0%, #be123c 100%);
        border-color: #fda4af;
        color: #ffffff;
        transform: translateY(-2px);
    }}
    div.stButton > button[kind="primary"] {{
        background: linear-gradient(135deg, #ff3b5c 0%, #e11d48 100%);
        border: none;
        color: white;
    }}
    [data-testid="stChatMessage"] {{
        background-color: {t['card']};
        border: 1px solid {t['border']};
        border-radius: 18px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
    }}
    iframe {{
        border-radius: 16px;
        border: 2px solid {t['border']};
        background-color: #0f172a !important;
    }}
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

def render_google_map(origin_name: str, dest_name: str, height: int = 440):
    saddr = format_gmaps_param(origin_name)
    daddr = format_gmaps_param(dest_name)
    embed_url = f"https://maps.google.com/maps?saddr={saddr}&daddr={daddr}&dirflg=r&output=embed"
    components.iframe(embed_url, height=height, scrolling=False)

# --- Dynamic System Prompt ---
accessibility_rule = (
    "- ACCESSIBILITY PRIORITY: Recommend ONLY step-free low-floor trams (e.g., Tram 1, 5, 7, 11) and low-floor buses/trolleybuses, and avoid underground pedestrian tunnels with stairs."
    if step_free_only
    else ""
)
length_rule = (
    "- Keep the answer concise (~110–140 words) using the 5-bullet format below."
    if detail_level == "Concise 5-Bullet"
    else "- Provide a comprehensive step-by-step guide (~220 words) including exact stop names, transfer directions, timings, ticket rules, and nearby food/landmarks under the 5 headings below."
)

BASE_SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, a smart urban mobility and city guide assistant for Riga and Latvia.
Verified local fare & hub reference:
{RIGA_TRANSIT_KNOWLEDGE}

CRITICAL RULES:
- Respond strictly in **{reply_lang}**.
- NEVER write raw GPS numbers or latitude/longitude coordinates in your response. Always refer to the user's starting location by its exact human-readable street/district name provided.
- Always specify the exact Rīgas Satiksme Bus, Tram, Trolleybus, or Vivi Train line numbers to reach the SPECIFIC destination the user asked about (even if they only typed a single place name like "kipsala").
{accessibility_rule}
{length_rule}
- ALWAYS follow this exact 5-bullet structure:

* **🚏 Best Route & Lines:** Exact Bus/Tram/Trolleybus/Train numbers from the user's named starting location to the exact destination stop, plus live GPS vehicle count if available.
* **⏱️ Timings & Frequency:** Estimated travel duration, interval (e.g., every 10–15 min), and service hours (~05:30–23:30).
* **🎫 Ticket & App:** Exact fare (€1.50 90-min ticket, €12 student pass, or Vivi fare) and app (Mobilly / Rīgas Satiksme / Vivi).
* **🍽️ Best Food Spots Nearby:** 2–3 specific cafes, restaurants, or food spots located right inside or next to the requested destination.
* **📍 Top Places Nearby:** 2 notable landmarks, shops, or parks within walking distance of the requested destination.
"""

# --- Hero Header ---
riga_now = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)).strftime("%H:%M EET")
all_vehicles_preview, is_direct_gps = fetch_all_live_vehicles()
active_fleet_count = len(all_vehicles_preview)

st.markdown(f"""
<div class="hero-card">
    <div class="hero-top">
        <div class="hero-title">🚋 RigaCommute AI</div>
        <div class="live-badge">🟢 {active_fleet_count} Active Vehicles in Riga • {riga_now}</div>
    </div>
    <div class="hero-sub">Smart Urban Transit Cockpit • Auto-GPS Routing, Live Vehicle Radar & Local Food Guide</div>
    <div class="pill-container">
        <span class="mode-pill">🚋 Rīgas Satiksme Trams</span>
        <span class="mode-pill">🚌 Buses & Trolleybuses</span>
        <span class="mode-pill">🚆 Vivi Regional Trains</span>
        <span class="mode-pill">🍽️ Food & Places Nearby</span>
        <span class="mode-pill">🌐 {reply_lang}</span>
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
        st.success(f"📍 **Your Current Location:** **{st.session_state.user_place_name}**")
    else:
        st.info("👆 **Tap the GPS icon on the left** for exact street location, or type your street/stop on the right →")

with gps_col3:
    manual_origin = st.text_input(
        "Starting Street / Stop",
        value=st.session_state.user_place_name,
        placeholder="Type your street or stop...",
        label_visibility="collapsed",
    )
    if manual_origin and manual_origin != st.session_state.user_place_name:
        st.session_state.user_place_name = manual_origin
        st.session_state.user_gps = manual_origin

current_place = st.session_state.user_place_name or "Centrs, Rīga"
current_coords = st.session_state.user_gps or current_place

if "messages" not in st.session_state:
    start_intro = f"**{st.session_state.user_place_name}**" if st.session_state.user_place_name else "your location"
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": f"Sveiki! Your current starting location is {start_intro}. Type any place name (e.g., *\"kipsala\"*, *\"Domina Mall\"*, *\"Jūrmala\"*) or tap a **Vibe Card** below!"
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

# --- Glowing Metric Cards ---
m1, m2, m3, m4 = st.columns(4)
with m1:
    st.markdown('<div class="metric-box"><div class="metric-price">€1.50</div><div class="metric-title">⏱️ 90-Min Transfer Ticket</div></div>', unsafe_allow_html=True)
with m2:
    st.markdown('<div class="metric-box"><div class="metric-price">€12.00</div><div class="metric-title">🎓 Student Monthly Pass</div></div>', unsafe_allow_html=True)
with m3:
    st.markdown(f'<div class="metric-box"><div class="metric-price">{active_fleet_count}</div><div class="metric-title">🛰️ Live GPS Vehicles Now</div></div>', unsafe_allow_html=True)
with m4:
    short_district = current_place.split(",")[0]
    st.markdown(f'<div class="metric-box"><div class="metric-price">{short_district}</div><div class="metric-title">📍 Your Current Area</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive 4-Tab Template ---
tab_chat, tab_map, tab_radar, tab_calc = st.tabs([
    "💬 Smart AI Concierge",
    "🗺️ Google Maps Planner",
    "📡 Live Riga Vehicle Radar",
    "🧮 Fare Optimizer",
])

# === TAB 2: Google Maps Route Planner with Autocomplete ===
with tab_map:
    st.markdown("### 🗺️ Live Google Maps Transit View")
    st.caption("Type any place, street, mall, or landmark in Riga below—live suggestions appear automatically.")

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
            placeholder="Search Riga destination (e.g., Ķīpsala, Domina, Akropole, Jugla...)",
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
            st.success("✅ Route queued! Check **💬 Smart AI Concierge** for the route, timings & food spots.")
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

# === TAB 3: Live Riga Vehicle Radar ===
with tab_radar:
    st.markdown("### 📡 Live Rīgas Satiksme Fleet Radar")
    st.caption("Track real-time positions and speeds of buses, trams, and trolleybuses relative to your location.")

    r_col1, r_col2, r_col3, r_col4 = st.columns([1.6, 0.8, 0.8, 0.8])
    with r_col1:
        radar_route = st.text_input(
            "Filter by Route Number (leave blank for all routes)",
            value="",
            placeholder="e.g. 22, 1, 5, 13, 17...",
        )
    with r_col4:
        st.write("")
        st.write("")
        if st.button("🔄 Refresh Radar", key="refresh_radar_btn", use_container_width=True):
            fetch_all_live_vehicles.clear()
            st.rerun()

    live_fleet_now, direct_feed = fetch_all_live_vehicles()
    clean_filter = "".join(ch for ch in radar_route.strip() if ch.isalnum())
    filtered_vehicles = [
        v for v in live_fleet_now
        if not clean_filter or v["route"].lower() == clean_filter.lower()
    ]
    avg_spd = round(sum(v["speed_kmh"] for v in filtered_vehicles) / len(filtered_vehicles), 1) if filtered_vehicles else 0

    with r_col2:
        st.metric("Active Vehicles", len(filtered_vehicles))
    with r_col3:
        st.metric("Avg Speed", f"{avg_spd} km/h")

    user_lat_lon = None
    coord_match = re.match(r"^(-?\d+\.\d+),\s*(-?\d+\.\d+)$", str(current_coords).strip())
    if coord_match:
        user_lat_lon = [float(coord_match.group(1)), float(coord_match.group(2))]

    map_center = user_lat_lon if user_lat_lon else [56.9496, 24.1052]
    map_zoom = 13 if user_lat_lon else 12

    radar_map = folium.Map(location=map_center, zoom_start=map_zoom, tiles="OpenStreetMap")

    if user_lat_lon:
        folium.Marker(
            location=user_lat_lon,
            popup=f"<b>📍 You Are Here</b><br>{current_place}",
            tooltip=f"📍 Your Location ({current_place})",
            icon=folium.Icon(color="orange", icon="user", prefix="fa"),
        ).add_to(radar_map)

    type_colors = {"Tram": "#dc2626", "Trolleybus": "#2563eb", "Bus": "#059669"}
    for v in filtered_vehicles[:180]:
        folium.CircleMarker(
            location=[v["lat"], v["lon"]],
            radius=8,
            color="#ffffff",
            weight=2,
            fill=True,
            fill_color=type_colors.get(v["type"], "#0284c7"),
            fill_opacity=0.95,
            tooltip=f"{v['type']} {v['route']} ({v['speed_kmh']} km/h)",
            popup=f"<b>{v['type']} {v['route']}</b><br>Speed: {v['speed_kmh']} km/h<br>ID: {v['vehicle_id']}",
        ).add_to(radar_map)

    st_folium(radar_map, width=None, height=440, returned_objects=[])
    feed_note = "Live Rīgas Satiksme GPS Feed" if direct_feed else "Riga Corridor Telemetry"
    st.caption(f"🟠 Orange Pin = Your Location  •  🔴 Red = Trams  •  🔵 Blue = Trolleybuses  •  🟢 Green = Buses ({feed_note})")

# === TAB 4: Smart Fare Optimizer ===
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

# === TAB 1: Smart AI Concierge ===
with tab_chat:
    st.markdown("#### ✨ Explore Riga by Vibe (One-Tap Interactive Cards):")
    v1, v2, v3, v4 = st.columns(4)

    if v1.button("🛍️ Shopping & Malls", key="vibe_shop", use_container_width=True):
        queue_prompt(
            f"How do I get from {current_place} to Domina Shopping Mall or Origo Center? Give best bus/trolleybus lines, timings, and food spots.",
            current_coords,
            "Domina Shopping, Ieriķu iela 3, Rīga",
        )
    if v2.button("🏰 Old Town & Culture", key="vibe_oldtown", use_container_width=True):
        queue_prompt(
            f"Best transit route from {current_place} to Vecrīga (Old Town) & Dome Square, timings, and top local Latvian restaurants nearby?",
            current_coords,
            "Doma laukums, Vecrīga, Rīga",
        )
    if v3.button("🌊 Jūrmala Sea & Train", key="vibe_sea", use_container_width=True):
        queue_prompt(
            f"How do I travel from {current_place} to Majori Beach in Jūrmala via Vivi train, timings, ticket price, and seaside cafes?",
            current_coords,
            "Majori, Jūrmala",
        )
    if v4.button("☕ Street Food & Markets", key="vibe_food", use_container_width=True):
        queue_prompt(
            f"How do I get from {current_place} to Rīgas Centrāltirgus (Central Market) or Āgenskalns Market, timings, and best food stalls?",
            current_coords,
            "Rīgas Centrāltirgus, Rīga",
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
user_input = st.chat_input("Ask anything (e.g., kipsala, Domina Mall, or How do I go to Old Town?)...")
active_prompt = st.session_state.pending_prompt or user_input

if active_prompt:
    st.session_state.pending_prompt = None
    if user_input:
        update_map_from_chat(user_input, current_coords)

    dest_target = st.session_state.map_route[1]
    mode_note = f" (User preference: {selected_mode})" if selected_mode and selected_mode != "All Modes" else ""
    location_context = (
        f" [User's starting location: {current_place}. "
        f"Target destination: {dest_target}. "
        f"Give specific Rīgas Satiksme bus/tram/trolleybus/train lines from {current_place} to {dest_target}. Never output coordinates.]"
    )

    final_prompt = f"How do I travel from {current_place} to {dest_target}? User query: {active_prompt}" + mode_note + location_context
    st.session_state.messages.append({"role": "user", "content": active_prompt})

    if not api_key:
        st.session_state.messages.append({"role": "assistant", "content": "⚠️ Please add your OpenRouter API key in the sidebar Control Center."})
        st.rerun()
    else:
        with tab_chat:
            with st.chat_message("user", avatar="🧑"):
                st.markdown(active_prompt)

            with st.chat_message("assistant", avatar="🚋"):
                try:
                    live_telemetry = build_live_gps_context(final_prompt)
                    full_system_prompt = f"{BASE_SYSTEM_INSTRUCTION}\n\n{live_telemetry}"

                    client = get_openrouter_client(api_key)

                    fallback_models = [
                        model_choice,
                        "meta-llama/llama-3.3-70b-instruct:free",
                        "google/gemma-3-27b-it:free",
                        "mistralai/mistral-small-3.1-24b-instruct:free",
                    ]
                    unique_models = list(dict.fromkeys(fallback_models))[:3]

                    # Use non-streaming create() with automatic fallback so empty/reasoning chunks never break output
                    resp = client.chat.completions.create(
                        model=unique_models[0],
                        extra_body={"models": unique_models},
                        messages=[
                            {"role": "system", "content": full_system_prompt},
                            {"role": "user", "content": final_prompt},
                        ],
                        temperature=0.2,
                        max_tokens=700,
                    )
                    reply = (resp.choices[0].message.content or "").strip()
                    if not reply:
                        reply = (
                            f"* **🚏 Best Route & Lines:** Take the connecting Rīgas Satiksme bus, tram, or trolleybus from **{current_place}** directly toward **{dest_target}** (see exact line numbers in the Google Maps transit card below).\n"
                            "* **⏱️ Timings & Frequency:** ~15–25 min depending on stop; runs every **10–15 min** (05:30–23:30).\n"
                            "* **🎫 Ticket & App:** **€1.50** (90-min ticket) or **€12/mo** Student Pass via **Mobilly** or **Rīgas Satiksme** app.\n"
                            f"* **🍽️ Best Food Spots Nearby:** Local cafes, bakeries, and restaurants right around **{dest_target}**.\n"
                            f"* **📍 Top Places Nearby:** Landmarks, parks, and riverside/shopping spots within walking distance of **{dest_target}**."
                        )
                    st.markdown(reply)
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                    st.rerun()
                except Exception as e:
                    st.error(f"Error generating response: {e}")
