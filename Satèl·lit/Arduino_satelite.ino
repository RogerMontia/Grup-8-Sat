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

// Librerías para el sensor de temperatura, la comunicación serie y el servo.
#include <DHT.h>
#include <SoftwareSerial.h>
#include <Servo.h>

#define DHTPIN 2
#define DHTTYPE DHT11
#define TRIG 4
#define ECHO 5
#define PIN_SERVO 3

DHT dht(DHTPIN, DHTTYPE);
SoftwareSerial tierra(10, 11);
Servo servo;

// Constantes físicas y parámetros de la órbita simulada.
const double G = 6.67430e-11;
const double M = 5.97219e24;
const double R_EARTH = 6371000;
const double ALTITUDE = 400000;
const double EARTH_ROTATION_RATE = 7.2921159e-5;
const double TIME_COMPRESSION = 9.0;

// Instante de la siguiente actualización orbital y valores calculados en setup.
unsigned long nextUpdate;
double real_orbital_period;
double r;

// Configuración inicial de los sensores y del radar.
int periodoTH = 3;
int periodoDistancia = 3;
int periodoPosicion = 15;           // segundos entre envios de la posicion
const int PERIODO_POSICION_MIN = 5; // para dejar turnos de radio a los demas datos
int orientacion = 90;

// Estados del sistema: permiten activar o detener cada función.
bool enviandoDatos = false;
bool radarActivo = false;
bool falloDetectado = false;
bool alarmaEnviada = false;

// Datos que se envían mientras el sistema está en marcha. Cada uno se puede parar por separado.
bool enviarTH = true;
bool enviarDistancia = true;
bool enviarPosicion = true;

bool modoRastreo = false;
bool calcularMediaSat = false;
bool Simulacion = false;
bool corromperSiguienteMensaje = false;

// Temporizadores: se usa millis() para organizar las tareas sin detener el programa.
unsigned long proximaLectura = 0;
unsigned long momentoAlarma = 0;
unsigned long ultimoEnvio = 0;
unsigned long proximaMedicionRadar = 0;
unsigned long proximoMovimientoServo = 0;

const unsigned long separacionMinimaEnvios = 2000;
const unsigned long periodoLatido = 20000;
const unsigned long intervaloMovimientoServo = 100;   // 1 grau cada 100 ms: mateixa velocitat que abans (2 graus cada 200 ms) pero mes suau
const unsigned long intervaloMedicionRastreo = 2000;

// Mensajes que esperan su turno para enviarse por radio.
String ackPendiente = "";
String mediaPendiente = "";

// Búfer circular con las últimas 10 temperaturas para calcular la media.
float ultimasTemperaturasSat[10];
float sumaTemperaturas = 0;
int numeroTemperaturas = 0;
int indiceTemperatura = 0;

// Posición y sentido del barrido del radar.
int anguloRadar = 90;
int direccionRadar = 1;
int ultimoAnguloOrdenado = -1;

// Comprueba si ha pasado el tiempo mínimo desde el último envío.
// Evita enviar dos paquetes seguidos sin respetar la separación mínima.
bool CanalLibre() {
    return millis() - ultimoEnvio >= separacionMinimaEnvios;
}

// ------------------------------------------------------------
// Evitar els "espasmes" del servo
// La llibreria Servo fa el pols del servo amb interrupcions. Mentre
// SoftwareSerial envia un byte (~1 ms) o el DHT11 llegeix (~5 ms), les
// interrupcions estan aturades i el pols surt mes llarg: el servo fa un
// petit salt. Per evitar-ho, el servo es "pausa" (sense polsos, es queda
// quiet on es) mentre s'envia per radio o es llegeix el DHT, i despres
// es torna a activar a la mateixa posicio.
// ------------------------------------------------------------
// Guarda si el servo está pausado durante una lectura o un envío.
bool servoPausado = false;

// Desconecta temporalmente el servo para evitar movimientos bruscos durante la comunicación.
void PausarServo() {
    if (!servo.attached()) return;

    // Esperar que acabi el pols actual (dura com a molt 2,4 ms);
    // si es talles a mitges, el servo faria un salt
    unsigned long inicio = micros();
    while (digitalRead(PIN_SERVO) == HIGH && micros() - inicio < 3000) {}

    servo.detach();
    digitalWrite(PIN_SERVO, LOW);
    servoPausado = true;
}

