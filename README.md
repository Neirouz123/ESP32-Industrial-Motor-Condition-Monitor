# ESP32 Industrial Motor Condition Monitor

A Wokwi-based learning prototype that sends simulated equipment telemetry from an ESP32 to a live Python dashboard over MQTT.

> **Prototype limitation:** Wokwi simulates the sensors. The MPU6050 acceleration magnitude includes gravity and is only a demonstration signal; it is not calibrated vibration severity or a real motor safety measurement.

## Architecture

```mermaid
flowchart LR
    A[DHT22 temperature and humidity] --> C[ESP32 in Wokwi]
    B[MPU6050 three-axis acceleration] --> C
    C -->|MQTT over virtual Wi-Fi| D[HiveMQ public broker]
    D --> E[Python Streamlit dashboard]
```

## Features

- Reads temperature and humidity from a DHT22.
- Reads three-axis acceleration from an MPU6050 and publishes the axes plus acceleration magnitude.
- Sends JSON telemetry over MQTT, including a sequence number, ESP32 uptime, and alert state.
- Displays live readings, recent history, and device-stale status in Streamlit.
- Flags demonstration thresholds for temperature and acceleration.

## Wokwi project

[Open the Wokwi simulation](https://wokwi.com/projects/482131382674999297)

## Wiring

| Sensor | Pin | ESP32 |
|---|---|---|
| DHT22 | VCC | 3V3 |
| DHT22 | GND | GND |
| DHT22 | SDA / DATA | GPIO 15 |
| MPU6050 | VCC | 3V3 |
| MPU6050 | GND | GND |
| MPU6050 | SDA | GPIO 21 |
| MPU6050 | SCL | GPIO 22 |

The Wokwi ESP32 joins the virtual Wi-Fi network named Wokwi-GUEST.

## Run the dashboard

Requirements: Python 3 and an internet connection. Keep the Wokwi simulation running while using the dashboard.

From PowerShell at the repository root:

```powershell
py -m pip install streamlit pandas "paho-mqtt>=2,<3"
py -m streamlit run App/Dashboard.py
```

The firmware and dashboard use the HiveMQ public broker at broker.hivemq.com:1883. The firmware publishes under neirouz/esp32-motor-condition-monitor/<generated-suffix>; the dashboard subscribes to the matching wildcard pattern.

## Demonstration alert thresholds

- High temperature: 40 °C or above.
- High acceleration magnitude: 12 m/s² or above.

These are arbitrary demo thresholds, not calibrated motor limits. The magnitude combines X, Y, and Z acceleration and includes gravity. Use MPU6050 controls or attributes in Wokwi to vary the simulated acceleration.

## Limitations

- The board and sensors are simulated; no real motor or sensor hardware is monitored.
- Acceleration magnitude is not a substitute for windowed RMS vibration analysis.
- The shared, unauthenticated HiveMQ broker is for learning only. Treat all messages as public; never publish credentials or sensitive data.
- Dashboard history is held in memory and resets when the app restarts.

## Next improvements

1. Calculate windowed acceleration RMS and document the sampling method.
2. Add automated integration checks for telemetry, alert thresholds, stale-device detection, and recovery.
3. Validate with physical hardware if available, then add test evidence and a short demo video.
