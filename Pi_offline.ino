#include "esp_camera.h"
#include <WiFi.h>
#include <WebServer.h>

// Red Wi-Fi que creará el ESP32-S3
const char* ssid_ap = "Dispensador";
const char* pass_ap = "12345678"; // Mínimo 8 caracteres
WebServer server(80);

// Pines estándar para ESP32-S3-WROOM CAM (N16R8 / Freenove / S3-EYE)
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  15
#define SIOD_GPIO_NUM   4
#define SIOC_GPIO_NUM   5

#define Y9_GPIO_NUM    16
#define Y8_GPIO_NUM    17
#define Y7_GPIO_NUM    18
#define Y6_GPIO_NUM    12
#define Y5_GPIO_NUM    10
#define Y4_GPIO_NUM     8
#define Y3_GPIO_NUM     9
#define Y2_GPIO_NUM    11

#define VSYNC_GPIO_NUM  6
#define HREF_GPIO_NUM   7
#define PCLK_GPIO_NUM  13

const char PAGINA_HTML[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Prueba Cámara ESP32-S3</title>
  <style>
    body { background: #12161f; color: #f1f5f9; font-family: Arial; text-align: center; padding: 20px; }
    img { max-width: 100%; border-radius: 10px; border: 2px solid #38bdf8; }
  </style>
</head>
<body>
  <h2>Prueba de Cámara ESP32-S3</h2>
  <img id="cam" src="/foto" alt="Cargando cámara...">
  <script>
    const img = document.getElementById('cam');
    setInterval(() => {
      img.src = '/foto?t=' + Date.now();
    }, 250);
  </script>
</body>
</html>
)rawliteral";

void manejarRaiz() {
  server.send(200, "text/html", PAGINA_HTML);
}

void manejarFoto() {
  camera_fb_t * fb = esp_camera_fb_get();
  if (!fb) {
    server.send(500, "text/plain", "Error al capturar imagen");
    return;
  }
  server.sendHeader("Cache-Control", "no-cache, no-store, must-revalidate");
  server.send_P(200, "image/jpeg", (const char *)fb->buf, fb->len);
  esp_camera_fb_return(fb);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\nIniciando prueba de camara...");

  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size   = FRAMESIZE_QVGA; // 320x240 para prueba rápida
  config.jpeg_quality = 12;
  config.fb_count     = 2;
  config.fb_location  = CAMERA_FB_IN_PSRAM;
  config.grab_mode    = CAMERA_GRAB_LATEST;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Error al iniciar la camara: 0x%x\n", err);
    return;
  }
  Serial.println("Camara iniciada correctamente.");
WiFi.mode(WIFI_AP);
  WiFi.softAP(ssid_ap, pass_ap);
  Serial.println("Modo Punto de Acceso iniciado.");
  Serial.print("Conéctate al Wi-Fi 'Dispensador_Asilo' y abre: http://");
  Serial.println(WiFi.softAPIP()); // Siempre será 192.168.4.1
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n¡Conectado!");
  Serial.print("Abre la cámara en: http://");
  Serial.println(WiFi.localIP());

  server.on("/", manejarRaiz);
  server.on("/foto", manejarFoto);
  server.begin();
}

void loop() {
  server.handleClient();
}