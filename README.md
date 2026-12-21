# Grup-8-Sat

[![CC Grup 8: Roger Montia, Marc Giménez i Nora Fernández](img/portada_grup8.jpg)](https://youtu.be/-yBJpZ4l2WU)

Projecte de comunicació entre un satèl·lit i una estació de terra fet amb dos Arduinos.

El satèl·lit mesura la temperatura i la humitat amb un DHT11, i amb un sensor HC-SR04 muntat sobre un servo mira a quina distància té els objectes del voltant. També simula on seria si estigués en òrbita. Ho envia tot per ràdio LoRa a l'Arduino de terra, que ho passa a l'ordinador i avisa de les alarmes amb LEDs i un brunzidor. A l'ordinador, un programa en Python mostra les gràfiques, el radar, l'òrbita i el registre del que ha anat passant, i també rep paquets de satèl·lits reals de la xarxa TinyGS.

Ciències de la Computació · Grup 8: Roger Montia, Marc Giménez i Nora Fernández.

## Vídeos

- Versió 1: https://www.youtube.com/watch?v=b4j67Jj1C08
- Versió 2: https://www.youtube.com/watch?v=dPbrPl-H-1Q
- Versió 3: https://youtu.be/G9eN251NBMU
- Versió 4 (final): https://youtu.be/-yBJpZ4l2WU

## Versions

- **Versió 1**: la primera. Només llegíem la temperatura i la humitat i les vèiem en una gràfica a l'ordinador. Tenia els botons d'iniciar, parar i reprendre, una alarma per si fallava el sensor i un LED per si es perdia la comunicació.
- **Versió 2**: hi vam posar el radar (el sensor de distància damunt del servo) i la mitjana de les 10 últimes temperatures, que podem calcular al satèl·lit o a terra. També vam fer el protocol d'aplicació, i des de la interfície ja podíem canviar els períodes.
- **Versió 3**: vam deixar el cable i vam passar a LoRa. Ara cada missatge porta checksum, i si arriba malament el llencem. El satèl·lit simula una òrbita, que dibuixem en 2D, i tot el que passa (ordres, alarmes, observacions) es guarda en un fitxer que després pots filtrar.
- **Versió 4 (final)**: els missatges ara són binaris i ocupen molt menys. Si el satèl·lit no contesta una ordre, la tornem a enviar, fins a 4 vegades. A terra tenim 4 LEDs i un brunzidor amb un so per a cada alarma. El servo ja no va a estrebades, i ara sabem si no hi ha res davant o si és el sensor que no respon. L'òrbita, inclinada 30 graus, surt en 3D i en 2D. I amb una ESP32 LoRa escoltem satèl·lits de veritat a través de TinyGS.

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

Per rebre paquets de satèl·lits reals cal tenir una estació TinyGS pròpia. A [Recepció de satèl·lits reals](#recepció-de-satèllits-reals) expliquem com és la nostra. Al principi de `python_tierra.py`, posa el teu usuari i la teva contrasenya MQTT a `MQTT_USUARIO` i `MQTT_CONTRASENA`, i el nom de l'estació a `NOMBRE_ESTACION`. Si no hi poses res, la resta del programa funciona igual.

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
| ![Radar amb els obstacles detectats](img/radar.png) | ![Paquets rebuts dels satèl·lits reals](img/satInt.png) |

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

## Recepció de satèl·lits reals

A més del satèl·lit simulat, escoltem satèl·lits de veritat, dels que ara mateix són en òrbita. La nostra estació forma part de [TinyGS](https://tinygs.com), una xarxa oberta d'estacions de tot el món que comparteixen els paquets que reben.

### L'antena i la placa

| L'antena sencera | La placa i el connector |
|---|---|
| ![Antena de fil de coure amb un fil vertical i quatre radials](img/antena.jpg) | ![Placa LILYGO T3 connectada a l'antena](img/antena_esp32.jpg) |

L'antena l'hem fet nosaltres amb fil de coure i un connector daurat. Té un fil vertical, que és el que capta el senyal, i quatre fils inclinats cap avall, els radials, que fan de terra. En aquest tipus d'antena cada fil fa més o menys un quart de la longitud d'ona. A 433 MHz l'ona fa uns 69 cm, així que surten uns 17 cm per fil.

Va enroscada directament a una placa LILYGO T3 V1.6.1, que porta una ESP32 i un mòdul LoRa. L'alimentem per USB amb una bateria externa, i així la podem portar a qualsevol lloc. Aquesta placa és independent dels dos Arduinos: no fa servir els seus mòduls LoRa ni el nostre protocol.

### El camí d'un paquet

1. El satèl·lit envia un paquet LoRa per ràdio, normalment al voltant dels 400 o dels 435 MHz.
2. L'antena capta el senyal i la ràdio de la placa el converteix en bytes.
3. La placa envia aquests bytes per WiFi al servidor de TinyGS.
4. `python_tierra.py` està connectat a aquest servidor per MQTT i rep el paquet al moment, encara que l'estació sigui lluny de l'ordinador.
5. El programa el guarda a `Datos/satelite_real.txt`, el mostra a la taula i, si en coneix el format, en treu les dades.

### Quan passa un satèl·lit

Un satèl·lit d'òrbita baixa només es pot escoltar els minuts que és per sobre de l'horitzó. TinyGS calcula les passades i configura la ràdio de l'estació per al satèl·lit que toca.

![Passades previstes per al 21/12 entre les 10:20 i les 11:30](img/tinygs_passades.png)

Cada corba és una passada, i l'altura és l'elevació: 0° vol dir a l'horitzó i 90°, just a sobre nostre. Com més elevació, més a prop passa i més fàcil és rebre'l. En aquesta gràfica el Polytech_Universe-3 havia de passar pel punt més alt cap a les 10:49, a més de 70°. El nostre programa en va guardar un paquet a les 10:50:23.

### Què hem rebut

El 20/12, entre les 11:27 i les 12:11, el programa va guardar 43 paquets:

| Satèl·lit | Paquets | Freqüència (MHz) | Senyal (RSSI, dBm) |
|---|---|---|---|
| Tianqi | 21 | 400,27 i 400,45 | de -133,5 a -115,8 |
| KOSAR 1.5 433 | 12 | 436,10 | de -131,8 a -123,3 |
| Surv-ET-001 | 5 | 465,50 | de -131,8 a -125,3 |
| CSTP-1.2 | 2 | 436,27 | -133,5 |
| ANSAT-1 | 1 | 435,74 | -126,5 |
| MorSat-1 | 1 | 435,00 | -125,5 |
| Surv_CSTP_261114_A | 1 | 436,91 | -135,0 |

Són senyals molt febles: 37 dels 43 paquets van arribar per sota del nivell del soroll. LoRa els pot llegir igualment perquè escampa cada bit en un senyal llarg, però això el fa lent. Un paquet de 100 bytes del Tianqi-25 triga 1,026 segons a arribar.

![Paquets de la nostra estació els últims 30 dies, segons TinyGS](img/tinygs_paquets.png)

A la gràfica de TinyGS el dia 20 surten 41 paquets i no 43, perquè només compta els que no estan repetits.

![Posició dels satèl·lits quan vam rebre els seus paquets](img/tinygs_mapa.png)

Al mapa, l'antena verda és la nostra estació i cada punt és la posició d'un satèl·lit quan en vam rebre un paquet. Alguns eren a més de 2.000 km.

### Un paquet per dins

![Fitxa d'un paquet del Tianqi-25 a la web de TinyGS](img/tinygs_tianqi25.jpg)

Aquest és un dels paquets del Tianqi-25, rebut el 20/12 a les 12:11, quan el satèl·lit era a 897 km d'altura. A la vista hexadecimal es veuen els 100 bytes que va enviar. Comencen per `EB FC E8 10`, i són els mateixos que va guardar el nostre programa. Aquest en concret porta gairebé tot zeros, i per això l'òrbita surt a 0. Al mapa hi ha les altres estacions que també el van rebre.

## Tests

Cada test prova una sola part del sistema, i així, quan alguna cosa falla, veiem de seguida si és un cable mal posat o un component espatllat. La [guia dels tests](Tests/README_tests.md) explica com fer-los servir.

| Test | Què comprova |
|---|---|
| `Test_Sensor_Distancia` | El sensor HC-SR04, amb calibratge a 20 cm |
| `Test_LoRa_Satelit` i `Test_LoRa_Terra` | L'enllaç de ràdio entre les dues plaques |
| `Test_Alarmas` | Els 4 LEDs i el brunzidor de terra |
| `Test_Gràfiques` | Les gràfiques de temperatura, del radar i de l'òrbita en 3D |
| `Test_Checksum` | Que l'ordinador descarta els missatges amb el checksum incorrecte |
| `Test_Ficheros` | Que les dades es guarden als fitxers de la carpeta `Datos/` |
| `Interficies_antigues` | Primeres versions de la interfície, que vam fer servir a les proves inicials |

## Problemes que hem trobat

**El port sèrie ocupat.** Al principi el programa de Python no es podia connectar a l'Arduino. Teníem el monitor sèrie de l'Arduino IDE obert, i Windows no deixa que dos programes facin servir el mateix port alhora. Ho vam solucionar tancant el monitor sèrie i posant a `device` el port correcte.

**Els 5 V i el mòdul LoRa.** L'Arduino treballa a 5 V i el mòdul LoRa a 3,3 V. Connectar el TX de l'Arduino directament al RXD del mòdul el podia fer funcionar malament, així que hi vam posar un divisor de tensió.

**El sensor de distància.** A la prova del 19/12 el sensor de distància va deixar de respondre, i al final era un cable mal connectat. Per trobar errors així vam fer el `Test_Sensor_Distancia`.

**Escoltar satèl·lits reals.** Al principi teníem l'antena a la finestra de casa, que és metàl·lica, i l'ESP32 no rebia res. A més, la primera antena que vam fer servir era molt poc potent. Amb l'antena de fil de coure i una bateria ens en vam anar al parc, i allà, en menys d'una hora, vam rebre 43 paquets de satèl·lits reals.

**Llegir els paquets de TinyGS.** Cada satèl·lit envia les dades a la seva manera, i la majoria no publica el format. Per saber què volia dir cada byte, vam comparar els nostres paquets amb els valors que mostra la web de TinyGS. Ho hem aconseguit amb quatre satèl·lits; els altres paquets els mostrem com a dades sense identificar.

**Comunicació binària entre els LoRa.** Enviàvem tantes dades que la comunicació entre els LoRa se saturava, i llavors deixaven d'arribar missatges entre l'estació i el satèl·lit. Ho vam resoldre passant els missatges de text a binari, que ocupen molts menys bytes.

## Declaració d'ús de la IA

Hem fet servir sobretot Claude i ChatGPT, i Gemini per a la imatge de la portada i la del final del vídeo.

| Part | Ús de la IA |
|---|---|
| Codi | Resoldre errors que no havíem pogut solucionar i escriure algunes parts noves, com la descodificació dels paquets de TinyGS i el doble clic per obrir la fitxa del satèl·lit. Tot ho hem provat nosaltres. |
| README |Esquema general del ReadMe, i dibuix de l'esquema de connexions. |
| Repositori | Ordenar les carpetes. |
| Vídeo final |Música i so ben posats, Subtítols, Rètols dels apartats, i gravació de pantalla de la terminal per mostrar els missatges de pantalla i col·locació dels audios en els moments precisos|
| Imatge de la portada i del final del vídeo | Fetes amb Gemini a partir de fotos nostres. Els textos els ha afegit Claude. |
