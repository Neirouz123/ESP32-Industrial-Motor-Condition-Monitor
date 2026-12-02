# Industrial IoT Monitoring System

A learning prototype for monitoring simulated industrial equipment. An ESP32 reads temperature and humidity from a DHT22 and uses a potentiometer as an adjustable vibration-signal proxy. It publishes readings over MQTT to a live Streamlit dashboard.

> **Status:** Wokwi simulation prototype. The potentiometer does not measure real vibration, and the displayed thresholds are demonstration values, not calibrated safety limits.

## System overview

```mermaid
flowchart LR
    A[DHT22 temperature and humidity] --> C[ESP32 in Wokwi]
    B[Potentiometer vibration proxy] --> C
    C -->|MQTT over Wi-Fi| D[HiveMQ public test broker]
    D --> E[Python Streamlit dashboard]
```

## Features

- Publishes temperature, humidity, vibration-proxy, and alert values as JSON over MQTT.
- Displays the latest measurements and a rolling history chart.
- Shows a high-temperature or high-vibration alert based on demo thresholds.
- Marks telemetry stale when no new reading arrives for six seconds.

## Wokwi wiring

| Component | Pin | ESP32 connection |
|---|---|---|
| DHT22 | VCC | 3V3 |
| DHT22 | GND | GND |
| DHT22 | SDA / DATA | GPIO 15 |
| Potentiometer | VCC | 3V3 |
| Potentiometer | GND | GND |
| Potentiometer | SIG | GPIO 34 |

The ESP32 connects to Wokwi's `Wokwi-GUEST` virtual Wi-Fi network. The Wokwi project/sketch is maintained in the Wokwi editor; add its project URL here after saving it.

## Run the Python dashboard

Requirements: Python 3 and an internet connection. Keep the Wokwi simulation running so the dashboard receives MQTT messages.

From PowerShell, run these commands in the project folder:

```powershell
py -m pip install streamlit pandas "paho-mqtt>=2,<3"
py -m streamlit run App/Dashboard.py
```

The dashboard subscribes to the topic pattern `stage/esp32-demo/#` on `broker.hivemq.com:1883`. The ESP32 publishes under a topic such as `stage/esp32-demo/<generated-suffix>`.

## Demo alert thresholds

- Temperature alert: `>= 40 °C`
- Potentiometer signal alert: `>= 3000` on the ESP32 ADC reading

These values exist to demonstrate the alert flow. They are not based on measured motor limits and should not be used for real equipment monitoring.

## Important limitations

- The current sensors and device are simulated in Wokwi.
- The potentiometer is only an adjustable analog input used as a vibration proxy.
- The HiveMQ public broker is shared and unauthenticated. Treat all messages as public; do not publish credentials, personal information, or other sensitive data. It is suitable for learning, not production use.
- The dashboard's recent-history data is kept in memory and resets when the app restarts.

## Planned improvements

1. Replace the potentiometer proxy with MPU6050 accelerometer readings, then validate the dashboard with the updated message schema.
2. Add message timestamps and sequence numbers, validate sensor data, and strengthen reconnect handling.
3. Add Python integration checks for telemetry, alerts, stale-device detection, and recovery.
4. Document results with a wiring diagram, test evidence, and a short demonstration video.

