# Grup-8-Sat

Projecte de comunicació entre un satèl·lit i una estació de terra fet amb dos Arduinos.

El satèl·lit mesura la temperatura i la humitat (DHT11) i la distància als objectes que es troben a prop (El sensor de distància HC-SR04 es troba sobre un servomotor). També simula la seva posició en òrbita. Envia les dades per ràdio LoRa a l'Arduino de terra, les quals les passa a l'ordinador i avisa de les alarmes amb LEDs i un brunzidor. A l'ordinador, un programa de Python mostra les gràfiques, el radar, l'òrbita i el registre d'esdeveniments ocurreguts. També rep paquets de satèl·lits reals a través de la xarxa TinyGS.

**Ciències de la Computació · Grup 8**: Roger Montia, Marc Giménez i Nora Fernández.

## Vídeos

- Versió 1: https://www.youtube.com/watch?v=b4j67Jj1C08
- Versió 2: https://www.youtube.com/watch?v=dPbrPl-H-1Q
- Versió 3: https://youtu.be/G9eN251NBMU

## Versions

- **Versió 1**: temperatura i humitat, gràfica a l'ordinador, botons per iniciar, parar i reprendre, alarma per fallada del sensor i LED de pèrdua de comunicació.
- **Versió 2**: radar (sensor de distància amb servo), mitjana de les 10 últimes temperatures (al satèl·lit o a terra), canvi dels períodes des de la interfície i protocol d'aplicació.
- **Versió 3**:
  - **Checksum**: es descarten els missatges que arriben alterats.
  - **Posició del satèl·lit**: simulació de l'òrbita i gràfica 2D a la interfície.
  - **Comunicació sense fils**: el cable entre les dues plaques se substitueix per mòduls LoRa.
  - **Registre d'esdeveniments**: comandes, alarmes i observacions de l'usuari, guardades en un fitxer i consultables amb filtres.

- **Versió 4 (final)**:
  - **Protocol binari**: els missatges viatgen en pocs bytes en lloc de text.
  - **Ordres confirmades**: cada ordre s'envia fins a 4 vegades si el satèl·lit no la confirma.
  - **Alarmes a terra**: 4 LEDs i un brunzidor, amb un so diferent per a cada alarma.
  - **Radar millorat**: el servo es mou sense estrebades i es distingeix "cap obstacle" de "el sensor no respon".
  - **Òrbita en 3D i en 2D**, inclinada 30 graus.
  - **Satèl·lit real**: recepció de paquets de la xarxa TinyGS amb una ESP32 LoRa.

## Fitxers

| Fitxer | Contingut |
|---|---|
| `Satèl·lit/Arduino_satelite.ino` | Arduino del satèl·lit: llegeix els sensors, mou el servo, simula l'òrbita i envia les dades. |
| `Recepció/Arduino_tierra.ino` | Arduino de terra: fa de pont entre la ràdio i l'ordinador i controla els LEDs i el brunzidor. |
| `Recepció/python_tierra.py` | Interfície gràfica: gràfiques, radar, òrbita, controls, registre d'esdeveniments i TinyGS. |
| `requirements.txt` | Llibreries de Python necessàries. |
| [`Tests/`](Tests/README.md) | Programes de prova, amb una guia per fer-los servir. |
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

El mòdul LoRa treballa a 3,3 V i l'Arduino a 5 V. Rebre 3,3 V pel pin RX no és un problema per a l'Arduino, però enviar 5 V al RXD del mòdul el pot fer funcionar malament. Per això el senyal del pin 11 passa per un divisor de tensió que el redueix a uns 3,3 V.

El mòdul LoRa també es comunica per UART, així que el codi continua fent servir `SoftwareSerial` als mateixos pins. No cal canviar el codi per passar del cable a LoRa.

### Configuració dels mòduls LoRa

Si hi ha diversos grups provant LoRa alhora, una estació de terra pot rebre els missatges del satèl·lit d'un altre grup. Per evitar-ho hem configurat els nostres mòduls amb 447Hz.

