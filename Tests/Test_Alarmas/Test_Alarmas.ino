// =====================================================================
//  TEST INDIVIDUAL: BRUNZIDOR + LEDs D'ALARMA (Arduino de terra)
//  Nomes cal connectar el brunzidor i els 4 LEDs (vegeu Alarmas_tierra.ino).
//  No cal LoRa ni Python: el test simula els seus paquets.
//  Obriu el monitor serie a 9600 i comproveu que sona i s'encen
//  el que diu cada pas. Dura uns 73 segons.
//  Fixeu-vos que el LED i el brunzidor s'encenen SEMPRE alhora.
//  Aquest fitxer NO s'ha de copiar enlloc: nomes serveix per provar.
// =====================================================================

// ######################## BLOC 1: COPIAR D'AQUI... ########################

#define PIN_BUZZER      8
#define LED_COMUNICACION 12
#define LED_SENSOR       7
#define LED_TEMPERATURA  6
#define LED_COMANDO      5

const unsigned long TIEMPO_MAXIMO = 30000;  // igual que tiempo_alarma_latido al Python (30 s)

bool alarmaSensor = false;       // la detecta terra (paquets 3 i 7 del satel·lit)
bool alarmaRadar = false;        // 4 distancies -2 seguides (el sensor de distancia no respon)
int distanciasSinSensor = 0;     // quantes distancies -2 seguides han arribat
bool alarmaTemperatura = false;  // l'avisa el Python
bool alarmaComando = false;      // l'avisa el Python
unsigned long ultimoPaquete = 0;

void ReenviarAlSatelite(byte b);  // en aquest test es mes avall

// ---------- Brunzidor i LEDs (sense delay, per no deixar de llegir el LoRa) ----------
// Cada so: llista de {frequencia Hz, durada ms}. 0 Hz = silenci.
// Mentre el brunzidor sona (5 s), el LED de l'alarma que sona s'encen quan
// el brunzidor fa so i s'apaga en els silencis: els dos canvien alhora.
// Passats els 5 s el brunzidor calla i el LED queda ences fix fins que
// l'alarma s'apaga. Els LEDs de les altres alarmes actives queden fixos.
struct Nota { int hz; int ms; };
const Nota SIRENA[]  = {{880, 400}, {660, 400}};
const Nota PITIDOS[] = {{2000, 120}, {0, 100}, {2000, 120}, {0, 100}, {2000, 120}, {0, 1000}};
const Nota LARGO[]   = {{1500, 600}, {0, 600}};
const Nota GRAVES[]  = {{600, 150}, {0, 100}, {600, 150}, {0, 2000}};

// Ordre de gravetat: 0 = la mes greu
const int   LEDS[4]      = {LED_COMUNICACION, LED_SENSOR, LED_TEMPERATURA, LED_COMANDO};
const Nota* SONIDOS[4]   = {SIRENA, PITIDOS, LARGO, GRAVES};
const int   NUM_NOTAS[4] = {2, 6, 2, 4};

const unsigned long DURACION_BUZZER = 5000;  // el brunzidor sona nomes 5 s; el LED continua

int alarmaSonando = -1;          // quina alarma sona (-1 = cap)
byte alarmasAntes = 0;           // alarmes actives a la volta anterior (1 bit per alarma)
int paso = 0;                    // nota actual
int hzActual = 0;                // frequencia que fa ara el brunzidor (0 = calla)
unsigned long inicioNota = 0;
unsigned long inicioSonido = 0;

void PonerBuzzer(int hz) {
  if (hz == hzActual) return;    // no tornar a cridar tone() a cada volta
  if (hz > 0) tone(PIN_BUZZER, hz);
  else noTone(PIN_BUZZER);
  hzActual = hz;
}

// Cridar un cop al setup()
void IniciarAlarmas() {
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(LED_COMUNICACION, OUTPUT);
  pinMode(LED_SENSOR, OUTPUT);
  pinMode(LED_TEMPERATURA, OUTPUT);
  pinMode(LED_COMANDO, OUTPUT);
  ultimoPaquete = millis();
}

