#include <DHT.h>
#include <SoftwareSerial.h>
#include <Servo.h>

// -------------------- SENSORES Y PINES --------------------

#define DHTPIN 2
#define DHTTYPE DHT11
#define TRIG 4      
#define ECHO 5
#define PIN_SERVO 3

DHT dht(DHTPIN, DHTTYPE);

SoftwareSerial tierra(10, 11);
Servo servo;

// Constants
const double G = 6.67430e-11;  // Gravitational constant (m^3 kg^-1 s^-2)
const double M = 5.97219e24;   // Mass of Earth (kg)
const double R_EARTH = 6371000;  // Radius of Earth (meters)
const double ALTITUDE = 400000;  // Altitude of satellite above Earth's surface (meters)
const double EARTH_ROTATION_RATE = 7.2921159e-5;  // Earth's rotational rate (radians/second)
const unsigned long MILLIS_BETWEEN_UPDATES = 1000; // Time in milliseconds between each orbit simulation update
const double  TIME_COMPRESSION = 90.0; // Time compression factor (90x)

// Variables
unsigned long nextUpdate; // Time in milliseconds when the next orbit simulation update should occur
double real_orbital_period;  // Real orbital period of the satellite (seconds)
double r;  // Total distance from Earth's center to satellite (meters)


// -------------------- VARIABLES GENERALES --------------------

int periodoTH = 3;
int periodoDistancia = 3;
int orientacion = 90;

bool enviandoDatos = false;
bool radarActivo = false;

bool falloDetectado = false;
bool alarmaEnviada = false;

bool modoRastreo = false;
bool calcularMediaSat = false;

bool Simulacion = false;
// -------------------- CONTROL DEL TIEMPO --------------------

unsigned long proximaLectura = 0;
unsigned long momentoAlarma = 0;
unsigned long ultimoLatido = 0;

unsigned long proximaMedicionRadar = 0;
unsigned long proximoMovimientoServo = 0;

const unsigned long intervaloMovimientoServo = 20;
const unsigned long intervaloMedicionRastreo = 350;
int ultimoAnguloOrdenado = -1;

// -------------------- VARIABLES DE LA MEDIA --------------------

// -------------------- VARIABLES DE LA MEDIA --------------------

// Cola circular que almacena las ultimas 10 temperaturas
float ultimasTemperaturasSat[10];

float sumaTemperaturas = 0;
int numeroTemperaturas = 0;

// Indica la posicion donde se guardara la siguiente temperatura
int indiceTemperatura = 0;

// -------------------- VARIABLES DEL RADAR --------------------

int anguloRadar = 90;
int direccionRadar = 1;


// -------------------- RECEPCION DE COMANDOS --------------------

String comando = "";

// ---------------- CHECKSUM ----------------

// Cuando se activa, el siguiente mensaje enviado se altera
// despues de calcular su checksum. Se usa solo para probar.
bool corromperSiguienteMensaje = false;

// ============================================================
//                         SETUP
// ============================================================

void setup() {

    Serial.begin(9600);
    tierra.begin(9600);

    dht.begin();

    // Arranque siempre en modo fijo y a 90 grados
    orientacion = 90;
    anguloRadar = 90;
    modoRastreo = false;
    radarActivo = false;

    // Conectar el servo y llevarlo a su posicion inicial
    servo.attach(PIN_SERVO);
    servo.write(90);
    ultimoAnguloOrdenado = 90;
    delay(700);

    pinMode(TRIG, OUTPUT);
    pinMode(ECHO, INPUT);

    digitalWrite(TRIG, LOW);

    anguloRadar = orientacion;

    proximaLectura = millis();
    proximaMedicionRadar = millis();

    Serial.println("Arduino satelite iniciado");
    
    nextUpdate = MILLIS_BETWEEN_UPDATES;
    
    r = R_EARTH + ALTITUDE;
    real_orbital_period = 2 * PI * sqrt(pow(r, 3) / (G * M)); 
}


// ============================================================
//                          LOOP
// ============================================================

