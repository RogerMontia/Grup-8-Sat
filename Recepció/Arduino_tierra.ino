// ============================================================
// PROTOCOLO DE APLICACIÓN
// Todos los paquetes son binarios: 0xAA | tipo | datos | checksum
//   - 0xAA: cabecera que marca el inicio del paquete.
//   - checksum: suma del tipo y de todos los datos, módulo 256.
//   - Los números de más de un byte van con el byte bajo primero.
//
// Del satélite a tierra (tipo: datos):
//   0x01: temperatura x100 y humedad x100 (int16 + int16)
//   0x02: ángulo (1 byte) y distancia en cm x100 (int32).
//         -100: ningún obstáculo. -200: el sensor no responde.
//   0x03: sin datos. Error al leer el DHT11.
//   0x04: media de temperatura x100 (int16), calculada en el satélite.
//   0x05: sin datos. Latido: se envía si hace 20 s que no se envía nada.
//   0x06: tiempo, x, y, z (int32 cada uno). Posición en metros.
//   0x07: sin datos. Alarma: el DHT11 lleva 5 s fallando.
//   0x81: código y valor (1 + 1 bytes). Confirmación (ACK) de una orden.
//
// De tierra al satélite (5 bytes): 0xAA | 0x10 | código | valor | checksum
//   0xF0 iniciar, 0xF1 parar, 0xF2 reanudar (valor 0)
//   1: periodo de temperatura y humedad (s)
//   2: orientación fija del sensor de distancia (0-180)
//   3: periodo de la posición (5-255 s)
//   4: datos activos, un bit por dato (1 temp. y humedad, 2 distancia, 4 posición)
//   5: media calculada en tierra (0) o en el satélite (1)
//   7: radar en modo fijo (0) o rastreo (1)
//   8: periodo del radar (s)
//   9: prueba, el satélite corrompe el checksum del paquete siguiente
// Si el satélite no confirma una orden en 4-6 s, se reenvía (hasta 4 intentos).
//
// Del ordenador al Arduino de tierra (5 bytes, no salen por radio):
//   0xAA | 0x20 | alarma (1 temperatura, 2 orden) | 1 encender, 0 apagar | checksum
// ============================================================

#include <SoftwareSerial.h>

// Comunicación con el módulo LoRa (RX, TX).
SoftwareSerial lora(10, 11);

// Pines del buzzer y de los LEDs de alarma.
// Cada LED necesita una resistencia en serie.
#define PIN_BUZZER       8
#define LED_COMUNICACION 12
#define LED_SENSOR       7
#define LED_TEMPERATURA  6
#define LED_COMANDO      5

// Estados de las alarmas y tiempo máximo sin recibir un paquete válido.
const unsigned long tiempoMaximo = 30000;
unsigned long ultimoMensaje = 0;
bool alarmaSensor = false;
bool alarmaRadar = false;
int distanciasSinSensor = 0;
bool alarmaTemperatura = false;
bool alarmaComando = false;

// Búfer para reconstruir los paquetes recibidos del satélite.
byte paquete[20];
int contador = 0;
int longitudPaquete = 0;

// Cada nota contiene la frecuencia en Hz y la duración en ms.
struct Nota { int hz; int ms; };

