import json
import uuid
from datetime import datetime
import pandas as pd
import paho.mqtt.client as mqtt
import streamlit as st

BROKER = "broker.hivemq.com"
PORT = 1883
TOPIC = "stage/esp32-demo/#"  # Matches your changing topic suffix

st.set_page_config(page_title="Industrial IoT Monitor", layout="wide")
st.title("Industrial IoT Monitor")
st.caption(f"Listening to `{TOPIC}`")

@st.cache_resource
def start_mqtt():
    state = {"connected": False, "latest": None, "error": None, "history": [],  "last_received": None}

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
            userdata["error"] = str(reason_code)

    def on_message(client, userdata, message):
        try:
            reading = json.loads(message.payload.decode("utf-8"))
            reading["topic"] = message.topic
            reading["topic"] = message.topic
            userdata["latest"] = reading
            userdata["last_received"] = datetime.now()


            userdata["history"].append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "temperature": float(reading["temperature"]),
                "vibration": int(reading["vibration"]),
                })

# Keep only the latest 60 readings
            userdata["history"] = userdata["history"][-60:]
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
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

    reading = state["latest"]
    if reading is None:
        st.info("Waiting for readings. Keep the Wokwi simulation running.")
        return


    age_seconds = (
        datetime.now() - state["last_received"]
    ).total_seconds()

    if age_seconds > 6:
        st.error(f"No new readings for {age_seconds:.0f} seconds — device may be offline.")
    else:
        st.success(f"Live — last reading {age_seconds:.0f} seconds ago.")


    col1, col2, col3 = st.columns(3)
    col1.metric("Temperature", f"{reading.get('temperature', '—')} °C")
    col2.metric("Humidity", f"{reading.get('humidity', '—')}%")
    col3.metric("Vibration signal", reading.get("vibration", "—"))

    alert = reading.get("alert", "UNKNOWN")
    if alert == "NORMAL":
        st.success(f"Status: {alert}")
    else:
        st.error(f"Status: {alert}")

    st.caption(f"Received on topic: `{reading.get('topic', '—')}`")

    history = pd.DataFrame(state["history"])

    if not history.empty:
        st.subheader("Recent readings")
        temp_chart, vibration_chart = st.columns(2)

        with temp_chart:
            st.caption("Temperature")
            st.line_chart(history.set_index("time")[["temperature"]])

        with vibration_chart:
            st.caption("Vibration signal")
            st.line_chart(history.set_index("time")[["vibration"]])
show_live_reading()