void loop() {
    unsigned long currentTime = millis();
    if(currentTime>nextUpdate) {
        simulate_orbit(currentTime, 0, 0);
        nextUpdate = currentTime + MILLIS_BETWEEN_UPDATES;
    } 

    // Recibir comandos desde tierra
RecibirComandos();

    // Enviar latido cada segundo
    if (millis() - ultimoLatido >= 3000) {

        ultimoLatido = millis();

        EnviarMensaje("5:");
    }
    // ---------------- TEMPERATURA Y HUMEDAD ----------------

    if (enviandoDatos &&
        (long)(millis() - proximaLectura) >= 0) {

        proximaLectura = millis() + periodoTH * 1000UL;

        float h = dht.readHumidity();
        float t = dht.readTemperature();


        // Comprobar errores del sensor
        if (isnan(h) || isnan(t) || t > 31) {

            if (!falloDetectado) {

                falloDetectado = true;
                alarmaEnviada = false;

                momentoAlarma = millis() + 5000;

                EnviarMensaje("3:");

                Serial.println("Error en el sensor");
            }
        }

        else {

            falloDetectado = false;
            alarmaEnviada = false;


            // Enviar temperatura y humedad
            String mensajeTH = String("1:") + String(t) + ":" + String(h);
            EnviarMensaje(mensajeTH);

            // Calcular y enviar la media
            // Calcular y enviar la media de las ultimas 10 temperaturas

        if (calcularMediaSat) {

        // Si todavia no tenemos 10 temperaturas
            if (numeroTemperaturas < 10) {

                ultimasTemperaturasSat[indiceTemperatura] = t;
                sumaTemperaturas += t;
                numeroTemperaturas++;
            }

        // Si ya tenemos 10, sustituimos la temperatura mas antigua
            else {

                sumaTemperaturas -= ultimasTemperaturasSat[indiceTemperatura];
                ultimasTemperaturasSat[indiceTemperatura] = t;
                sumaTemperaturas += t;
            }

        // Avanzar a la siguiente posicion de la cola circular
            indiceTemperatura = (indiceTemperatura + 1) % 10;

        // Calcular y enviar la media cuando tengamos 10 temperaturas
            if (numeroTemperaturas == 10) {

                float media = sumaTemperaturas / 10;

                String mensajeMedia = String("4:") + String(media);
                EnviarMensaje(mensajeMedia);

                Serial.print("4:");
                Serial.println(media);
            }

        }
    }
    }


    // ---------------- COMPROBAR ALARMA ----------------

    if (falloDetectado && !alarmaEnviada &&
        (long)(millis() - momentoAlarma) >= 0) {

        EnviarMensaje("ALARMA");

        alarmaEnviada = true;

        Serial.println("ALARMA activada");
    }


    // ---------------- ACTUALIZAR RADAR ----------------

    ActualizarRadar();

}


// ============================================================
//                   RECIBIR COMANDOS
// ============================================================

void RecibirComandos() {

    while (tierra.available() > 0) {

        char caracter = tierra.read();

        if (caracter == '\n') {

            comando.trim();

            if (comando.length() > 0) {
                Serial.println(comando);
                ProcesarComando(comando);
            }

            comando = "";
        }

        else {

            comando += caracter;
        }
    }
}

