import os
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

# --- Eye-Catching Custom CSS (Riga Crimson, Baltic Cyan & Amber Glow) ---
st.markdown("""
<style>
    /* Global App Gradient Background */
    .stApp {
        background: radial-gradient(circle at top right, #1e1b4b 0%, #0b1120 45%, #070b14 100%);
    }

    /* Animated Gradient Hero Banner */
    .hero-card {
        background: linear-gradient(125deg, #be123c 0%, #881337 35%, #0e7490 85%, #06b6d4 100%);
        padding: 2rem 2.2rem;
        border-radius: 20px;
        color: #ffffff;
        margin-bottom: 1.4rem;
        border: 1px solid rgba(255, 255, 255, 0.18);
        box-shadow: 0 12px 35px rgba(190, 18, 60, 0.35);
    }
    .hero-title {
        font-size: 2.3rem;
        font-weight: 900;
        margin: 0;
        letter-spacing: -0.6px;
        text-shadow: 0 2px 10px rgba(0,0,0,0.3);
    }
    .hero-sub {
        font-size: 1.05rem;
        margin-top: 0.4rem;
        color: #f1f5f9;
        opacity: 0.95;
    }

    /* Glowing Mode Pills */
    .pill-container {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 14px;
    }
    .mode-pill {
        padding: 6px 14px;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 700;
        letter-spacing: 0.2px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }
    .pill-tram { background: linear-gradient(90deg, #ef4444, #dc2626); color: white; }
    .pill-bus { background: linear-gradient(90deg, #3b82f6, #1d4ed8); color: white; }
    .pill-train { background: linear-gradient(90deg, #f59e0b, #d97706); color: #0f172a; }
    .pill-scooter { background: linear-gradient(90deg, #10b981, #059669); color: #0f172a; }

    /* Interactive Fare Metric Cards */
    .metric-box {
        background: linear-gradient(145deg, #162038, #0f172a);
        border: 1px solid rgba(56, 189, 248, 0.3);
        border-radius: 16px;
        padding: 1.1rem;
        text-align: center;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.3);
        transition: all 0.25s ease;
    }
    .metric-box:hover {
        transform: translateY(-4px);
        border-color: #ff3b5c;
        box-shadow: 0 10px 25px rgba(255, 59, 92, 0.28);
    }
    .metric-price {
        font-size: 1.6rem;
        font-weight: 900;
        background: linear-gradient(90deg, #38bdf8, #34d399);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .metric-title {
        font-size: 0.85rem;
        color: #cbd5e1;
        margin-top: 4px;
        font-weight: 600;
    }

    /* Vibrant Clickable Action Buttons */
    div.stButton > button {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        color: #f8fafc;
        border: 1px solid rgba(56, 189, 248, 0.45);
        border-radius: 14px;
        padding: 0.65rem 1rem;
        font-weight: 700;
        font-size: 0.92rem;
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

    /* Primary Button Override */
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #ff3b5c 0%, #e11d48 100%);
        border: none;
        color: white;
        box-shadow: 0 6px 20px rgba(255, 59, 92, 0.45);
    }
    div.stButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #fb7185 0%, #f43f5e 100%);
        transform: scale(1.02);
    }

    /* Chat Message Styling */
    [data-testid="stChatMessage"] {
        background-color: rgba(19, 28, 49, 0.88);
        border: 1px solid rgba(148, 163, 184, 0.18);
        border-radius: 16px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.2);
    }
</style>
""", unsafe_allow_html=True)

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

# --- Hero Header ---
st.markdown("""
<div class="hero-card">
    <div class="hero-title">🚋 RigaCommute AI</div>
    <div class="hero-sub">Next-Gen Multimodal Transit & Smart Fare Navigator for Riga & Latvia</div>
    <div class="pill-container">
        <span class="mode-pill pill-tram">🚋 Rīgas Satiksme Trams</span>
        <span class="mode-pill pill-bus">🚌 City Buses & Trolleybuses</span>
        <span class="mode-pill pill-train">🚆 Vivi Regional Trains</span>
        <span class="mode-pill pill-scooter">🛴 Bolt & Tuul Scooters</span>
    </div>
</div>
""", unsafe_allow_html=True)

