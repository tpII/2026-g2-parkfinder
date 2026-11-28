# Arranque desde el _pendrive_ con la cámara conectada

ParkFinder corre en una Raspberry Pi 3 B+ con el sistema en un _pendrive_ USB. Con la cámara USB conectada, el arranque directo desde USB de la Pi 3 B+ puede no llegar a detectar el _pendrive_, porque enumera también la cámara. Para evitarlo, la Pi arranca desde una tarjeta microSD que solo contiene el cargador de arranque (`bootcode.bin`), y desde ahí carga el sistema del _pendrive_. Es el modo _bootcode.bin-only_ de la documentación oficial:

- Raspberry Pi, _Special bootcode.bin-only boot mode_: https://www.raspberrypi.com/documentation/computers/raspberry-pi.html
- Caso con la misma placa y la misma cámara: https://community.octoprint.org/t/cant-boot-from-ssd-with-usb-camera-connected/29301

## Qué se necesita

- Una tarjeta microSD de cualquier capacidad (se usan unos pocos KB).
- El archivo `bootcode.bin` del sistema instalado en el _pendrive_ (está en `/boot/firmware/bootcode.bin`).

## Pasos

1. Copiar `bootcode.bin` desde la Pi a la PC:

   ```bash
   scp g2@parkfinder.local:/boot/firmware/bootcode.bin .
   ```

2. Formatear la microSD en **FAT32**. El formateo borra todo su contenido.
3. Copiar a la raíz de la tarjeta:
   - `bootcode.bin`;
   - un archivo vacío llamado `timeout`, sin extensión, que alarga la espera del dispositivo USB.
4. Con la Pi apagada, insertar la microSD, dejar conectados el _pendrive_ y la cámara, y encenderla.

## Verificación

Con la Pi encendida, por SSH:

```bash
findmnt -n -o SOURCE /               # la raíz está en el pendrive (/dev/sda2)
findmnt -n -o SOURCE /boot/firmware  # también en el pendrive (/dev/sda1)
ls /dev/video0                       # la cámara está presente
```

Conviene repetir varios arranques en frío (`sudo poweroff`, esperar a que el LED verde deje de parpadear, desconectar y volver a conectar la alimentación).

## Observaciones

- La microSD tiene que quedar colocada: sin ella, la Pi vuelve a intentar el arranque directo desde USB.
- Las actualizaciones del sistema (`apt upgrade`) se instalan en el _pendrive_ y no requieren tocar la tarjeta.
- Si el modo _bootcode.bin-only_ no alcanza, la alternativa es copiar a la tarjeta toda la partición de arranque (`/boot/firmware`), dejando en `cmdline.txt` el `root=PARTUUID=...` del _pendrive_.