// Vuelve a activar el servo después de la operación.
void ReanudarServo() {
    if (!servoPausado) return;
    servo.attach(PIN_SERVO);   // recorda l'ultim angle de servo.write()
    servoPausado = false;
}

// Inicializa los sensores, la comunicación y los valores de la órbita.
void setup() {
    // Inicia la comunicación con el ordenador y con el módulo de radio.
    Serial.begin(9600);
    tierra.begin(9600);
    dht.begin();

    // Configura los pines del sensor ultrasónico.
    pinMode(TRIG, OUTPUT);
    pinMode(ECHO, INPUT);
    digitalWrite(TRIG, LOW);

    // Coloca el radar inicialmente en el centro. El servo llega solo,
    // sin que el programa se quede esperando.
    servo.attach(PIN_SERVO);
    servo.write(90);
    ultimoAnguloOrdenado = 90;

    // Calcula el radio y el periodo de la órbita circular.
    nextUpdate = millis() + periodoPosicion * 1000UL;
    r = R_EARTH + ALTITUDE;
    real_orbital_period = 2 * PI * sqrt(pow(r, 3) / (G * M));

    proximaLectura = millis();
    proximaMedicionRadar = millis();

    Serial.println("\n============================================");
    Serial.println("             SATELITE");
    Serial.println("============================================");
    Serial.println("Sistema iniciado. Esperando comandos...\n");
}

// Bucle principal: recibe órdenes y realiza las tareas cuando corresponde.
void loop() {
    // Primero se comprueban las órdenes recibidas desde tierra.
    RecibirComandos();

    // Las confirmaciones y las medias pendientes se envían cuando el canal está libre.
    if (ackPendiente.length() > 0 && CanalLibre()) {
        // ACK confirma a tierra que se ha recibido la orden.
        EnviarMensaje("ACK:" + ackPendiente);
        ackPendiente = "";
    }

    if (mediaPendiente.length() > 0 && CanalLibre()) {
        EnviarMensaje(mediaPendiente);
        mediaPendiente = "";
    }

    // Envía la posición orbital cuando corresponde y el canal está libre.
    // Va antes que la temperatura y el radar: como se envía con menos frecuencia,
    // si fuera la última los demás datos ocuparían siempre el canal.
    if (enviandoDatos && enviarPosicion && CanalLibre() &&
        (long)(millis() - nextUpdate) >= 0) {
        unsigned long currentTime = millis();
        simulate_orbit(currentTime, PI/6, 0);
        nextUpdate = currentTime + periodoPosicion * 1000UL;
    }

    // Lee temperatura y humedad cuando llega el momento de la siguiente medida.
    if (enviandoDatos && enviarTH && CanalLibre() &&
        (long)(millis() - proximaLectura) >= 0) {

        // Convierte el periodo de segundos a milisegundos.
        proximaLectura = millis() + periodoTH * 1000UL;

        PausarServo();               // el DHT11 atura les interrupcions mentre llegeix
        float h = dht.readHumidity();
        float t = dht.readTemperature();
        ReanudarServo();

        // Solo es un fallo si el sensor no da ningún valor. Una temperatura alta es
        // un dato bueno: se envía, y la alarma del límite la gestiona Python.
        if (isnan(h) || isnan(t)) {
            proximaLectura = millis() + 2000UL;

            // Envía el aviso inicial solo cuando aparece un fallo nuevo.
            if (!falloDetectado) {
                falloDetectado = true;
                alarmaEnviada = false;
                momentoAlarma = millis() + 5000;
                EnviarMensaje("3:");
                Serial.println("[ALARMA] Error en el sensor");
            }
        } else {
            // Una lectura válida elimina el estado de fallo anterior.
            falloDetectado = false;
            alarmaEnviada = false;

            // Envía la temperatura y la humedad a tierra.
            EnviarMensaje(String("1:") + String(t) + ":" + String(h));

            // Actualiza la media de las últimas 10 medidas si está activada.
            if (calcularMediaSat) {
                // Mientras no haya diez datos, añade la nueva temperatura.
                if (numeroTemperaturas < 10) {
                    ultimasTemperaturasSat[indiceTemperatura] = t;
                    sumaTemperaturas += t;
                    numeroTemperaturas++;
                } else {
                    // Cuando está lleno, sustituye el dato más antiguo.
                    sumaTemperaturas -= ultimasTemperaturasSat[indiceTemperatura];
                    ultimasTemperaturasSat[indiceTemperatura] = t;
                    sumaTemperaturas += t;
                }

                // Al llegar al final del vector, vuelve a la posición cero.
                indiceTemperatura = (indiceTemperatura + 1) % 10;

                // Solo calcula la media cuando hay diez lecturas.
                if (numeroTemperaturas == 10) {
                    float media = sumaTemperaturas / 10;
                    mediaPendiente = String("4:") + String(media);
                    Serial.print("[DATOS] Temperatura media: ");
                    Serial.print(media);
                    Serial.println("ÂºC");
                }
            }
        }
    }

    // Si el fallo persiste, envía el aviso de alarma una sola vez.
    if (falloDetectado && !alarmaEnviada && CanalLibre() &&
        (long)(millis() - momentoAlarma) >= 0) {
        EnviarMensaje("ALARMA");
        alarmaEnviada = true;
        Serial.println("[ALARMA] Fallo persistente del sensor");
    }

    // Actualiza el radar mientras el sistema está activo.
    if (enviandoDatos && enviarDistancia) ActualizarRadar();

    // Envía un latido si no se ha enviado otro mensaje recientemente.
    if (millis() - ultimoEnvio >= periodoLatido) {
        EnviarMensaje("5:");
    }
}

