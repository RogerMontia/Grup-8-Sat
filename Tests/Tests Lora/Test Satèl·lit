
#include <SoftwareSerial.h>

SoftwareSerial lora(10, 11); // RX, TX

const int ledComando = 13;

const unsigned long periodoLatido = 4000;
const unsigned long periodoDatos = 2000;

unsigned long ultimoLatido = 0;
unsigned long ultimoDato = 0;
bool enviandoDatos = false;
unsigned long contador = 0;

String comando = "";

byte CalcularChecksum(String mensaje) {
  unsigned int suma = 0;
  for (unsigned int i = 0; i < mensaje.length(); i++) {
    suma = (suma + (byte)mensaje[i]) & 0xFF;
  }
  return (byte)suma;
}

void EnviarMensaje(String mensaje) {
  byte checksum = CalcularChecksum(mensaje);
  lora.print(mensaje);
  lora.print("*");
  lora.println(checksum);

  // Copia por el USB para depurar con el monitor serie
  Serial.print("Enviado: ");
  Serial.print(mensaje);
  Serial.print("*");
  Serial.println(checksum);
}

void ProcesarComando(String c) {
  c.trim();
  Serial.print("Recibido: ");
  Serial.println(c);

  digitalWrite(ledComando, HIGH);
  delay(50);
  digitalWrite(ledComando, LOW);

  if (c == "INICIAR" || c == "REANUDAR") {
    enviandoDatos = true;
    ultimoDato = millis() - periodoDatos; // enviar el primero ya
  }
  else if (c == "PARAR") {
    enviandoDatos = false;
  }
}

void setup() {
  Serial.begin(9600);
  lora.begin(9600);
  pinMode(ledComando, OUTPUT);
  Serial.println("Test LoRa satelite iniciado");
}

void loop() {
  // Recibir comandos de tierra por LoRa
  while (lora.available() > 0) {
    char dato = lora.read();
    if (dato == '\n') {
      if (comando.length() > 0) {
        ProcesarComando(comando);
      }
      comando = "";
    }
    else if (dato != '\r') {
      comando += dato;
      if (comando.length() > 50) {
        comando = "";
      }
    }
  }

  // Latido
  if (millis() - ultimoLatido >= periodoLatido) {
    ultimoLatido = millis();
    EnviarMensaje("5:");
  }

  // Datos simulados de temperatura y humedad
  if (enviandoDatos && millis() - ultimoDato >= periodoDatos) {
    ultimoDato = millis();
    contador++;
    float temperatura = 20.0 + (contador % 10);
    float humedad = 50.0;
    EnviarMensaje("1:" + String(temperatura, 2) + ":" + String(humedad, 2));
  }
}
