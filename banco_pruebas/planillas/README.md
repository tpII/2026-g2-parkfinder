# Planillas de prueba

Dos planillas, para las pruebas en la maqueta:

- `escenas_banco.csv`: escenas fijas del banco de capturas. Las ejecuta `../correr_escenas.py`, que llama a `../capturar_banco.py` para cada una.
- `secuencias_corridas.csv`: orden en que entran los autos en cada corrida con el sistema completo. Lo usa `../resumen_corrida.py --corrida` para saber qué patente se esperaba en cada entrada y separar los errores silenciosos.

Patentes de prueba, todas impresas con `../generar_patentes.py` en la tipografía FE-Schrift: el grupo `actuales` (BJ741CY, RE483UK, MPT236, XSO059) y el grupo `nuevas` (AJ606JC, JU160OC, CY696VJ, OD806UY, JUC606, OVY360, ICJ068, GUO660). Las del grupo `nuevas` llevan un 6 y letras que Tesseract tiende a confundir (J, U, O, C, V, Y).

## Banco de capturas

Se hace con el servicio `parkfinder` detenido, porque el servicio usa la cámara. Cada escena toma 10 capturas.

```
sudo systemctl stop parkfinder
cd ~/parkfinder/banco_pruebas
../venv/bin/python correr_escenas.py --grupo actuales
../venv/bin/python correr_escenas.py --grupo nuevas
```

Posiciones vistas desde la cámara: `izq_1cm` y `der_1cm` corren las dos cajas 1 cm con la regla. Así se mide el margen de las zonas.

| Escena | Grupo | Posición | Plaza 1 | Plaza 2 | Hecha |
|---|---|---|---|---|---|
| E01 | actuales | centrada | BJ741CY | RE483UK | |
| E02 | actuales | centrada | RE483UK | BJ741CY | |
| E03 | actuales | centrada | MPT236 | XSO059 | |
| E04 | actuales | centrada | XSO059 | MPT236 | |
| E05 | actuales | izq_1cm | BJ741CY | RE483UK | |
| E06 | actuales | der_1cm | BJ741CY | RE483UK | |
| E07 | actuales | izq_1cm | MPT236 | XSO059 | |
| E08 | actuales | der_1cm | MPT236 | XSO059 | |
| E09 | actuales | centrada | VACIA | VACIA | |
| E10 | actuales | centrada | BJ741CY | VACIA | |
| E11 | actuales | centrada | VACIA | RE483UK | |
| E12 | nuevas | centrada | AJ606JC | JUC606 | |
| E13 | nuevas | centrada | JUC606 | AJ606JC | |
| E14 | nuevas | centrada | JU160OC | OVY360 | |
| E15 | nuevas | centrada | OVY360 | JU160OC | |
| E16 | nuevas | centrada | CY696VJ | ICJ068 | |
| E17 | nuevas | centrada | ICJ068 | CY696VJ | |
| E18 | nuevas | centrada | OD806UY | GUO660 | |
| E19 | nuevas | centrada | GUO660 | OD806UY | |
| E20 | nuevas | izq_1cm | AJ606JC | JUC606 | |
| E21 | nuevas | der_1cm | AJ606JC | JUC606 | |
| E22 | nuevas | izq_1cm | JU160OC | OVY360 | |
| E23 | nuevas | der_1cm | JU160OC | OVY360 | |
| E24 | nuevas | izq_1cm | CY696VJ | ICJ068 | |
| E25 | nuevas | der_1cm | CY696VJ | ICJ068 | |
| E26 | nuevas | izq_1cm | OD806UY | GUO660 | |
| E27 | nuevas | der_1cm | OD806UY | GUO660 | |

## Corridas con el sistema completo

Las corridas se hacen con el servicio corriendo. Cada entrada sigue estos pasos:

1. Poner el auto en la plaza indicada.
2. Esperar el registro en el tótem y, si hay relectura, esperar a que termine.
3. Sacar el auto.

Se anota la hora de inicio de cada corrida para el `--desde`.

| Corrida | Qué mide | Entradas |
|---|---|---|
| A1, A2 | Precisión y latencia, un vehículo por vez (RNF01, RNF02). Cada patente entra una vez en cada plaza. | 24 + 24 |
| B | Dos plazas a la vez, como valor medido. Los dos autos de cada par se ponen juntos. | 10 pares |
| C | Integración en la red propia de la Pi, sin internet, solo con las 4 patentes actuales. | 8 |

Resumen de cada corrida, en la Pi:

```
../venv/bin/python resumen_corrida.py --desde 2026-11-26T10:00 --hasta 2026-11-26T10:40 --corrida A1 --csv corrida_A1.csv
```