// Reconstruye los comandos recibidos y comprueba su checksum antes de procesarlos.
void RecibirComandos() {
    static byte paquete[5];
    static int contador = 0;

    while (tierra.available() > 0) {
        byte dato = tierra.read();

        if (contador == 0 && dato != 0xAA) continue;

        paquete[contador++] = dato;

        if (contador == 5) {
            // Comprueba la suma de los bytes antes de aceptar la orden.
            byte checksum = (paquete[1] + paquete[2] + paquete[3]) & 0xFF;

            if (paquete[1] == 0x10 && checksum == paquete[4]) {
                // Separa el código de la orden y su valor.
                byte codigo = paquete[2];
                byte valor = paquete[3];
                String mensaje = "";

                if (codigo == 0xF0) mensaje = "INICIAR";
                else if (codigo == 0xF1) mensaje = "PARAR";
                else if (codigo == 0xF2) mensaje = "REANUDAR";
                else if (codigo == 1 || codigo == 2 || codigo == 3 || codigo == 4 ||
                         codigo == 5 || codigo == 7 || codigo == 8 || codigo == 9) {
                    mensaje = String(codigo) + ":" + String(valor);
                }

                if (mensaje.length() > 0) {
                    // Serial.println("[COMANDO] Recibido: " + mensaje);
                    // Ejecuta la orden y prepara su confirmación.
                    ProcesarComando(mensaje);
                    ackPendiente = mensaje;
                }
            } else {
                Serial.println("[ERROR] Comando binario incorrecto");
            }

            contador = 0;
        }
    }
}

