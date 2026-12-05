
#include <SoftwareSerial.h>

// Comunicacion con el modulo LoRa
SoftwareSerial lora(10, 11); // RX, TX

// LED de alarma
const int ledAlarma = 12;

// Control de comunicacion
const unsigned long tiempoMaximo = 5000;
unsigned long ultimoMensaje = 0;

bool alarmaComunicacion = false;
bool alarmaSensor = false;

String mensaje = "";

void setup() {
  Serial.begin(9600);
  lora.begin(9600);

  pinMode(ledAlarma, OUTPUT);
  digitalWrite(ledAlarma, LOW);

  ultimoMensaje = millis();
}

void loop() {

  // Recibir ordenes desde Python y enviarlas por LoRa
  while (Serial.available() > 0) {
    char dato = Serial.read();
    lora.write(dato);
  }

  // Recibir mensajes del satelite por LoRa
  while (lora.available() > 0) {
    char dato = lora.read();

    if (dato == '\n') {
      mensaje.trim();

      if (mensaje.length() > 0) {

        // Enviar mensaje a Python
        Serial.println(mensaje);

        ultimoMensaje = millis();
        alarmaComunicacion = false;

        // Comprobar errores del sensor
        if (mensaje == "3:" || mensaje == "ALARMA") {
          alarmaSensor = true;
        }

        // Si vuelve a recibir temperatura, el sensor funciona
        else if (mensaje.startsWith("1:")) {
          alarmaSensor = false;
        }
      }

      mensaje = "";
    }
    else {
      mensaje += dato;
    }
  }

  // Comprobar si se ha perdido la comunicacion
  if (millis() - ultimoMensaje >= tiempoMaximo) {
    alarmaComunicacion = true;
  }

  // Encender el LED si hay alguna alarma
  if (alarmaComunicacion || alarmaSensor) {
    digitalWrite(ledAlarma, HIGH);
  }
  else {
    digitalWrite(ledAlarma, LOW);
  }
}