# --- Sidebar with Clickable Popular Hubs ---
with st.sidebar:
    st.markdown("## 🧭 Explore Riga Hubs")
    st.caption("Tap any destination below for instant directions:")

    hub_prompt = None
    if st.button("✈️ Riga Airport (RIX)", use_container_width=True):
        hub_prompt = "How do I get between Riga Airport (RIX) and Riga Central Station? Give exact bus lines, times, and ticket rules."
    if st.button("🏰 Vecrīga (Old Town)", use_container_width=True):
        hub_prompt = "Best transit or walking routes from Central Station to Old Town (Vecrīga)?"
    if st.button("🏖️ Jūrmala (Majori Beach)", use_container_width=True):
        hub_prompt = "How do I travel from Riga Central Station to Majori beach in Jūrmala by Vivi train?"
    if st.button("🌲 Sigulda (Gauja Valley)", use_container_width=True):
        hub_prompt = "How do I get from Riga to Sigulda by Vivi train, and what does the ticket cost?"
    if st.button("🛒 Centrāltirgus (Central Market)", use_container_width=True):
        hub_prompt = "Which trams and buses stop at Centrāltirgus and how do transfers work?"

    st.divider()
    st.markdown("### ⚙️ Settings")
    api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        api_key = st.text_input("OpenRouter API Key", type="password")
    else:
        st.success("🟢 Live AI Engine Connected")

    if st.button("🔄 Reset Chat History", use_container_width=True):
        st.session_state.messages = [
            {"role": "assistant", "content": "Sveiki! Tap any colorful route card or ask me anything about Riga buses, trams, and Vivi trains."}
        ]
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
    st.markdown('<div class="metric-box"><div class="metric-price">100%</div><div class="metric-title">🛡️ Verified Local Rules</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive Tabs ---
tab_chat, tab_builder, tab_calc = st.tabs([
    "💬 Interactive Transit Chat",
    "🗺️ Point-to-Point Route Builder",
    "🧮 Smart Ticket Calculator"
])

# === TAB 2: Interactive Route Builder ===
HUBS = [
    "Riga Airport (RIX)",
    "Rīgas Pasažieru stacija (Central Station)",
    "Vecrīga (Old Town)",
    "Centrāltirgus (Central Market)",
    "Jugla",
    "Imanta",
    "Majori (Jūrmala)",
    "Sigulda",
    "Jelgava"
]

builder_prompt = None
with tab_builder:
    st.markdown("### 🚦 Build Your Custom Journey")
    c1, c2, c3 = st.columns([2, 2, 1.5])
    origin = c1.selectbox("📍 Starting Point", HUBS, index=0)
    destination = c2.selectbox("🏁 Destination", HUBS, index=2)
    rider = c3.selectbox("👤 Traveler Type", ["Daily Commuter", "University Student", "Tourist / Visitor"])

    if st.button("🚀 Generate Live Route Card", type="primary"):
        if origin == destination:
            st.warning("Please select two different locations.")
        else:
            builder_prompt = (
                f"Plan the fastest route from {origin} to {destination} for a {rider}. "
                "Follow the strict 4-part schema with exact lines, duration, fare, and app to use."
            )
            st.success("✅ Route generated! Click the **💬 Interactive Transit Chat** tab to see your itinerary.")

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
    clicked_prompt = None

    if b1.button("✈️ Airport → City Center\nBus 22 • €1.50", use_container_width=True):
        clicked_prompt = "How do I get from Riga Airport (RIX) to the city center?"
    if b2.button("🏖️ Riga → Jūrmala\nVivi Train • ~30 min", use_container_width=True):
        clicked_prompt = "Best way to travel from Riga Central Station to Majori, Jūrmala?"
    if b3.button("🎓 Student Pass Guide\n€12/mo • 60% Off", use_container_width=True):
        clicked_prompt = "How does the €12 student monthly pass work in Riga?"
    if b4.button("🎫 90-Min Ticket Rules\nTransfers & Validation", use_container_width=True):
        clicked_prompt = "Explain the €1.50 90-minute ticket rules and transfers."

    st.markdown("#### 🏷️ Filter by Transit Mode:")
    selected_mode = st.pills(
        "Preferred Transport Mode",
        ["All Modes", "🚋 Tram Only", "🚌 Bus / Trolleybus", "🚆 Vivi Regional Train", "🛴 Scooter + Transit"],
        default="All Modes",
        label_visibility="collapsed"
    )

    st.divider()

    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "Sveiki! Tap any **Quick Action Card** above, pick a destination in the sidebar, or type your route below."
            }
        ]

    for msg in st.session_state.messages:
        avatar = "🚋" if msg["role"] == "assistant" else "🧑"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    user_input = st.chat_input("Ask anything (e.g., How do I get from Central Station to Jugla?)...")
    raw_prompt = hub_prompt or builder_prompt or clicked_prompt or user_input

    if raw_prompt:
        mode_note = f" (User preference: {selected_mode})" if selected_mode and selected_mode != "All Modes" else ""
        final_prompt = raw_prompt + mode_note

        st.session_state.messages.append({"role": "user", "content": raw_prompt})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(raw_prompt)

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
                    except Exception as e:
                        st.error(f"Error generating response: {e}")