// Ejecuta las órdenes de inicio, parada y configuración recibidas desde tierra.
void ProcesarComando(String mensaje) {
    mensaje.trim();

    if (mensaje == "INICIAR" || mensaje == "REANUDAR") {
        // Activa la lectura de sensores, el radar y la simulación orbital.
        enviandoDatos = true;
        radarActivo = true;
        Simulacion = true;
        proximaLectura = millis();
        proximaMedicionRadar = millis();

        if (modoRastreo) {
            if (!servo.attached()) servo.attach(PIN_SERVO);
            servo.write(anguloRadar);
            proximoMovimientoServo = millis() + intervaloMovimientoServo;
        } else {
            MoverServoFijo(orientacion);
        }

        Serial.println(mensaje == "INICIAR" ?
               "[SISTEMA] Envio y radar iniciados" :
               "[SISTEMA] Envio y radar reanudados");        
        return;
    }

    if (mensaje == "PARAR") {
        // Detiene las tareas de medida y simulación.
        enviandoDatos = false;
        radarActivo = false;
        Simulacion = false;
        Serial.println("[SISTEMA] Envio y radar detenidos");
        return;
    }

    // Separa las órdenes de configuración con formato código:valor.
    int separador = mensaje.indexOf(':');
    if (separador == -1) return;

    int codigo = mensaje.substring(0, separador).toInt();
    String dato = mensaje.substring(separador + 1);
    dato.trim();
    int valor = dato.toInt();

    // Cambia el intervalo de lectura de temperatura y humedad.
    if (codigo == 1 && valor > 0) {
        periodoTH = valor;
        proximaLectura = millis();
        Serial.println("[CONFIGURACION] Periodo de temperatura actualizado");
    }

    // Cambia el ángulo fijo del radar.
    else if (codigo == 2 && valor >= 0 && valor <= 180) {
        orientacion = valor;
        if (!modoRastreo) MoverServoFijo(orientacion);
        Serial.println("[CONFIGURACION] Orientacion actualizada");
    }

    // Cambia el intervalo de envío de la posición orbital.
    else if (codigo == 3 && valor >= PERIODO_POSICION_MIN) {
        periodoPosicion = valor;
        nextUpdate = millis();
        Serial.println("[CONFIGURACION] Periodo de posicion actualizado");
    }

    // Para o reanuda cada dato por separado. El valor lleva un bit por dato:
    // 1 = temperatura y humedad, 2 = distancia, 4 = posición (7 = todos).
    else if (codigo == 4 && valor >= 0 && valor <= 7) {
        enviarTH = valor & 1;
        enviarDistancia = valor & 2;
        enviarPosicion = valor & 4;

        // Con la temperatura parada no debe saltar una alarma ni salir una media pendiente.
        if (!enviarTH) {
            falloDetectado = false;
            mediaPendiente = "";
        }
        Serial.println("[CONFIGURACION] Datos activos actualizados");
    }

    // Activa o desactiva la media y reinicia sus datos.
    else if (codigo == 5 && (valor == 0 || valor == 1)) {
        calcularMediaSat = (valor == 1);
        sumaTemperaturas = 0;
        numeroTemperaturas = 0;
        indiceTemperatura = 0;
        Serial.println(valor == 1 ?
               "[CONFIGURACION] Calculo de media activado" :
               "[CONFIGURACION] Calculo de media desactivado");
    }

    // Selecciona entre barrido automático y orientación fija.
    else if (codigo == 7 && (valor == 0 || valor == 1)) {
        modoRastreo = (valor == 1);

        if (modoRastreo) {
            anguloRadar = 0;
            direccionRadar = 1;
            if (!servo.attached()) servo.attach(PIN_SERVO);
            servo.write(anguloRadar);
            ultimoAnguloOrdenado = anguloRadar;
            proximoMovimientoServo = millis() + intervaloMovimientoServo;
            Serial.println("[CONFIGURACION] Radar en modo rastreo");
        } else {
            MoverServoFijo(orientacion);
            Serial.println("[CONFIGURACION] Radar en modo fijo");
        }

        proximaMedicionRadar = millis();
    }

    // Modifica el periodo de medida en modo fijo.
    else if (codigo == 8 && valor > 0) {
        periodoDistancia = valor;
        proximaMedicionRadar = millis();
        Serial.println("[CONFIGURACION] Periodo del radar actualizado");
    }

    // Activa la prueba de corrupción del siguiente paquete enviado.
    else if (codigo == 9 && valor == 1) {
        corromperSiguienteMensaje = true;
        Serial.println("Prueba de checksum: se corrompera el siguiente mensaje");
    }
}

// Coloca el servo en el ángulo indicado, limitado entre 0 y 180 grados.
void MoverServoFijo(int angulo) {
    angulo = constrain(angulo, 0, 180);
    if (!servo.attached()) servo.attach(PIN_SERVO);

    orientacion = angulo;
    anguloRadar = angulo;

    // Evita repetir la orden si el servo ya tiene ese ángulo.
    if (angulo != ultimoAnguloOrdenado) {
        servo.write(angulo);
        ultimoAnguloOrdenado = angulo;
    }
}

