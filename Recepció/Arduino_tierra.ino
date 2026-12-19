  #include <SoftwareSerial.h>

SoftwareSerial lora(10, 11);  // RX, TX

// ============================================================
// NOU: pins del brunzidor i dels LEDs d'alarma
// Cada LED: pin -> resistencia 220 ohm -> pota llarga; pota curta a GND
// ============================================================
#define PIN_BUZZER       8
#define LED_COMUNICACION 12   // (abans ledAlarma)
#define LED_SENSOR       7
#define LED_TEMPERATURA  6
#define LED_COMANDO      5

const unsigned long tiempoMaximo = 30000; // Igual que tiempo_alarma_latido al Python (30 s), perque saltin alhora
unsigned long ultimoMensaje = 0;
bool alarmaSensor = false;
bool alarmaRadar = false;        // 4 distancies -2 seguides (el sensor de distancia no respon)
int distanciasSinSensor = 0;     // quantes distancies -2 seguides han arribat
bool alarmaTemperatura = false;  // NOU: l'avisa el Python (3 mitjanes altes)
bool alarmaComando = false;      // NOU: l'avisa el Python (comanda no confirmada)
byte paquete[20]; // Buffer para comprobar los paquetes recibidos
int contador = 0;
int longitudPaquete = 0;

struct Nota { int hz; int ms; };  // NOU: una nota del brunzidor (va aqui dalt perque Arduino ho necessita)

int ObtenerLongitud(byte tipo) {  // Obtener la longitud del paquete según su tipo

    switch (tipo) {
        case 0x81: return 5;
        case 1:    return 7;
        case 2:    return 8;
        case 3:    return 3;
        case 4:    return 5;
        case 5:    return 3;
        case 6:    return 19;
        case 7:    return 3;

        default:   return 0;
    }
}


// ============================================================
// NOU: brunzidor i LEDs (sense delay, per no deixar de llegir el LoRa)
// Cada so: llista de {frequencia Hz, durada ms}. 0 Hz = silenci.
//
// Regles:
//  - El LED d'una alarma s'encen EN EL MATEIX MOMENT que salta l'alarma,
//    i el LED i el brunzidor s'escriuen a la mateixa funcio, un darrere l'altre.
//  - Mentre el brunzidor sona (5 s), el LED de l'alarma que sona s'encen
//    exactament quan el brunzidor fa so i s'apaga quan fa silenci.
//  - Passats els 5 s el brunzidor calla i el LED queda ences fix
//    fins que l'alarma s'apaga.
//  - Els LEDs de les altres alarmes actives queden encesos fixos.
//  - Si salta una alarma nova (o la mateixa torna a saltar), torna a sonar 5 s.
// ============================================================
const Nota SIRENA[]  = {{880, 400}, {660, 400}};                               // comunicacio perduda
const Nota PITIDOS[] = {{2000, 120}, {0, 100}, {2000, 120},
                        {0, 100}, {2000, 120}, {0, 1000}};                     // error del sensor
const Nota LARGO[]   = {{1500, 600}, {0, 600}};                                // mitjanes altes
const Nota GRAVES[]  = {{600, 150}, {0, 100}, {600, 150}, {0, 2000}};          // comanda perduda

// Ordre de gravetat: 0 = la mes greu
const int   LEDS[4]     = {LED_COMUNICACION, LED_SENSOR, LED_TEMPERATURA, LED_COMANDO};
const Nota* SONIDOS[4]  = {SIRENA, PITIDOS, LARGO, GRAVES};
const int   NUM_NOTAS[4] = {2, 6, 2, 4};

const unsigned long DURACION_BUZZER = 5000;  // el brunzidor sona nomes 5 s; el LED continua

int alarmaSonando = -1;          // quina alarma sona (-1 = cap)
byte alarmasAntes = 0;           // alarmes actives a la volta anterior (1 bit per alarma)
int paso = 0;                    // nota actual
int hzActual = 0;                // frequencia que esta fent ara el brunzidor (0 = calla)
unsigned long inicioNota = 0;
unsigned long inicioSonido = 0;