// Cridar a cada volta del loop()
void ActualizarAlarmas() {
  unsigned long ahora = millis();

  bool activa[4];
  activa[0] = ahora - ultimoPaquete >= TIEMPO_MAXIMO;   // comunicacio perduda
  activa[1] = alarmaSensor || alarmaRadar;
  activa[2] = alarmaTemperatura;
  activa[3] = alarmaComando;

  byte alarmas = 0;
  int masGrave = -1;
  for (int i = 0; i < 4; i++) {
    if (activa[i]) {
      alarmas |= (1 << i);
      if (masGrave < 0) masGrave = i;
    }
  }

  // Alarma nova, o canvia la que ha de sonar: el so torna a comencar (5 s mes)
  if ((alarmas & ~alarmasAntes) != 0 || masGrave != alarmaSonando) {
    alarmaSonando = masGrave;
    paso = 0;
    inicioNota = ahora;
    inicioSonido = ahora;
  }
  alarmasAntes = alarmas;

  // Brunzidor
  bool buzzerEncendido = alarmaSonando >= 0 && ahora - inicioSonido < DURACION_BUZZER;
  if (buzzerEncendido) {
    const Nota* s = SONIDOS[alarmaSonando];
    if (ahora - inicioNota >= (unsigned long)s[paso].ms) {   // passar a la nota seguent
      paso = (paso + 1) % NUM_NOTAS[alarmaSonando];
      inicioNota = ahora;
    }
    PonerBuzzer(s[paso].hz);
  }
  else {
    PonerBuzzer(0);
  }

  // LEDs: just despres del brunzidor, perque canviin alhora
  for (int i = 0; i < 4; i++) {
    bool encendido = activa[i];
    if (i == alarmaSonando && buzzerEncendido) encendido = (hzActual > 0);
    digitalWrite(LEDS[i], encendido ? HIGH : LOW);
  }
}

// ---------- Paquets del satel·lit (LoRa -> terra) ----------
// Bytes de dades de cada tipus (els mateixos que 'longitudes' al Python)
int LongitudDatos(byte tipo) {
  switch (tipo) {
    case 0x81: return 2;  // ACK
    case 1:    return 4;  // temperatura i humitat
    case 2:    return 5;  // radar
    case 4:    return 2;  // mitjana
    case 6:    return 16; // orbita
    case 3: case 5: case 7: return 0;  // error, batec, alarma
    default:   return -1; // tipus desconegut
  }
}

byte paquete[20];
int recibidos = 0, esperados = 0;

// Cridar amb cada byte que arriba del LoRa
void ProcesarByte(byte b) {
  if (recibidos == 0) {             // esperant l'inici 0xAA
    if (b == 0xAA) paquete[recibidos++] = b;
    return;
  }
  if (recibidos == 1) {             // tipus
    int n = LongitudDatos(b);
    if (n < 0) { recibidos = (b == 0xAA) ? 1 : 0; return; }
    esperados = n + 3;              // 0xAA + tipus + dades + checksum
  }
  paquete[recibidos++] = b;
  if (recibidos < esperados) return;

  recibidos = 0;
  byte suma = 0;
  for (int i = 1; i < esperados - 1; i++) suma += paquete[i];
  if (suma != paquete[esperados - 1]) return;   // corrupte: es descarta

  ultimoPaquete = millis();                // la comunicacio funciona
  byte tipo = paquete[1];
  if (tipo == 3 || tipo == 7) alarmaSensor = true;
  else if (tipo == 1) alarmaSensor = false;

  // distancia -2 = el sensor de distancia no respon (desconnectat).
  // (-1 = el sensor respon pero no veu cap obstacle: NO es una alarma)
  // L'alarma salta a la 4a distancia -2 seguida i s'apaga quan el sensor torna a respondre.
  // Bytes del paquet: [2] angle, [3..6] distancia en cm*100 (int32, byte baix primer)
  if (tipo == 2) {
    long distancia = (long)paquete[3]
                   | ((long)paquete[4] << 8)
                   | ((long)paquete[5] << 16)
                   | ((long)paquete[6] << 24);
    if (distancia == -200) {
      distanciasSinSensor++;
      if (distanciasSinSensor >= 4) alarmaRadar = true;
    }
    else {
      distanciasSinSensor = 0;
      alarmaRadar = false;
    }
  }

}