// Mueve el servo en modo rastreo y envía las medidas de distancia.
void ActualizarRadar() {
    if (!radarActivo) return;

    // En rastreo, desplaza el servo un grado cada intervalo.
    if (modoRastreo) {
        if (!servo.attached()) servo.attach(PIN_SERVO);

        if ((long)(millis() - proximoMovimientoServo) >= 0) {
            anguloRadar += direccionRadar;

            // Al llegar a un extremo, invierte el sentido del barrido.
            if (anguloRadar >= 180) {
                anguloRadar = 180;
                direccionRadar = -1;
            } else if (anguloRadar <= 0) {
                anguloRadar = 0;
                direccionRadar = 1;
            }

            servo.write(anguloRadar);
            ultimoAnguloOrdenado = anguloRadar;
            proximoMovimientoServo = millis() + intervaloMovimientoServo;
        }
    }

    if ((long)(millis() - proximaMedicionRadar) < 0 || !CanalLibre()) return;

    // Mide la distancia solo cuando toca y el canal está disponible.
    float distancia = MedirDistancia();

    if (modoRastreo) {
        proximaMedicionRadar = millis() + intervaloMedicionRastreo;
    } else {
        proximaMedicionRadar = millis() + periodoDistancia * 1000UL;
        anguloRadar = orientacion;
    }

    // Serial.println("[DEBUG] Enviando radar");

    EnviarMensaje(String("2:") + String(anguloRadar) + ":" + String(distancia));
}

// Mide la duración del eco del sensor ultrasónico y calcula la distancia en cm.
float MedirDistancia() {
    // Genera el pulso de disparo del sensor ultrasónico.
    digitalWrite(TRIG, LOW);
    delayMicroseconds(2);
    digitalWrite(TRIG, HIGH);
    delayMicroseconds(10);
    digitalWrite(TRIG, LOW);

    // El sensor posa ECHO a HIGH poc despres del TRIG (< 1 ms) encara que no
    // trobi cap obstacle. Si no ho fa, el sensor no respon (desconnectat): -2
    unsigned long espera = micros();
    while (digitalRead(ECHO) == LOW) {
        if (micros() - espera > 5000) return -2;
    }

    // Durada del pols. Si dura massa, no hi ha cap obstacle a l'abast: -1
    unsigned long inicio = micros();
    while (digitalRead(ECHO) == HIGH) {
        if (micros() - inicio > 25000) return -1;
    }
    unsigned long duracion = micros() - inicio;

    // La onda va hasta el objeto y vuelve: por eso se divide entre dos.
    return duracion * 0.0343 / 2;
}

// Calcula la posición de una órbita circular simulada a partir del tiempo.
void simulate_orbit(unsigned long millisActual, double inclination, int ecef) {
    if (!Simulacion) return;

    // Aplica la compresión temporal y calcula el ángulo orbital.
    double tiempo = (millisActual / 1000.0) * TIME_COMPRESSION;
    double angle = 2 * PI * (tiempo / real_orbital_period);
    // Calcula las coordenadas de la posición del satélite.
    double x = r * cos(angle);
    double y = r * sin(angle) * cos(inclination);
    double z = r * sin(angle) * sin(inclination);

    // Si se solicita, transforma las coordenadas al sistema que gira con la Tierra.
    if (ecef) {
        double theta = EARTH_ROTATION_RATE * tiempo;
        double x_ecef = x * cos(theta) - y * sin(theta);
        double y_ecef = x * sin(theta) + y * cos(theta);
        x = x_ecef;
        y = y_ecef;
    }

    // Prepara el tiempo y las tres coordenadas para enviarlos a tierra.
    String mensaje = String("6:") + String((long)tiempo) + ":" +
                     String((long)x) + ":" + String((long)y) + ":" +
                     String((long)z);
    // Serial.println("[DEBUG] Enviando orbita");
    EnviarMensaje(mensaje);
}

// Construye el paquete binario, calcula el checksum y lo transmite por LoRa.
void EnviarPaquete(byte tipo, byte datos[], byte longitud) {
    PausarServo();               // SoftwareSerial atura les interrupcions mentre envia
    // Envía la cabecera y el tipo de paquete.
    tierra.write((byte)0xAA);
    tierra.write(tipo);

    // Suma el tipo y los datos para comprobar la integridad del paquete.
    byte checksum = tipo;
    for (byte i = 0; i < longitud; i++) {
        tierra.write(datos[i]);
        checksum = (checksum + datos[i]) & 0xFF;
    }

    // En la prueba se altera el checksum para que el receptor rechace el paquete.
    if (corromperSiguienteMensaje) {
        checksum = (checksum + 1) & 0xFF;
        corromperSiguienteMensaje = false;
    }

    tierra.write(checksum);
    ReanudarServo();
    ultimoEnvio = millis();
}

