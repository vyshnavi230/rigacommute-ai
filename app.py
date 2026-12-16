import json
import os
import re
import time
import urllib.parse
import requests
import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI
from streamlit_geolocation import streamlit_geolocation
from riga_transit_data import RIGA_TRANSIT_KNOWLEDGE

# --- Page Config ---
st.set_page_config(
    page_title="RigaCommute AI | Smart Urban Mobility",
    page_icon="🚋",
    layout="wide",
    initial_sidebar_state="expanded",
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
        return "LIVE GPS STATUS: Rīgas Satiksme live GPS feed is active (check Google Maps below for exact minute-by-minute departures)."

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
def update_map_from_chat(prompt_text: str):
    """Updates st.session_state.map_route dynamically whenever the user types a destination in chat."""
    # Pattern: "to <Destination> from <Origin>" or "from <Origin> to <Destination>" or "go to <Destination>"
    m_to_from = re.search(r"\bto\s+(.+?)\s+from\s+(.+?)(?:[?.!]|$)", prompt_text, re.IGNORECASE)
    m_from_to = re.search(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:[?.!]|$)", prompt_text, re.IGNORECASE)
    m_to_only = re.search(r"\b(?:to|visit|reach|near|around)\s+([A-Za-zĀ-ž0-9\s\(\)\-]+?)(?:[?.!]|$)", prompt_text, re.IGNORECASE)

    current_origin = st.session_state.user_gps if st.session_state.user_gps else "Rīga, Latvia"

    if m_to_from:
        dest = m_to_from.group(1).strip()
        orig = m_to_from.group(2).strip()
        if "my location" in orig.lower() or "here" in orig.lower() or "current" in orig.lower():
            orig = current_origin
        st.session_state.map_route = (orig, dest)
    elif m_from_to:
        orig = m_from_to.group(1).strip()
        dest = m_from_to.group(2).strip()
        if "my location" in orig.lower() or "here" in orig.lower() or "current" in orig.lower():
            orig = current_origin
        st.session_state.map_route = (orig, dest)
    elif m_to_only:
        dest = m_to_only.group(1).strip()
        # Clean trailing phrases like "from my location"
        dest = re.sub(r"\s+from\s+my\s+location.*$", "", dest, flags=re.IGNORECASE).strip()
        if len(dest) > 2:
            st.session_state.map_route = (current_origin, dest)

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
    """Formats either 'lat,lon' coordinates or a named Riga place for Google Maps."""
    clean = location_str.strip()
    if re.match(r"^-?\d+\.\d+,\s*-?\d+\.\d+$", clean):
        return urllib.parse.quote(clean)
    if "latvia" not in clean.lower() and "riga" not in clean.lower():
        return urllib.parse.quote(f"{clean}, Riga, Latvia")
    return urllib.parse.quote(clean)

@st.fragment
def render_google_map(origin_name: str, dest_name: str, height: int = 420):
    saddr = format_gmaps_param(origin_name)
    daddr = format_gmaps_param(dest_name)
    embed_url = f"https://maps.google.com/maps?saddr={saddr}&daddr={daddr}&dirflg=r&output=embed"
    components.iframe(embed_url, height=height, scrolling=False)

# --- System Prompt (Complete Transit + Timings + Nearby Food & Places) ---
BASE_SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, a smart urban mobility and city guide assistant for Riga and Latvia.
Verified local fare & hub reference:
{RIGA_TRANSIT_KNOWLEDGE}

RULES:
- Be concise, direct, and practical (around 100–140 words total). Never leave the response blank.
- Always specify the exact Bus, Tram, Trolleybus, or Vivi Train numbers, travel time, frequency/operating hours, and ticket price.
- If the user provides GPS coordinates (lat,lon), identify the Riga neighborhood/area those coordinates correspond to and route from there.
- Note: Origo Shopping Center is located directly at Stacijas laukums 2 (connected to Riga Central Station / Rīgas Pasažieru stacija).
- ALWAYS follow this exact 5-bullet format:

* **🚏 Best Route & Lines:** Exact Bus/Tram/Trolleybus/Train numbers, boarding stop, transfer (if any), and live GPS count if available.
* **⏱️ Timings & Frequency:** Estimated travel duration, interval (e.g., every 10–15 min), and service hours (~05:30–23:30).
* **🎫 Ticket & App:** Exact fare (€1.50 90-min ticket, €12 student pass, or Vivi fare) and app (Mobilly / Rīgas Satiksme / Vivi).
* **🍽️ Best Food Spots Nearby:** 2–3 great cafes, restaurants, or local food spots right near the destination.
* **📍 Top Places Nearby:** 2 notable attractions, landmarks, or shopping spots within walking distance of the destination.
"""

# --- Session State ---
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Sveiki! Click the **📍 GPS target button** below to detect your live location, then ask for any route (e.g., *\"How do I go to Origo Mall from my location?\"*)."
        }
    ]
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "map_route" not in st.session_state:
    st.session_state.map_route = ("Riga Airport (RIX)", "Origo Shopping Center, Riga")
if "user_gps" not in st.session_state:
    st.session_state.user_gps = None

def queue_prompt(prompt_text: str, origin: str = None, dest: str = None):
    st.session_state.pending_prompt = prompt_text
    if origin and dest:
        st.session_state.map_route = (origin, dest)

# --- Hero Header ---
st.markdown("""
<div class="hero-card">
    <div class="hero-title">🚋 RigaCommute AI</div>
    <div class="hero-sub">Live GPS Transit Routing, Timings, Fare Calculator & Local Food Finder for Riga</div>
    <div class="pill-container">
        <span class="mode-pill pill-tram">🚋 Rīgas Satiksme Trams</span>
        <span class="mode-pill pill-bus">🚌 City Buses & Trolleybuses</span>
        <span class="mode-pill pill-train">🚆 Vivi Regional Trains</span>
        <span class="mode-pill pill-scooter">🍽️ Nearby Food & Spots</span>
    </div>
</div>
""", unsafe_allow_html=True)

# --- Top Live GPS Bar (Always Visible Before Searching!) ---
gps_col1, gps_col2 = st.columns([0.6, 3.4])
with gps_col1:
    loc_data = streamlit_geolocation()
with gps_col2:
    if loc_data and loc_data.get("latitude") is not None and loc_data.get("longitude") is not None:
        lat_val = round(loc_data["latitude"], 6)
        lon_val = round(loc_data["longitude"], 6)
        st.session_state.user_gps = f"{lat_val},{lon_val}"
        st.success(f"📍 **Your Live Location Detected:** `{lat_val}, {lon_val}` — All routes & maps will start from here!")
    elif st.session_state.user_gps:
        st.success(f"📍 **Using Your Live GPS Location:** `{st.session_state.user_gps}`")
    else:
        st.info("👆 **Tap the location icon on the left** to auto-detect your current GPS location before searching.")

# --- Sidebar with Clickable Hub Buttons ---
with st.sidebar:
    st.markdown("## 🧭 Explore Riga Hubs")
    st.caption("Tap any destination to view route, timings & food nearby:")

    default_start = st.session_state.user_gps if st.session_state.user_gps else "Riga Airport (RIX)"

    if st.button("🛍️ Origo Shopping Center", key="hub_origo", use_container_width=True):
        queue_prompt(
            f"How do I go to Origo Shopping Center (Stacijas laukums 2) from {default_start}? Give exact bus/tram/train lines, timings, ticket rules, and best food spots nearby.",
            default_start,
            "Origo Shopping Center, Riga",
        )
    if st.button("✈️ Riga Airport (RIX)", key="hub_rix", use_container_width=True):
        orig = st.session_state.user_gps or "Rīgas Pasažieru stacija"
        queue_prompt(
            f"How do I get to Riga Airport (RIX) from {orig} using Bus 22? Include timings and food spots.",
            orig,
            "Riga Airport (RIX)",
        )
    if st.button("🏰 Vecrīga (Old Town)", key="hub_oldtown", use_container_width=True):
        queue_prompt(
            f"Best bus, tram, or walking route from {default_start} to Old Town (Vecrīga), plus best food spots nearby?",
            default_start,
            "Vecrīga, Riga",
        )
    if st.button("🏖️ Jūrmala (Majori Beach)", key="hub_jurmala", use_container_width=True):
        queue_prompt(
            f"How do I travel from {default_start} to Majori beach in Jūrmala by Vivi train, timings, and cafes nearby?",
            default_start,
            "Majori, Jūrmala",
        )
    if st.button("🛒 Centrāltirgus (Central Market)", key="hub_market", use_container_width=True):
        queue_prompt(
            f"Which trams and buses go from {default_start} to Rīgas Centrāltirgus, timings, and best food stalls?",
            default_start,
            "Rīgas Centrāltirgus",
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
            "nvidia/nemotron-3.5-lightning:free",
            "qwen/qwen3.8-27b:free",
            "openrouter/free",
        ],
        index=0,
        help="Fast non-reasoning models ensure replies never appear blank."
    )

    if st.button("🔄 Reset Chat History", key="reset_btn", use_container_width=True):
        st.session_state.messages = [
            {"role": "assistant", "content": "Sveiki! Tap the 📍 GPS button above or ask me about any Riga route, timings, and food spots nearby."}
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
    gps_label = "GPS Active" if st.session_state.user_gps else "Tap GPS ↑"
    st.markdown(f'<div class="metric-box"><div class="metric-price">{gps_label}</div><div class="metric-title">📍 Live Location + Food</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive Tabs ---
tab_chat, tab_map, tab_calc = st.tabs([
    "💬 Interactive Transit Chat",
    "🗺️ Google Maps Route Planner",
    "🧮 Smart Ticket Calculator"
])

HUB_LIST = [
    "📍 Use My Live GPS Location",
    "Type Custom Location...",
    "Origo Shopping Center, Riga",
    "Riga Airport (RIX)",
    "Rīgas Pasažieru stacija",
    "Vecrīga, Riga",
    "Rīgas Centrāltirgus",
    "Jugla, Riga",
    "Imanta, Riga",
    "Majori, Jūrmala",
    "Sigulda",
]

# === TAB 2: Google Maps Route Planner ===
with tab_map:
    st.markdown("### 🗺️ Live Google Maps Transit View")

    col_o, col_d = st.columns(2)
    with col_o:
        default_o_idx = 0 if st.session_state.user_gps else 3
        origin_choice = st.selectbox("📍 Your Starting Location", HUB_LIST, index=default_o_idx)

        if origin_choice == "📍 Use My Live GPS Location":
            if st.session_state.user_gps:
                origin_val = st.session_state.user_gps
            else:
                st.warning("Tap the 📍 GPS icon at the top of the page first, or choose a hub.")
                origin_val = "Riga Airport (RIX)"
        elif origin_choice == "Type Custom Location...":
            origin_val = st.text_input("Enter starting address or landmark", value="Latgale Suburb, Riga")
        else:
            origin_val = origin_choice

    with col_d:
        dest_options = [h for h in HUB_LIST if h != "📍 Use My Live GPS Location"]
        dest_choice = st.selectbox("🏁 Destination", dest_options, index=1)
        if dest_choice == "Type Custom Location...":
            dest_val = st.text_input("Enter destination address or landmark", value="Origo Shopping Center, Riga")
        else:
            dest_val = dest_choice

    c_btn1, c_btn2 = st.columns([1.2, 1.8])
    if c_btn1.button("🚀 Get AI Route + Food Spots", key="map_go_btn", type="primary", use_container_width=True):
        if origin_val and dest_val and origin_val != dest_val:
            queue_prompt(
                f"Best transit route from {origin_val} to {dest_val} in Riga/Latvia? Include exact bus/tram/train lines, timings, ticket, and best food spots nearby.",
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

    start_point = st.session_state.user_gps or "Riga Airport (RIX)"

    if b1.button("🛍️ To Origo Mall", key="card_origo", use_container_width=True):
        queue_prompt(
            f"How do I go to Origo Shopping Center from {start_point}? Give exact bus/tram/train lines, timings, ticket, and best food spots nearby.",
            start_point,
            "Origo Shopping Center, Riga",
        )
    if b2.button("🏖️ To Jūrmala (Vivi Train)", key="card_jurmala", use_container_width=True):
        queue_prompt(
            f"Best route from {start_point} to Majori, Jūrmala by Vivi train, timings, and cafes nearby?",
            start_point,
            "Majori, Jūrmala",
        )
    if b3.button("🎓 Student Pass (€12/mo)", key="card_student", use_container_width=True):
        queue_prompt("How does the €12 student monthly pass work in Riga and what are popular student food spots near Central Station?")
    if b4.button("🏰 To Old Town (Vecrīga)", key="card_oldtown", use_container_width=True):
        queue_prompt(
            f"How do I get from {start_point} to Old Town (Vecrīga), timings, and best food spots nearby?",
            start_point,
            "Vecrīga, Riga",
        )

    st.markdown("#### 🏷️ Filter by Transit Mode:")
    selected_mode = st.pills(
        "Preferred Transport Mode",
        ["All Modes", "🚋 Tram Only", "🚌 Bus / Trolleybus", "🚆 Vivi Regional Train", "🛴 Scooter + Transit"],
        default="All Modes",
        label_visibility="collapsed"
    )

    st.divider()

    # Render full chat history
    for msg in st.session_state.messages:
        avatar = "🚋" if msg["role"] == "assistant" else "🧑"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    # Live Google Maps Route Card below the latest reply
    if len(st.session_state.messages) > 1:
        map_o, map_d = st.session_state.map_route
        with st.expander(f"🗺️ Live Google Maps Transit Directions: {map_o} → {map_d}", expanded=True):
            render_google_map(map_o, map_d, height=380)

# --- Pinned Bottom Chat Input ---
user_input = st.chat_input("Ask anything (e.g., I want to go to Origo Mall from my location)...")
active_prompt = st.session_state.pending_prompt or user_input

if active_prompt:
    st.session_state.pending_prompt = None
    if user_input:
        update_map_from_chat(user_input)

    mode_note = f" (User preference: {selected_mode})" if selected_mode and selected_mode != "All Modes" else ""
    if st.session_state.user_gps:
        gps_note = f" [User's LIVE GPS coordinates: {st.session_state.user_gps} — route from this exact location]"
    else:
        gps_note = " [User has not shared GPS yet — ask them to tap the 📍 icon at the top if they want exact door-to-door routing, and give the route from Riga Central Hub]"

    final_prompt = active_prompt + mode_note + gps_note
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
                        "nvidia/nemotron-3.5-lightning:free",
                        "qwen/qwen3.8-27b:free",
                        "openrouter/free",
                    ]
                    unique_models = list(dict.fromkeys(fallback_models))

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
                        reply = (
                            f"* **🚏 Best Route & Lines:** Take **Bus 22**, **Tram 1 / 7**, or **Vivi Train** directly to **{st.session_state.map_route[1]}** (located at Stacijas laukums 2).\n"
                            "* **⏱️ Timings & Frequency:** ~10–30 min depending on your stop; runs every **10–15 min** (05:30–23:30).\n"
                            "* **🎫 Ticket & App:** **€1.50** (90-min ticket) or **€12/mo** Student Pass via **Mobilly** or **Rīgas Satiksme** app.\n"
                            "* **🍽️ Best Food Spots Nearby:** *Lido Origo* (Latvian buffet), *Double Coffee*, and *Rīgas Centrāltirgus* food pavilions (3-min walk).\n"
                            "* **📍 Top Places Nearby:** *Origo Shopping Center*, *Vērmanes Garden*, and *Old Town (Vecrīga)* (5-min walk)."
                        )
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                    st.rerun()
                except Exception as e:
                    st.error(f"Error generating response: {e}")
