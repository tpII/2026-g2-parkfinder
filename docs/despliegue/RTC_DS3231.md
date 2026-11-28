# Reloj de tiempo real DS3231

La Raspberry Pi no tiene un reloj con batería: sin internet, al encender no sabe la hora. ParkFinder registra la hora de ingreso y egreso de cada vehículo y funciona sin internet, así que usa un módulo RTC DS3231 con pila. Al arrancar el servicio, `despliegue/hora_rtc.sh` corrige el RTC con la hora de internet (NTP) si la hay, o carga en el sistema la hora del RTC si no la hay. El servicio solo registra si la hora es confiable: sincronizada por NTP o coincidente con la del RTC.

## Qué se necesita

- Módulo DS3231 (por ejemplo, el ZS-042, que incluye una EEPROM 24C32 que no se usa) con pila CR2032.
- Paquetes `i2c-tools` y `util-linux-extra` (este último trae `hwclock` en Raspberry Pi OS Lite).

## Conexión (con la Pi apagada)

| Módulo DS3231 | Raspberry Pi (conector GPIO) |
|---|---|
| VCC | Pin 1 (3,3 V) |
| GND | Pin 6 (GND) |
| SDA | Pin 3 (GPIO 2) |
| SCL | Pin 5 (GPIO 3) |
| 32K, SQW | Sin conectar |

El módulo se alimenta con **3,3 V**, no con 5 V: con 5 V, su circuito de carga puede dañar una pila CR2032 (que no es recargable), y las líneas I2C quedarían a 5 V, que la Pi no tolera.

## Instalación

1. Instalar los paquetes y habilitar I2C:

   ```bash
   sudo apt install -y i2c-tools util-linux-extra
   sudo raspi-config nonint do_i2c 0
   sudo reboot
   ```

2. Comprobar que se ve el módulo: `sudo i2cdetect -y 1` tiene que mostrar `68`.
3. Activar el _driver_ agregando al final de `/boot/firmware/config.txt`:

   ```
   dtoverlay=i2c-rtc,ds3231
   ```

   y reiniciar. Ahora `i2cdetect` muestra `UU` en `68` y existe `/dev/rtc0`.

4. Poner en hora el RTC una vez, con internet:

   ```bash
   timedatectl              # "System clock synchronized: yes"
   sudo hwclock -w --utc    # guarda la hora del sistema en el RTC
   sudo hwclock -r          # muestra la hora del RTC
   ```

   Sin internet, se puede fijar la hora a mano con `sudo date -s "AAAA-MM-DD HH:MM:SS"` y guardarla con `sudo hwclock -w --utc`.

5. Instalar el servicio de ParkFinder, que ejecuta `hora_rtc.sh` antes de arrancar (ver el README).

## Verificación

Apagar la Pi, dejarla sin alimentación unos minutos y encenderla **sin internet**:

```bash
timedatectl                                     # sin sincronizar, pero con la hora correcta
cat /sys/class/rtc/rtc0/since_epoch; date +%s   # deben coincidir
journalctl -u parkfinder -b | grep hora_rtc     # "hora cargada desde el RTC"
```

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `i2cdetect` no muestra `68` | Cableado (SDA y SCL invertidos, o falta GND) o I2C sin habilitar |
| No existe `/dev/rtc0` | Falta la línea `dtoverlay` en `config.txt` |
| `hwclock -r` da error | Pila agotada o mal colocada |
| El servicio informa que la hora no es confiable | El RTC no está en hora (paso 4) |