// Guarda un entero de 16 bits en dos bytes, empezando por el menos significativo.
void Guardar16(byte datos[], int posicion, int16_t valor) {
    datos[posicion] = valor & 0xFF;
    datos[posicion + 1] = (valor >> 8) & 0xFF;
}

// Guarda un entero de 32 bits en cuatro bytes.
void Guardar32(byte datos[], int posicion, int32_t valor) {
    datos[posicion] = valor & 0xFF;
    datos[posicion + 1] = (valor >> 8) & 0xFF;
    datos[posicion + 2] = (valor >> 16) & 0xFF;
    datos[posicion + 3] = (valor >> 24) & 0xFF;
}

// Convierte los mensajes de texto internos al formato binario de cada tipo de paquete.
void EnviarMensaje(String mensaje) {
    byte datos[16];
    int s1, s2, s3, s4;

    // Cada tipo de mensaje tiene una estructura binaria diferente.
    if (mensaje.startsWith("ACK:")) {
        String ack = mensaje.substring(4);
        byte codigo;
        byte valor = 0;

        if (ack == "INICIAR") codigo = 0xF0;
        else if (ack == "PARAR") codigo = 0xF1;
        else if (ack == "REANUDAR") codigo = 0xF2;
        else {
            s1 = ack.indexOf(':');
            codigo = ack.substring(0, s1).toInt();
            valor = ack.substring(s1 + 1).toInt();
        }

        // Guarda el código y el valor de la orden confirmada.
        datos[0] = codigo;
        datos[1] = valor;
        EnviarPaquete(0x81, datos, 2);
    }

    else if (mensaje.startsWith("1:")) {
        s1 = mensaje.indexOf(':');
        s2 = mensaje.indexOf(':', s1 + 1);

        float temperatura = mensaje.substring(s1 + 1, s2).toFloat();
        float humedad = mensaje.substring(s2 + 1).toFloat();

        // Multiplica por 100 para transmitir dos decimales como enteros.
        Guardar16(datos, 0, (int16_t)(temperatura * 100));
        Guardar16(datos, 2, (int16_t)(humedad * 100));
        EnviarPaquete(1, datos, 4);
    }

    else if (mensaje.startsWith("2:")) {
        s1 = mensaje.indexOf(':');
        s2 = mensaje.indexOf(':', s1 + 1);

        // Guarda el ángulo y la distancia del radar.
        datos[0] = mensaje.substring(s1 + 1, s2).toInt();
        int32_t distancia = (int32_t)(mensaje.substring(s2 + 1).toFloat() * 100);

        Guardar32(datos, 1, distancia);
        EnviarPaquete(2, datos, 5);
    }

    else if (mensaje.startsWith("3:")) EnviarPaquete(3, datos, 0);

    else if (mensaje.startsWith("4:")) {
        float media = mensaje.substring(2).toFloat();
        Guardar16(datos, 0, (int16_t)(media * 100));
        EnviarPaquete(4, datos, 2);
    }

    else if (mensaje.startsWith("5:")) EnviarPaquete(5, datos, 0);

    else if (mensaje.startsWith("6:")) {
        s1 = mensaje.indexOf(':');
        s2 = mensaje.indexOf(':', s1 + 1);
        s3 = mensaje.indexOf(':', s2 + 1);
        s4 = mensaje.indexOf(':', s3 + 1);

        // Extrae el tiempo y las coordenadas de la órbita.
        uint32_t tiempo = mensaje.substring(s1 + 1, s2).toInt();
        int32_t x = mensaje.substring(s2 + 1, s3).toInt();
        int32_t y = mensaje.substring(s3 + 1, s4).toInt();
        int32_t z = mensaje.substring(s4 + 1).toInt();

        // Guarda cada valor en bytes para transmitirlo por radio.
        datos[0] = tiempo & 0xFF;
        datos[1] = (tiempo >> 8) & 0xFF;
        datos[2] = (tiempo >> 16) & 0xFF;
        datos[3] = (tiempo >> 24) & 0xFF;

        Guardar32(datos, 4, x);
        Guardar32(datos, 8, y);
        Guardar32(datos, 12, z);
        EnviarPaquete(6, datos, 16);
    }

    else if (mensaje == "ALARMA") EnviarPaquete(7, datos, 0);
}
