# 🚋 RigaCommute AI
**Smart Transit & Urban Mobility Assistant for Riga & Latvia**  
*Author: Vyshnavi Prakash | Course: Programming in Data Science*

## Overview
RigaCommute AI unifies fragmented transit information across **Rīgas Satiksme** (buses, trams, trolleybuses), **Vivi** regional trains, and micro-mobility options into a single conversational assistant.

## Key Features
- **Strict 4-Part Output Schema:** Route, Duration & Frequency, Ticketing & Payment, and Local Pro-Tips.
- **Fare Optimization:** Advises on the €1.50 90-minute transfer ticket, €12 student monthly pass, and Vivi regional train zones.
- **Hallucination Guardrails:** Grounded in verified Riga transit schedules and ticketing rules.

## Run Locally
```bash
pip install -r requirements.txt
export GEMINI_API_KEY="your_api_key_here"
streamlit run app.py
