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

# --- Custom CSS for Modern Transit UI ---
st.markdown("""
<style>
    /* Main Hero Banner */
    .hero-banner {
        background: linear-gradient(135deg, #0f4c5c 0%, #1b6b7d 60%, #9a031e 100%);
        padding: 1.8rem 2rem;
        border-radius: 16px;
        color: white;
        margin-bottom: 1.2rem;
        box-shadow: 0 8px 24px rgba(15, 76, 92, 0.25);
    }
    .hero-banner h1 {
        margin: 0;
        font-size: 2.1rem;
        font-weight: 800;
        letter-spacing: -0.5px;
    }
    .hero-banner p {
        margin: 0.4rem 0 0 0;
        font-size: 1.02rem;
        opacity: 0.92;
    }

    /* Mode Badges */
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 12px;
    }
    .transit-badge {
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 600;
        display: inline-block;
    }
    .badge-tram { background: #dc2626; color: #fff; }
    .badge-bus { background: #2563eb; color: #fff; }
    .badge-train { background: #f59e0b; color: #111827; }
    .badge-scooter { background: #10b981; color: #fff; }

    /* Info Stat Cards */
    .stat-card {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(128, 128, 128, 0.22);
        border-radius: 12px;
        padding: 1rem;
        text-align: center;
        transition: transform 0.15s ease;
    }
    .stat-card:hover {
        transform: translateY(-2px);
        border-color: #1b6b7d;
    }
    .stat-val {
        font-size: 1.35rem;
        font-weight: 800;
        color: #10b981;
    }
    .stat-label {
        font-size: 0.82rem;
        opacity: 0.8;
    }

    /* Make buttons sleek */
    div.stButton > button {
        border-radius: 10px;
        font-weight: 600;
        transition: all 0.2s ease;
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
<div class="hero-banner">
    <h1>🚋 RigaCommute AI</h1>
    <p>Unified Multimodal Transit & Smart Fare Assistant for Riga & Latvia</p>
    <div class="badge-row">
        <span class="transit-badge badge-tram">🚋 Rīgas Satiksme Trams</span>
        <span class="transit-badge badge-bus">🚌 Municipal Buses & Trolleybuses</span>
        <span class="transit-badge badge-train">🚆 Vivi Regional Rail</span>
        <span class="transit-badge badge-scooter">🛴 Bolt / Tuul Micro-Mobility</span>
    </div>
</div>
""", unsafe_allow_html=True)

# --- Sidebar ---
with st.sidebar:
    st.header("⚙️ Agent Controls")
    api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        api_key = st.text_input("OpenRouter API Key", type="password")
    else:
        st.success("API Connected (Free Tier)")

    if st.button("🗑️ Clear Conversation", use_container_width=True):
        st.session_state.messages = [
            {"role": "assistant", "content": "Sveiki! Chat cleared. Where are you heading in Riga or Latvia next?"}
        ]
        st.rerun()

    st.divider()
    st.subheader("📍 Key Riga Transit Hubs")
    st.markdown("""
    - **Rīgas Pasažieru stacija** (Central Rail & Bus Hub)
    - **Lidosta Rīga (RIX)** (Bus 22 Express)
    - **Centrāltirgus** (Central Market Intermodal)
    - **Vecrīga** (Old Town / 13. janvāra iela)
    - **Majori / Dubulti** (Jūrmala Beach Line)
    - **Sigulda** (Gauja Valley Regional Rail)
    """)

    st.divider()
    st.caption("Built by Vyshnavi Prakash • Programming in Data Science")

# --- Top Quick Stats Bar ---
s1, s2, s3, s4 = st.columns(4)
with s1:
    st.markdown('<div class="stat-card"><div class="stat-val">€1.50</div><div class="stat-label">90-Min City Transfer Ticket</div></div>', unsafe_allow_html=True)
with s2:
    st.markdown('<div class="stat-card"><div class="stat-val">€12.00</div><div class="stat-label">Student Monthly Pass (60% Off)</div></div>', unsafe_allow_html=True)
with s3:
    st.markdown('<div class="stat-card"><div class="stat-val">€5.00</div><div class="stat-label">24-Hour Unlimited City Pass</div></div>', unsafe_allow_html=True)
with s4:
    st.markdown('<div class="stat-card"><div class="stat-val">3 Apps</div><div class="stat-label">Mobilly • Rīgas Satiksme • Vivi</div></div>', unsafe_allow_html=True)

st.write("")

