import os
import urllib.parse
import requests
import folium
from streamlit_folium import st_folium
import streamlit as st
from openai import OpenAI
from riga_transit_data import RIGA_TRANSIT_KNOWLEDGE

# --- Page Config ---
st.set_page_config(
    page_title="RigaCommute AI | Smart Urban Mobility",
    page_icon="🚋",
    layout="wide",
    initial_sidebar_state="expanded",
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
</style>
""", unsafe_allow_html=True)

# --- Verified Coordinates for Key Riga & Latvia Transit Hubs ---
HUB_COORDS = {
    "Riga Airport (RIX)": (56.9236, 23.9711),
    "Rīgas Pasažieru stacija (Central Station)": (56.9465, 24.1215),
    "Vecrīga (Old Town)": (56.9496, 24.1052),
    "Centrāltirgus (Central Market)": (56.9438, 24.1153),
    "Jugla": (56.9856, 24.2528),
    "Imanta": (56.9585, 24.0114),
    "Latgale Suburb (Maskavas forštate)": (56.9355, 24.1485),
    "Majori (Jūrmala)": (56.9736, 23.7963),
    "Sigulda": (57.1537, 24.8598),
    "Jelgava": (56.6511, 23.7214),
}

@st.cache_data(ttl=3600)
def geocode_place(place_name: str):
    """Look up coordinates from preset hubs or OpenStreetMap Nominatim (Latvia)."""
    if place_name in HUB_COORDS:
        return HUB_COORDS[place_name]
    try:
        url = "https://nominatim.openstreetmap.org/search"
        params = {"q": f"{place_name}, Latvia", "format": "json", "limit": 1}
        headers = {"User-Agent": "RigaCommuteAI/1.0"}
        res = requests.get(url, params=params, headers=headers, timeout=5)
        data = res.json()
        if data:
            return (float(data[0]["lat"]), float(data[0]["lon"]))
    except Exception:
        pass
    return None

@st.cache_data(ttl=3600)
def get_route_geometry(start_coords, end_coords):
    """Fetch street/corridor route polyline and distance from OSRM."""
    try:
        url = (
            f"https://router.project-osrm.org/route/v1/driving/"
            f"{start_coords[1]},{start_coords[0]};{end_coords[1]},{end_coords[0]}"
            f"?overview=full&geometries=geojson"
        )
        res = requests.get(url, timeout=5).json()
        if res.get("routes"):
            route = res["routes"][0]
            coords = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
            dist_km = round(route["distance"] / 1000, 1)
            return coords, dist_km
    except Exception:
        pass
    return [start_coords, end_coords], None

def build_route_map(origin_name: str, dest_name: str):
    """Create a dark-themed Folium map with origin/destination pins and route line."""
    start = geocode_place(origin_name)
    end = geocode_place(dest_name)
    if not start or not end:
        return None, None

    path_coords, dist_km = get_route_geometry(start, end)
    center_lat = (start[0] + end[0]) / 2
    center_lon = (start[1] + end[1]) / 2

    m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles="CartoDB dark_matter")

    folium.Marker(
        start,
        popup=f"<b>Start:</b> {origin_name}",
        tooltip=f"📍 Start: {origin_name}",
        icon=folium.Icon(color="green", icon="play", prefix="fa"),
    ).add_to(m)

    folium.Marker(
        end,
        popup=f"<b>Destination:</b> {dest_name}",
        tooltip=f"🏁 Destination: {dest_name}",
        icon=folium.Icon(color="red", icon="flag-checkered", prefix="fa"),
    ).add_to(m)

    folium.PolyLine(
        path_coords,
        color="#38bdf8",
        weight=5,
        opacity=0.9,
        tooltip=f"{origin_name} → {dest_name}",
    ).add_to(m)

    m.fit_bounds([start, end], padding=(40, 40))
    return m, dist_km

# --- System Prompt ---
SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, an authoritative, concise, and locally knowledgeable urban mobility assistant for Riga and Latvia.
Provide direct, practical advice without conversational filler.

Use the following verified local transit knowledge:
{RIGA_TRANSIT_KNOWLEDGE}

STRICT OUTPUT FORMAT:
Every route or transit recommendation MUST follow this exact 4-part structure using Markdown:

### 1. 🚏 Recommended Route
- Specify exact line numbers (e.g., Tram 1, Bus 22, Vivi Train) and transfer hubs.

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
            "content": "Sveiki! Tap any **Quick Action Card**, pick a hub on the left, or open the **🗺️ Live Route Map & Builder** tab to see your journey on a live Riga map."
        }
    ]
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "map_route" not in st.session_state:
    st.session_state.map_route = ("Riga Airport (RIX)", "Rīgas Pasažieru stacija (Central Station)")

def queue_prompt(prompt_text: str, origin: str = None, dest: str = None):
    st.session_state.pending_prompt = prompt_text
    if origin and dest:
        st.session_state.map_route = (origin, dest)

# --- Hero Header ---
st.markdown("""
<div class="hero-card">
    <div class="hero-title">🚋 RigaCommute AI</div>
    <div class="hero-sub">Next-Gen Multimodal Transit, Live Route Map & Smart Fare Navigator for Riga & Latvia</div>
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
    st.caption("Tap any destination to view its route & map:")

    if st.button("✈️ Riga Airport (RIX)", key="hub_rix", use_container_width=True):
        queue_prompt(
            "How do I get between Riga Airport (RIX) and Riga Central Station? Give exact bus lines, times, and ticket rules.",
            "Riga Airport (RIX)",
            "Rīgas Pasažieru stacija (Central Station)",
        )
    if st.button("🏰 Vecrīga (Old Town)", key="hub_oldtown", use_container_width=True):
        queue_prompt(
            "Best transit or walking routes from Central Station to Old Town (Vecrīga)?",
            "Rīgas Pasažieru stacija (Central Station)",
            "Vecrīga (Old Town)",
        )
    if st.button("🏖️ Jūrmala (Majori Beach)", key="hub_jurmala", use_container_width=True):
        queue_prompt(
            "How do I travel from Riga Central Station to Majori beach in Jūrmala by Vivi train?",
            "Rīgas Pasažieru stacija (Central Station)",
            "Majori (Jūrmala)",
        )
    if st.button("🌲 Sigulda (Gauja Valley)", key="hub_sigulda", use_container_width=True):
        queue_prompt(
            "How do I get from Riga to Sigulda by Vivi train, and what does the ticket cost?",
            "Rīgas Pasažieru stacija (Central Station)",
            "Sigulda",
        )
    if st.button("🛒 Centrāltirgus (Central Market)", key="hub_market", use_container_width=True):
        queue_prompt(
            "Which trams and buses stop at Centrāltirgus and how do transfers work?",
            "Riga Airport (RIX)",
            "Centrāltirgus (Central Market)",
        )

    st.divider()
    st.markdown("### ⚙️ Settings")
    api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        api_key = st.text_input("OpenRouter API Key", type="password")
    else:
        st.success("🟢 Live AI & Map Engine Ready")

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
    st.markdown('<div class="metric-box"><div class="metric-price">Live Map</div><div class="metric-title">🗺️ Interactive Route Pins</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive Tabs ---
tab_chat, tab_map, tab_calc = st.tabs([
    "💬 Interactive Transit Chat",
    "🗺️ Live Route Map & Builder",
    "🧮 Smart Ticket Calculator"
])

HUB_LIST = list(HUB_COORDS.keys())

# === TAB 2: Live Route Map & Custom Location Builder ===
with tab_map:
    st.markdown("### 🗺️ Interactive Riga & Latvia Route Map")
    st.caption("Choose a preset hub or type any custom address/landmark in Riga to visualize the route.")

    col_o, col_d = st.columns(2)
    with col_o:
        origin_choice = st.selectbox("📍 Your Starting Location", ["Custom Location..."] + HUB_LIST, index=1)
        if origin_choice == "Custom Location...":
            origin_val = st.text_input("Enter starting street or landmark", value="Latgale Suburb, Riga")
        else:
            origin_val = origin_choice

    with col_d:
        dest_choice = st.selectbox("🏁 Destination", ["Custom Location..."] + HUB_LIST, index=3)
        if dest_choice == "Custom Location...":
            dest_val = st.text_input("Enter destination street or landmark", value="Arena Riga")
        else:
            dest_val = dest_choice

    c_btn1, c_btn2 = st.columns([1.2, 1.8])
    if c_btn1.button("🗺️ Show Route on Map & Ask AI", key="map_go_btn", type="primary", use_container_width=True):
        if origin_val and dest_val and origin_val != dest_val:
            queue_prompt(
                f"Plan the best transit route from {origin_val} to {dest_val} in Riga/Latvia. "
                "Follow the strict 4-part schema with exact bus/tram/train lines, duration, fare, and app to use.",
                origin_val,
                dest_val,
            )
            st.success("✅ Map updated below! Switch to **💬 Interactive Transit Chat** to read the step-by-step transit instructions.")
        else:
            st.warning("Please enter two different locations.")

    gmaps_url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={urllib.parse.quote(origin_val + ', Latvia')}"
        f"&destination={urllib.parse.quote(dest_val + ', Latvia')}"
        "&travelmode=transit"
    )
    c_btn2.link_button("📲 Open Live Turn-by-Turn Transit in Google Maps", gmaps_url, use_container_width=True)

    active_o, active_d = (origin_val, dest_val) if (origin_val and dest_val) else st.session_state.map_route
    route_map, distance_km = build_route_map(active_o, active_d)
    if route_map:
        if distance_km:
            st.info(f"📏 **Route Corridor:** {active_o} ➔ {active_d}  |  **Estimated Distance:** {distance_km} km")
        st_folium(route_map, width=None, height=440, returned_objects=[])
    else:
        st.warning("Could not pinpoint one of those addresses on OpenStreetMap—try adding a nearby Riga street or selecting a hub.")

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
            "How do I get from Riga Airport (RIX) to the city center?",
            "Riga Airport (RIX)",
            "Rīgas Pasažieru stacija (Central Station)",
        )
    if b2.button("🏖️ Riga → Jūrmala (Vivi Train)", key="card_jurmala", use_container_width=True):
        queue_prompt(
            "Best way to travel from Riga Central Station to Majori, Jūrmala?",
            "Rīgas Pasažieru stacija (Central Station)",
            "Majori (Jūrmala)",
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

    user_input = st.chat_input("Ask anything (e.g., How do I get from Latgale Suburb to Old Town?)...")
    active_prompt = st.session_state.pending_prompt or user_input

    if active_prompt:
        st.session_state.pending_prompt = None
        mode_note = f" (User preference: {selected_mode})" if selected_mode and selected_mode != "All Modes" else ""
        final_prompt = active_prompt + mode_note

        st.session_state.messages.append({"role": "user", "content": active_prompt})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(active_prompt)

        if not api_key:
            st.error("Please add your OpenRouter API key in Streamlit Secrets.")
        else:
            with st.chat_message("assistant", avatar="🚋"):
                with st.spinner("Finding the best Riga route..."):
                    try:
                        client = OpenAI(
                            base_url="https://openrouter.ai/api/v1",
                            api_key=api_key,
                        )
                        response = client.chat.completions.create(
                            model="openrouter/free",
                            messages=[
                                {"role": "system", "content": SYSTEM_INSTRUCTION},
                                {"role": "user", "content": final_prompt},
                            ],
                            temperature=0.2,
                        )
                        reply = response.choices[0].message.content
                        st.markdown(reply)
                        st.session_state.messages.append({"role": "assistant", "content": reply})

                        map_o, map_d = st.session_state.map_route
                        chat_map, chat_dist = build_route_map(map_o, map_d)
                        if chat_map:
                            with st.expander(f"🗺️ View Interactive Route Map: {map_o} → {map_d} ({chat_dist} km)", expanded=True):
                                st_folium(chat_map, width=None, height=320, returned_objects=[], key=f"chat_map_{len(st.session_state.messages)}")
                    except Exception as e:
                        st.error(f"Error generating response: {e}")
