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
        return "LIVE GPS STATUS: Rīgas Satiksme live GPS feed is temporarily unreachable."

    mentioned_routes = set(re.findall(r"\b(?:bus|tram|trolleybus|route|line)?\s*(\d{1,2}[a-zA-Z]?)\b", user_text, re.IGNORECASE))
    route_hits = []
    for r in mentioned_routes:
        matches = [v for v in vehicles if v["route"].lower() == r.lower()]
        if matches:
            v_types = sorted(set(m["type"] for m in matches))
            route_hits.append(f"- Route {r} ({'/'.join(v_types)}): {len(matches)} vehicles actively running on GPS right now.")

    summary = [
        f"LIVE RĪGAS SATIKSME GPS TELEMETRY (checked at {time.strftime('%H:%M:%S')}):",
        f"- Total active vehicles across Riga right now: {len(vehicles)}",
    ]
    if route_hits:
        summary.extend(route_hits)
    else:
        summary.append("- No specific route number detected in query; use verified Riga hub lines and note live network is active.")
    return "\n".join(summary)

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
        padding: 1.8rem 2rem;
        border-radius: 20px;
        color: #ffffff;
        margin-bottom: 1.2rem;
        border: 1px solid rgba(255, 255, 255, 0.18);
        box-shadow: 0 12px 35px rgba(190, 18, 60, 0.35);
    }
    .hero-title {
        font-size: 2.2rem;
        font-weight: 900;
        margin: 0;
        letter-spacing: -0.6px;
        text-shadow: 0 2px 10px rgba(0,0,0,0.3);
    }
    .hero-sub {
        font-size: 1.02rem;
        margin-top: 0.35rem;
        color: #f1f5f9;
        opacity: 0.95;
    }
    .pill-container {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 12px;
    }
    .mode-pill {
        padding: 5px 13px;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 700;
        box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }
    .pill-tram { background: linear-gradient(90deg, #ef4444, #dc2626); color: white; }
    .pill-bus { background: linear-gradient(90deg, #3b82f6, #1d4ed8); color: white; }
    .pill-train { background: linear-gradient(90deg, #f59e0b, #d97706); color: #0f172a; }
    .pill-scooter { background: linear-gradient(90deg, #10b981, #059669); color: #0f172a; }

    .metric-box {
        background: linear-gradient(145deg, #162038, #0f172a);
        border: 1px solid rgba(56, 189, 248, 0.3);
        border-radius: 16px;
        padding: 1rem;
        text-align: center;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.3);
        transition: all 0.25s ease;
    }
    .metric-box:hover {
        transform: translateY(-3px);
        border-color: #ff3b5c;
        box-shadow: 0 10px 25px rgba(255, 59, 92, 0.28);
    }
    .metric-price {
        font-size: 1.5rem;
        font-weight: 900;
        background: linear-gradient(90deg, #38bdf8, #34d399);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .metric-title {
        font-size: 0.82rem;
        color: #cbd5e1;
        margin-top: 4px;
        font-weight: 600;
    }
    div.stButton > button {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        color: #f8fafc;
        border: 1px solid rgba(56, 189, 248, 0.45);
        border-radius: 14px;
        padding: 0.6rem 0.9rem;
        font-weight: 700;
        font-size: 0.9rem;
        box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
        transition: all 0.2s ease;
    }
    div.stButton > button:hover {
        background: linear-gradient(135deg, #e11d48 0%, #be123c 100%);
        border-color: #fda4af;
        color: #ffffff;
        transform: translateY(-2px);
        box-shadow: 0 8px 20px rgba(225, 29, 72, 0.45);
    }
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #ff3b5c 0%, #e11d48 100%);
        border: none;
        color: white;
        box-shadow: 0 6px 20px rgba(255, 59, 92, 0.45);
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

# --- Smart Google Maps Embed Helper (Supports Exact GPS Coordinates & Place Names) ---
def format_gmaps_param(location_str: str) -> str:
    """Formats either 'lat,lon' coordinates or a named Riga place for Google Maps."""
    if re.match(r"^-?\d+\.\d+,\s*-?\d+\.\d+$", location_str.strip()):
        return urllib.parse.quote(location_str.strip())
    return urllib.parse.quote(f"{location_str.strip()}, Latvia")

@st.fragment
def render_google_map(origin_name: str, dest_name: str, height: int = 450):
    saddr = format_gmaps_param(origin_name)
    daddr = format_gmaps_param(dest_name)
    embed_url = f"https://maps.google.com/maps?saddr={saddr}&daddr={daddr}&dirflg=r&output=embed"
    components.iframe(embed_url, height=height, scrolling=False)

# --- Base System Prompt ---
BASE_SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, an authoritative, concise, and locally knowledgeable urban mobility assistant for Riga and Latvia.
Provide direct, practical advice without conversational filler.

Verified local fare & hub reference:
{RIGA_TRANSIT_KNOWLEDGE}

STRICT OUTPUT FORMAT:
Every route or transit recommendation MUST follow this exact 4-part structure using Markdown:

### 1. 🚏 Recommended Route
- Specify exact line numbers (e.g., Tram 1, Bus 22, Vivi Train), transfer hubs, and the exact live GPS active vehicle count provided in the LIVE TELEMETRY block. If the user provided GPS coordinates, identify the nearest major Riga stop/area and recommend the best line from there.

### 2. ⏱️ Duration & Frequency
- Provide estimated travel time and typical departure intervals.

### 3. 🎫 Ticketing & Payment
- State exact ticket price, pass options (mentioning the €12 student pass or €1.50 90-min ticket when relevant), and which app to use (Mobilly, Rīgas Satiksme, or Vivi).

### 4. 💡 Local Pro-Tip
- Give one high-value local tip (e.g., re-validating on transfers, train zone boundaries, or avoiding conductor surcharges).
"""

# --- Session State ---
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Sveiki! Tap any **Quick Action Card**, pick a hub on the left, or open the **🗺️ Google Maps Route Planner** tab to detect your live GPS location."
        }
    ]
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "map_route" not in st.session_state:
    st.session_state.map_route = ("Riga Airport (RIX)", "Rīgas Pasažieru stacija (Central Station)")
if "user_gps" not in st.session_state:
    st.session_state.user_gps = None  # Stores "lat,lon" string once detected

def queue_prompt(prompt_text: str, origin: str = None, dest: str = None):
    st.session_state.pending_prompt = prompt_text
    if origin and dest:
        st.session_state.map_route = (origin, dest)

# --- Hero Header ---
st.markdown("""
<div class="hero-card">
    <div class="hero-title">🚋 RigaCommute AI</div>
    <div class="hero-sub">Next-Gen Multimodal Transit, Auto-GPS Google Maps & Smart Fare Navigator for Riga & Latvia</div>
    <div class="pill-container">
        <span class="mode-pill pill-tram">🚋 Rīgas Satiksme Trams</span>
        <span class="mode-pill pill-bus">🚌 City Buses & Trolleybuses</span>
        <span class="mode-pill pill-train">🚆 Vivi Regional Trains</span>
        <span class="mode-pill pill-scooter">🛴 Bolt & Tuul Scooters</span>
    </div>
</div>
""", unsafe_allow_html=True)

# --- Sidebar with Clickable Hub Buttons ---
with st.sidebar:
    st.markdown("## 🧭 Explore Riga Hubs")
    st.caption("Tap any destination to view its route & Google Map:")

    default_start = st.session_state.user_gps if st.session_state.user_gps else "Rīgas Pasažieru stacija"

    if st.button("✈️ Riga Airport (RIX)", key="hub_rix", use_container_width=True):
        origin_hub = st.session_state.user_gps or "Riga Airport (RIX)"
        dest_hub = "Riga Airport (RIX)" if st.session_state.user_gps else "Rīgas Pasažieru stacija"
        queue_prompt(
            f"How do I get from {origin_hub} to {dest_hub}? Give live Bus 22 status and ticket rules.",
            origin_hub,
            dest_hub,
        )
    if st.button("🏰 Vecrīga (Old Town)", key="hub_oldtown", use_container_width=True):
        queue_prompt(
            f"Best transit or walking routes from {default_start} to Old Town (Vecrīga) using Tram 1 or Bus 3?",
            default_start,
            "Vecrīga, Riga",
        )
    if st.button("🏖️ Jūrmala (Majori Beach)", key="hub_jurmala", use_container_width=True):
        queue_prompt(
            f"How do I travel from {default_start} to Majori beach in Jūrmala by Vivi train?",
            default_start,
            "Majori, Jūrmala",
        )
    if st.button("🌲 Sigulda (Gauja Valley)", key="hub_sigulda", use_container_width=True):
        queue_prompt(
            f"How do I get from {default_start} to Sigulda by Vivi train, and what does the ticket cost?",
            default_start,
            "Sigulda",
        )
    if st.button("🛒 Centrāltirgus (Central Market)", key="hub_market", use_container_width=True):
        queue_prompt(
            f"Best transit route from {default_start} to Rīgas Centrāltirgus and how do transfers work?",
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
        "AI Model (Auto-Fallback Active)",
        [
            "openrouter/free",
            "nvidia/nemotron-3.5-lightning:free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "qwen/qwen3.8-27b:free",
        ],
        index=0,
        help="Automatically falls back to backup free models if any provider is busy."
    )

    if st.button("🔄 Reset Chat History", key="reset_btn", use_container_width=True):
        st.session_state.messages = [
            {"role": "assistant", "content": "Sveiki! Tap any colorful route card or ask me anything about Riga buses, trams, and Vivi trains."}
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
    st.markdown('<div class="metric-box"><div class="metric-price">Auto-GPS</div><div class="metric-title">📍 Live Location + Maps</div></div>', unsafe_allow_html=True)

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
    "Riga Airport (RIX)",
    "Rīgas Pasažieru stacija",
    "Vecrīga, Riga",
    "Rīgas Centrāltirgus",
    "Jugla, Riga",
    "Imanta, Riga",
    "Latgale Suburb, Riga",
    "Majori, Jūrmala",
    "Sigulda",
    "Jelgava",
]

# === TAB 2: Google Maps Route Planner with Auto-Location ===
with tab_map:
    st.markdown("### 🗺️ Live Google Maps Transit View")
    st.caption("Click the location target button below to auto-detect your current GPS position as your starting point.")

    col_gps_btn, col_gps_status = st.columns([1, 3])
    with col_gps_btn:
        loc_data = streamlit_geolocation()
    with col_gps_status:
        if loc_data and loc_data.get("latitude") is not None and loc_data.get("longitude") is not None:
            lat_val = round(loc_data["latitude"], 6)
            lon_val = round(loc_data["longitude"], 6)
            st.session_state.user_gps = f"{lat_val},{lon_val}"
            st.success(f"📍 Live Location Detected: **{lat_val}, {lon_val}** (Accuracy: ~{round(loc_data.get('accuracy', 0))}m)")
        elif st.session_state.user_gps:
            st.info(f"📍 Using Saved Live GPS: **{st.session_state.user_gps}**")
        else:
            st.info("👆 Click the **location icon** on the left to detect where you are right now.")

    col_o, col_d = st.columns(2)
    with col_o:
        default_o_idx = 0 if st.session_state.user_gps else 3
        origin_choice = st.selectbox("📍 Your Starting Location", HUB_LIST, index=default_o_idx)

        if origin_choice == "📍 Use My Live GPS Location":
            if st.session_state.user_gps:
                origin_val = st.session_state.user_gps
            else:
                st.warning("Click the location button above first, or pick a hub below.")
                origin_val = "Rīgas Pasažieru stacija"
        elif origin_choice == "Type Custom Location...":
            origin_val = st.text_input("Enter starting address or landmark", value="Latgale Suburb, Riga")
        else:
            origin_val = origin_choice

    with col_d:
        dest_options = [h for h in HUB_LIST if h != "📍 Use My Live GPS Location"]
        dest_choice = st.selectbox("🏁 Destination", dest_options, index=3)
        if dest_choice == "Type Custom Location...":
            dest_val = st.text_input("Enter destination address or landmark", value="Arena Riga")
        else:
            dest_val = dest_choice

    c_btn1, c_btn2 = st.columns([1.2, 1.8])
    if c_btn1.button("🚀 Get AI Route + Update Map", key="map_go_btn", type="primary", use_container_width=True):
        if origin_val and dest_val and origin_val != dest_val:
            queue_prompt(
                f"Plan the best transit route from my current location ({origin_val}) to {dest_val} in Riga/Latvia. "
                "Follow the strict 4-part schema with exact bus/tram/train lines, duration, fare, and app to use.",
                origin_val,
                dest_val,
            )
            st.success("✅ Route queued! Switch to **💬 Interactive Transit Chat** for the 4-part breakdown, or view the live Google Map below.")
        else:
            st.warning("Please choose a destination different from your starting location.")

    full_gmaps_url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={format_gmaps_param(origin_val)}"
        f"&destination={format_gmaps_param(dest_val)}"
        "&travelmode=transit"
    )
    c_btn2.link_button("📲 Open Full Screen in Google Maps App", full_gmaps_url, use_container_width=True)

    st.write("")
    if origin_val and dest_val:
        render_google_map(origin_val, dest_val, height=480)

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

    if b1.button("✈️ Airport → Center (Bus 22)", key="card_rix", use_container_width=True):
        queue_prompt(
            "How do I get from Riga Airport (RIX) to the city center on Bus 22? Include live Bus 22 vehicle count.",
            "Riga Airport (RIX)",
            "Rīgas Pasažieru stacija",
        )
    if b2.button("🏖️ Riga → Jūrmala (Vivi Train)", key="card_jurmala", use_container_width=True):
        queue_prompt(
            "Best way to travel from Riga Central Station to Majori, Jūrmala?",
            "Rīgas Pasažieru stacija",
            "Majori, Jūrmala",
        )
    if b3.button("🎓 Student Pass (€12/mo)", key="card_student", use_container_width=True):
        queue_prompt("How does the €12 student monthly pass work in Riga?")
    if b4.button("🎫 90-Min Ticket (€1.50)", key="card_90min", use_container_width=True):
        queue_prompt("Explain the €1.50 90-minute ticket rules and transfers.")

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

    user_input = st.chat_input("Ask anything (e.g., How do I get from my location to Old Town?)...")
    active_prompt = st.session_state.pending_prompt or user_input

    if active_prompt:
        st.session_state.pending_prompt = None
        mode_note = f" (User preference: {selected_mode})" if selected_mode and selected_mode != "All Modes" else ""
        gps_note = f" [User's current live GPS coordinates: {st.session_state.user_gps}]" if st.session_state.user_gps else ""
        final_prompt = active_prompt + mode_note + gps_note

        st.session_state.messages.append({"role": "user", "content": active_prompt})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(active_prompt)

        if not api_key:
            st.error("Please add your OpenRouter API key in Streamlit Secrets.")
        else:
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
                    )
                    reply = st.write_stream(stream)
                    st.session_state.messages.append({"role": "assistant", "content": reply})

                    map_o, map_d = st.session_state.map_route
                    with st.expander(f"🗺️ View Live Google Maps Route: {map_o} → {map_d}", expanded=True):
                        render_google_map(map_o, map_d, height=360)
                except Exception as e:
                    st.error(f"Error generating response: {e}")