//                  PROCESAR COMANDOS
// ============================================================
void ProcesarComando(String mensaje) {

    mensaje.trim();
    // ---------------- INICIAR ----------------
    if (mensaje == "INICIAR") {

        enviandoDatos = true;
        radarActivo = true;
        Simulacion = true;
        
        proximaLectura = millis();
        proximaMedicionRadar = millis();
        if (modoRastreo) {

            if (!servo.attached()) {
                servo.attach(PIN_SERVO);
            }

            servo.write(anguloRadar);

            proximoMovimientoServo =
                millis() + intervaloMovimientoServo;
        }
        else {

            MoverServoFijo(orientacion);
        }

        Serial.println("Envio y radar iniciados");
    }

    // ---------------- PARAR ----------------
    else if (mensaje == "PARAR") {
        enviandoDatos = false;
        radarActivo = false;
        Simulacion = false;
       
       Serial.println("Envio y radar parados");
    }

    // ---------------- REANUDAR ----------------
    else if (mensaje == "REANUDAR") {

        enviandoDatos = true;
        radarActivo = true;
        Simulacion = true;

        proximaLectura = millis();
        proximaMedicionRadar = millis();

        if (modoRastreo) {

            if (!servo.attached()) {
                servo.attach(PIN_SERVO);
            }

            servo.write(anguloRadar);

            proximoMovimientoServo =
                millis() + intervaloMovimientoServo;
        }
        else {

            MoverServoFijo(orientacion);
        }
        Serial.println("Envio y radar reanudados");
    }

    // ---------------- COMANDOS NUMERICOS ----------------
    else {

        int separador = mensaje.indexOf(':');

        if (separador == -1) {
            return;
        }

        int codigo = mensaje.substring(0, separador).toInt();
        String dato = mensaje.substring(separador + 1);

        dato.trim();


        // 1: Periodo de temperatura y humedad
        if (codigo == 1) {

            int nuevoPeriodo = dato.toInt();

            if (nuevoPeriodo > 0) {

                periodoTH = nuevoPeriodo;

                proximaLectura = millis();

                Serial.print("Nuevo periodo TH: ");
                Serial.println(periodoTH);
            }
        }


        // 2: Orientacion fija del servo
        else if (codigo == 2) {

            int nuevoAngulo = dato.toInt();

            if (nuevoAngulo >= 0 && nuevoAngulo <= 180) {

                orientacion = nuevoAngulo;

                if (!modoRastreo) {

                    MoverServoFijo(orientacion);
                }

                Serial.print("Nueva orientacion: ");
                Serial.println(orientacion);
            }
        }

        // 5: Modo de calculo de la media
        else if (codigo == 5) {

            int nuevoModo = dato.toInt();

            if (nuevoModo == 0 || nuevoModo == 1) {

                calcularMediaSat = (nuevoModo == 1);

                sumaTemperaturas = 0;
                numeroTemperaturas = 0;
                indiceTemperatura = 0;

                Serial.print("Modo de calculo de media: ");
                Serial.println(nuevoModo);
            }
        }

        // 7: Modo del radar
        else if (codigo == 7) {

            int nuevoModo = dato.toInt();

            if (nuevoModo == 0) {

                modoRastreo = false;

                MoverServoFijo(orientacion);

                Serial.println("RADAR EN MODO FIJO");
            }

            else if (nuevoModo == 1) {

                modoRastreo = true;

                anguloRadar = 0;
                direccionRadar = 1;

                if (!servo.attached()) {
                    servo.attach(PIN_SERVO);
                }

                servo.write(anguloRadar);
                ultimoAnguloOrdenado = anguloRadar;

                proximoMovimientoServo =
                    millis() + intervaloMovimientoServo;

                Serial.println("RADAR EN MODO RASTREO");
            }

            proximaMedicionRadar = millis();
        }

        // 9: Activar prueba de corrupcion del siguiente mensaje
        else if (codigo == 9) {
            if (dato.toInt() == 1) {
                corromperSiguienteMensaje = true;
                Serial.println("Prueba de checksum: se corrompera el siguiente mensaje");
            }
        }

        // 8: Periodo de medicion del radar
        else if (codigo == 8) {

            int nuevoPeriodo = dato.toInt();

            if (nuevoPeriodo > 0) {

                periodoDistancia = nuevoPeriodo;

                proximaMedicionRadar = millis();

                Serial.print("Nuevo periodo del radar: ");
                Serial.println(periodoDistancia);
            }
        }
    }
}

//                MOVER SERVO EN MODO FIJO
// ============================================================

void MoverServoFijo(int angulo) {

    angulo = constrain(angulo, 0, 180);

    // Conectar el servo si fuera necesario
    if (!servo.attached()) {
        servo.attach(PIN_SERVO);
    }

    // Guardar la orientacion solicitada
    orientacion = angulo;
    anguloRadar = angulo;

    // No repetir la misma orden: evita correcciones innecesarias
    if (angulo != ultimoAnguloOrdenado) {
        servo.write(angulo);
        ultimoAnguloOrdenado = angulo;
    }
}


