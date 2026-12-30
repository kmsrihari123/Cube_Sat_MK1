// CubeSat MK-1 ground station receiver (ESP32 + Ra-02 / SX1278)
// Prints every packet as: PKT <rssi> <hex bytes>
// ground_station.py reads these lines over USB serial.
#include <SPI.h>
#include <LoRa.h>   // "LoRa" by Sandeep Mistry

// Ra-02 wiring: SCK 18, MISO 19, MOSI 23, NSS 5, RST 14, DIO0 26
void setup() {
  Serial.begin(115200);
  LoRa.setPins(5, 14, 26);
  if (!LoRa.begin(433500000)) {
    Serial.println("LoRa NOT FOUND");
    while (true) delay(1000);
  }
  LoRa.enableCrc();
  Serial.println("READY");
}

void loop() {
  int size = LoRa.parsePacket();
  if (size) {
    Serial.print("PKT ");
    Serial.print(LoRa.packetRssi());
    Serial.print(" ");
    while (LoRa.available()) {
      byte b = LoRa.read();
      if (b < 16) Serial.print("0");
      Serial.print(b, HEX);
    }
    Serial.println();
  }
}
