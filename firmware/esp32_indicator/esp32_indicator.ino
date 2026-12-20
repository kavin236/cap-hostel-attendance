/*
 * CAP - Smart Hostel Attendance Management System
 * ESP32-WROOM-32 Hardware Indicator Firmware
 *
 * Team The Outlaws - KPR Institute of Engineering and Technology
 * Hardware Connections (Appendix B & E):
 *   - Green LED (+ 220 ohm resistor) : GPIO 25
 *   - Red LED   (+ 220 ohm resistor) : GPIO 26
 *   - Active Buzzer (5V module)      : GPIO 27
 *   - Optional PIR Motion Sensor     : GPIO 33
 */

#include <WiFi.h>
#include <HTTPClient.h>

// Wi-Fi credentials (update before flashing)
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Flask backend recognition-state endpoint (update with laptop IP or deployed URL)
const char* STATE_URL = "http://192.168.1.100:5000/api/state";

// GPIO pin assignments
const int GREEN_LED_PIN = 25;
const int RED_LED_PIN   = 26;
const int BUZZER_PIN    = 27;
const int PIR_PIN       = 33;

const unsigned long POLL_INTERVAL_MS = 500;

String lastStatus = "idle";
long lastEventId = -1;

String extractJsonString(const String& json, const String& key) {
  String pattern = "\"" + key + "\"";
  int keyIndex = json.indexOf(pattern);
  if (keyIndex < 0) return "";
  int colonIndex = json.indexOf(':', keyIndex + pattern.length());
  if (colonIndex < 0) return "";
  int firstQuote = json.indexOf('"', colonIndex + 1);
  if (firstQuote < 0) return "";
  int secondQuote = json.indexOf('"', firstQuote + 1);
  if (secondQuote < 0) return "";
  return json.substring(firstQuote + 1, secondQuote);
}

long extractJsonLong(const String& json, const String& key, long fallback) {
  String pattern = "\"" + key + "\"";
  int keyIndex = json.indexOf(pattern);
  if (keyIndex < 0) return fallback;
  int colonIndex = json.indexOf(':', keyIndex + pattern.length());
  if (colonIndex < 0) return fallback;

  int start = colonIndex + 1;
  while (start < (int)json.length() && (json[start] == ' ' || json[start] == '\t')) {
    start++;
  }
  int end = start;
  while (end < (int)json.length() && isDigit(json[end])) {
    end++;
  }
  if (end == start) return fallback;
  return json.substring(start, end).toInt();
}

void setIndicators(const String& status, long eventId) {
  if (status == "recognized") {
    digitalWrite(GREEN_LED_PIN, HIGH);
    digitalWrite(RED_LED_PIN, LOW);

    // Sound one short beep per new recognition event
    if (lastStatus != "recognized" || (eventId >= 0 && eventId != lastEventId)) {
      tone(BUZZER_PIN, 2000, 150);
    }
  } else if (status == "unknown") {
    digitalWrite(GREEN_LED_PIN, LOW);
    digitalWrite(RED_LED_PIN, HIGH);
    noTone(BUZZER_PIN);
  } else {
    digitalWrite(GREEN_LED_PIN, LOW);
    digitalWrite(RED_LED_PIN, LOW);
    noTone(BUZZER_PIN);
  }

  lastStatus = status;
  if (eventId >= 0) {
    lastEventId = eventId;
  }
}

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.print("Connecting to Wi-Fi ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 40) {
    delay(250);
    Serial.print(".");
    attempts++;
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Connected! ESP32 IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("Wi-Fi connection failed; retrying in next cycle.");
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(GREEN_LED_PIN, OUTPUT);
  pinMode(RED_LED_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(PIR_PIN, INPUT);

  digitalWrite(GREEN_LED_PIN, LOW);
  digitalWrite(RED_LED_PIN, LOW);
  noTone(BUZZER_PIN);

  connectWiFi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    delay(POLL_INTERVAL_MS);
    return;
  }

  HTTPClient http;
  http.setTimeout(2500);
  http.begin(STATE_URL);
  int httpCode = http.GET();

  if (httpCode == HTTP_CODE_OK) {
    String payload = http.getString();
    payload.trim();

    String status = extractJsonString(payload, "status");
    if (status.length() == 0) {
      // Support plain-text /api/state?format=text fallback as well
      if (payload == "recognized" || payload == "unknown" || payload == "idle") {
        status = payload;
      } else {
        status = "idle";
      }
    }
    long eventId = extractJsonLong(payload, "event_id", -1);
    setIndicators(status, eventId);

    Serial.print("State: ");
    Serial.print(status);
    Serial.print(" | PIR: ");
    Serial.println(digitalRead(PIR_PIN));
  } else {
    // Keep last known state on brief network interruption (Appendix G)
    Serial.print("HTTP poll error: ");
    Serial.println(httpCode);
  }

  http.end();
  delay(POLL_INTERVAL_MS);
}