1. Connecta el mòdul LoRa a l'ordinador amb l'adaptador USB-C.
2. Obre el programa **DRF Tool** ([descàrrega](https://www.instructables.com/Make-Lora-Node-and-Lora-Gateway-by-Using-DORJI-DRF/)).
3. Llegeix la configuració actual i canvia la freqüència o l'identificador.
4. Desa la configuració.
5. Repeteix-ho amb l'altre mòdul. **Els dos han de tenir la mateixa configuració.**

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

Per rebre paquets de satèl·lits reals cal una estació TinyGS pròpia. Posa el teu usuari i la teva contrasenya MQTT a `MQTT_USUARIO` i `MQTT_CONTRASENA`, i el nom de l'estació a `NOMBRE_ESTACION`, al principi de `python_tierra.py`. Sense aquestes dades, la resta del programa funciona igual.

> **No pugis mai aquestes claus al repositori.**

## Ús de la interfície

![Finestra principal, amb els controls i les gràfiques de temperatura](img/interficie.png)

### Control

- **Iniciar / Parar / Reanudar**: comença, atura o continua l'enviament de dades.
- **Dades actives**: tres caselles per parar o reprendre per separat la temperatura i humitat, la distància i la posició. Actuen al moment, sense prémer **Aplicar configuració**.
- **Període de temperatura i humitat**: cada quants segons s'envien les dades del DHT11.
- **Període del radar**: cada quants segons es mesura la distància (en mode fix).
- **Període de la posició**: cada quants segons s'envia la posició, de 5 a 255.
- **Orientació**: angle fix del sensor de distància, de 0 a 180 graus.
- **Mode radar**: fix (mira a l'angle triat) o rastreig (escombrat continu de 0 a 180 graus).
- **Càlcul de la mitjana**: al satèl·lit o a l'ordinador.
- **Temperatura màxima**: límit per a l'alarma de la mitjana.

### Gràfiques

Totes les gràfiques estan integrades a la finestra i s'actualitzen en temps real:

- **Temperatura**, amb la mitjana de les 10 últimes temperatures.
- **Radar**: angle del servo i distància mesurada.
- **Òrbita**: vista en 3D i projecció en 2D sobre el pla X-Y.
- **Satèl·lit real**: paquets rebuts de TinyGS i potència del senyal de cadascun. Quan coneixem el format, els bytes es converteixen en dades reals: temperatura (MorSat-1 i CSTP-1.2), bateria (CSTP-1.2), hora i òrbita (Tianqi) i posició, altura i velocitat (KOSAR). Hem deduït els camps a partir dels paquets rebuts i dels valors que publica la web de TinyGS; la resta surt com a «Recibido, datos sin identificar». Amb un doble clic en un paquet s'obre la fitxa del seu satèl·lit a la web de TinyGS.

| Radar | Satèl·lit real (TinyGS) |
|---|---|
| ![Radar amb els obstacles detectats](img/radar.png) | ![Paquet rebut del satèl·lit Surveillance-433](img/tinygs.png) |

![Òrbita del satèl·lit en 3D i en 2D](img/orbita.png)

### Registre d'esdeveniments

![Finestra del registre d'esdeveniments](img/esdeveniments.png)

- **Observacions**: escriu el text i prem el botó per guardar-lo.
- **Consulta**: tria el dia i el tipus d'esdeveniment per veure només els que t'interessen.

## Protocol d'aplicació

Tots els missatges són paquets binaris amb aquesta forma:

| `0xAA` | tipus | dades | checksum |
|---|---|---|---|
| 1 byte | 1 byte | de 0 a 16 bytes | 1 byte |

Els nombres de més d'un byte s'envien amb el byte baix primer.

### Checksum

El checksum és la suma del tipus i de totes les dades, truncada a un byte (la capçalera `0xAA` no hi entra). El receptor la torna a calcular i, si no coincideix, descarta el missatge. Si el missatge corrupte arriba del satèl·lit, l'ordinador també registra una alarma.

Exemple: el batec té tipus `0x05` i cap dada, de manera que s'envia `0xAA 0x05 0x05`.

Per provar-ho, l'ordre `9` fa que el satèl·lit alteri el checksum del missatge següent.

### Del satèl·lit a terra

| Tipus | Dades | Significat |
|---|---|---|
| `0x01` | temperatura ×100 i humitat ×100 (2 + 2 bytes) | Dades del DHT11 |
| `0x02` | angle (1 byte) i distància en cm ×100 (4 bytes) | Radar. Distància -1: cap obstacle. Distància -2: el sensor no respon |
| `0x03` | cap | Error en llegir el DHT11 |
| `0x04` | mitjana ×100 (2 bytes) | Mitjana calculada al satèl·lit |
| `0x05` | cap | Batec: s'envia si fa 20 segons que no s'ha enviat res |
| `0x06` | temps, x, y, z (4 bytes cadascun) | Posició del satèl·lit, en metres |
| `0x07` | cap | Alarma: la fallada del DHT11 dura 5 segons |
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

Els paquets de tipus `0x20` es queden a l'Arduino de terra i no s'envien per ràdio. Encenen (1) o apaguen (0) l'alarma de temperatura (1) o la d'ordre no confirmada (2).

## Detecció d'errors (checksum)

Un missatge pot arribar alterat: un bit es perd o canvia de valor pel camí. Per detectar-ho, cada paquet porta un **checksum**:

1. L'emissor suma tots els bytes, des del tipus fins a l'última dada, i es queda amb el resultat mòdul 256 (perquè càpiga en un byte).
2. L'afegeix al final del paquet.
3. El receptor el torna a calcular i el compara amb el que ha rebut.
4. Si no coincideixen, el paquet es descarta.

Exemple: 24,60 °C i 45,00 % d'humitat s'envien com a `AA 01 9C 09 94 11 4B`.

## Posició del satèl·lit

L'Arduino no pot anar a l'espai, però pot simular el moviment d'un satèl·lit. Suposem una òrbita circular a 400 km d'altura, inclinada 30 graus respecte a l'equador.

- Cada 15 segons (es pot canviar des de la interfície), la funció `simulate_orbit` calcula la posició a partir del temps transcorregut.
- Les coordenades x, y, z tenen l'origen al centre de la Terra. L'eix z apunta al pol nord.
- Una òrbita real a 400 km dura uns 90 minuts. Per veure-la més ràpid, el temps s'accelera 9 vegades: una volta completa dura uns 10 minuts.
- No es té en compte la rotació de la Terra.

## Mitjana de temperatures

La interfície mostra la mitjana de les 10 últimes temperatures, calculada amb una cua circular. L'usuari tria on es calcula:

- **Al satèl·lit**: arriba ja calculada i no cal enviar tots els valors.
- **A terra**: el satèl·lit gasta menys energia.

Si arriben tres mitjanes seguides per sobre de la temperatura màxima, salta una alarma.

## Alarmes

De més a menys greu:

| Alarma | Quan salta | LED | So |
|---|---|---|---|
| Comunicació | 30 segons sense rebre cap paquet correcte | Vermell | Sirena de dos tons |
| Sensor | Error del DHT11, o 4 mesures seguides sense resposta del sensor de distància | Groc (pin 7) | 3 xiulets aguts |
| Temperatura | 3 mitjanes seguides per sobre del màxim | Groc (pin 6) | Xiulet llarg |
| Ordre | El satèl·lit no confirma una ordre després de 4 intents | Blau | 2 xiulets greus |

El brunzidor sona 5 segons i el LED queda encès fins que l'alarma s'apaga. Si n'hi ha diverses alhora, sona la més greu.

## Registre d'esdeveniments

El sistema guarda quatre tipus d'esdeveniments:

| Tipus | Exemples |
|---|---|
| **Comando** | Ordres enviades al satèl·lit: iniciar, canvi de període... |
| **Alarma** | Missatge corrupte, temperatura excessiva, sensor de distància sense resposta, pèrdua de comunicació, ordre no confirmada... |
| **Observacion** | Text escrit per l'usuari |
| **Satelite real** | Paquets rebuts de TinyGS |

Es guarden a `Datos/eventos.txt`, una línia per esdeveniment, perquè no es perdin en tancar el programa:

```
19/12/2026;20:08:56;Comando;Iniciar envio de temperatura
19/12/2026;20:02:51;Alarma;No se reciben latidos del satelite
```

Des de la interfície es poden consultar filtrant per dia, per hora i per tipus.

## Tests

Cada test prova una sola part del sistema, per trobar ràpidament un cable mal posat o un component que falla. La [guia dels tests](Tests/README.md) explica com fer-los servir.

| Test | Què comprova |
|---|---|
| `Test_Sensor_Distancia` | El sensor HC-SR04, amb calibratge a 20 cm |
| `Test_LoRa_Satelit` i `Test_LoRa_Terra` | L'enllaç de ràdio entre les dues plaques |
| `Test_Alarmas` | Els 4 LEDs i el brunzidor de terra |
| `Interficies_antigues` | Primeres versions de la interfície, per a les proves inicials |

## Declaració d'ús de la IA

### Com l'hem fet servir

Hem fet servir principalment Claude i ChatGPT, amb Gemini per crear la imatge del principi.

| Part | Ús de la IA |
|---|---|
| Codi | Resoldre errors que el grup no havia pogut solucionar |
| Repositori |Dibuix de l'esquema de connexions i ordenar carpetes del repositori |
| Vídeo final | Idea del muntatge del video|