// Longitud total de cada tipo de paquete, incluida cabecera y checksum.
int ObtenerLongitud(byte tipo) {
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

// Patrones de sonido: una frecuencia de 0 significa silencio.
const Nota SIRENA[]  = {{880, 400}, {660, 400}};
const Nota PITIDOS[] = {{2000, 120}, {0, 100}, {2000, 120},
                        {0, 100}, {2000, 120}, {0, 1000}};
const Nota LARGO[]   = {{1500, 600}, {0, 600}};
const Nota GRAVES[]  = {{600, 150}, {0, 100}, {600, 150}, {0, 2000}};

// Las alarmas se ordenan de mayor a menor prioridad.
const int LEDS[4] = {LED_COMUNICACION, LED_SENSOR, LED_TEMPERATURA, LED_COMANDO};
const Nota* SONIDOS[4] = {SIRENA, PITIDOS, LARGO, GRAVES};
const int NUM_NOTAS[4] = {2, 6, 2, 4};
const unsigned long DURACION_BUZZER = 5000;

int alarmaSonando = -1;
byte alarmasAntes = 0;
int paso = 0;
int hzActual = 0;
unsigned long inicioNota = 0;
unsigned long inicioSonido = 0;

// Cambia la frecuencia del buzzer solo si es diferente de la actual.
void PonerBuzzer(int hz) {
    if (hz == hzActual) return;
    if (hz > 0) tone(PIN_BUZZER, hz);
    else noTone(PIN_BUZZER);
    hzActual = hz;
}

// Gestiona los sonidos y LEDs sin usar delay(), para seguir recibiendo datos.
void ActualizarAlarmas() {
    unsigned long ahora = millis();

    // Comprueba qué alarmas están activas.
    bool activa[4];
    activa[0] = ahora - ultimoMensaje >= tiempoMaximo;
    activa[1] = alarmaSensor || alarmaRadar;
    activa[2] = alarmaTemperatura;
    activa[3] = alarmaComando;

    // Guarda las alarmas en bits y selecciona la de mayor prioridad.
    byte alarmas = 0;
    int masGrave = -1;
    for (int i = 0; i < 4; i++) {
        if (activa[i]) {
            alarmas |= (1 << i);
            if (masGrave < 0) masGrave = i;
        }
    }

    // Si aparece una alarma nueva, reinicia el sonido.
    if ((alarmas & ~alarmasAntes) != 0 || masGrave != alarmaSonando) {
        alarmaSonando = masGrave;
        paso = 0;
        inicioNota = ahora;
        inicioSonido = ahora;
    }
    alarmasAntes = alarmas;

    // El buzzer suena durante 5 segundos y va cambiando de nota.
    bool buzzerEncendido = alarmaSonando >= 0 && ahora - inicioSonido < DURACION_BUZZER;
    if (buzzerEncendido) {
        const Nota* s = SONIDOS[alarmaSonando];
        if (ahora - inicioNota >= (unsigned long)s[paso].ms) {
            paso = (paso + 1) % NUM_NOTAS[alarmaSonando];
            inicioNota = ahora;
        }
        PonerBuzzer(s[paso].hz);
    }
    else {
        PonerBuzzer(0);
    }

    // El LED de la alarma que suena sigue el ritmo del buzzer.
    // Los demás LEDs activos permanecen encendidos.
    for (int i = 0; i < 4; i++) {
        bool encendido = activa[i];
        if (i == alarmaSonando && buzzerEncendido) encendido = (hzActual > 0);
        digitalWrite(LEDS[i], encendido ? HIGH : LOW);
    }
}

// Paquete de 5 bytes enviado desde Python.
// El tipo 0x20 controla las alarmas locales; los demás se reenvían por LoRa.
byte pc[5];
int nPC = 0;

// Procesa un byte recibido del ordenador (parámetro b) y no devuelve nada.
// Junta los bytes en un paquete de 5: si es de tipo 0x20, enciende o apaga
// una alarma local; si no, lo reenvía al satélite por LoRa.
void ProcesarBytePC(byte b) {
    if (nPC == 0 && b != 0xAA) { lora.write(b); return; }
    pc[nPC++] = b;
    if (nPC < 5) return;
    nPC = 0;

    // Los avisos de alarma se quedan en la estación de tierra.
    if (pc[1] == 0x20 && (byte)(pc[1] + pc[2] + pc[3]) == pc[4]) {
        if (pc[2] == 1) alarmaTemperatura = (pc[3] == 1);
        else if (pc[2] == 2) alarmaComando = (pc[3] == 1);
        return;
    }

    // Reenvía los paquetes de comandos al satélite.
    for (int i = 0; i < 5; i++) lora.write(pc[i]);
}

// Configura las comunicaciones y las salidas de alarma.
void setup() {
    Serial.begin(9600);
    lora.begin(9600);

    pinMode(PIN_BUZZER, OUTPUT);
    pinMode(LED_COMUNICACION, OUTPUT);
    pinMode(LED_SENSOR, OUTPUT);
    pinMode(LED_TEMPERATURA, OUTPUT);
    pinMode(LED_COMANDO, OUTPUT);

    ultimoMensaje = millis();
}

// Bucle principal: comunica el PC con el satélite y actualiza las alarmas.
void loop() {
    // Recibe los bytes enviados por Python.
    while (Serial.available() > 0) {
        byte dato = Serial.read();
        ProcesarBytePC(dato);
    }

    // Reenvía al PC los datos recibidos por radio.
    while (lora.available() > 0) {
        byte dato = lora.read();
        Serial.write(dato);

        // Espera la cabecera y reconstruye el paquete byte a byte.
        if (contador == 0 && dato != 0xAA) continue;
        paquete[contador] = dato;
        contador++;

        if (contador == 2) {
            longitudPaquete = ObtenerLongitud(paquete[1]);
            if (longitudPaquete == 0) {
                contador = 0;
                continue;
            }
        }

        // Comprueba el checksum cuando el paquete está completo.
        if (longitudPaquete > 0 && contador == longitudPaquete) {
            byte checksum = 0;
            for (int i = 1; i < longitudPaquete - 1; i++) {
                checksum = (checksum + paquete[i]) & 0xFF;
            }

            if (checksum == paquete[longitudPaquete - 1]) {
                byte tipo = paquete[1];

                // Un paquete válido indica que el satélite sigue comunicando.
                ultimoMensaje = millis();

                // El error del sensor activa la alarma; una lectura válida la apaga.
                if (tipo == 3 || tipo == 7) {
                    alarmaSensor = true;
                }
                else if (tipo == 1) {
                    alarmaSensor = false;
                }

                // Cuatro medidas consecutivas de -2 indican fallo del radar.
                // -1 significa que no se ha detectado ningún obstáculo.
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

            // Prepara el búfer para el siguiente paquete.
            contador = 0;
            longitudPaquete = 0;
        }
    }

    // Actualiza el buzzer y los LEDs en cada vuelta.
    ActualizarAlarmas();
}
