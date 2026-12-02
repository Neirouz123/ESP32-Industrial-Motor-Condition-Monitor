# ESP32 Industrial Motor Condition Monitor

A Wokwi learning prototype for on-device TinyML inference from simulated MPU6050 acceleration. The ESP32 samples 64 acceleration readings, computes three standard-deviation features, runs a tiny logistic-regression model locally, and publishes its prediction to a Python dashboard over MQTT.

> **Important:** The model is trained on synthetic waveforms. It demonstrates the TinyML workflow and on-device inference; it does not diagnose real motor faults. Wokwi's MPU6050 does not generate realistic motor vibration.

## Architecture

```mermaid
flowchart LR
    A[Wokwi MPU6050] --> B[ESP32 samples 64 points]
    C[Simulation signal injection] --> B
    B --> D[Axis standard-deviation features]
    D --> E[On-device logistic-regression model]
    E --> F[MQTT prediction and confidence]
    F --> G[HiveMQ public broker]
    G --> H[Streamlit dashboard]
```

## What it demonstrates

- DHT22 temperature and humidity readings.
- MPU6050 three-axis acceleration sampling at approximately 50 Hz.
- A compact logistic-regression classifier running on the ESP32.
- MQTT messages containing the predicted state and abnormal probability.
- A live dashboard with temperature, TinyML result, probability trend, and stale-device warning.

## Wokwi project

[Open the simulation](https://wokwi.com/projects/482131382674999297)

The diagram connects the DHT22 data line to GPIO 15 and the MPU6050 SDA/SCL lines to GPIO 21/22. The firmware adds a small synthetic acceleration signal for the demo.

## Try both classes in Wokwi

In `sketch.ino`, set:

- `SIMULATED_ABNORMAL 0` for `normal_motion`.
- `SIMULATED_ABNORMAL 1` for `abnormal_motion`.

Save and restart the simulation after changing the value. The ESP32 then computes a prediction on-device and publishes `modelLabel` and `abnormalProbability`.

## Retrain the model

The training script uses only Python's standard library. It generates labeled synthetic 64-sample windows, trains logistic regression, reports holdout metrics, and rewrites `TinyMlModel.h`.

From PowerShell at the repository root:

```powershell
py model/train_model.py
```

The generated data contains low-noise windows labelled normal and sinusoidal windows labelled abnormal. Holdout accuracy measures separation of these synthetic patterns only; it is not a measure of performance on real equipment.

## Run the dashboard

Keep the Wokwi simulation running. From PowerShell at the repository root:

```powershell
py -m pip install streamlit pandas "paho-mqtt>=2,<3"
py -m streamlit run App/Dashboard.py
```

The firmware publishes to `broker.hivemq.com:1883` under `neirouz/esp32-motor-condition-monitor/<generated-suffix>`; the dashboard subscribes to that topic pattern.

The HiveMQ public broker is shared and unauthenticated. Treat all messages as public and do not send credentials or sensitive data.

## Model inputs and output

- Input: standard deviation of X, Y, and Z acceleration across a 64-sample window.
- Sampling interval: 20 ms (nominally 50 Hz).
- Output classes: `normal_motion` or `abnormal_motion`.
- Decision threshold: abnormal probability >= 0.5.

## Limitations and next steps

- The training and injected Wokwi signals are synthetic; a high test score only shows that the model learned those synthetic patterns.
- The simulated abnormal waveform is a software-injected sine wave, not a measured motor imbalance.
- For genuine condition monitoring, collect labeled data from a physical accelerometer mounted on a motor, then retrain and evaluate on separate runs.
- Dashboard history is held in memory and resets when the app restarts.