void PonerBuzzer(int hz) {
    if (hz == hzActual) return;  // no tornar a cridar tone() a cada volta
    if (hz > 0) tone(PIN_BUZZER, hz);
    else noTone(PIN_BUZZER);
    hzActual = hz;
}

// Cridar a cada volta del loop(): fa sonar el brunzidor i encen els LEDs
void ActualizarAlarmas() {
    unsigned long ahora = millis();

    bool activa[4];
    activa[0] = ahora - ultimoMensaje >= tiempoMaximo;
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


// ============================================================
// NOU: bytes del Python (PC -> terra)
// Tots els paquets del Python fan 5 bytes: 0xAA, tipus, dada1, dada2, checksum
//   0x10 = comanda per al satel·lit -> es reenvia per LoRa (com abans)
//   0x20 = avis d'alarma            -> es queda aqui (alarma 1 = mitjanes,
//                                      2 = comanda; estat 1 = encendre, 0 = apagar)
// ============================================================
byte pc[5];
int nPC = 0;

void ProcesarBytePC(byte b) {
    if (nPC == 0 && b != 0xAA) { lora.write(b); return; }
    pc[nPC++] = b;
    if (nPC < 5) return;
    nPC = 0;

    if (pc[1] == 0x20 && (byte)(pc[1] + pc[2] + pc[3]) == pc[4]) {
        if (pc[2] == 1) alarmaTemperatura = (pc[3] == 1);
        else if (pc[2] == 2) alarmaComando = (pc[3] == 1);
        return;
    }

    for (int i = 0; i < 5; i++) lora.write(pc[i]);
}


void setup() {
    Serial.begin(9600);
    lora.begin(9600);

    // NOU: brunzidor i LEDs (substitueix pinMode(ledAlarma, ...))
    pinMode(PIN_BUZZER, OUTPUT);
    pinMode(LED_COMUNICACION, OUTPUT);
    pinMode(LED_SENSOR, OUTPUT);
    pinMode(LED_TEMPERATURA, OUTPUT);
    pinMode(LED_COMANDO, OUTPUT);

    ultimoMensaje = millis();
}


void loop() {

    while (Serial.available() > 0) {

        byte dato = Serial.read();
        ProcesarBytePC(dato);   // NOU (abans: lora.write(dato);)
    }

    while (lora.available() > 0) {

        byte dato = lora.read();
        Serial.write(dato);

        if (contador == 0 && dato != 0xAA) {
            continue;
        }

        paquete[contador] = dato;
        contador++;

        if (contador == 2) {

            longitudPaquete = ObtenerLongitud(paquete[1]);

            if (longitudPaquete == 0) {
                contador = 0;
                continue;
            }
        }


        // Comprobar el paquete completo
        if (longitudPaquete > 0 && contador == longitudPaquete) {
            byte checksum = 0;

            for (int i = 1; i < longitudPaquete - 1; i++) {
                checksum = (checksum + paquete[i]) & 0xFF;
            }

            if (checksum == paquete[longitudPaquete - 1]) {

                byte tipo = paquete[1];

                // Qualsevol paquet correcte (tambe els ACK) demostra que el
                // satel·lit comunica. Igual que al Python, perque saltin alhora.
                ultimoMensaje = millis();

                // Error del sensor o alarma
                if (tipo == 3 || tipo == 7) {
                    alarmaSensor = true;
                }

                // Una lectura correcta del sensor
                // permite quitar la alarma del sensor.
                else if (tipo == 1) {
                    alarmaSensor = false;
                }

                // NOU: distancia -2 = el sensor de distancia no respon (desconnectat).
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

            contador = 0;
            longitudPaquete = 0;
        }
    }


    // --------------------------------
    // NOU: CONTROL DEL BRUNZIDOR I DELS LEDs D'ALARMA
    // (substitueix l'antic control de ledAlarma)
    // --------------------------------
    ActualizarAlarmas();
}