// ---------- Bytes del Python (PC -> terra) ----------
// Tots els paquets del Python fan 5 bytes: 0xAA, tipus, dada1, dada2, checksum
//   0x10 = comanda per al satel·lit -> es reenvia per LoRa
//   0x20 = avis d'alarma            -> es queda aqui (alarma 1 = mitjanes, 2 = comanda; estat 1/0)
byte pc[5];
int nPC = 0;

// Cridar amb cada byte que arriba del Python (Serial.read()),
// en lloc de reenviar-lo directament al LoRa
void ProcesarBytePC(byte b) {
  if (nPC == 0 && b != 0xAA) { ReenviarAlSatelite(b); return; }
  pc[nPC++] = b;
  if (nPC < 5) return;
  nPC = 0;

  if (pc[1] == 0x20 && (byte)(pc[1] + pc[2] + pc[3]) == pc[4]) {
    if (pc[2] == 1) alarmaTemperatura = (pc[3] == 1);
    else if (pc[2] == 2) alarmaComando = (pc[3] == 1);
    return;
  }

  for (int i = 0; i < 5; i++) ReenviarAlSatelite(pc[i]);
}

// ######################## ...FINS AQUI (fi del BLOC 1) ####################


// ------------------- NOMES PER AL TEST -------------------

int bytesReenviats = 0;
void ReenviarAlSatelite(byte b) { bytesReenviats++; }  // aqui no hi ha LoRa

// Fabrica un paquet del satel·lit i el passa byte a byte per ProcesarByte()
void Satelite(byte tipus, const byte* dades, int n, bool corrompre) {
  byte suma = tipus;
  ProcesarByte(0xAA);
  ProcesarByte(tipus);
  for (int i = 0; i < n; i++) { ProcesarByte(dades[i]); suma += dades[i]; }
  ProcesarByte(corrompre ? suma + 1 : suma);
}

// Paquet de radar: angle i distancia en cm (-1 = cap obstacle, -2 = sensor no respon)
void Radar(byte angle, long cm) {
  long d = cm * 100;
  byte dades[5] = {angle, (byte)d, (byte)(d >> 8), (byte)(d >> 16), (byte)(d >> 24)};
  Satelite(2, dades, 5, false);
}

// Fabrica un paquet del Python (avis o comanda) i el passa per ProcesarBytePC()
void Python(byte tipus, byte a, byte b) {
  byte p[5] = {0xAA, tipus, a, b, (byte)(tipus + a + b)};
  for (int i = 0; i < 5; i++) ProcesarBytePC(p[i]);
}

const byte TH[] = {0x2E, 0x09, 0x94, 0x11};  // 23,50 C i 45,00 % (x100, little-endian)

struct Pas { unsigned long ms; const char* text; };
const Pas PASSOS[] = {
  {0,     "0 s   inici: els 4 LEDs s'encenen 1 s (comproveu que funcionen)"},
  {1000,  "1 s   batec                    -> silenci, LEDs apagats"},
  {3000,  "3 s   error del sensor         -> 3 xiulets aguts i LED sensor (pin 7) alhora; als 5 s calla i el LED queda fix"},
  {9000,  "9 s   temperatura              -> silenci, LED sensor apagat"},
  {11000, "11 s  paquet corrupte          -> res (es descarta)"},
  {13000, "13 s  Python: mitjanes altes   -> xiulet llarg i LED temperatura (pin 6) alhora; als 5 s LED fix"},
  {19000, "19 s  Python: mitjanes normals -> silenci, LED temperatura apagat"},
  {21000, "21 s  Python: comanda 1:5      -> res (es reenvia al satel.lit)"},
  {23000, "23 s  Python: comanda perduda  -> 2 xiulets greus i LED comanda (pin 5) alhora; als 5 s LED fix"},
  {29000, "29 s  comanda ok               -> silenci, LED comanda apagat"},
  {31000, "31 s  3 distancies -1 (cap obstacle) + 3 distancies -2 -> res encara"},
  {33000, "33 s  4a distancia -2 seguida  -> 3 xiulets i LED sensor (pin 7) alhora; als 5 s LED fix"},
  {39000, "39 s  distancia 50 cm (ultim paquet) -> tot apagat; als 69 s sirena i LED comunicacio (pin 12) alhora"},
  {73000, ""}
};
const int ULTIM = 13;
int pasTest = 0;
unsigned long inici;
bool radarOk = true;     // l'alarma de distancia salta just a la 4a -2, ni abans ni despres
bool alhoraOk = true;    // el LED que sona sempre esta ences quan el brunzidor fa so