# --- Interactive Tabs ---
tab_chat, tab_planner, tab_fares = st.tabs([
    "💬 AI Transit Assistant",
    "🗺️ Quick Route Builder",
    "🧮 Smart Fare Calculator"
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

built_prompt = None
with tab_planner:
    st.subheader("Build a Point-to-Point Journey")
    c_from, c_to, c_mode = st.columns([2, 2, 1.5])
    origin = c_from.selectbox("Origin Hub", HUBS, index=0)
    destination = c_to.selectbox("Destination Hub", HUBS, index=2)
    rider_profile = c_mode.selectbox("Rider Profile", ["Standard Commuter", "University Student", "Tourist"])

    if st.button("🚀 Plan This Route in AI Chat", type="primary"):
        if origin == destination:
            st.warning("Origin and destination are the same—choose two different hubs.")
        else:
            built_prompt = (
                f"Plan the best route from {origin} to {destination} for a {rider_profile}. "
                "Include exact lines, travel duration, ticket price, and which app to use."
            )
            st.info("Route sent to the **AI Transit Assistant** tab! Switch to the first tab to view your itinerary.")

# === TAB 3: Interactive Fare Calculator ===
with tab_fares:
    st.subheader("Riga & Regional Fare Optimizer")
    fc1, fc2 = st.columns(2)
    user_type = fc1.radio("Select Your Status", ["Higher Education Student (Riga)", "Daily Local Commuter", "Visitor / Tourist"])
    days = fc2.slider("How many days are you traveling?", min_value=1, max_value=30, value=5)
    trips_per_day = fc2.slider("Estimated rides per day", min_value=1, max_value=6, value=2)

    total_rides = days * trips_per_day
    single_cost = total_rides * 1.50

    if user_type == "Higher Education Student (Riga)":
        best_option = "Student Monthly Pass (€12.00)" if single_cost > 12.0 else f"Single 90-Min Tickets (€{single_cost:.2f})"
        savings = max(0.0, single_cost - 12.0)
        tip = "Students enrolled in accredited Riga universities qualify for the €12/month pass via Rīgas Satiksme."
    elif days <= 1 and trips_per_day >= 4:
        best_option = "24-Hour Ticket (€5.00)"
        savings = max(0.0, single_cost - 5.0)
        tip = "4 or more rides within 24 hours makes the €5.00 pass cheaper than €1.50 single tickets."
    elif days <= 3 and single_cost > 8.0:
        best_option = "3-Day Ticket (€8.00)"
        savings = single_cost - 8.0
        tip = "Ideal for weekend visitors—covers unlimited buses, trams, and trolleybuses for 72 hours."
    elif days <= 5 and single_cost > 10.0:
        best_option = "5-Day Ticket (€10.00)"
        savings = single_cost - 10.0
        tip = "Activate your 5-day code ticket in the Rīgas Satiksme or Mobilly app before boarding."
    elif single_cost > 30.0:
        best_option = "Standard 1-Month Pass (€30.00)"
        savings = single_cost - 30.0
        tip = "Covers all Rīgas Satiksme routes 7 days a week (does not include Vivi regional trains)."
    else:
        best_option = f"Pay-As-You-Go 90-Min Tickets (€{single_cost:.2f})"
        savings = 0.0
        tip = "Remember to re-validate your €1.50 ticket every time you transfer within the 90-minute window."

    st.success(f"**Recommended Ticket:** {best_option}  |  **Estimated Savings vs. Single Tickets:** €{savings:.2f}")
    st.caption(f"💡 {tip}")

# === TAB 1: AI Transit Assistant ===
with tab_chat:
    st.markdown("**⚡ One-Tap Transit Prompts:**")
    q1, q2, q3, q4 = st.columns(4)
    preset_prompt = None

    if q1.button("✈️ Airport → Center", use_container_width=True):
        preset_prompt = "How do I get from Riga Airport (RIX) to the city center?"
    if q2.button("🏖️ Riga → Jūrmala", use_container_width=True):
        preset_prompt = "Best way to travel from Riga Central Station to Majori, Jūrmala?"
    if q3.button("🎓 €12 Student Pass", use_container_width=True):
        preset_prompt = "How does the €12 student monthly pass work in Riga?"
    if q4.button("🎫 90-Min Transfer Rules", use_container_width=True):
        preset_prompt = "Explain the €1.50 90-minute ticket rules and transfers."

    st.divider()

    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "Sveiki! Ask me for any route across **Rīgas Satiksme** or **Vivi trains**, or use the **Quick Route Builder** and **Fare Calculator** tabs above."
            }
        ]

    for msg in st.session_state.messages:
        avatar = "🚋" if msg["role"] == "assistant" else "🧑"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    user_input = st.chat_input("Ask about any Riga route, Vivi train, or ticket (e.g., Central Station to Jugla)...")
    active_prompt = built_prompt or preset_prompt or user_input

    if active_prompt:
        st.session_state.messages.append({"role": "user", "content": active_prompt})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(active_prompt)

        if not api_key:
            st.error("Please add your OpenRouter API key in Streamlit Secrets.")
        else:
            with st.chat_message("assistant", avatar="🚋"):
                with st.spinner("Optimizing Riga transit route..."):
                    try:
                        client = OpenAI(
                            base_url="https://openrouter.ai/api/v1",
                            api_key=api_key,
                        )
                        response = client.chat.completions.create(
                            model="openrouter/free",
                            messages=[
                                {"role": "system", "content": SYSTEM_INSTRUCTION},
                                {"role": "user", "content": active_prompt},
                            ],
                            temperature=0.2,
                        )
                        reply = response.choices[0].message.content
                        st.markdown(reply)
                        st.session_state.messages.append({"role": "assistant", "content": reply})
                    except Exception as e:
                        st.error(f"Error generating response: {e}")
