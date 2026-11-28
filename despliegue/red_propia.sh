#!/bin/bash
# Red propia de ParkFinder en la Raspberry Pi: broker con usuario y permisos,
# y punto de acceso WiFi para el ESP32 y el tótem, sin internet.
#
# Se ejecuta en la Pi, con sudo, desde ~/parkfinder:
#
#   sudo despliegue/red_propia.sh broker   Mosquitto sin acceso anónimo, con
#                                          los usuarios esp32 y parkfinder-pi y
#                                          los permisos de parkfinder.acl.
#                                          Pide las claves (no se muestran) y
#                                          escribe config/mqtt.env. No toca la
#                                          red: se puede hacer por SSH.
#   sudo despliegue/red_propia.sh ap       Crea (la primera vez) y levanta la
#                                          red "ParkFinder". Corta la conexión
#                                          WiFi actual y, con ella, el SSH.
#   sudo despliegue/red_propia.sh volver   Baja la red propia y vuelve a la red
#                                          WiFi que había antes (mantenimiento,
#                                          internet). Desde la red ParkFinder:
#                                          ssh g2@10.42.0.1
#   sudo despliegue/red_propia.sh estado   Muestra qué red está activa y si el
#                                          broker pide usuario.
#
# Con la red propia, la Pi queda en 10.42.0.1 y reparte direcciones a quien se
# conecta (ESP32 y tótem). El tótem se abre en http://10.42.0.1 (o
# http://parkfinder.local). La red propia queda como la de mayor prioridad:
# al encender, la Pi la levanta sola.
#
# Guía completa: docs/despliegue/RED_PROPIA.md

set -euo pipefail

RAIZ=/home/g2/parkfinder
AP=parkfinder-ap                    # nombre de la conexión en NetworkManager
SSID=ParkFinder
IP_AP=10.42.0.1/24
CANAL=6                             # 2,4 GHz: el ESP32 no admite 5 GHz
RED_ANTERIOR="$RAIZ/config/red_anterior"   # nombre de la conexión a la que se vuelve

if [ "$(id -u)" -ne 0 ]; then
    echo "Ejecutar con sudo: sudo $0 $*" >&2
    exit 1
fi

pedir_clave() {   # pedir_clave "texto" -> imprime la clave (mínimo 8 caracteres)
    local clave otra
    while true; do
        read -r -s -p "$1: " clave; echo >&2
        read -r -s -p "Repetir: " otra; echo >&2
        if [ "$clave" != "$otra" ]; then echo "No coinciden." >&2; continue; fi
        if [ ${#clave} -lt 8 ]; then echo "Mínimo 8 caracteres." >&2; continue; fi
        printf '%s' "$clave"
        return
    done
}

broker() {
    echo "== Broker: usuario y permisos"
    # Otros archivos de conf.d que definan un listener o el acceso anónimo
    # chocarían con parkfinder.conf: se guardan aparte.
    local respaldo="/etc/mosquitto/conf.d.respaldo_$(date +%F_%H%M%S)"
    for f in /etc/mosquitto/conf.d/*.conf; do
        [ -e "$f" ] || continue
        [ "$(basename "$f")" = parkfinder.conf ] && continue
        if grep -qE '^\s*(listener|allow_anonymous|port)\b' "$f"; then
            mkdir -p "$respaldo"
            mv "$f" "$respaldo/"
            echo "   $f movido a $respaldo"
        fi
    done

    local clave_esp32 clave_pi
    clave_esp32=$(pedir_clave "Clave del usuario esp32 (va en credenciales.h)")
    clave_pi=$(pedir_clave "Clave del usuario parkfinder-pi (servicio de la Pi)")

    install -m 644 "$RAIZ/despliegue/mosquitto/parkfinder.conf" /etc/mosquitto/conf.d/parkfinder.conf
    install -m 640 -o root -g mosquitto "$RAIZ/despliegue/mosquitto/parkfinder.acl" /etc/mosquitto/parkfinder.acl
    rm -f /etc/mosquitto/passwd
    install -m 640 -o root -g mosquitto /dev/null /etc/mosquitto/passwd
    mosquitto_passwd -b /etc/mosquitto/passwd esp32 "$clave_esp32"
    mosquitto_passwd -b /etc/mosquitto/passwd parkfinder-pi "$clave_pi"

    install -m 600 -o g2 -g g2 /dev/null "$RAIZ/config/mqtt.env"
    printf 'MQTT_USUARIO=parkfinder-pi\nMQTT_CLAVE=%s\n' "$clave_pi" > "$RAIZ/config/mqtt.env"

    systemctl restart mosquitto
    sleep 1
    if ! systemctl is-active --quiet mosquitto; then
        echo "Mosquitto no arrancó con la configuración nueva:" >&2
        journalctl -u mosquitto -n 15 --no-pager >&2
        exit 1
    fi
    systemctl restart parkfinder
    echo "   Mosquitto pide usuario; config/mqtt.env escrito; parkfinder reiniciado."
    echo "   Falta: credenciales.h del ESP32 con MQTT_USUARIO \"esp32\" y su clave."
}

ap() {
    echo "== Red propia \"$SSID\""
    # Recordar la red WiFi actual para poder volver.
    local actual
    actual=$(nmcli -t -f NAME,TYPE con show --active | awk -F: '$2=="802-11-wireless"{print $1; exit}')
    if [ -n "$actual" ] && [ "$actual" != "$AP" ]; then
        echo "$actual" > "$RED_ANTERIOR"
        echo "   Red anterior: $actual (se vuelve con: sudo $0 volver)"
    fi

    if ! nmcli -t -f NAME con show | grep -qx "$AP"; then
        local clave
        clave=$(pedir_clave "Clave de la red $SSID (WPA2, va en credenciales.h y en el tótem)")
        nmcli con add type wifi ifname wlan0 con-name "$AP" autoconnect yes \
            ssid "$SSID" mode ap 802-11-wireless.band bg 802-11-wireless.channel "$CANAL" \
            ipv4.method shared ipv4.addresses "$IP_AP" ipv6.method disabled \
            wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp \
            wifi-sec.group ccmp wifi-sec.psk "$clave" >/dev/null
        echo "   Conexión $AP creada."
    fi
    nmcli con modify "$AP" connection.autoconnect yes connection.autoconnect-priority 100
    echo "   Levantando $SSID: la conexión actual (y el SSH) se corta ahora."
    nmcli con up "$AP"
}

volver() {
    echo "== Vuelta a la red anterior"
    nmcli con modify "$AP" connection.autoconnect no || true
    nmcli con down "$AP" || true
    if [ -s "$RED_ANTERIOR" ]; then
        nmcli con up "$(cat "$RED_ANTERIOR")"
    else
        echo "No se guardó la red anterior; elegir una de:" >&2
        nmcli -t -f NAME,TYPE con show | awk -F: '$2=="802-11-wireless"{print "   " $1}' >&2
        exit 1
    fi
    echo "   Para volver a la red propia: sudo $0 ap"
}

estado() {
    nmcli -t -f NAME,TYPE,DEVICE con show --active
    ip -4 -br addr show wlan0 || true
    if grep -qs '^allow_anonymous false' /etc/mosquitto/conf.d/parkfinder.conf; then
        echo "broker: con usuario y permisos"
    else
        echo "broker: sin usuario (acceso anónimo)"
    fi
}

case "${1:-}" in
    broker) broker ;;
    ap)     ap ;;
    volver) volver ;;
    estado) estado ;;
    *) sed -n '2,25p' "$0"; exit 1 ;;
esac