// ============================================================
//                    ACTUALIZAR RADAR
// ============================================================
void ActualizarRadar() {

    // Si el radar esta parado, no mover el servo ni medir distancia
    if (!radarActivo) {
        return;
    }

    // ---------------- MOVIMIENTO DEL SERVO ----------------

    if (modoRastreo) {

        if (!servo.attached()) {
            servo.attach(PIN_SERVO);
        }

        if ((long)(millis() - proximoMovimientoServo) >= 0) {

            anguloRadar += direccionRadar * 2;

            if (anguloRadar >= 180) {
                anguloRadar = 180;
                direccionRadar = -1;
            }
            else if (anguloRadar <= 0) {
                anguloRadar = 0;
                direccionRadar = 1;
            }

            servo.write(anguloRadar);
            ultimoAnguloOrdenado = anguloRadar;

            proximoMovimientoServo =
                millis() + intervaloMovimientoServo;
        }
    }

    // ---------------- MEDICION DE DISTANCIA ----------------

    if ((long)(millis() - proximaMedicionRadar) < 0) {
        return;
    }

    // Medir distancia
    float distancia = MedirDistancia();

// Actualizar el siguiente momento de medicion
    if (modoRastreo) {
        proximaMedicionRadar = millis() + intervaloMedicionRastreo;
    }
    else {
        proximaMedicionRadar = millis() + periodoDistancia * 1000UL;
        anguloRadar = orientacion;
    }

// Enviar los datos
    if (distancia > 0) {
        String mensajeDistancia = String("2:") + String(anguloRadar) + ":" + String(distancia);
        EnviarMensaje(mensajeDistancia);
    }
}

//                    MEDIR DISTANCIA
// ============================================================

float MedirDistancia() {

    digitalWrite(TRIG, LOW);
    delayMicroseconds(2);

    digitalWrite(TRIG, HIGH);
    delayMicroseconds(10);

    digitalWrite(TRIG, LOW);

    unsigned long duracion = pulseIn(ECHO, HIGH, 25000);

    // Si no se recibe respuesta
    if (duracion == 0) {

        return -1;
    }

    // Calcular distancia en centimetros
    float distancia = duracion * 0.0343 / 2;

    return distancia;
}

void simulate_orbit(unsigned long millis, double inclination, int ecef) {
    if (Simulacion == true){
        double time = (millis / 1000) * TIME_COMPRESSION;  // Real orbital time
        double angle = 2 * PI * (time / real_orbital_period);  // Angle in radians
        double x = r * cos(angle);  // X-coordinate (meters)
        double y = r * sin(angle) * cos(inclination);  // Y-coordinate (meters)
        double z = r * sin(angle) * sin(inclination);  // Z-coordinate (meters)

        if (ecef) {
            double theta = EARTH_ROTATION_RATE * time;
            double x_ecef = x * cos(theta) - y * sin(theta);
            double y_ecef = x * sin(theta) + y * cos(theta);
            x = x_ecef;
            y = y_ecef;
            }
    // Send the data to the 
        String mensajeOrbita = String("Time: ") + String(time) +
                              " s | Position: (X: " + String(x) +
                              " m, Y: " + String(y) +
                              " m, Z: " + String(z) + " m)";
        EnviarMensaje(mensajeOrbita);
}
}

// Suma todos los bytes del mensaje y conserva solo 8 bits.
byte CalcularChecksum(String mensaje) {
    unsigned int suma = 0;

    for (unsigned int i = 0; i < mensaje.length(); i++) {
        suma = (suma + (byte)mensaje[i]) & 0xFF;
    }

    return (byte)suma;
}

// Envia el mensaje original seguido de * y su checksum decimal.
void EnviarMensaje(String mensaje) {

    // Calcular el checksum antes de cualquier posible alteracion.
    byte checksum = CalcularChecksum(mensaje);

    // Prueba de corrupcion: modificar un caracter despues del checksum.
    if (corromperSiguienteMensaje && mensaje.length() > 0) {
        if (mensaje[0] == '9') {
            mensaje[0] = '8';
        }
        else {
            mensaje[0] = '9';
        }

        corromperSiguienteMensaje = false;
    }

    tierra.print(mensaje);
    tierra.print("*");
    tierra.println(checksum);
}
