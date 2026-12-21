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

## Tests de Python

`Test_Gràfiques`, `Test_Checksum` i `Test_Ficheros` s'executen a l'ordinador, amb l'Arduino de terra connectat per USB. Abans de començar:

- Canvia `COM3` a la variable `device` pel port del teu Arduino.
- Tanca el monitor sèrie de l'Arduino IDE.
- Puja als dos Arduinos el codi de la versió que demana cada test. Les versions 2 i 3 són a les etiquetes `Versió2` i `Versió3` del repositori.

| Fitxer | Missatges que entén | Codi dels Arduinos |
|---|---|---|
| `Grafica temperatura.py` | Text, com `1:23.4` | Els de les primeres proves |
| `Grafica de radar.py` | Text, sense checksum | Versió 2 |
| `Ficheros 1.py` | Text, sense checksum | Versió 2 |
| `Checksum 1.py` | Text, amb checksum | Versió 3 |
| `Grafica òrbita 3D.py` | Protocol binari | Versió 4 |

### Test_Gràfiques

1. Executa el fitxer de la gràfica que vulguis provar.
2. Als de radar i òrbita, prem **INICIAR**. El de temperatura no té botons i dibuixa el que va arribant.

**Resultat esperat:** la gràfica s'actualitza cada vegada que arriba una dada. A la de l'òrbita, prem **VER ÓRBITA** per veure la posició del satèl·lit en 3D.

> `Grafica temperatura.py` espera un número a cada missatge. S'atura si en rep un sense número, com el batec (`5:`).

### Test_Checksum

1. Executa `Checksum 1.py` des d'un terminal, per poder llegir els missatges, i prem **INICIAR**.
2. Mira el que surt al terminal cada vegada que arriba un missatge.

**Resultat esperat:** `Mensaje correcto:` quan el checksum coincideix i `Mensaje corrupto. Se descarta.` quan no. Els missatges descartats no surten a les gràfiques.

### Test_Ficheros

1. Executa `Ficheros 1.py`, prem **INICIAR** i deixa que arribin unes quantes dades.
2. Obre la carpeta `Datos`, que es crea al costat del test.

**Resultat esperat:** hi ha un fitxer per a cada tipus de dada (`temperatura.txt`, `humedad.txt`, `distancia.txt`...) i cada línia porta la data i l'hora.

## Interficies_antigues

Primeres versions de la interfície en Python, conservades per veure com ha evolucionat el projecte. Fan servir els missatges de text antics i **no funcionen amb els Arduinos de la versió 4**. Cal posar el port sèrie a la variable `device`.
