import json
import os
import time
import urllib.parse
import requests
import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI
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
def get_live_route_status(route_number: str) -> dict:
    """Fetches real-time active vehicles from Rīgas Satiksme live GPS feed."""
    try:
        resp = requests.get(GPS_URL, timeout=4)
        resp.raise_for_status()
        clean_route = "".join(ch for ch in str(route_number) if ch.isdigit())
        matches = []
        for line in resp.text.strip().splitlines():
            parts = line.split(",")
            if len(parts) >= 7:
                t_type, r_num, lon, lat, speed, _, vid = parts[:7]
                if clean_route and r_num.strip() == clean_route:
                    matches.append({
                        "type": {"1": "Trolleybus", "2": "Bus", "3": "Tram"}.get(t_type, "Transit"),
                        "route": r_num.strip(),
                        "speed_kmh": speed,
                        "vehicle_id": vid,
                    })
        return {
            "status": "live",
            "checked_at_unix": int(time.time()),
            "route_queried": route_number,
            "active_vehicles_running_now": len(matches),
            "sample_vehicles": matches[:5],
        }
    except Exception as e:
        return {"status": "unavailable", "reason": str(e)}

# --- Cached OpenRouter Client ---
@st.cache_resource
def get_openrouter_client(key: str):
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=key,
    )

# --- Live Tool Definition for OpenRouter ---
LIVE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_live_route_status",
            "description": "Check how many live buses, trams, or trolleybuses are currently running on a Riga route right now.",
            "parameters": {
                "type": "object",
                "properties": {
                    "route_number": {
                        "type": "string",
                        "description": "Route number only, e.g. '22', '1', '3', '15'",
                    }
                },
                "required": ["route_number"],
            },
        },
    }
]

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

# --- Isolated Google Maps Embed Helper (Prevents Full-Page Reload Lag) ---
@st.fragment
def render_google_map(origin_name: str, dest_name: str, height: int = 450):
    """Embeds an authentic Google Maps transit route directly inside Streamlit."""
    saddr = urllib.parse.quote(f"{origin_name}, Latvia")
    daddr = urllib.parse.quote(f"{dest_name}, Latvia")
    embed_url = f"https://maps.google.com/maps?saddr={saddr}&daddr={daddr}&dirflg=r&output=embed"
    components.iframe(embed_url, height=height, scrolling=False)

# --- System Prompt ---
SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, an authoritative, concise, and locally knowledgeable urban mobility assistant for Riga and Latvia.
Provide direct, practical advice without conversational filler.

Use the following verified local fare & hub reference:
{RIGA_TRANSIT_KNOWLEDGE}

LIVE DATA RULE:
- Whenever a user asks about a specific Rīgas Satiksme bus, tram, or trolleybus route (e.g., Bus 22, Tram 1, Bus 3), ALWAYS call `get_live_route_status` first to report how many live vehicles are currently running on GPS right now.
- Never invent live departure times or delays if the live feed returns 0 vehicles or unavailable.

STRICT OUTPUT FORMAT:
Every route or transit recommendation MUST follow this exact 4-part structure using Markdown:

