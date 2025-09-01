#include "DHT.h"
// Define the pin and sensor type
#define DHTPIN 2         // Digital pin connected to DHT11
#define DHTTYPE DHT11    // DHT11 sensor

#include <ArduinoBLE.h>
#include <Arduino_LSM6DS3.h>  // IMU sensor

DHT dht(DHTPIN, DHTTYPE);

// BLE service and characteristic UUIDs
BLEService envService("181A"); // environmental service
BLECharacteristic tempCharacteristic("19B10001-E8F2-537E-4F6C-D104768A1214", BLERead | BLENotify, 32); // characteristic for temp
BLEDescriptor tempDesc("2901", "Temperature °C"); // 2901 is human readable description
BLECharacteristic humidityCharacteristic("19B10002-E8F2-537E-4F6C-D104768A1214", BLERead | BLENotify, 32); // for humidity
BLEDescriptor humidityDesc("2901", "Humidity %");

BLEService ledService("19B20000-E8F2-537E-4F6C-D104768A1214"); 
BLECharacteristic ledCharacteristic(
  "19B20001-E8F2-537E-4F6C-D104768A1214",
  BLEWrite | BLERead,
  1  // Single byte: 0 = off, 1 = on
);

unsigned long lastUpdate = 0;
const unsigned long updateInterval = 5000; // 5 second

void setup() {
  Serial.begin(9600);

  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  Serial.println("DHT11 Sensor Test");
  dht.begin();

  if (!IMU.begin()) {
    Serial.println("Failed to initialize IMU!");
    while (1);
  }

  if (!BLE.begin()) {
    Serial.println("Starting BLE failed!");
    while (1);
  }

  // advertise both environmental and led service
  BLE.setLocalName("Angus_Arduino");
  BLE.setAdvertisedService(envService);
  BLE.setAdvertisedService(ledService);

  // add descriptors to characteristics, then register them to the environmental service
  tempCharacteristic.addDescriptor(tempDesc);
  humidityCharacteristic.addDescriptor(humidityDesc);

  envService.addCharacteristic(tempCharacteristic);
  envService.addCharacteristic(humidityCharacteristic);

  ledService.addCharacteristic(ledCharacteristic);

  BLE.addService(envService);
  BLE.addService(ledService);

  // Set default values for temp and humidity to 0
  tempCharacteristic.setValue("0.00");
  humidityCharacteristic.setValue("0.00");

  // Set default LED state to off
  uint8_t off = 0; // single byte int
  ledCharacteristic.writeValue(off);

  BLE.advertise();
  Serial.println("BLE temp + humidity advertising service started");
  Serial.println("BLE LED Control service started");
}

void loop() {
  BLE.poll();

  if (ledCharacteristic.written()) {
    uint8_t value = *ledCharacteristic.value(); // dereference the pointer for characteristic value
    if (value == 0) {
      digitalWrite(LED_BUILTIN, LOW);
      Serial.println("LED OFF");
    } else {
      digitalWrite(LED_BUILTIN, HIGH);
      Serial.println("LED ON");
    }
  }
  
  // periodic update
  if (millis() - lastUpdate >= updateInterval) {
    lastUpdate = millis();

    // Read sensors
    float temp = dht.readTemperature();
    float humidity = dht.readHumidity();

    if (isnan(temp) || isnan(humidity)) {
      Serial.println("Failed to read from DHT sensor!");
      return;
    }

    // Send as simple text strings
    String tempString = String(temp, 2);
    tempCharacteristic.setValue(tempString.c_str()); // convert Arduino String object to char*

    String humidityString = String(humidity, 2);
    humidityCharacteristic.setValue(humidityString.c_str());

    Serial.println("Sent Temp: " + tempString + "  Hum: " + humidityString);
  }
}