En la corrida B el orden entre los dos autos de un par no importa: la comparación se hace por plaza.

### Corrida A1

Inicio: ______  Fin: ______

| N.º | Plaza | Patente | Leída | Observación |
|---|---|---|---|---|
| 1 | 1 | XSO059 | | |
| 2 | 2 | OD806UY | | |
| 3 | 1 | ICJ068 | | |
| 4 | 2 | RE483UK | | |
| 5 | 1 | OVY360 | | |
| 6 | 2 | BJ741CY | | |
| 7 | 1 | CY696VJ | | |
| 8 | 2 | AJ606JC | | |
| 9 | 1 | JUC606 | | |
| 10 | 2 | OVY360 | | |
| 11 | 1 | JU160OC | | |
| 12 | 2 | GUO660 | | |
| 13 | 1 | MPT236 | | |
| 14 | 2 | ICJ068 | | |
| 15 | 1 | AJ606JC | | |
| 16 | 2 | CY696VJ | | |
| 17 | 1 | RE483UK | | |
| 18 | 2 | MPT236 | | |
| 19 | 1 | BJ741CY | | |
| 20 | 2 | JUC606 | | |
| 21 | 1 | GUO660 | | |
| 22 | 2 | XSO059 | | |
| 23 | 1 | OD806UY | | |
| 24 | 2 | JU160OC | | |

### Corrida A2

Inicio: ______  Fin: ______

| N.º | Plaza | Patente | Leída | Observación |
|---|---|---|---|---|
| 1 | 1 | OD806UY | | |
| 2 | 2 | GUO660 | | |
| 3 | 1 | BJ741CY | | |
| 4 | 2 | XSO059 | | |
| 5 | 1 | JUC606 | | |
| 6 | 2 | OVY360 | | |
| 7 | 1 | CY696VJ | | |
| 8 | 2 | ICJ068 | | |
| 9 | 1 | MPT236 | | |
| 10 | 2 | JU160OC | | |
| 11 | 1 | ICJ068 | | |
| 12 | 2 | RE483UK | | |
| 13 | 1 | AJ606JC | | |
| 14 | 2 | JUC606 | | |
| 15 | 1 | JU160OC | | |
| 16 | 2 | OD806UY | | |
| 17 | 1 | GUO660 | | |
| 18 | 2 | MPT236 | | |
| 19 | 1 | XSO059 | | |
| 20 | 2 | BJ741CY | | |
| 21 | 1 | OVY360 | | |
| 22 | 2 | AJ606JC | | |
| 23 | 1 | RE483UK | | |
| 24 | 2 | CY696VJ | | |

### Corrida B

Inicio: ______  Fin: ______

| N.º | Plaza | Patente | Leída | Observación |
|---|---|---|---|---|
| 1 | 1 y 2 | MPT236 / JU160OC | | |
| 2 | 1 y 2 | AJ606JC / RE483UK | | |
| 3 | 1 y 2 | RE483UK / MPT236 | | |
| 4 | 1 y 2 | ICJ068 / OD806UY | | |
| 5 | 1 y 2 | JUC606 / GUO660 | | |
| 6 | 1 y 2 | BJ741CY / CY696VJ | | |
| 7 | 1 y 2 | XSO059 / AJ606JC | | |
| 8 | 1 y 2 | GUO660 / XSO059 | | |
| 9 | 1 y 2 | CY696VJ / BJ741CY | | |
| 10 | 1 y 2 | JU160OC / GUO660 | | |

### Corrida C

Con la red propia, sin internet, con el soporte definitivo de la cámara. Un vehículo por vez: las 12 patentes, alternando las plazas. Después de cada registro se busca la patente en el tótem (celular conectado a la red ParkFinder) y se anota si la encontró en la plaza correcta. Se retira la caja antes de colocar la siguiente.

Inicio: ______  Fin: ______

| N.º | Plaza | Patente | Leída | Tótem | Observación |
|---|---|---|---|---|---|
| 1 | 1 | JU160OC | | | |
| 2 | 2 | OVY360 | | | |
| 3 | 1 | GUO660 | | | |
| 4 | 2 | JUC606 | | | |
| 5 | 1 | AJ606JC | | | |
| 6 | 2 | MPT236 | | | |
| 7 | 1 | XSO059 | | | |
| 8 | 2 | CY696VJ | | | |
| 9 | 1 | BJ741CY | | | |
| 10 | 2 | ICJ068 | | | |
| 11 | 1 | RE483UK | | | |
| 12 | 2 | OD806UY | | | |
