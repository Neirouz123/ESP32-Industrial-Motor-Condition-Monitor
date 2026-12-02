import uuid
import sqlite3
from datetime import datetime, timezone

import pandas as pd
import paho.mqtt.client as mqtt
import streamlit as st
from storage import (
    DEFAULT_DB_PATH,
    initialize_database,
    load_device_statuses,
    load_recent_alerts,
    load_recent_readings,
    save_reading,
)
from telemetry import is_alerting, is_stale, parse_telemetry

BROKER = "broker.hivemq.com"
PORT = 1883
TOPIC = "neirouz/esp32-motor-condition-monitor/#"

st.set_page_config(page_title="Industrial Motor Monitor", layout="wide")
st.title("Industrial Motor Condition Monitor")
st.caption(f"Listening to MQTT topic pattern: {TOPIC}")
initialize_database(DEFAULT_DB_PATH)


@st.cache_resource
def start_mqtt():
    state = {
        "connected": False,
        "latest": None,
        "error": None,
        "last_received": None,
        "storage_error": None,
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

    def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
        userdata["connected"] = False
        if reason_code != 0:
            userdata["error"] = f"MQTT disconnected: {reason_code}"

    def on_message(client, userdata, message):
        try:
            reading = parse_telemetry(message.payload, message.topic)
            received_at = datetime.now(timezone.utc)
            userdata["latest"] = reading
            userdata["last_received"] = received_at
            userdata["error"] = None
            try:
                save_reading(reading, received_at, DEFAULT_DB_PATH)
                userdata["storage_error"] = None
            except sqlite3.Error as error:
                userdata["storage_error"] = str(error)
        except (TypeError, ValueError) as error:
            userdata["error"] = f"Could not read message: {error}"

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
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

    if state["storage_error"]:
        st.error(f"Could not save telemetry to SQLite: {state['storage_error']}")

    reading = state["latest"]
    if reading is None:
        st.warning("No MQTT readings received yet. Device status is unknown or offline.")
    else:
        age_seconds = (datetime.now(timezone.utc) - state["last_received"]).total_seconds()
        last_message = state["last_received"].astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        if is_stale(state["last_received"], now=datetime.now(timezone.utc)):
            st.error(f"OFFLINE — no new message for {age_seconds:.0f} seconds. Last message: {last_message}")
        else:
            st.success(f"LIVE — last message {age_seconds:.0f} seconds ago ({last_message}).")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Temperature", f"{reading['temperature']} °C")
        col2.metric("Humidity", f"{reading['humidity']}%")
        col3.metric("TinyML state", reading["modelLabel"])
        col4.metric("Abnormal probability", f"{reading['abnormalProbability'] * 100:.1f}%")

        st.caption(
            "Acceleration standard deviation (m/s²): "
            f"X={reading['accelStdX']}, Y={reading['accelStdY']}, Z={reading['accelStdZ']}"
        )
        alert = reading["alert"]
        if is_alerting(alert):
            st.error(f"Status: {alert}")
        else:
            st.success(f"Status: {alert}")
        st.caption(f"Sequence: {reading.get('sequence', '—')} · Topic: {reading['topic']}")

    device_rows = []
    now = datetime.now(timezone.utc)
    for device in load_device_statuses(DEFAULT_DB_PATH):
        last_received = datetime.fromisoformat(device["received_at"])
        if last_received.tzinfo is None:
            last_received = last_received.replace(tzinfo=timezone.utc)
        age = max(0.0, (now - last_received).total_seconds())
        device_rows.append({
            "Device topic": device["topic"],
            "Connection": "OFFLINE" if is_stale(last_received, now=now) else "LIVE",
            "Last message (UTC)": device["received_at"],
            "Seconds since message": round(age, 1),
            "Last alert": device["alert"],
            "Sequence": device["sequence"],
        })
    st.subheader("Device health")
    if device_rows:
        st.dataframe(pd.DataFrame(device_rows), hide_index=True, use_container_width=True)
    else:
        st.info("No device history is stored yet.")

    history = pd.DataFrame(load_recent_readings(DEFAULT_DB_PATH, limit=60))
    if not history.empty:
        st.subheader("Recent readings")
        temperature_chart, probability_chart = st.columns(2)

        with temperature_chart:
            st.caption("Temperature")
            st.line_chart(history.set_index("received_at")[["temperature"]])

        with probability_chart:
            st.caption("TinyML abnormal probability")
            st.line_chart(history.set_index("received_at")[["abnormalProbability"]])

    st.subheader("Alert and recovery events")
    alerts = pd.DataFrame(load_recent_alerts(DEFAULT_DB_PATH))
    if not alerts.empty:
        alerts = alerts.rename(columns={"event_type": "Event", "alert": "Alert", "topic": "Device topic", "occurred_at": "Time (UTC)", "abnormalProbability": "Abnormal probability"})
        st.dataframe(alerts, hide_index=True, use_container_width=True)
    else:
        st.info("No alert events have been recorded.")


show_live_reading()
