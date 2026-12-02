# ESP32 Industrial Motor Condition Monitor

A Wokwi learning prototype that connects ESP32 sensor sampling, on-device TinyML, MQTT telemetry, a Python dashboard, and a local SQLite history store.

> **Simulation boundary:** The MPU6050 readings and model training data are synthetic. This project demonstrates an embedded-to-dashboard workflow; its model does not diagnose real motor faults.

## System design

```mermaid
flowchart LR
    A[Wokwi DHT22 and MPU6050] --> B[ESP32 samples 64 acceleration windows]
    B --> C[Features: X/Y/Z standard deviation]
    C --> D[On-device logistic regression]
    D --> E[JSON telemetry over MQTT]
    E --> F[Python validation]
    F --> G[(SQLite readings and alert events)]
    F --> H[Live Streamlit dashboard]
    G --> H
    I[Generated synthetic dataset] --> J[Python training and evaluation]
    J --> K[TinyMlModel.h and evaluation.json]
    K --> D
    J --> L[GitHub Actions checks]
```

The MQTT callback validates a message before accepting it, then stores the reading and any alert state change in one SQLite transaction. The dashboard reads both live MQTT state and persisted history, so charts and alert events remain available after restarting the app.

## What TinyML does

TinyML runs a small machine-learning model on the ESP32 itself. For every window of 64 MPU6050 samples, the firmware calculates the standard deviation of acceleration on the X, Y, and Z axes and passes those three values to the logistic-regression model in `TinyMlModel.h`. The model returns an abnormal-motion probability. A value of 0.5 or higher is labeled `abnormal_motion`; a lower value is labeled `normal_motion`.

The ESP32 publishes the prediction, probability, sensor readings, sequence number, and alert over MQTT. The Python dashboard does not run the model; it validates and displays the ESP32's result.

## Features

- DHT22 temperature and humidity telemetry.
- MPU6050 three-axis sampling at approximately 50 Hz.
- Logistic-regression inference on the ESP32.
- MQTT message validation, including numeric bounds and required fields.
- SQLite storage for telemetry and alert/recovery events.
- Device health table with last message time and a six-second stale/offline indicator.
- Live charts, persisted history, and alert-event history in Streamlit.
- Standard-library unit and SQLite integration tests using saved MQTT message fixtures.
- Reproducible model training and a synthetic holdout evaluation report.
- GitHub Actions checks for Python 3.12 and 3.13.

## Wokwi simulation

[Open the simulation](https://wokwi.com/projects/482131382674999297)

The diagram connects the DHT22 data line to GPIO 15 and MPU6050 SDA/SCL to GPIO 21/22. The firmware adds synthetic acceleration noise because Wokwi's MPU6050 does not generate realistic motor vibration.

To try both classes, change `SIMULATED_ABNORMAL` in `sketch.ino` to `0` for normal motion or `1` for the injected abnormal sine wave, then save and restart Wokwi.

## Set up locally

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Keep the Wokwi simulation running, then start the dashboard:

```powershell
python -m streamlit run App/Dashboard.py
```

Open the local URL printed by Streamlit. The app creates `data/telemetry.sqlite3` automatically. SQLite files are ignored by Git and remain on the local machine across app restarts.

The firmware publishes to `broker.hivemq.com:1883` under `neirouz/esp32-motor-condition-monitor/<generated-suffix>`. The dashboard subscribes to that topic pattern. The public broker is shared and unauthenticated; do not publish credentials or sensitive data.

## Device health and alert events

The dashboard reports whether its MQTT client is connected and lists the last persisted message time for each device topic. A device is shown as offline when no reading has arrived for more than six seconds. This is an application heartbeat rule, not a claim about the physical motor's safety.

Telemetry is recorded for every valid message. Alert events are recorded when a device enters an alert state, changes alert type, or returns to `NORMAL` (as a `CLEARED` event). Repeated messages with the same alert do not create duplicate transition events.

## Run automated tests

Saved MQTT fixtures cover normal, abnormal, and malformed payloads. Tests exercise validation, live/offline recovery, SQLite persistence, alert transitions, and per-device status without needing Wokwi or a network broker.

```powershell
python -m unittest discover -s tests -v
```

GitHub Actions runs compilation, the test suite, and a reproducibility check whenever code is pushed or a pull request is opened.

## Train and evaluate the TinyML model

The training script uses only Python's standard library. It generates a deterministic synthetic dataset, uses a held-out split, trains logistic regression, and writes the on-device header plus `model/evaluation.json`:

```powershell
python model/train_model.py
```

The report contains accuracy, abnormal precision/recall/F1, normal specificity, and a confusion matrix whose rows are actual classes and columns are predicted classes. These scores only measure separation of the generated waveforms. They are not estimates of real equipment performance. The GitHub Actions workflow regenerates both artifacts and checks that they match the committed versions.

Current deterministic synthetic holdout result (480 generated windows):

| Actual \\ Predicted | normal_motion | abnormal_motion |
| --- | ---: | ---: |
| normal_motion | 237 | 0 |
| abnormal_motion | 0 | 243 |

The generated-data accuracy, precision, recall, specificity, and F1 are all 1.0000. This perfect score reflects how clearly the script separates its own simple synthetic patterns; it must not be presented as real-world motor-fault accuracy.

## Limitations and responsible next step

- Wokwi readings and injected abnormal motion are simulated.
- The synthetic classifier is a workflow demonstration, not an industrial diagnostic model.
- Real condition monitoring requires collecting representative labeled motor data, splitting evaluation by separate runs/motors, and validating alerts with domain expertise before relying on them.
- SQLite history is local to the machine running the dashboard and has no automatic retention policy yet.
