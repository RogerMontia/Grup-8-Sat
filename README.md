# Grup-8-Sat

Projecte de comunicació entre un satèl·lit i una estació de terra fet amb dos Arduinos.

El satèl·lit mesura la temperatura i la humitat (DHT11) i la distància als objectes propers (HC-SR04 sobre un servo). També simula la seva posició en òrbita. Envia les dades a l'Arduino de terra, que les passa a l'ordinador. Allà, un programa en Python mostra les gràfiques, el radar, l'òrbita i el registre d'esdeveniments.

## Vídeos

- Versió 1: https://www.youtube.com/watch?v=b4j67Jj1C08
- Versió 2: https://www.youtube.com/watch?v=dPbrPl-H-1Q
- Versió 3: <!-- REVISAR: afegir l'enllaç --> *(pendent)*

## Versions

- **Versió 1**: temperatura i humitat, gràfica a l'ordinador, botons per iniciar, parar i reprendre, alarma per fallada del sensor i LED de pèrdua de comunicació.
- **Versió 2**: radar (sensor de distància amb servo), mitjana de les 10 últimes temperatures (al satèl·lit o a terra), canvi dels períodes des de la interfície i protocol d'aplicació.
- **Versió 3**:
  - **Checksum**: es descarten els missatges que arriben alterats.
  - **Posició del satèl·lit**: simulació de l'òrbita i gràfica 2D a la interfície.
  - **Comunicació sense fils**: el cable entre les dues plaques se substitueix per mòduls LoRa.
  - **Registre d'esdeveniments**: comandes, alarmes i observacions de l'usuari, guardades en un fitxer i consultables amb filtres.

## Fitxers

| Fitxer | Contingut |
|---|---|
| `Arduino_satelite.ino` | Arduino del satèl·lit: llegeix els sensors, mou el servo, simula l'òrbita i envia les dades. |
| `Arduino_tierra/Arduino_tierra.ino` | Arduino de terra: rep les dades, les passa a l'ordinador, envia les ordres al satèl·lit i controla el LED. |
| `python_tierra.py` | Interfície gràfica: gràfiques, radar, òrbita, controls i registre d'esdeveniments. |
| `registre_events.txt` | Fitxer on es guarden els esdeveniments. Es crea automàticament. <!-- REVISAR: nom real del fitxer --> |
| `tests/` | Tests unitaris. |

## Connexions

### Satèl·lit

- DHT11: pin 2
- Servo: pin 3
- HC-SR04: TRIG al pin 4 i ECHO al pin 5
- Comunicació amb terra: pin 10 (RX) i pin 11 (TX)

### Terra

- LED d'alarma: pin 12
- Comunicació amb el satèl·lit: pin 10 (RX) i pin 11 (TX)

### Amb cable (versions 1 i 2)

Els pins RX i TX de les dues plaques es creuen i els GND es connecten.

### Amb LoRa (versió 3)

Cada Arduino porta el seu mòdul LoRa (xip SX1276), connectat igual a les dues plaques:

| Mòdul LoRa | Arduino |
|---|---|
| Pin 5 (TXD) | Pin 10 (RX) |
| Pin 4 (RXD) | Pin 11 (TX), **a través d'un divisor de tensió** |
| VCC | <!-- REVISAR: 3,3 V o 5 V segons el kit --> |
| GND | GND |

El mòdul LoRa treballa a 3,3 V i l'Arduino a 5 V. Rebre 3,3 V pel pin RX no és un problema per a l'Arduino, però enviar 5 V al RXD del mòdul el pot fer funcionar malament. Per això el senyal del pin 11 passa per un divisor de tensió que el redueix a uns 3,3 V. <!-- REVISAR: indicar els valors de les resistències -->

El mòdul LoRa també es comunica per UART, així que el codi continua fent servir `SoftwareSerial` als mateixos pins. No cal canviar el codi per passar del cable a LoRa.

