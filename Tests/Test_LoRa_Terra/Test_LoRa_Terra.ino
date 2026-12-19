#include <SoftwareSerial.h>

SoftwareSerial lora(10, 11); // RX, TX

const int ledAlarma = 12;
const int ledMensaje = 13;
const unsigned long tiempoMaximo = 10000;

unsigned long ultimoMensaje = 0;
unsigned long apagarLedMensaje = 0;
String mensaje = "";

void setup() {
  Serial.begin(9600);
  lora.begin(9600);
  pinMode(ledAlarma, OUTPUT);
  pinMode(ledMensaje, OUTPUT);
  ultimoMensaje = millis();
}

void loop() {
  // Ordenador -> LoRa
  while (Serial.available() > 0) {
    lora.write(Serial.read());
  }

  // LoRa -> ordenador (linea a linea)
  while (lora.available() > 0) {
    char dato = lora.read();
    if (dato == '\n') {
      mensaje.trim();
      if (mensaje.length() > 0) {
        Serial.println(mensaje);
        ultimoMensaje = millis();
        digitalWrite(ledMensaje, HIGH);
        apagarLedMensaje = millis() + 50;
      }
      mensaje = "";
    }
    else {
      mensaje += dato;
      if (mensaje.length() > 100) {
        mensaje = "";
      }
    }
  }

  if (apagarLedMensaje != 0 && (long)(millis() - apagarLedMensaje) >= 0) {
    digitalWrite(ledMensaje, LOW);
    apagarLedMensaje = 0;
  }

  digitalWrite(ledAlarma, millis() - ultimoMensaje >= tiempoMaximo ? HIGH : LOW);
}
