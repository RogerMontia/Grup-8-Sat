# Tests

Cada programa prova una sola part del sistema. Els `.ino` s'obren amb l'Arduino IDE i el monitor sèrie ha d'estar a **9600 bauds**.

## Test_Sensor_Distancia

**Connexions:** HC-SR04 amb TRIG al pin 4 i ECHO al pin 5.

1. Puja el test a l'Arduino del satèl·lit i obre el monitor sèrie.
2. Es fa una mesura cada mig segon i un resum cada 10 mesures.
3. Posa un objecte pla a 20 cm i envia `c` per calibrar. Envia `r` per reiniciar les estadístiques.

**Resultat esperat:** `RESULTADO: OK`. Vol dir que almenys 18 de les 20 mesures són correctes i que la mitjana té un error de menys de 2 cm.

## Test_LoRa_Satelit i Test_LoRa_Terra

**Connexions:** un mòdul LoRa a cada placa, als pins 10 (RX) i 11 (TX), i un LED al pin 12 de terra.

1. Puja cada test a la seva placa i obre el monitor sèrie de terra, amb el final de línia **Nova línia**.
2. Escriu `INICIAR`, `PARAR` o `REANUDAR`.

**Resultat esperat:** a terra arriba un batec (`5:`) cada 4 segons i, després d'`INICIAR`, una temperatura simulada cada 2 segons. Si apagues el satèl·lit, el LED del pin 12 s'encén al cap de 10 segons.

> Aquests tests envien text, com a la versió 3. Serveixen per provar els mòduls i els cables, no el protocol binari de la versió 4.

## Test_Alarmas

**Connexions:** LEDs als pins 12, 7, 6 i 5 i brunzidor al pin 8. No cal LoRa ni Python.

1. Puja el test a l'Arduino de terra i obre el monitor sèrie.
2. Comprova que sona i s'encén el que diu cada pas. Dura uns 73 segons.

**Resultat esperat:** cada alarma encén el seu LED i fa el seu so.

## Interficies_antigues

Primeres versions de la interfície en Python, conservades per veure com ha evolucionat el projecte. Fan servir els missatges de text antics i **no funcionen amb els Arduinos de la versió 4**. Cal posar el port sèrie a la variable `device`.
