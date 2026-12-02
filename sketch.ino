#include "DHTesp.h"
#include <WiFi.h>
#include <PubSubClient.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Wire.h>
#include <math.h>

const int DHT_PIN = 15;
const char* mqttServer = "broker.hivemq.com";
const int mqttPort = 1883;
const float HIGH_TEMPERATURE_C = 40.0;
const float HIGH_ACCELERATION_MPS2 = 12.0;

DHTesp dhtSensor;
Adafruit_MPU6050 mpu;
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

String mqttTopic;
String clientId;
uint32_t sequenceNumber = 0;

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

  WiFi.begin("Wokwi-GUEST", "", 6);
  Serial.print("Connecting to WiFi");

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\nWiFi connected!");
  Serial.println(WiFi.localIP());

  randomSeed(micros());
  String suffix = String(random(0xFFFF), HEX);
  mqttTopic = "neirouz/esp32-motor-condition-monitor/" + suffix;
  clientId = "wokwi-" + suffix;

  Serial.print("MQTT topic: ");
  Serial.println(mqttTopic);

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
    delay(2000);
    return;
  }

  sensors_event_t accel, gyro, mpuTemperature;
  mpu.getEvent(&accel, &gyro, &mpuTemperature);

  const float ax = accel.acceleration.x;
  const float ay = accel.acceleration.y;
  const float az = accel.acceleration.z;
  const float accelMagnitude = sqrtf(ax * ax + ay * ay + az * az);

  String alert = "NORMAL";
  const bool highTemperature = data.temperature >= HIGH_TEMPERATURE_C;
  const bool highAcceleration = accelMagnitude >= HIGH_ACCELERATION_MPS2;

  if (highTemperature && highAcceleration) {
    alert = "HIGH_TEMP_AND_ACCELERATION";
  } else if (highTemperature) {
    alert = "HIGH_TEMPERATURE";
  } else if (highAcceleration) {
    alert = "HIGH_ACCELERATION";
  }

  String payload = "{\"sequence\":";
  payload += String(++sequenceNumber);
  payload += ",\"uptimeMs\":";
  payload += String(millis());
  payload += ",\"temperature\":";
  payload += String(data.temperature, 1);
  payload += ",\"humidity\":";
  payload += String(data.humidity, 0);
  payload += ",\"accelX\":";
  payload += String(ax, 2);
  payload += ",\"accelY\":";
  payload += String(ay, 2);
  payload += ",\"accelZ\":";
  payload += String(az, 2);
  payload += ",\"accelMagnitude\":";
  payload += String(accelMagnitude, 2);
  payload += ",\"alert\":\"";
  payload += alert;
  payload += "\"}";

  if (mqtt.publish(mqttTopic.c_str(), payload.c_str())) {
    Serial.print("Published: ");
    Serial.println(payload);
  } else {
    Serial.println("Publish failed");
  }

  delay(2000);
}
