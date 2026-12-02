 #include "DHTesp.h"
#include <WiFi.h>
#include <PubSubClient.h>

const int DHT_PIN = 15;
const int vibrationPin = 34;

const char* mqttServer = "broker.hivemq.com";
const int mqttPort = 1883;

DHTesp dhtSensor;
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

String mqttTopic;
String clientId;

void setup() {
  Serial.begin(115200);
  dhtSensor.setup(DHT_PIN, DHTesp::DHT22);

  WiFi.begin("Wokwi-GUEST", "", 6);
  Serial.print("Connecting to WiFi");

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\nWiFi connected!");
  Serial.println(WiFi.localIP());

  // Give this demo a topic name and MQTT client ID.
  randomSeed(micros());
  String suffix = String(random(0xFFFF), HEX);
  mqttTopic = "stage/esp32-demo/" + suffix;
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
  int vibration = analogRead(vibrationPin);
String alert = "NORMAL";

if (data.temperature >= 40.0 && vibration >= 3000) {
  alert = "HIGH_TEMPERATURE_AND_VIBRATION";
} else if (data.temperature >= 40.0) {
  alert = "HIGH_TEMPERATURE";
} else if (vibration >= 3000) {
  alert = "HIGH_VIBRATION";
}

String payload = "{\"temperature\":";
payload += String(data.temperature, 1);
payload += ",\"humidity\":";
payload += String(data.humidity, 0);
payload += ",\"vibration\":";
payload += String(vibration);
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
