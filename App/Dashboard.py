import json
import uuid
from datetime import datetime

import pandas as pd
import paho.mqtt.client as mqtt
import streamlit as st

BROKER = "broker.hivemq.com"
PORT = 1883
TOPIC = "neirouz/esp32-motor-condition-monitor/#"

st.set_page_config(page_title="Industrial Motor Monitor", layout="wide")
st.title("Industrial Motor Condition Monitor")
st.caption(f"Listening to MQTT topic pattern: {TOPIC}")


@st.cache_resource
def start_mqtt():
    state = {
        "connected": False,
        "latest": None,
        "error": None,
        "history": [],
        "last_received": None,
    }

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"python-dashboard-{uuid.uuid4().hex[:8]}",
        userdata=state,
    )

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            userdata["connected"] = True
            userdata["error"] = None
            client.subscribe(TOPIC)
        else:
            userdata["connected"] = False
            userdata["error"] = str(reason_code)

    def on_message(client, userdata, message):
        try:
            reading = json.loads(message.payload.decode("utf-8"))
            required_fields = (
                "temperature",
                "humidity",
                "accelStdX",
                "accelStdY",
                "accelStdZ",
                "modelLabel",
                "abnormalProbability",
                "alert",
            )
            missing = [field for field in required_fields if field not in reading]
            if missing:
                userdata["error"] = "Message is missing fields: " + ", ".join(missing)
                return

            reading["topic"] = message.topic
            userdata["latest"] = reading
            userdata["last_received"] = datetime.now()
            userdata["error"] = None

            userdata["history"].append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "temperature": float(reading["temperature"]),
                "abnormalProbability": float(reading["abnormalProbability"]),
            })
            userdata["history"] = userdata["history"][-60:]
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as error:
            userdata["error"] = f"Could not read message: {error}"

    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(BROKER, PORT, 60)
        client.loop_start()
    except Exception as error:
        state["error"] = str(error)

    return state


state = start_mqtt()


@st.fragment(run_every=1)
def show_live_reading():
    if state["error"]:
        st.error(f"Connection or message error: {state['error']}")
    elif state["connected"]:
        st.success("Connected to MQTT")
    else:
        st.warning("Connecting to MQTT...")

    reading = state["latest"]
    if reading is None:
        st.info("Waiting for readings. Keep the Wokwi simulation running.")
        return

    age_seconds = (datetime.now() - state["last_received"]).total_seconds()
    if age_seconds > 6:
        st.error(f"No new readings for {age_seconds:.0f} seconds — device may be offline.")
    else:
        st.success(f"Live — last reading {age_seconds:.0f} seconds ago.")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Temperature", f"{reading['temperature']} °C")
    col2.metric("Humidity", f"{reading['humidity']}%")
    col3.metric("TinyML state", reading["modelLabel"])
    col4.metric("Abnormal probability", f"{float(reading['abnormalProbability']) * 100:.1f}%")

    st.caption(
        "Acceleration standard deviation (m/s²): "
        f"X={reading['accelStdX']}, Y={reading['accelStdY']}, Z={reading['accelStdZ']}"
    )

    alert = reading["alert"]
    if alert == "NORMAL":
        st.success(f"Status: {alert}")
    else:
        st.error(f"Status: {alert}")

    st.caption(f"Sequence: {reading.get('sequence', '—')} · Topic: {reading['topic']}")

    history = pd.DataFrame(state["history"])
    if not history.empty:
        st.subheader("Recent readings")
        temperature_chart, probability_chart = st.columns(2)

        with temperature_chart:
            st.caption("Temperature")
            st.line_chart(history.set_index("time")[["temperature"]])

        with probability_chart:
            st.caption("TinyML abnormal probability")
            st.line_chart(history.set_index("time")[["abnormalProbability"]])


show_live_reading()
