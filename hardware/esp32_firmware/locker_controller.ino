/*
  ESP32 locker controller STARTER / SAFE BENCH SIMULATION.
  This sketch intentionally does not energize motors or unlock real locks.
  Add validated drivers, interlocks, emergency stop, sensors and independent
  safety review before enabling any physical outputs.
*/
#include <WiFi.h>
#include <WebServer.h>
const char* WIFI_SSID = "YOUR_WIFI";
const char* WIFI_PASSWORD = "YOUR_PASSWORD";
const char* API_TOKEN = "CHANGE_ME";
WebServer server(80);
bool doorClosed[6] = {true,true,true,true,true,true};
void statusHandler() {
  String json = "{\"mode\":\"SAFE_SIMULATION\",\"lockers\":[";
  for (int i=0;i<6;i++) {
    if(i) json += ",";
    json += "{\"id\":"+String(i+1)+",\"door_closed\":"+(doorClosed[i]?"true":"false")+"}";
  }
  json += "]}";
  server.send(200,"application/json",json);
}
void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
  while(WiFi.status()!=WL_CONNECTED){delay(500);Serial.print(".");}
  server.on("/status",HTTP_GET,statusHandler);
  server.begin();
  Serial.println("\nSafe simulation controller online.");
}
void loop(){server.handleClient();}
