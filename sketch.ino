#include "DHTesp.h"
#include "TinyMlModel.h"
#include <WiFi.h>
#include <PubSubClient.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Wire.h>
#include <math.h>

#define TINYML_SIMULATION_MODE 1
#define SIMULATED_ABNORMAL 0  // Change to 1 and restart Wokwi to simulate abnormal motion.

const int DHT_PIN = 15;
const char* mqttServer = "broker.hivemq.com";
const int mqttPort = 1883;
const float HIGH_TEMPERATURE_C = 40.0f;
const int WINDOW_SAMPLES = 64;
const int SAMPLE_INTERVAL_MS = 20;

DHTesp dhtSensor;
Adafruit_MPU6050 mpu;
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

String mqttTopic;
String clientId;
uint32_t sequenceNumber = 0;

void readAccelerationFeatures(float features[3]) {
  float samples[3][WINDOW_SAMPLES];
  float sums[3] = {0.0f, 0.0f, 0.0f};

  for (int i = 0; i < WINDOW_SAMPLES; ++i) {
    sensors_event_t accel, gyro, mpuTemperature;
    mpu.getEvent(&accel, &gyro, &mpuTemperature);

    float sample[3] = {
      accel.acceleration.x,
      accel.acceleration.y,
      accel.acceleration.z
    };

#if TINYML_SIMULATION_MODE
    // Wokwi's MPU6050 holds configured acceleration values. Add a small,
    // labeled synthetic signal so the on-device classifier can be exercised.
    sample[0] += static_cast<float>(random(-12, 13)) / 100.0f;
    sample[1] += static_cast<float>(random(-12, 13)) / 100.0f;
    sample[2] += static_cast<float>(random(-12, 13)) / 100.0f;
#if SIMULATED_ABNORMAL
    const float timeSeconds = static_cast<float>(i) / 50.0f;
    sample[0] += 1.5f * sinf(2.0f * PI * 5.0f * timeSeconds);
#endif
#endif

    for (int axis = 0; axis < 3; ++axis) {
      samples[axis][i] = sample[axis];
      sums[axis] += sample[axis];
    }

    mqtt.loop();
    delay(SAMPLE_INTERVAL_MS);
  }

  for (int axis = 0; axis < 3; ++axis) {
    const float mean = sums[axis] / WINDOW_SAMPLES;
    float variance = 0.0f;
    for (int i = 0; i < WINDOW_SAMPLES; ++i) {
      const float difference = samples[axis][i] - mean;
      variance += difference * difference;
    }
    features[axis] = sqrtf(variance / WINDOW_SAMPLES);
  }
}

void setup() {
  Serial.begin(115200);
  dhtSensor.setup(DHT_PIN, DHTesp::DHT22);

  Wire.begin(21, 22);
  if (!mpu.begin()) {
    Serial.println("MPU6050 not found. Check SDA=21 and SCL=22.");
    while (true) {
      delay(1000);
    }
  }

  mpu.setAccelerometerRange(MPU6050_RANGE_2_G);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  Serial.println("MPU6050 ready!");
  Serial.println("TinyML logistic-regression model ready.");

  WiFi.begin("Wokwi-GUEST", "", 6);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\nWiFi connected!");
  Serial.println(WiFi.localIP());

  randomSeed(micros());
  const String suffix = String(random(0xFFFF), HEX);
  mqttTopic = "neirouz/esp32-motor-condition-monitor/" + suffix;
  clientId = "wokwi-" + suffix;

  Serial.print("MQTT topic: ");
  Serial.println(mqttTopic);
  if (!mqtt.setBufferSize(512)) {
    Serial.println("Could not enlarge MQTT packet buffer.");
  }
  mqtt.setServer(mqttServer, mqttPort);
}

void loop() {
  if (!mqtt.connected()) {
    Serial.print("Connecting to MQTT... ");
    if (mqtt.connect(clientId.c_str())) {
      Serial.println("connected!");
    } else {
      Serial.print("failed, state=");
      Serial.println(mqtt.state());
      delay(3000);
      return;
    }
  }

  mqtt.loop();

  TempAndHumidity data = dhtSensor.getTempAndHumidity();
  if (!isfinite(data.temperature) || !isfinite(data.humidity)) {
    Serial.println("DHT22 read failed; skipping this message.");
    delay(500);
    return;
  }

  float accelStd[3];
  readAccelerationFeatures(accelStd);
  const float abnormalProbability = TinyMlModel::abnormalProbability(accelStd);
  const bool abnormalMotion = abnormalProbability >= 0.5f;
  const String modelLabel = abnormalMotion ? "abnormal_motion" : "normal_motion";

  String alert = "NORMAL";
  const bool highTemperature = data.temperature >= HIGH_TEMPERATURE_C;
  if (highTemperature && abnormalMotion) {
    alert = "HIGH_TEMP_AND_ABNORMAL_MOTION";
  } else if (highTemperature) {
    alert = "HIGH_TEMPERATURE";
  } else if (abnormalMotion) {
    alert = "ABNORMAL_MOTION";
  }

  String payload = "{\"sequence\":";
  payload += String(++sequenceNumber);
  payload += ",\"uptimeMs\":";
  payload += String(millis());
  payload += ",\"temperature\":";
  payload += String(data.temperature, 1);
  payload += ",\"humidity\":";
  payload += String(data.humidity, 0);
  payload += ",\"accelStdX\":";
  payload += String(accelStd[0], 4);
  payload += ",\"accelStdY\":";
  payload += String(accelStd[1], 4);
  payload += ",\"accelStdZ\":";
  payload += String(accelStd[2], 4);
  payload += ",\"modelLabel\":\"";
  payload += modelLabel;
  payload += "\",\"abnormalProbability\":";
  payload += String(abnormalProbability, 4);
  payload += ",\"alert\":\"";
  payload += alert;
  payload += "\"}";

  if (mqtt.publish(mqttTopic.c_str(), payload.c_str())) {
    Serial.print("Published: ");
    Serial.println(payload);
  } else {
    Serial.println("Publish failed");
  }

  delay(250);
}
