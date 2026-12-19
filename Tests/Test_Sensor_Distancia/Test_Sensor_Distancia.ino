#define TRIG 4
#define ECHO 5

const int ledError = 13;
const unsigned long periodoMedida = 500;
const int medidasPorResumen = 10;
const float distanciaCalibracion = 20.0;  // cm
const float errorMaximo = 2.0;            // cm

unsigned long ultimaMedida = 0;

int medidasOk = 0;
int medidasFallidas = 0;
float suma = 0;
float minimo = 9999;
float maximo = 0;

// Misma funcion que en Arduino_satelite.ino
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
  return duracion * 0.0343 / 2;
}

void ReiniciarEstadisticas() {
  medidasOk = 0;
  medidasFallidas = 0;
  suma = 0;
  minimo = 9999;
  maximo = 0;
}

void EscribirResumen() {
  Serial.println("---------- RESUMEN ----------");
  Serial.print("Medidas correctas: ");
  Serial.println(medidasOk);
  Serial.print("Medidas fallidas:  ");
  Serial.println(medidasFallidas);
  if (medidasOk > 0) {
    Serial.print("Minimo: ");
    Serial.print(minimo);
    Serial.print(" cm  Maximo: ");
    Serial.print(maximo);
    Serial.print(" cm  Media: ");
    Serial.print(suma / medidasOk);
    Serial.println(" cm");
  }
  if (medidasOk == 0) {
    Serial.println("AVISO: ninguna medida correcta. Revisa TRIG/ECHO y la alimentacion.");
  }
  Serial.println("-----------------------------");
}

void Calibrar() {
  Serial.println();
  Serial.println("CALIBRACION: pon un objeto plano a 20 cm del sensor.");
  Serial.println("Empieza en 5 segundos...");
  delay(5000);

  int correctas = 0;
  float sumaCal = 0;
  for (int i = 0; i < 20; i++) {
    float d = MedirDistancia();
    if (d > 0) {
      correctas++;
      sumaCal += d;
    }
    delay(60);  // el HC-SR04 necesita ~60 ms entre medidas
  }

  if (correctas == 0) {
    Serial.println("RESULTADO: FALLO (ninguna medida correcta)");
    return;
  }

  float media = sumaCal / correctas;
  float error = media - distanciaCalibracion;
  Serial.print("Medidas correctas: ");
  Serial.print(correctas);
  Serial.println(" / 20");
  Serial.print("Media: ");
  Serial.print(media);
  Serial.print(" cm  Error: ");
  Serial.print(error);
  Serial.println(" cm");

  if (abs(error) < errorMaximo && correctas >= 18) {
    Serial.println("RESULTADO: OK");
  } else {
    Serial.println("RESULTADO: FALLO");
  }
  Serial.println();
}

void setup() {
  Serial.begin(9600);
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
  pinMode(ledError, OUTPUT);
  digitalWrite(TRIG, LOW);

  Serial.println("Test sensor de distancia HC-SR04");
  Serial.println("Comandos: c = calibrar a 20 cm, r = reiniciar estadisticas");
}

void loop() {
  // Comandos
  if (Serial.available() > 0) {
    char c = Serial.read();
    if (c == 'c') {
      Calibrar();
      ReiniciarEstadisticas();
    }
    else if (c == 'r') {
      ReiniciarEstadisticas();
      Serial.println("Estadisticas reiniciadas");
    }
  }

  // Medida periodica
  if (millis() - ultimaMedida >= periodoMedida) {
    ultimaMedida = millis();

    float distancia = MedirDistancia();
    if (distancia > 0) {
      digitalWrite(ledError, LOW);
      Serial.print("Distancia: ");
      Serial.print(distancia);
      Serial.println(" cm");

      medidasOk++;
      suma += distancia;
      if (distancia < minimo) minimo = distancia;
      if (distancia > maximo) maximo = distancia;
    }
    else {
      digitalWrite(ledError, HIGH);
      Serial.println("Sin eco (fuera de rango o mal conectado)");
      medidasFallidas++;
    }

    if (medidasOk + medidasFallidas >= medidasPorResumen) {
      EscribirResumen();
      ReiniciarEstadisticas();
    }
  }
}
