// CubeSat MK-1 final STM32 code: all sensors -> one "S,..." line per second on A9 (to the Pi)
#include <Wire.h>
#include <DHT.h>
#include <Adafruit_BMP280.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <TinyGPS++.h>

const uint8_t MPU_ADDR = 0x68;
const int GAS_PINS[6] = {PA0, PA1, PA4, PA5, PA6, PA7};
const float DIVIDER = 1.0;                 // no resistors fitted yet (use 2.0 with 10k/10k)
const unsigned long WARMUP = 300000;       // gas sensors: 5 minutes, then auto zero
const bool GAS_FITTED = true;          // false for review 1 (gas board not connected)
const float GAS_ALERT = 20.0;              // percent above clean air

DHT dht(PB5, DHT11);
Adafruit_BMP280 bmp;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
Uart gpsPort(PA3, PA2);                    // GPS TX -> A3, GPS RX -> A2
TinyGPSPlus gps;
bool bmpOk = false, mpuOk = false, oledOk = false, gasReady = false;
float base = 0, gasZero[6];
unsigned long last = 0;

float readGas(int pin) {
  long sum = 0;
  for (int i = 0; i < 64; i++) sum += analogRead(pin);
  return sum / 64.0 * 3.3 / 4095.0 * DIVIDER;
}

bool startMPU() {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write((uint8_t)0x6B);
  Wire.write((uint8_t)0);
  return Wire.endTransmission() == 0;
}

bool readMPU(float &roll, float &pitch) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write((uint8_t)0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MPU_ADDR, (size_t)6) < 6) return false;
  int16_t ax = (Wire.read() << 8) | Wire.read();
  int16_t ay = (Wire.read() << 8) | Wire.read();
  int16_t az = (Wire.read() << 8) | Wire.read();
  float x = ax, y = ay, z = az;
  roll = atan2(y, z) * 57.3;
  pitch = atan2(-x, sqrt(y * y + z * z)) * 57.3;
  return true;
}

String num(float v, int digits) {
  if (isnan(v)) return "-";
  String s = String(v, digits);
  s.trim();
  return s;
}

void setup() {
  Serial1.begin(115200);
  gpsPort.begin(9600);
  analogReadResolution(12);
  Wire.setSDA(PB7);
  Wire.setSCL(PB6);
  Wire.begin();
  dht.begin();
  bmpOk = bmp.begin(0x76) || bmp.begin(0x77);
  mpuOk = startMPU();
  oledOk = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  delay(2000);
  if (bmpOk) base = bmp.readPressure() / 100.0;
}

void loop() {
  while (gpsPort.available()) gps.encode(gpsPort.read());
  if (millis() - last < 1000) return;
  last = millis();

  // gas: zero automatically after warm-up
  if (!gasReady && millis() > WARMUP) {
    for (int i = 0; i < 6; i++) gasZero[i] = readGas(GAS_PINS[i]);
    gasReady = true;
  }
  String gas[6];
  bool alarm = false;
  for (int i = 0; i < 6; i++) {
    if (!GAS_FITTED) { gas[i] = "-"; continue; }
    if (!gasReady || gasZero[i] < 0.01) { gas[i] = "W"; continue; }
    float volts = readGas(GAS_PINS[i]);
    if (volts / DIVIDER > 2.8) {
      Serial1.print("WARNING: gas sensor ");
      Serial1.print(i + 1);
      Serial1.print(" pin at ");
      Serial1.print(volts / DIVIDER, 2);
      Serial1.println(" V");
    }
    float change = (volts / gasZero[i] - 1.0) * 100.0;
    if (change > GAS_ALERT) alarm = true;
    gas[i] = num(change, 0);
  }

  float t = dht.readTemperature(), h = dht.readHumidity();
  float hpa = bmpOk ? bmp.readPressure() / 100.0 : NAN;
  float alt = bmpOk ? bmp.readAltitude(base) : NAN;
  float roll = NAN, pitch = NAN;
  if (mpuOk) readMPU(roll, pitch);
  bool fix = gps.location.isValid() && gps.location.age() < 5000;
  int sats = gps.satellites.isValid() ? gps.satellites.value() : 0;

  // S,temp,hum,hPa,alt,roll,pitch,lat,lon,sats,gas1..gas6*checksum
  String line = "S," + num(t, 1) + "," + num(h, 0) + "," + num(hpa, 1) + "," + num(alt, 1) + "," +
                num(roll, 0) + "," + num(pitch, 0) + ",";
  if (fix) line += String(gps.location.lat(), 6) + "," + String(gps.location.lng(), 6);
  else line += "-,-";
  line += "," + String(sats);
  for (int i = 0; i < 6; i++) line += "," + gas[i];
  uint8_t check = 0;
  for (unsigned int i = 0; i < line.length(); i++) check ^= line[i];
  Serial1.print(line);
  Serial1.print("*");
  if (check < 16) Serial1.print("0");
  Serial1.println(check, HEX);

  if (oledOk) {
    oled.clearDisplay();
    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(1);
    oled.setCursor(22, 4); oled.print("CUBESAT MK-1");
    oled.setCursor(0, 18); oled.print("Temp "); oled.print(num(t, 1)); oled.print("C  "); oled.print(num(h, 0)); oled.print("%");
    oled.setCursor(0, 28); oled.print("Alt  "); oled.print(num(alt, 1)); oled.print(" m");
    oled.setCursor(0, 38); oled.print("Sats "); oled.print(sats); oled.print(fix ? "  FIX" : "  no fix");
    oled.setCursor(0, 48);
    if (!GAS_FITTED) oled.print("Gas: not fitted");
    else if (!gasReady) { oled.print("Gas warming "); oled.print((WARMUP - millis()) / 60000 + 1); oled.print(" min"); }
    else oled.print(alarm ? "GAS: ALERT!" : "Gas: normal");
    oled.display();
  }
}