### Configuració dels mòduls LoRa

Si hi ha diversos grups provant LoRa alhora, una estació de terra pot rebre els missatges del satèl·lit d'un altre grup. Per evitar-ho hem configurat els nostres mòduls amb **[REVISAR: freqüència i/o identificador de xarxa]**.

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
5. Posa aquest port a la variable `device` de `python_tierra.py` (ara és `COM3`).
6. Instal·la les llibreries de Python:
   ```
   pip install pyserial matplotlib
   ```
7. Executa el programa i prem **Iniciar**:
   ```
   python python_tierra.py
   ```

> **Important:** tanca el monitor sèrie de l'Arduino IDE abans d'executar el programa. Windows només deixa que un programa alhora faci servir el port sèrie.

## Ús de la interfície

### Control

- **Iniciar / Parar / Reanudar**: comença, atura o continua l'enviament de dades.
- **Període de temperatura i humitat**: cada quants segons s'envien les dades del DHT11.
- **Període del radar**: cada quants segons es mesura la distància (en mode fix).
- **Període de la posició**: cada quants segons s'envia la posició. <!-- REVISAR -->
- **Orientació**: angle fix del sensor de distància, de 0 a 180 graus.
- **Mode radar**: fix (mira a l'angle triat) o rastreig (escombrat continu de 0 a 180 graus).
- **Càlcul de la mitjana**: al satèl·lit o a l'ordinador.
- **Temperatura màxima**: límit per a l'alarma de la mitjana.

### Gràfiques

Totes les gràfiques estan integrades a la finestra i s'actualitzen en temps real:

- **Temperatura i humitat**, amb la mitjana de les 10 últimes temperatures.
- **Radar**: angle del servo i distància mesurada.
- **Òrbita**: vista des del pol nord. La Terra és el cercle taronja, l'òrbita la línia blava i la posició actual el punt vermell.

### Registre d'esdeveniments

- **Observacions**: escriu el text i prem **[REVISAR: nom del botó]** per guardar-lo.
- **Consulta**: tria el dia i el tipus d'esdeveniment per veure només els que t'interessen.

## Protocol d'aplicació

Tots els missatges són text acabat en salt de línia. Tenen la forma `codi:dada`, amb les dades separades per `:`. A la versió 3, cada missatge porta també un checksum al final (vegeu l'apartat següent).

### Del satèl·lit a terra

| Missatge | Significat |
|---|---|
| `1:temperatura:humitat` | Dades del DHT11 |
| `2:angle:distància` | Distància en cm i angle del servo |
| `3:` | Fallada del sensor de temperatura i humitat |
| `4:mitjana` | Mitjana de temperatura calculada al satèl·lit |
| `5:` | Batec: s'envia cada segon per indicar que el satèl·lit funciona |
| `6:temps:x:y:z` | Posició del satèl·lit en metres <!-- REVISAR: codi i format reals --> |
| `ALARMA` | El sensor porta 5 segons fallant o la temperatura passa de 31 ºC |

### De terra al satèl·lit

| Missatge | Significat |
|---|---|
| `INICIAR` | Comença l'enviament de dades, el radar i la simulació de l'òrbita |
| `PARAR` | Atura-ho tot |
| `REANUDAR` | Continua l'enviament |
| `1:segons` | Període de temperatura i humitat |
| `2:angle` | Orientació fixa del sensor de distància (0-180) |
| `5:0` / `5:1` | Mitjana calculada a terra (0) o al satèl·lit (1) |
| `7:0` / `7:1` | Radar en mode fix (0) o rastreig (1) |
| `8:segons` | Període del radar |
| `[REVISAR]` | Parar / reprendre l'enviament de la posició |
| `[REVISAR]` | Període de la posició |

## Detecció d'errors (checksum)

Un missatge pot arribar alterat: un bit es perd o canvia de valor pel camí. Això no és una pèrdua de comunicació (per a això ja hi ha l'alarma), sinó un missatge amb el contingut incorrecte.

Per detectar-ho, cada missatge porta un **checksum**:

1. L'emissor suma tots els bytes del missatge i es queda amb el resultat mòdul 256 (perquè càpiga en un byte).
2. L'afegeix al final, separat per `*`. <!-- REVISAR: separador i format reals -->
3. El receptor separa el checksum, el torna a calcular i el compara amb el que ha rebut.
4. Si no coincideixen, el missatge es descarta i es registra una alarma de **missatge corrupte**.

Exemple: el missatge `5:` té els bytes `'5'` = 53 i `':'` = 58. La suma és 111, de manera que s'envia `5:*111`.

**Com ho hem provat:** [REVISAR: explicar com s'altera el missatge al satèl·lit després de calcular el checksum i abans d'enviar-lo].

## Posició del satèl·lit

L'Arduino no pot anar a l'espai, però pot simular el moviment d'un satèl·lit. Suposem una òrbita circular a 400 km d'altura, al pla equatorial.

- Cada cert temps, la funció `simulate_orbit` calcula la posició a partir del temps transcorregut.
- Les coordenades x, y, z tenen l'origen al centre de la Terra. L'eix z apunta al pol nord. Com que l'òrbita és equatorial, z és sempre 0.
- Una òrbita real a 400 km dura uns 90 minuts. Per veure-la més ràpid, el temps s'accelera 90 vegades: una volta completa dura una mica més d'un minut.
- No es té en compte la rotació de la Terra.

## Mitjana de temperatures

La interfície mostra la mitjana de les 10 últimes temperatures, calculada amb una cua circular. L'usuari tria on es calcula:

- **Al satèl·lit**: arriba ja calculada i no cal enviar tots els valors.
- **A terra**: el satèl·lit gasta menys energia.

Si arriben tres mitjanes seguides per sobre de la temperatura màxima, salta una alarma.

## Alarmes

| Situació | Què passa |
|---|---|
| El sensor DHT11 falla 5 segons o passa de 31 ºC | El satèl·lit envia `ALARMA` |
| El sensor de distància no rep eco | [REVISAR: com s'avisa a terra] |
| Tres mitjanes seguides superen el màxim | Alarma a la interfície |
| Arriba un missatge amb el checksum incorrecte | Es descarta i es registra una alarma de missatge corrupte |
| Terra no rep res durant 5 segons | S'encén el LED de pèrdua de comunicació. S'apaga quan tornen a arribar dades. |

Totes les alarmes queden guardades al registre d'esdeveniments.

## Registre d'esdeveniments

El sistema guarda tres tipus d'esdeveniments:

| Tipus | Exemples |
|---|---|
| **Comanda** | Ordres enviades al satèl·lit: `PARAR`, canvi de període... |
| **Alarma** | Missatge corrupte, temperatura excessiva, pèrdua de comunicació... |
| **Observació** | Text escrit per l'usuari: "surto un moment a dinar" |

Cada esdeveniment té la data i l'hora, el tipus i una descripció. Es guarden en un fitxer de text, una línia per esdeveniment, perquè no es perdin en tancar el programa:

```
2026-12-05 10:32:15;COMANDA;PARAR
2026-12-05 10:33:02;ALARMA;Missatge corrupte
2026-12-05 10:40:47;OBSERVACIO;Surto un moment a dinar
```
<!-- REVISAR: format real del fitxer -->

Des de la interfície es poden consultar filtrant per dia i per tipus.

## Tests

La carpeta `tests/` conté els tests unitaris:

- Sensor de distància
- [REVISAR: afegir els tests de la versió 3, per exemple el càlcul del checksum o el registre d'esdeveniments]

## Ús de la IA

Hem fet servir la IA (principalment Claude i ChatGPT) per resoldre errors del codi que el grup no havia pogut solucionar.


