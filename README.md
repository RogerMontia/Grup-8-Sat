# Grup-8-Sat

[![CC Grup 8: Roger Montia, Marc Giménez i Nora Fernández](img/portada_grup8.jpg)](https://youtu.be/-yBJpZ4l2WU)

Projecte de comunicació entre un satèl·lit i una estació de terra fet amb dos Arduinos.

El satèl·lit mesura la temperatura i la humitat amb un DHT11 i la distància als objectes que té a prop amb un sensor HC-SR04 muntat sobre un servomotor. També simula la seva posició en òrbita. Envia totes aquestes dades per ràdio LoRa a l'Arduino de terra, que les passa a l'ordinador i avisa de les alarmes amb LEDs i un brunzidor. A l'ordinador, un programa en Python mostra les gràfiques, el radar, l'òrbita i el registre del que ha anat passant. A més, rep paquets de satèl·lits reals a través de la xarxa TinyGS.

Ciències de la Computació · Grup 8: Roger Montia, Marc Giménez i Nora Fernández.

## Vídeos

- Versió 1: https://www.youtube.com/watch?v=b4j67Jj1C08
- Versió 2: https://www.youtube.com/watch?v=dPbrPl-H-1Q
- Versió 3: https://youtu.be/G9eN251NBMU
- Versió 4 (final): https://youtu.be/-yBJpZ4l2WU

## Versions

- **Versió 1**: temperatura i humitat, gràfica a l'ordinador, botons per iniciar, parar i reprendre, alarma quan falla el sensor i LED de pèrdua de comunicació.
- **Versió 2**: radar (sensor de distància amb servo), mitjana de les 10 últimes temperatures (calculada al satèl·lit o a terra), canvi dels períodes des de la interfície i protocol d'aplicació.
- **Versió 3**: checksum per descartar els missatges que arriben alterats, simulació de l'òrbita amb gràfica 2D, mòduls LoRa en lloc del cable i registre d'esdeveniments (ordres, alarmes i observacions) guardat en un fitxer i consultable amb filtres.
- **Versió 4 (final)**: protocol binari, perquè els missatges ocupin pocs bytes en lloc de text. Cada ordre es torna a enviar fins a 4 vegades si el satèl·lit no la confirma. A terra hi ha 4 LEDs i un brunzidor amb un so diferent per a cada alarma. El servo del radar ja no es mou a estrebades, i ara distingim "cap obstacle" de "el sensor no respon". L'òrbita, inclinada 30 graus, es veu en 3D i en 2D. I amb una ESP32 LoRa rebem paquets de satèl·lits reals de la xarxa TinyGS.

## Fitxers

| Fitxer | Contingut |
|---|---|
| `Satèl·lit/Arduino_satelite.ino` | Arduino del satèl·lit: llegeix els sensors, mou el servo, simula l'òrbita i envia les dades. |
| `Recepció/Arduino_tierra.ino` | Arduino de terra: fa de pont entre la ràdio i l'ordinador i controla els LEDs i el brunzidor. |
| `Recepció/python_tierra.py` | Interfície gràfica: gràfiques, radar, òrbita, controls, registre d'esdeveniments i TinyGS. |
| `requirements.txt` | Llibreries de Python necessàries. |
| [`Tests/`](Tests/README_tests.md) | Programes de prova, amb una guia per fer-los servir. |
| `img/` | Imatges d'aquest README. |

El programa crea la carpeta `Datos/` i hi guarda les mesures, les alarmes i els esdeveniments (`eventos.txt`).

## Connexions

![Esquema de connexions del satèl·lit i de l'estació de terra](img/connexions.png)

### Satèl·lit

- DHT11: pin 2
- Servo: pin 3
- HC-SR04: TRIG al pin 4 i ECHO al pin 5
- Comunicació amb terra: pin 10 (RX) i pin 11 (TX)

### Terra

- LED de comunicació (vermell): pin 12
- LED del sensor (groc): pin 7
- LED de temperatura (groc): pin 6
- LED d'ordre no confirmada (blau): pin 5
- Brunzidor: pin 8
- Comunicació amb el satèl·lit: pin 10 (RX) i pin 11 (TX)

Cada LED porta una resistència de 220 Ω.

### Amb cable (versions 1 i 2)

Els pins RX i TX de les dues plaques es creuen i els GND es connecten.

### Amb LoRa (versions 3 i 4)

Cada Arduino porta el seu mòdul LoRa (xip SX1276), connectat igual a les dues plaques:

| Mòdul LoRa | Arduino |
|---|---|
| Pin 5 (TXD) | Pin 10 (RX) |
| Pin 4 (RXD) | Pin 11 (TX), **a través d'un divisor de tensió** |
| VCC | 3,3 V |
| GND | GND |

El mòdul LoRa funciona a 3,3 V i l'Arduino a 5 V. Que l'Arduino rebi 3,3 V pel pin RX no és cap problema, però si li enviem 5 V al RXD del mòdul, pot funcionar malament. Per això el senyal del pin 11 passa per un divisor de tensió que el baixa a uns 3,3 V.

El mòdul LoRa també es comunica per UART, així que el codi continua fent servir `SoftwareSerial` als mateixos pins i no hem hagut de tocar res per passar del cable a LoRa.

### Configuració dels mòduls LoRa

Quan diversos grups proven LoRa alhora, una estació de terra pot rebre els missatges del satèl·lit d'un altre grup. Per evitar-ho, hem posat els nostres mòduls a 447 MHz.

1. Connecta el mòdul LoRa a l'ordinador amb l'adaptador USB-C.
2. Obre el programa **DRF Tool** ([descàrrega](https://www.instructables.com/Make-Lora-Node-and-Lora-Gateway-by-Using-DORJI-DRF/)).
3. Llegeix la configuració actual i canvia la freqüència o l'identificador.
4. Desa la configuració.
5. Fes el mateix amb l'altre mòdul. **Els dos han de tenir la mateixa configuració.**

## Com utilitzar

1. Instal·la la llibreria DHT a l'Arduino IDE.
2. Puja `Arduino_satelite.ino` a l'Arduino del satèl·lit.
3. Puja `Arduino_tierra.ino` a l'Arduino de terra.
4. Connecta l'Arduino de terra a l'ordinador i mira quin port COM fa servir.
5. Posa aquest port a la variable `device` de `python_tierra.py` (ara és `COM6`).
6. Instal·la les llibreries de Python:
   ```
   pip install -r requirements.txt
   ```
7. Executa el programa i prem **Iniciar**:
   ```
   python Recepció/python_tierra.py
   ```

> **Important:** tanca el monitor sèrie de l'Arduino IDE abans d'executar el programa. Windows només deixa que un programa alhora faci servir el port sèrie.

### TinyGS (opcional)

Per rebre paquets de satèl·lits reals cal tenir una estació TinyGS pròpia. Al principi de `python_tierra.py`, posa el teu usuari i la teva contrasenya MQTT a `MQTT_USUARIO` i `MQTT_CONTRASENA`, i el nom de l'estació a `NOMBRE_ESTACION`. Si no hi poses res, la resta del programa funciona igual.

> **No pugis mai aquestes claus al repositori.**

## Ús de la interfície

![Finestra principal, amb els controls i les gràfiques de temperatura](img/interfaz.png)

### Control

- **Iniciar / Parar / Reanudar**: comença, atura o continua l'enviament de dades.
- **Dades actives**: tres caselles per parar o reprendre per separat la temperatura i humitat, la distància i la posició. Funcionen al moment, sense haver de prémer **Aplicar configuració**.
- **Període de temperatura i humitat**: cada quants segons s'envien les dades del DHT11.
- **Període del radar**: cada quants segons es mesura la distància (en mode fix).
- **Període de la posició**: cada quants segons s'envia la posició, de 5 a 255.
- **Orientació**: angle fix del sensor de distància, de 0 a 180 graus.
- **Mode radar**: fix (mira a l'angle triat) o rastreig (va i ve de 0 a 180 graus).
- **Càlcul de la mitjana**: al satèl·lit o a l'ordinador.
- **Temperatura màxima**: límit a partir del qual salta l'alarma de la mitjana.

### Gràfiques

Les gràfiques són dins de la mateixa finestra i s'actualitzen en temps real:

- Temperatura, amb la mitjana de les 10 últimes.
- Radar, amb l'angle del servo i la distància mesurada.
- Òrbita, en 3D i projectada en 2D sobre el pla X-Y.
- Satèl·lit real, amb els paquets rebuts de TinyGS i la potència del senyal de cadascun.

Dels paquets de TinyGS, quan en sabem el format, traiem dades de veritat: la temperatura del MorSat-1 i del CSTP-1.2, la bateria del CSTP-1.2, l'hora i l'òrbita del Tianqi i la posició, l'altura i la velocitat del KOSAR. Els camps els hem deduït comparant els paquets que rebíem amb els valors que publica la web de TinyGS. La resta surten com a «Recibido, datos sin identificar». Si fas doble clic en un paquet, s'obre la fitxa del seu satèl·lit a la web de TinyGS.

| Radar | Satèl·lit real (TinyGS) |
|---|---|
| ![Radar amb els obstacles detectats](img/radar.png) | ![Paquet rebut del satèl·lit Surveillance-433](img/tinygs.png) |

![Òrbita del satèl·lit en 3D i en 2D](img/orbita.png)

### Registre d'esdeveniments

![Finestra del registre d'esdeveniments](img/esdeveniments.png)

Per afegir una observació, escriu el text i prem el botó per guardar-la. Per consultar el registre, tria el dia i el tipus d'esdeveniment que vols veure.

## Protocol d'aplicació

Tots els missatges són paquets binaris amb aquesta forma:

| `0xAA` | tipus | dades | checksum |
|---|---|---|---|
| 1 byte | 1 byte | de 0 a 16 bytes | 1 byte |

Els nombres de més d'un byte s'envien amb el byte baix primer.

### Checksum

Un missatge pot arribar alterat si pel camí es perd un bit o canvia de valor. Per detectar-ho, l'emissor suma el tipus i totes les dades, es queda amb el resultat mòdul 256 perquè càpiga en un byte i l'afegeix al final del paquet. La capçalera `0xAA` no entra a la suma. El receptor fa la mateixa suma i, si no coincideix amb la que ha rebut, descarta el missatge. Si el missatge alterat ve del satèl·lit, l'ordinador també ho apunta com a alarma.

Per exemple, el batec té tipus `0x05` i cap dada, així que s'envia `0xAA 0x05 0x05`. Una lectura de 24,60 °C i 45,00 % d'humitat s'envia com a `AA 01 9C 09 94 11 4B`.

Per provar-ho, l'ordre `9` fa que el satèl·lit espatlli a propòsit el checksum del missatge següent.

### Del satèl·lit a terra

| Tipus | Dades | Significat |
|---|---|---|
| `0x01` | temperatura ×100 i humitat ×100 (2 + 2 bytes) | Dades del DHT11 |
| `0x02` | angle (1 byte) i distància en cm ×100 (4 bytes) | Radar. Distància -1: cap obstacle. Distància -2: el sensor no respon |
| `0x03` | cap | Error en llegir el DHT11 |
| `0x04` | mitjana ×100 (2 bytes) | Mitjana calculada al satèl·lit |
| `0x05` | cap | Batec: s'envia si fa 20 segons que no s'ha enviat res |
| `0x06` | temps, x, y, z (4 bytes cadascun) | Posició del satèl·lit, en metres |
| `0x07` | cap | Alarma: el DHT11 porta 5 segons fallant |
| `0x81` | codi i valor (1 + 1 bytes) | Confirmació (ACK) d'una ordre |

### De terra al satèl·lit

Les ordres són paquets de 5 bytes: `0xAA`, `0x10`, codi, valor i checksum.

| Codi | Valor | Significat |
|---|---|---|
| `0xF0` | 0 | Iniciar |
| `0xF1` | 0 | Parar |
| `0xF2` | 0 | Reprendre |
| `1` | segons | Període de temperatura i humitat |
| `2` | 0-180 | Orientació fixa del sensor de distància |
| `3` | 5-255 | Període de la posició, en segons |
| `4` | 0-7 | Dades actives, amb un bit per dada: 1 temperatura i humitat, 2 distància, 4 posició (7: totes) |
| `5` | 0 / 1 | Mitjana calculada a terra (0) o al satèl·lit (1) |
| `7` | 0 / 1 | Radar en mode fix (0) o rastreig (1) |
| `8` | segons | Període del radar |
| `9` | 1 | Prova: el satèl·lit envia el missatge següent amb el checksum incorrecte |

Si el satèl·lit no confirma una ordre en 4-6 segons, es torna a enviar. Després de 4 intents salta una alarma.

### De l'ordinador a l'Arduino de terra

Els paquets de tipus `0x20` es queden a l'Arduino de terra i no surten per ràdio. Serveixen per encendre (1) o apagar (0) l'alarma de temperatura (1) o la d'ordre no confirmada (2).

## Posició del satèl·lit

Com que l'Arduino no pot anar a l'espai, simulem el moviment d'un satèl·lit en una òrbita circular a 400 km d'altura, inclinada 30 graus respecte a l'equador.

Cada 15 segons (es pot canviar des de la interfície), la funció `simulate_orbit` calcula la posició a partir del temps que ha passat. Les coordenades x, y, z tenen l'origen al centre de la Terra, i l'eix z apunta al pol nord. Una òrbita real a 400 km dura uns 90 minuts; per no haver d'esperar tant, accelerem el temps 9 vegades i una volta dura uns 10 minuts. No tenim en compte la rotació de la Terra.

## Mitjana de temperatures

La interfície mostra la mitjana de les 10 últimes temperatures, que es calcula amb una cua circular. L'usuari tria on es calcula. Si es fa al satèl·lit, arriba ja feta i no cal enviar tots els valors. Si es fa a terra, el satèl·lit gasta menys energia.

Si arriben tres mitjanes seguides per sobre de la temperatura màxima, salta una alarma.

## Alarmes

Ordenades de més a menys greu:

| Alarma | Quan salta | LED | So |
|---|---|---|---|
| Comunicació | 30 segons sense rebre cap paquet correcte | Vermell | Sirena de dos tons |
| Sensor | Error del DHT11, o 4 mesures seguides sense resposta del sensor de distància | Groc (pin 7) | 3 xiulets aguts |
| Temperatura | 3 mitjanes seguides per sobre del màxim | Groc (pin 6) | Xiulet llarg |
| Ordre | El satèl·lit no confirma una ordre després de 4 intents | Blau | 2 xiulets greus |

El brunzidor sona 5 segons i el LED queda encès fins que l'alarma s'apaga. Si n'hi ha diverses alhora, sona la més greu.

## Registre d'esdeveniments

El programa apunta quatre tipus d'esdeveniments:

| Tipus | Exemples |
|---|---|
| Comando | Ordres enviades al satèl·lit: iniciar, canvi de període... |
| Alarma | Missatge corrupte, temperatura excessiva, sensor de distància sense resposta, pèrdua de comunicació, ordre no confirmada... |
| Observacion | Text escrit per l'usuari |
| Satelite real | Paquets rebuts de TinyGS |

Es guarden a `Datos/eventos.txt`, una línia per esdeveniment, perquè no es perdin quan es tanca el programa:

```
19/12/2026;20:08:56;Comando;Iniciar envio de temperatura
19/12/2026;20:02:51;Alarma;No se reciben latidos del satelite
```

Des de la interfície es poden filtrar per dia, per hora i per tipus.

## Tests

Cada test prova una sola part del sistema. Així, si alguna cosa falla, trobem de seguida si és un cable mal posat o un component espatllat. A la [guia dels tests](Tests/README_tests.md) s'explica com fer-los servir.

| Test | Què comprova |
|---|---|
| `Test_Sensor_Distancia` | El sensor HC-SR04, amb calibratge a 20 cm |
| `Test_LoRa_Satelit` i `Test_LoRa_Terra` | L'enllaç de ràdio entre les dues plaques |
| `Test_Alarmas` | Els 4 LEDs i el brunzidor de terra |
| `Interficies_antigues` | Primeres versions de la interfície, que vam fer servir a les proves inicials |


## Problemes que hem trobat

**El port sèrie ocupat.** Al principi el programa de Python no es podia connectar a l'Arduino i no enteníem per què. Era perquè teníem el monitor sèrie de l'Arduino IDE obert, i Windows no deixa que dos programes facin servir el mateix port alhora. Ara ho avisem a les instruccions.

**Els 5 V i el mòdul LoRa.** L'Arduino treballa a 5 V i el mòdul LoRa a 3,3 V. Connectar el TX de l'Arduino directament al RXD del mòdul el podia fer funcionar malament, així que hi vam posar un divisor de tensió.


**El sensor de distància.** A la prova del 19/12 el sensor de distància va deixar de respondre. No era el codi: era un cable mal connectat. Per trobar errors així vam fer el `Test_Sensor_Distancia`.

**Escoltar satèl·lits reals.** Amb l'antena dins de casa, l'ESP32 no rebia cap paquet. Ens la vam endur al parc amb una bateria, i allà, en menys d'una hora, vam rebre 43 paquets de satèl·lits reals.

**Llegir els paquets de TinyGS.** Cada satèl·lit envia les dades a la seva manera, i la majoria no publica el format. Per saber què volia dir cada byte, vam comparar els nostres paquets amb els valors que mostra la web de TinyGS. Ho hem aconseguit amb quatre satèl·lits; els altres paquets els mostrem com a dades sense identificar.

**Comunicació binària entre LoRas** Degut a l'alta quantitat de dades que necessitavem enviar i rebre la comunicació entre LoRas es saturava.

## Declaració d'ús de la IA

Hem fet servir sobretot Claude i ChatGPT, i Gemini per a la imatge de la portada i la del final del vídeo.

| Part | Ús de la IA |
|---|---|
| Codi | Resoldre errors que no havíem pogut solucionar i escriure algunes parts noves, com la descodificació dels paquets de TinyGS i el doble clic per obrir la fitxa del satèl·lit. Tot ho hem provat nosaltres. |
| README |Esquema general del ReadMe, i dibuix de l'esquema de connexions. |
| Repositori | Ordenar les carpetes. |
| Vídeo final |Música i so ben posats, Subtítols, Rètols dels apartats, i gravació de pantalla de la terminal per mostrar els missatges de pantalla i col·locació dels audios en els moments precisos|
| Imatge de la portada i del final del vídeo | Fetes amb Gemini a partir de fotos nostres. Els textos els ha afegit Claude. |
