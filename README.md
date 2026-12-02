# Mia — asistente de voz xiaozhi en ESP32-S3 (breadboard)

Configuración de compilación, idioma y script de provisionamiento WiFi para un
asistente de voz [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) (v2.5.0)
armado en protoboard con la variante de referencia `bread-compact-wifi`.

> **Este repo NO contiene el firmware completo.** El fuente vive en el repositorio
> oficial de 78/xiaozhi-esp32 (MIT). Aquí solo está lo propio de esta build: el
> `sdkconfig` resultante, el archivo de idioma generado y el helper de provisionamiento.

## Hardware

| Parte | Detalle |
|---|---|
| MCU | ESP32-S3 (N16R8) |
| Board del firmware | `bread-compact-wifi` |
| Mic / parlante | según esquema breadboard del board oficial |
| Flash | 16 MB (partición custom `partitions/v2/16m.csv`) |

## Qué incluye este repo

| Archivo | Qué es |
|---|---|
| `sdkconfig` | Config completa con la que se compiló el binario de Mia (board, idioma, particiones). Sin secretos: el firmware NO guarda el WiFi en sdkconfig. |
| `sdkconfig.defaults` | Defaults base del proyecto upstream. |
| `main/assets/lang_config.h` | Archivo de idioma auto-generado (zh-CN con fallback en-US) que quedó de la build. |
| `scripts/wifi_portal.py` | Driver del portal de provisionamiento (192.168.4.1): escanear, enviar SSID, listar/borrar redes guardadas. |

## Compilar y flashear

Requisitos: [ESP-IDF](https://github.com/espressif/esp-idf) **v6.0.1+** (6.1 recomendado).

```bash
# clona el firmware oficial y entra a su carpeta
git clone https://github.com/78/xiaozhi-esp32.git
cd xiaozhi-esp32

idf.py set-target esp32s3

# copia este sdkconfig sobre el del proyecto (o usa menuconfig y elige
# la board bread-compact-wifi + el idioma) y compila:
idf.py build

idf.py -p COMx flash monitor
```

Tras el boot, el firmware se registra contra el server OTA público de xiaozhi
(`api.tenclass.net`) y muestra el código de 6 dígitos para vincularlo a tu agente
en la consola de xiaozhi.

## WiFi (sin tocar el código)

El firmware guarda las redes en NVS del chip vía su portal de configuración —
**nunca en este repo**. Con el dispositivo en modo config (AP `Xiaozhi-XXXX`,
entrar con un click corto del botón BOOT en el arranque):

```bash
python scripts/wifi_portal.py scan
python scripts/wifi_portal.py submit "TU_SSID" "TU_PASSWORD"
python scripts/wifi_portal.py saved
```

El `/submit` solo persiste la red si el dispositivo conecta en ese momento.
Para grabar una red que no está físicamente cerca, broadcastea un AP con ese
SSID/password exactos (hotspot de un teléfono renombrado sirve).

## Estructura del board `bread-compact-wifi`

Definida en el firmware oficial: `main/boards/bread-compact-wifi/` — incluye el
esquema de protoboard (pines de I2S mic/speaker, botones BOOT, LED) en el README
del board upstream.

## Licencia

MIT — el firmware oficial de xiaozhi-esp32 es MIT y este repo hereda la misma
licencia para su config y scripts.