void setup() {
  Serial.begin(9600);
  IniciarAlarmas();
  Serial.println(F("Test alarmes de terra (brunzidor pin 8, LEDs 12/7/6/5):"));
  inici = millis();
}

void loop() {
  if (pasTest <= ULTIM && millis() - inici >= PASSOS[pasTest].ms) {
    Serial.println(PASSOS[pasTest].text);

    switch (pasTest) {
      case 0:
        digitalWrite(LED_COMUNICACION, HIGH); digitalWrite(LED_SENSOR, HIGH);
        digitalWrite(LED_TEMPERATURA, HIGH); digitalWrite(LED_COMANDO, HIGH);
        break;
      case 1: Satelite(5, nullptr, 0, false); break;
      case 2: Satelite(3, nullptr, 0, false); break;
      case 3: Satelite(1, TH, 4, false); break;
      case 4: Satelite(5, nullptr, 0, true); break;
      case 5: Satelite(5, nullptr, 0, false); Python(0x20, 1, 1); break;
      case 6: Satelite(5, nullptr, 0, false); Python(0x20, 1, 0); break;
      case 7: Python(0x10, 1, 5); break;
      case 8: Satelite(5, nullptr, 0, false); Python(0x20, 2, 1); break;
      case 9: Satelite(5, nullptr, 0, false); Python(0x20, 2, 0); break;
      case 10:
        for (int i = 0; i < 3; i++) Radar(90, -1);
        if (alarmaRadar) radarOk = false;            // -1 no es una alarma
        for (int i = 0; i < 3; i++) Radar(90, -2);
        if (alarmaRadar) radarOk = false;            // encara nomes 3 seguides
        break;
      case 11:
        Radar(90, -2);
        if (!alarmaRadar) radarOk = false;           // ara si: 4a seguida
        break;
      case 12:
        Radar(90, 50);
        if (alarmaRadar) radarOk = false;            // el sensor torna a respondre
        break;
      case 13: {
        bool ok = alarmaSonando == 0 && bytesReenviats == 5 && radarOk && alhoraOk &&
                  !alarmaSensor && !alarmaRadar && !alarmaTemperatura && !alarmaComando;
        PonerBuzzer(0);
        for (int i = 0; i < 4; i++) digitalWrite(LEDS[i], LOW);
        if (!radarOk)  Serial.println(F("  ERROR: l'alarma de distancia no ha saltat a la 4a -2"));
        if (!alhoraOk) Serial.println(F("  ERROR: el brunzidor ha sonat amb el LED apagat"));
        Serial.println(ok ? F("RESULTAT: OK (si heu sentit i vist cada pas)") : F("RESULTAT: ERROR"));
        Serial.println(F("Premeu reset per repetir."));
        break;
      }
    }
    pasTest++;
  }

  // El primer segon els LEDs es deixen encesos per comprovar-los
  if (pasTest >= 2 && pasTest <= ULTIM) {
    ActualizarAlarmas();
    if (hzActual > 0 && digitalRead(LEDS[alarmaSonando]) == LOW) alhoraOk = false;
  }
}