### 1. 🚏 Recommended Route
- Specify exact line numbers (e.g., Tram 1, Bus 22, Vivi Train), transfer hubs, and live active vehicle count if checked.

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
            "content": "Sveiki! Tap any **Quick Action Card**, pick a hub on the left, or open the **🗺️ Google Maps Route Planner** tab to see real Google Maps transit directions."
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
    <div class="hero-sub">Next-Gen Multimodal Transit, Live Google Maps & Smart Fare Navigator for Riga & Latvia</div>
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

    if st.button("✈️ Riga Airport (RIX)", key="hub_rix", use_container_width=True):
        queue_prompt(
            "How do I get between Riga Airport (RIX) and Riga Central Station? Check live Bus 22 status and give ticket rules.",
            "Riga Airport (RIX)",
            "Rīgas Pasažieru stacija",
        )
    if st.button("🏰 Vecrīga (Old Town)", key="hub_oldtown", use_container_width=True):
        queue_prompt(
            "Best transit or walking routes from Central Station to Old Town (Vecrīga)? Check live Tram 1 or Bus 3 status.",
            "Rīgas Pasažieru stacija",
            "Vecrīga, Riga",
        )
    if st.button("🏖️ Jūrmala (Majori Beach)", key="hub_jurmala", use_container_width=True):
        queue_prompt(
            "How do I travel from Riga Central Station to Majori beach in Jūrmala by Vivi train?",
            "Rīgas Pasažieru stacija",
            "Majori, Jūrmala",
        )
    if st.button("🌲 Sigulda (Gauja Valley)", key="hub_sigulda", use_container_width=True):
        queue_prompt(
            "How do I get from Riga to Sigulda by Vivi train, and what does the ticket cost?",
            "Rīgas Pasažieru stacija",
            "Sigulda",
        )
    if st.button("🛒 Centrāltirgus (Central Market)", key="hub_market", use_container_width=True):
        queue_prompt(
            "Which trams and buses stop at Centrāltirgus and how do transfers work?",
            "Riga Airport (RIX)",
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
        "AI Speed Mode",
        [
            "google/gemma-4-26b-a4b-it:free",
            "nvidia/nemotron-3.5-lightning:free",
            "openrouter/free",
            "openai/gpt-4o-mini",
        ],
        index=0,
        help="Free fast models with live GPS tool calling support."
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
    st.markdown('<div class="metric-box"><div class="metric-price">Live GPS</div><div class="metric-title">🗺️ Rīgas Satiksme + Maps</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive Tabs ---
tab_chat, tab_map, tab_calc = st.tabs([
    "💬 Interactive Transit Chat",
    "🗺️ Google Maps Route Planner",
    "🧮 Smart Ticket Calculator"
])

HUB_LIST = [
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

# === TAB 2: Original Google Maps Route Planner ===
with tab_map:
    st.markdown("### 🗺️ Live Google Maps Transit View")
    st.caption("Select any hub or enter your exact street/landmark in Riga to see real Google Maps transit routes.")

    col_o, col_d = st.columns(2)
    with col_o:
        origin_choice = st.selectbox("📍 Your Starting Location", ["Type Custom Location..."] + HUB_LIST, index=1)
        if origin_choice == "Type Custom Location...":
            origin_val = st.text_input("Enter starting address or landmark", value="Latgale Suburb, Riga")
        else:
            origin_val = origin_choice

    with col_d:
        dest_choice = st.selectbox("🏁 Destination", ["Type Custom Location..."] + HUB_LIST, index=3)
        if dest_choice == "Type Custom Location...":
            dest_val = st.text_input("Enter destination address or landmark", value="Arena Riga")
        else:
            dest_val = dest_choice

    c_btn1, c_btn2 = st.columns([1.2, 1.8])
    if c_btn1.button("🚀 Get AI Route + Update Map", key="map_go_btn", type="primary", use_container_width=True):
        if origin_val and dest_val and origin_val != dest_val:
            queue_prompt(
                f"Plan the best transit route from {origin_val} to {dest_val} in Riga/Latvia. "
                "Follow the strict 4-part schema with exact bus/tram/train lines, duration, fare, and app to use.",
                origin_val,
                dest_val,
            )
            st.success("✅ Route queued! Switch to **💬 Interactive Transit Chat** for the 4-part breakdown, or view the live Google Map below.")
        else:
            st.warning("Please enter two different locations.")

    full_gmaps_url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={urllib.parse.quote(origin_val + ', Latvia')}"
        f"&destination={urllib.parse.quote(dest_val + ', Latvia')}"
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
            "How do I get from Riga Airport (RIX) to the city center? Check live Bus 22 GPS vehicles right now.",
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

    user_input = st.chat_input("Ask anything (e.g., How many Bus 22 vehicles are running right now?)...")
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
                try:
                    client = get_openrouter_client(api_key)
                    api_messages = [
                        {"role": "system", "content": SYSTEM_INSTRUCTION},
                        {"role": "user", "content": final_prompt},
                    ]

                    # Step 1: Check if live Rīgas Satiksme GPS data is needed
                    if model_choice != "openrouter/free":
                        first_resp = client.chat.completions.create(
                            model=model_choice,
                            messages=api_messages,
                            tools=LIVE_TOOLS,
                            tool_choice="auto",
                            temperature=0.1,
                        )
                        assistant_msg = first_resp.choices[0].message

                        if assistant_msg.tool_calls:
                            api_messages.append(assistant_msg)
                            for tc in assistant_msg.tool_calls:
                                args = json.loads(tc.function.arguments)
                                live_info = get_live_route_status(args.get("route_number", ""))
                                api_messages.append({
                                    "role": "tool",
                                    "tool_call_id": tc.id,
                                    "content": json.dumps(live_info),
                                })

                    # Step 2: Stream final 4-part response immediately
                    stream = client.chat.completions.create(
                        model=model_choice,
                        messages=api_messages,
                        stream=True,
                        temperature=0.2,
                    )
                    reply = st.write_stream(stream)
                    st.session_state.messages.append({"role": "assistant", "content": reply})

                    # Embed real Google Maps route right below the AI reply
                    map_o, map_d = st.session_state.map_route
                    with st.expander(f"🗺️ View Live Google Maps Route: {map_o} → {map_d}", expanded=True):
                        render_google_map(map_o, map_d, height=360)
                except Exception as e:
                    st.error(f"Error generating response: {e}")
