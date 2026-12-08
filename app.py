import os
import streamlit as st
from openai import OpenAI
from riga_transit_data import RIGA_TRANSIT_KNOWLEDGE

st.set_page_config(page_title="RigaCommute AI", page_icon="🚋", layout="centered")

SYSTEM_INSTRUCTION = f"""
You are RigaCommute AI, an authoritative, concise, and locally knowledgeable urban mobility assistant for Riga and Latvia.
Provide direct, practical advice without conversational filler.

Use the following verified local transit knowledge:
{RIGA_TRANSIT_KNOWLEDGE}

STRICT OUTPUT FORMAT:
Every route or transit recommendation MUST follow this exact 4-part structure using Markdown:

### 1. Recommended Route
- Specify exact line numbers (e.g., Tram 1, Bus 22, Vivi Train) and transfer hubs.

### 2. Duration & Frequency
- Provide estimated travel time and typical departure intervals.

### 3. Ticketing & Payment
- State exact ticket price, pass options (mentioning the €12 student pass or €1.50 90-min ticket when relevant), and which app to use (Mobilly, Rīgas Satiksme, or Vivi).

### 4. Local Pro-Tip
- Give one high-value local tip (e.g., re-validating on transfers, train zone boundaries, or avoiding conductor surcharges).
"""

st.title("🚋 RigaCommute AI")
st.caption("Smart Transit & Urban Mobility Assistant for Riga & Latvia")

with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        api_key = st.text_input("Enter OpenRouter API Key", type="password")
    st.divider()
    st.subheader("📍 Popular Hubs")
    st.markdown("- **Rīgas Pasažieru stacija** (Central Station)\n- **Lidosta Rīga (RIX)** (Airport)\n- **Centrāltirgus** (Central Market)\n- **Vecrīga** (Old Town)\n- **Majori** (Jūrmala)")

st.markdown("**Quick Inquiries:**")
col1, col2, col3, col4 = st.columns(4)
preset_prompt = None

if col1.button("✈️ Airport → Center"):
    preset_prompt = "How do I get from Riga Airport (RIX) to the city center?"
if col2.button("🏖️ Riga → Jūrmala"):
    preset_prompt = "Best way to travel from Riga Central Station to Majori, Jūrmala?"
if col3.button("🎓 Student Pass"):
    preset_prompt = "How does the €12 student monthly pass work in Riga?"
if col4.button("🎫 90-Min Ticket"):
    preset_prompt = "Explain the €1.50 90-minute ticket rules and transfers."

if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "Sveiki! Where are you traveling in Riga or Latvia today? Ask about any route, ticket, or transfer."}
    ]

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

user_input = st.chat_input("e.g., How do I get from Central Station to Old Town?")
active_prompt = preset_prompt or user_input

if active_prompt:
    st.session_state.messages.append({"role": "user", "content": active_prompt})
    with st.chat_message("user"):
        st.markdown(active_prompt)

    if not api_key:
        st.error("Please add your OpenRouter API key in Streamlit Secrets.")
    else:
        with st.chat_message("assistant"):
            with st.spinner("Checking Riga transit routes..."):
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
