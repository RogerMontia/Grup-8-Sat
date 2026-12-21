# ============================================================
# PROTOCOLO DE APLICACIÓN
# Todos los paquetes son binarios: 0xAA | tipo | datos | checksum
#   - 0xAA: cabecera que marca el inicio del paquete.
#   - checksum: suma del tipo y de todos los datos, módulo 256.
#   - Los números de más de un byte van con el byte bajo primero.
#
# Del satélite a tierra (tipo: datos):
#   0x01: temperatura x100 y humedad x100 (int16 + int16)
#   0x02: ángulo (1 byte) y distancia en cm x100 (int32).
#         -100: ningún obstáculo. -200: el sensor no responde.
#   0x03: sin datos. Error al leer el DHT11.
#   0x04: media de temperatura x100 (int16), calculada en el satélite.
#   0x05: sin datos. Latido: se envía si hace 20 s que no se envía nada.
#   0x06: tiempo, x, y, z (int32 cada uno). Posición en metros.
#   0x07: sin datos. Alarma: el DHT11 lleva 5 s fallando.
#   0x81: código y valor (1 + 1 bytes). Confirmación (ACK) de una orden.
#
# De tierra al satélite (5 bytes): 0xAA | 0x10 | código | valor | checksum
#   0xF0 iniciar, 0xF1 parar, 0xF2 reanudar (valor 0)
#   1: periodo de temperatura y humedad (s)
#   2: orientación fija del sensor de distancia (0-180)
#   3: periodo de la posición (5-255 s)
#   4: datos activos, un bit por dato (1 temp. y humedad, 2 distancia, 4 posición)
#   5: media calculada en tierra (0) o en el satélite (1)
#   7: radar en modo fijo (0) o rastreo (1)
#   8: periodo del radar (s)
#   9: prueba, el satélite corrompe el checksum del paquete siguiente
# Si el satélite no confirma una orden en 4-6 s, se reenvía (hasta 4 intentos).
#
# Del ordenador al Arduino de tierra (5 bytes, no salen por radio):
#   0xAA | 0x20 | alarma (1 temperatura, 2 orden) | 1 encender, 0 apagar | checksum
# ============================================================

# 1. IMPORTACION DE LIBRERIAS
# Serial comunica con Arduino; Tkinter crea la interfaz y Matplotlib las graficas.
# Las colas y los hilos permiten recibir datos sin bloquear la ventana.
import serial
import time
import os
import math
import random
import threading
import queue
import struct
import json
import base64
import ssl
import re
import webbrowser
from urllib.parse import quote

# Libreria MQTT para recibir los paquetes del satelite real (TinyGS)
# Instalar con: pip install paho-mqtt
try:
    import paho.mqtt.client as mqtt
    MQTT_DISPONIBLE = True
except ImportError:
    MQTT_DISPONIBLE = False

from tkinter import *
from tkinter import messagebox
from tkinter import ttk

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Circle
from matplotlib.ticker import MaxNLocator

# 2. COMUNICACION SERIE Y ESTADOS GENERALES
# Puerto serie del Arduino de tierra y velocidad de comunicación.
device = 'COM6'
mySerial = serial.Serial(device, 9600, timeout=0.05)

# Estados generales: envío de datos y vigilancia del satélite.
funcionando = False
monitor_activo = False

tiempo_inicio = time.time()
ultimo_latido = time.time()

alarma_latido = False
tiempo_alarma_latido = 30  # Segundos sin recibir mensajes


# 3. CONFIGURACION DEL SATELITE REAL (TinyGS)
# El puerto es el que aparece en el panel de la estacion (MQTT_PORT)

MQTT_SERVIDOR = "mqtt.tinygs.com"
MQTT_PUERTO = 8883
MQTT_USUARIO = "TU_USUARIO_MQTT"
MQTT_CONTRASENA = "TU_CONTRASENA_MQTT"
NOMBRE_ESTACION = "Castelldefels_EETAC_UPC"

# Cola donde el hilo MQTT deja los mensajes para procesarlos en la ventana
cola_tinygs = queue.Queue()

# Datos del satelite real
paquetes_reales = 0
rssi_reales = []
horas_reales = []
estado_tinygs = "Desconectado"


# 4. VARIABLES DE TEMPERATURA Y ALARMAS

# Listas de datos para las gráficas y el cálculo de la media.
temperaturas = []
humedades = []
eje_x = []

ultimas_temperaturas = []

medias = []
tiempos_medias = []

modo_calculo = 0  # 0: calculo en tierra, 1: calculo en satelite

limite = 30
medias_superiores = 0

alarma_temperatura_activa = False


# 5. VARIABLES DEL RADAR

modoRadar = 0  # 0: orientacion fija, 1: rastreo automatico

orientacionRadar = 90

radar_angulos = []
radar_distancias = []

contador_radar = 0

# Fallo del sensor de distancia: medidas seguidas sin respuesta (-2).
# Son 4, igual que en el Arduino de tierra, que enciende el LED y el buzzer.
MEDIDAS_FALLO_DISTANCIA = 4
distancias_sin_sensor = 0

# Modo rastreo: ultimo angulo recibido y sentido del barrido (1 sube, -1 baja, 0 aun no se sabe)
ultimo_angulo_radar = None
sentido_radar = 0


# 6. VARIABLES DE LA ORBITA DEL SATELITE

posiciones_x = []
posiciones_y = []
posiciones_z = []

R_EARTH = 6371000  # Radio de la Tierra en metros


# 7. GESTION DE ARCHIVOS Y REGISTRO DE EVENTOS

# Crear la carpeta donde se guardaran los datos
carpeta_datos = os.path.join(os.path.dirname(os.path.abspath(__file__)),"Datos")
os.makedirs(carpeta_datos, exist_ok=True)

# Archivo de registro de eventos
fichero_eventos = os.path.join(carpeta_datos, "eventos.txt")


# Guardar un dato en su archivo correspondiente
# Añade un dato al final del archivo indicado, junto con la fecha y hora.
def GuardarDato(nombre_archivo, dato):

    ruta = os.path.join(carpeta_datos, nombre_archivo)
    fecha = time.strftime("%d/%m/%Y %H:%M:%S")

    with open(ruta, "a", encoding="utf-8") as archivo:
        archivo.write(fecha + "  " + str(dato) + "\n")


# Registrar un evento (comando, alarma u observacion)
# Guarda en eventos.txt el tipo de evento y su descripción.
def RegistrarEvento(tipo, descripcion):

    dia = time.strftime("%d/%m/%Y")
    hora = time.strftime("%H:%M:%S")

    with open(fichero_eventos, "a", encoding="utf-8") as archivo:
        archivo.write(dia + ";" + hora + ";" + tipo + ";" + descripcion + "\n")


# Guardar las alarmas en el archivo correspondiente
# Guarda la alarma tanto en alarmas.txt como en el registro de eventos.
def RegistrarAlarma(descripcion):

    GuardarDato("alarmas.txt", descripcion)
    RegistrarEvento("Alarma", descripcion)


# 8. GESTION DE COMANDOS Y CONFIRMACIONES

cola_comandos = []          # Comandos esperando su turno
comando_actual = None       # Comando que espera confirmacion

intentos_comando = 0
momento_envio = 0.0
espera_ack = 0.0

ultimo_mensaje_recibido = 0.0

MAX_INTENTOS = 4

lock_comandos = threading.Lock()

# Cola donde se guardan los mensajes recibidos para procesarlos
# desde la ventana principal
cola_lineas = queue.Queue()

# Ultimo valor enviado de cada parametro
config_enviada = {}
ALARMA_TEMPERATURA = 1
ALARMA_COMANDO = 2
alarma_comando = False
cola_avisos = queue.Queue()

# Prepara un paquete binario para activar o desactivar una alarma en Arduino.
def AvisarArduino(alarma, activa):
    paquete = bytearray([0xAA, 0x20, alarma, 1 if activa else 0])
    paquete.append(sum(paquete[1:]) & 0xFF)
    cola_avisos.put(bytes(paquete))



# Solicita detener el envío y espera antes de cerrar la ventana.
def CerrarPrograma():
    AvisarArduino(ALARMA_TEMPERATURA, False)
    AvisarArduino(ALARMA_COMANDO, False)
    EnviarComando("PARAR", "Detener envio de datos")
    window.after(100, ComprobarCierre)

# Comprueba si quedan comandos pendientes antes de cerrar el puerto y la ventana.
def ComprobarCierre():
    if comando_actual == "PARAR" or cola_comandos:
        window.after(100, ComprobarCierre)
    else:
        mySerial.close()
        window.destroy()

# Identificar el tipo de comando
# Agrupa los comandos de estado o identifica el código de un parámetro.
def TipoComando(comando):
    if comando in ("INICIAR", "PARAR", "REANUDAR"):
        return "ESTADO"
    return comando.split(":")[0]


# Introducir un comando en la cola de envio
# Añade el comando a la cola y registra la acción del usuario.
def EnviarComando(comando, descripcion):
    with lock_comandos:
        cola_comandos.append(comando)

    RegistrarEvento("Comando", descripcion)


# Enviar un parametro solamente si ha cambiado
# Evita volver a enviar un parámetro si su valor no ha cambiado.
def EnviarParametro(codigo, valor, descripcion):
    if config_enviada.get(codigo) == str(valor):
        return

    config_enviada[codigo] = str(valor)

    EnviarComando(codigo + ":" + str(valor), descripcion)


# Confirmar que Arduino ha recibido un comando
# Si llega el ACK esperado, libera el comando actual y desactiva su alarma.
def ConfirmarComando(comando):
    global comando_actual, alarma_comando

    if comando == comando_actual:
        comando_actual = None

        # Si el satel·lit torna a respondre, s'apaga l'alarma de comanda
        if alarma_comando:
            alarma_comando = False
            AvisarArduino(ALARMA_COMANDO, False)


# Gestionar el envio y los reintentos de los comandos
# Envía los comandos por turnos y controla las confirmaciones y los reintentos.
def GestionarEnvioComandos(ahora):
    global comando_actual
    global intentos_comando
    global momento_envio
    global espera_ack
    global alarma_comando

    # Solo se envia un comando a la vez; el siguiente espera su confirmacion.
    if comando_actual is None and cola_comandos:
        comando_actual = cola_comandos.pop(0)
        intentos_comando = 0

    if comando_actual is None:
        return

    toca_enviar = (intentos_comando == 0 or ahora - momento_envio >= espera_ack)

    if not toca_enviar:
        return

    # Si no llega el ACK tras varios intentos, se registra una alarma.
    if intentos_comando >= MAX_INTENTOS:
        alarma_comando = True
        AvisarArduino(ALARMA_COMANDO, True)
        RegistrarAlarma("Comando no confirmado por el satelite: " + comando_actual)
        print("[ERROR] Comando perdido:", comando_actual)

        config_enviada.pop(TipoComando(comando_actual), None)

        comando_actual = None
        return

    # Se evita enviar durante parte de la recepcion para reducir colisiones.
    silencio = ahora - ultimo_mensaje_recibido

    if silencio < 0.3 or silencio > 6.0:
        mySerial.write(CodificarComando(comando_actual))

        intentos_comando += 1
        momento_envio = ahora

        espera_ack = random.uniform(4.0, 6.0)


# Mostrar el estado de los comandos en la interfaz
# Construye el texto que muestra el estado de la cola de comandos.
def TextoEstadoComandos():

    with lock_comandos:
        if comando_actual is None and not cola_comandos:
            return "Comandos: todos confirmados"
        texto = "Comandos: "

        if comando_actual is not None:
            texto += ("enviando " + comando_actual+ " (intento " + str(intentos_comando) + ")")

        if cola_comandos:
            texto += "   |   en cola: " + ", ".join(cola_comandos)
        return texto


# 9. COMUNICACION BINARIA

# Buffer para reconstruir los paquetes binarios recibidos
buffer_recepcion = bytearray()

# Convertir los comandos en paquetes binarios
# Convierte un comando de texto en un paquete de bytes para Arduino.
def CodificarComando(comando):

    if comando == "INICIAR":
        codigo, valor = 0xF0, 0

    elif comando == "PARAR":
        codigo, valor = 0xF1, 0

    elif comando == "REANUDAR":
        codigo, valor = 0xF2, 0

    else:
        codigo, valor = comando.split(":")
        codigo = int(codigo)
        valor = int(valor)

    paquete = bytearray([0xAA, 0x10, codigo, valor])

    checksum = sum(paquete[1:]) & 0xFF
    paquete.append(checksum)

    return bytes(paquete)


# Recibir y decodificar los paquetes binarios
# Lee los bytes recibidos y reconstruye los mensajes del satélite.
def LeerMensajeBinario():

    global buffer_recepcion

    if mySerial.in_waiting > 0:
        buffer_recepcion.extend(mySerial.read(mySerial.in_waiting))

    # Longitud de los datos de cada tipo de paquete
    longitudes = {
        0x81: 2,
        1: 4,
        2: 5,
        3: 0,
        4: 2,
        5: 0,
        6: 16,
        7: 0
    }

    while len(buffer_recepcion) >= 3:

        # 0xAA marca el inicio; se descartan bytes anteriores a esa marca.
        if buffer_recepcion[0] != 0xAA:
            del buffer_recepcion[0]
            continue

        tipo = buffer_recepcion[1]

        if tipo not in longitudes:
            del buffer_recepcion[0]
            continue

        longitud = longitudes[tipo]
        total = longitud + 3

        # Si faltan bytes, se espera a la siguiente lectura sin perderlos.
        if len(buffer_recepcion) < total:
            return None

        paquete = buffer_recepcion[:total]
        del buffer_recepcion[:total]

        # El checksum permite detectar si el paquete ha llegado alterado.
        checksum = sum(paquete[1:-1]) & 0xFF

        if checksum != paquete[-1]:
            # Se avisa a la ventana principal, que registra la alarma.
            return "CORRUPTO"

        # Se separan los datos de la cabecera y del checksum.
        datos = paquete[2:-1]

        if tipo == 0x81:    # Confirmacion de comandos (ACK)

            codigo, valor = struct.unpack("<BB", datos)

            if codigo == 0xF0:
                return "ACK:INICIAR"

            elif codigo == 0xF1:
                return "ACK:PARAR"

            elif codigo == 0xF2:
                return "ACK:REANUDAR"

            else:
                return "ACK:" + str(codigo) + ":" + str(valor)


        elif tipo == 1:     # Temperatura y humedad
            temperatura, humedad = struct.unpack("<hh", datos)
            return ("1:" + str(temperatura / 100)+ ":" + str(humedad / 100))


        elif tipo == 2:     # Radar
            angulo, distancia = struct.unpack("<Bi", datos)
            return "2:" + str(angulo) + ":" + str(distancia / 100)


        elif tipo == 3:     # Error del sensor
            return "3:"


        elif tipo == 4:     # Temperatura media
            media, = struct.unpack("<h", datos)
            return "4:" + str(media / 100)


        elif tipo == 5:     # Latido del satelite
            return "5:"


        elif tipo == 6:     # Posicion orbital
            tiempo, x, y, z = struct.unpack("<Iiii", datos)
            return ("6:" + str(tiempo)+ ":" + str(x)+ ":" + str(y)+ ":" + str(z))


        elif tipo == 7:     # Alarma del satelite
            return "ALARMA"

    return None


# 10. HILO DE COMUNICACION

# Recibir mensajes y gestionar los comandos en segundo plano
# Mantiene la comunicación serie en segundo plano para no bloquear la interfaz.
def HiloComunicacion():
    global ultimo_mensaje_recibido

    while mySerial.is_open:
        mensaje = LeerMensajeBinario()
        ahora = time.time()

        if mensaje is not None:
            ultimo_mensaje_recibido = ahora

            if mensaje.startswith("ACK:"):
                with lock_comandos:
                    ConfirmarComando(mensaje[4:])

            cola_lineas.put(mensaje)

        with lock_comandos:
            GestionarEnvioComandos(ahora)

        while not cola_avisos.empty():
            mySerial.write(cola_avisos.get())

        time.sleep(0.01)


# 11. COMUNICACION CON EL SATELITE REAL (TinyGS por MQTT)
# El hilo MQTT no toca la ventana: solo deja los mensajes en cola_tinygs.
# La ventana los procesa en ActualizarGrafica, igual que los del Arduino.

# Al conectar con TinyGS, se suscribe a los mensajes de la estación.
def AlConectarMQTT(cliente, userdata, flags, codigo, properties=None):
    if codigo == 0:
        tema = "tinygs/" + MQTT_USUARIO + "/#"
        cliente.subscribe(tema)
        cola_tinygs.put(("ESTADO", "Conectado a TinyGS"))
        print("[TinyGS] Conectado. Escuchando:", tema)
    else:
        cola_tinygs.put(("ESTADO", "Error de conexion (codigo " + str(codigo) + ")"))
        print("[TinyGS] No se pudo conectar. Codigo:", codigo)


# Comunica a la interfaz que no se ha podido conectar con el servidor.
def AlFallarConexionMQTT(cliente, userdata):
    # No se ha podido abrir la conexion (sin Internet, puerto cerrado, TLS...).
    # paho lo vuelve a intentar solo.
    cola_tinygs.put(("ESTADO", "No se puede conectar con " + MQTT_SERVIDOR + ":" + str(MQTT_PUERTO) + " (reintentando...)"))
    print("[TinyGS] No se puede conectar con el servidor. Se reintentara.")


# Informa de la desconexión de la estación real.
def AlDesconectarMQTT(cliente, userdata, *args):
    cola_tinygs.put(("ESTADO", "Desconectado (reintentando...)"))


# Convierte el mensaje MQTT de JSON y lo envía a la cola correspondiente.
def AlRecibirMQTT(cliente, userdata, mensaje):
    texto = mensaje.payload.decode("utf-8", errors="replace")

    try:
        datos = json.loads(texto)
    except json.JSONDecodeError:
        datos = None

    # Paquete recibido del satelite
    if mensaje.topic.endswith("/tele/rx"):
        print("[TinyGS] JSON del paquete:", texto[:300])
        if isinstance(datos, dict):
            cola_tinygs.put(("PAQUETE", datos))

    # Otros mensajes de la estacion (estado, ping...)
    elif isinstance(datos, dict):
        cola_tinygs.put(("INFO", datos))


# Configura el cliente MQTT y comienza la conexión con TinyGS.
def IniciarMQTT():
    if not MQTT_DISPONIBLE:
        cola_tinygs.put(("ESTADO", "Falta instalar paho-mqtt"))
        print("[TinyGS] Instala la libreria con: pip install paho-mqtt")
        return

    if MQTT_USUARIO == "TU_USUARIO_MQTT":
        cola_tinygs.put(("ESTADO", "Faltan las credenciales MQTT"))
        print("[TinyGS] Pon tu usuario y contraseña MQTT al principio del programa")
        return

    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    cliente.username_pw_set(MQTT_USUARIO, MQTT_CONTRASENA)

    if MQTT_PUERTO == 8883:
        # TinyGS firma su certificado con su propia autoridad ("TinyGS Root CA"),
        # que Windows y Python no conocen. Con CERT_REQUIRED la conexion TLS falla
        # y la ventana se quedaba en "Conectando..." para siempre.
        # La conexion sigue cifrada; solo no se comprueba quien firma el certificado.
        cliente.tls_set(cert_reqs=ssl.CERT_NONE)
        cliente.tls_insecure_set(True)

    cliente.on_connect = AlConectarMQTT
    cliente.on_connect_fail = AlFallarConexionMQTT
    cliente.on_disconnect = AlDesconectarMQTT
    cliente.on_message = AlRecibirMQTT

    try:
        cliente.connect_async(MQTT_SERVIDOR, MQTT_PUERTO, keepalive=60)
        cliente.loop_start()   # Crea su propio hilo en segundo plano
        cola_tinygs.put(("ESTADO", "Conectando..."))
    except Exception as error:
        cola_tinygs.put(("ESTADO", "Error: " + str(error)))


# 12. OBSERVACIONES Y REGISTRO DE EVENTOS

# Guardar una observacion escrita por el usuario
# Guarda el texto introducido por el usuario como una observación.
# Lee la observacion escrita por el usuario y la guarda en el registro si no esta vacia.
def GuardarObservacion():

    observacion = entrada_observacion.get().strip()

    if observacion == "":
        messagebox.showwarning("Aviso","Escribe una observacion antes de guardar.")
        return

    RegistrarEvento("Observacion", observacion)
    entrada_observacion.delete(0, END)

    messagebox.showinfo("Observacion","Observacion guardada correctamente.")


# Leer y filtrar los eventos guardados
# Lee el archivo de eventos y selecciona los que cumplen los filtros.
# Lee eventos del archivo y aplica los filtros de fecha, hora y tipo. Los filtros vacios se ignoran.
def LeerEventos(dia, desde, hasta, tipo):

    eventos = []

    if not os.path.exists(fichero_eventos):
        return eventos

    with open(fichero_eventos, "r", encoding="utf-8") as archivo:

        for linea in archivo:

            partes = linea.strip().split(";", 3)

            if len(partes) != 4:
                continue

            fecha, hora, tipo_evento, descripcion = partes

            if dia != "" and fecha != dia:
                continue

            if desde != "" and hora < desde:
                continue

            if hasta != "" and hora > hasta:
                continue

            if tipo != "Todos" and tipo_evento != tipo:
                continue

            eventos.append((fecha, hora, tipo_evento, descripcion))

    return eventos


# Abrir la ventana del registro de eventos
# Abre una ventana para consultar y filtrar el historial de eventos.
# Crea una ventana secundaria con una tabla de eventos y controles para filtrarlos.
def VerEventos():

    ventana_eventos = Toplevel(window)

    ventana_eventos.title("Registro de eventos")
    ventana_eventos.geometry("850x500")
    ventana_eventos.configure(bg="#f2f4f7")

    # Filtros
    Label(ventana_eventos,text="Fecha (DD/MM/AAAA):").grid(row=0, column=0, padx=5, pady=10)

    entrada_dia = Entry(ventana_eventos)
    entrada_dia.grid(row=0, column=1, padx=5)

    Label(ventana_eventos,text="Desde (HH:MM:SS):").grid(row=1, column=0, padx=5)

    entrada_desde = Entry(ventana_eventos)
    entrada_desde.grid(row=1, column=1, padx=5)

    Label(ventana_eventos,text="Hasta (HH:MM:SS):").grid(row=1, column=2, padx=5)

    entrada_hasta = Entry(ventana_eventos)
    entrada_hasta.grid(row=1, column=3, padx=5)

    Label(ventana_eventos,text="Tipo:").grid(row=0, column=2, padx=5)

    tipo_var = StringVar(value="Todos")  # Guarda el filtro seleccionado.

    tipo_menu = ttk.Combobox(ventana_eventos,textvariable=tipo_var,values=["Todos", "Comando", "Alarma", "Observacion", "Satelite real"],state="readonly")

    tipo_menu.grid(row=0, column=3, padx=5)

    # Tabla de eventos
    tabla = ttk.Treeview(ventana_eventos,columns=("Fecha", "Hora", "Tipo", "Descripcion"),show="headings")

    tabla.heading("Fecha", text="Fecha")
    tabla.heading("Hora", text="Hora")
    tabla.heading("Tipo", text="Tipo")
    tabla.heading("Descripcion", text="Descripcion")

    tabla.column("Fecha", width=100)
    tabla.column("Hora", width=100)
    tabla.column("Tipo", width=120)
    tabla.column("Descripcion", width=450)

    tabla.grid(row=2,column=0,columnspan=4,padx=10,pady=10,sticky="nsew")

    # Barra de desplazamiento
    scrollbar = ttk.Scrollbar(ventana_eventos,orient="vertical",command=tabla.yview)
    scrollbar.grid(row=2, column=4, sticky="ns")

    tabla.configure(yscrollcommand=scrollbar.set)

    ventana_eventos.columnconfigure(3, weight=1)
    ventana_eventos.rowconfigure(2, weight=1)

    # Aplicar filtros
    # Borra la tabla y vuelve a mostrar solo los eventos que cumplen los filtros.
    def Filtrar():

        for elemento in tabla.get_children():
            tabla.delete(elemento)

        eventos = LeerEventos(entrada_dia.get(),entrada_desde.get(),entrada_hasta.get(),tipo_var.get())

        for evento in eventos:
            tabla.insert("", END, values=evento)

    # Limpiar filtros
    # Vacía los campos y vuelve a mostrar todos los eventos.
    def Limpiar():
        entrada_dia.delete(0, END)
        entrada_desde.delete(0, END)
        entrada_hasta.delete(0, END)

        tipo_var.set("Todos")

        Filtrar()

    # Botones
    Button(ventana_eventos,text="FILTRAR",command=Filtrar).grid(row=3, column=1, pady=10)
    Button(ventana_eventos,text="LIMPIAR FILTROS",command=Limpiar).grid(row=3, column=2, pady=10)

    Filtrar()


# 13. FUNCIONES DE LAS GRAFICAS

# Actualizar los ejes horizontales de temperatura y media
# Ajusta el eje de tiempo de las gráficas conforme avanza la simulación.
def ActualizarEjes(tiempo):

    if tiempo > 10:
        ax_temp.set_xlim(0, tiempo + 1)
        ax_media.set_xlim(0, tiempo + 1)

    else:
        ax_temp.set_xlim(0, 10)
        ax_media.set_xlim(0, 10)


# Registrar una media y comprobar si supera el limite
# Guarda la media, actualiza su gráfica y comprueba el límite de temperatura.
def RegistrarMedia(media, tiempo):

    global medias_superiores
    global alarma_temperatura_activa

    # Guardar la temperatura media
    GuardarDato("media.txt",str(round(media, 2)) + " ºC")

    medias.append(media)
    tiempos_medias.append(tiempo)

    # Actualizar la grafica de temperatura media
    linea_grafica_media.set_data(tiempos_medias, medias)
    ax_media.relim()
    ax_media.autoscale_view(scalex=False, scaley=True)
    canvas_media.draw_idle()
    ActualizarEjes(tiempo)

    # Se activa la alarma tras tres medias consecutivas por encima del limite.
    # Una media dentro del limite reinicia el contador.
    if media > limite:

        medias_superiores += 1

        if medias_superiores >= 3 and not alarma_temperatura_activa:
            alarma_temperatura_activa = True
            AvisarArduino(ALARMA_TEMPERATURA, True)   # abans del messagebox, que bloqueja
            RegistrarAlarma("Tres medias consecutivas superiores al limite")
            messagebox.showwarning("Alarma de temperatura","¡ALERTA! Se han detectado tres medias consecutivas superiores al limite.")

    else:

        medias_superiores = 0

        if alarma_temperatura_activa:
            AvisarArduino(ALARMA_TEMPERATURA, False)

        alarma_temperatura_activa = False


# 14. FUNCIONES DE LOS BOTONES PRINCIPALES

# Boton INICIAR
# Reinicia los datos de las gráficas y envía el comando INICIAR.
# Inicia una nueva sesion: limpia las graficas, reinicia las alarmas y envia INICIAR.
def IniciarClick():

    global funcionando, monitor_activo
    global temperaturas, humedades, eje_x
    global ultimas_temperaturas, medias, tiempos_medias
    global tiempo_inicio, ultimo_latido, alarma_latido
    global medias_superiores, alarma_temperatura_activa
    global modo_calculo

    if funcionando:
        return

    # Una nueva sesion empieza con las listas y los contadores vacios.
    temperaturas = []
    humedades = []
    eje_x = []

    ultimas_temperaturas = []

    medias = []
    tiempos_medias = []

    medias_superiores = 0
    alarma_temperatura_activa = False
    AvisarArduino(ALARMA_TEMPERATURA, False)
    AvisarArduino(ALARMA_COMANDO, False)

    tiempo_inicio = time.time()
    ultimo_latido = time.time()

    alarma_latido = False
    monitor_activo = True

    modo_calculo = modo_var.get()

    # Limpiar las dos graficas
    linea_grafica.set_data([], [])
    linea_humedad.set_data([], [])
    linea_grafica_media.set_data([], [])

    ax_temp.set_xlim(0, 10)
    ax_media.set_xlim(0, 10)

    canvas_temp.draw_idle()
    canvas_media.draw_idle()

    EnviarComando("INICIAR","Iniciar envio de temperatura")

    funcionando = True

    print("\n[COMANDO] Envio de datos iniciado\n")


# Deja un hueco en las graficas de temperatura para que se vea que el envio se ha parado.
def CortarGraficas():

    tiempo = time.time() - tiempo_inicio

    eje_x.append(tiempo)
    temperaturas.append(float('nan'))
    humedades.append(float('nan'))

    tiempos_medias.append(tiempo)
    medias.append(float('nan'))

    linea_grafica.set_data(eje_x, temperaturas)
    linea_humedad.set_data(eje_x, humedades)
    linea_grafica_media.set_data(tiempos_medias, medias)

    canvas_temp.draw_idle()
    canvas_media.draw_idle()


# Boton PARAR
# Detiene el envío de temperatura y deja un hueco en las gráficas.
# Detiene la recepcion de temperatura en la interfaz y envia PARAR. Mantiene el historial.
def PararClick():
    global funcionando

    if not funcionando:
        return

    funcionando = False

    print("\n[COMANDO] Envio de datos detenido\n")

    # Crear un espacio en blanco en las graficas
    CortarGraficas()

    # Parar solamente el envio de temperatura
    EnviarComando("PARAR","Parar envio de temperatura")


# Boton REANUDAR
# Solicita continuar el envío de temperatura sin reiniciar el historial.
# Continua la sesion anterior sin borrar las graficas y envia REANUDAR.
def ReanudarClick():
    global funcionando

    if funcionando:
        return

    EnviarComando("REANUDAR","Reanudar envio de temperatura")
    funcionando = True

    print("\n[COMANDO] Envio de datos reanudado\n")


# Casillas de datos activos
# Devuelve un numero con un bit por dato: 1 temperatura y humedad, 2 distancia, 4 posicion.
def DatosActivos():
    return activo_th.get() + 2 * activo_distancia.get() + 4 * activo_posicion.get()


# Para o reanuda un solo dato al marcar o desmarcar su casilla.
# Parametros: casilla es la variable de la casilla y nombre, el dato que aparece en el registro.
def CambiarDatoActivo(casilla, nombre):

    accion = "Reanudar" if casilla.get() else "Parar"
    EnviarParametro("4", DatosActivos(), accion + " envio de " + nombre)

    if casilla is activo_th and not casilla.get() and funcionando:
        CortarGraficas()


# 15. CONFIGURACION DE LOS PARAMETROS DEL SATELITE

# Lee y valida la configuración de la interfaz y envía los parámetros modificados.
# Lee los campos de configuracion, comprueba los valores y envia solo los parametros modificados.
def AplicarTodo():

    global modo_calculo, limite
    global ultimas_temperaturas
    global medias_superiores, alarma_temperatura_activa
    global modoRadar, orientacionRadar
    global radar_angulos, radar_distancias
    global contador_radar, ultimo_angulo_radar, sentido_radar

    try:

        nuevo_limite = float(entrada_limite.get())
        nuevo_periodo = int(entrada_periodo.get())
        nueva_orientacion = int(entrada_orientacion.get())
        nuevo_periodo_distancia = int(entrada_periodo_distancia.get())
        nuevo_periodo_posicion = int(entrada_periodo_posicion.get())

        nuevo_modo = modo_var.get()
        modo_radar = radar_var.get()

        if nuevo_periodo <= 0 or nuevo_periodo_distancia <= 0:
            messagebox.showerror("Error","Los periodos deben ser mayores que cero.")
            return

        # El valor viaja en un solo byte: no puede pasar de 255.
        if nuevo_periodo > 255 or nuevo_periodo_distancia > 255:
            messagebox.showerror("Error","Los periodos no pueden ser mayores que 255 segundos.")
            return

        # Minimo 5 s: el satelite necesita turnos de radio para los demas datos.
        if not 5 <= nuevo_periodo_posicion <= 255:
            messagebox.showerror("Error","El periodo de posicion debe estar entre 5 y 255 segundos.")
            return

        if not 0 <= nueva_orientacion <= 180:
            messagebox.showerror("Error","La orientacion debe estar entre 0 y 180 grados.")
            return

        limite = nuevo_limite

        # Guardar el modo y la orientacion del radar
        if modo_radar != modoRadar or nueva_orientacion != orientacionRadar:

            radar_angulos = []
            radar_distancias = []

            linea_traza_radar.set_data([], [])
            linea_haz_radar.set_data([], [])
            punto_radar.set_data([], [])

            # Empezar de cero el barrido y la escala del radar
            contador_radar = 0
            ultimo_angulo_radar = None
            sentido_radar = 0
            ax_radar.set_ylim(0, 100)

            canvas_radar.draw_idle()

        modoRadar = modo_radar
        orientacionRadar = nueva_orientacion

        # Comprobar si cambia el modo de calculo
        if nuevo_modo != modo_calculo:

            ultimas_temperaturas = []

            medias_superiores = 0
            alarma_temperatura_activa = False
            AvisarArduino(ALARMA_TEMPERATURA, False)

            modo_calculo = nuevo_modo

        # Cada parametro tiene un codigo que Arduino reconoce.
        # EnviarParametro evita repetir valores ya enviados.
        EnviarParametro("5",modo_calculo,"Cambiar modo de calculo")
        EnviarParametro("1",nuevo_periodo,"Cambiar periodo de temperatura")
        EnviarParametro("2",nueva_orientacion,"Cambiar orientacion")
        EnviarParametro("7",modo_radar,"Cambiar modo del radar")
        EnviarParametro("8",nuevo_periodo_distancia,"Cambiar periodo de distancia")
        EnviarParametro("3",nuevo_periodo_posicion,"Cambiar periodo de posicion")
        EnviarParametro("4",DatosActivos(),"Cambiar datos activos")

        print("[CONFIGURACION] Parametros actualizados")

    except ValueError:
        messagebox.showerror("Error","Introduce valores numericos validos.")


# 16. RECEPCION Y PROCESAMIENTO DE DATOS

# ------------------------------------------------------------
# SATELITE REAL: procesar los mensajes que llegan de TinyGS
# ------------------------------------------------------------

# Buscar un campo probando varios nombres posibles
# Busca un dato entre varios nombres posibles del paquete recibido.
# Busca un dato en varios nombres posibles del paquete; si no existe, devuelve el valor por defecto.
def Campo(datos, nombres, defecto="-"):
    for nombre in nombres:
        if nombre in datos and datos[nombre] not in (None, ""):
            return datos[nombre]
    return defecto


# Extrae los datos del paquete de TinyGS y los guarda para mostrarlos.
# Extrae los datos del paquete recibido por TinyGS, guarda el historial y actualiza la ventana.
def ProcesarPaqueteReal(datos):
    satelite = str(Campo(datos, ["satellite", "sat", "satName", "NORAD"]))
    rssi = Campo(datos, ["rssi"])
    snr = Campo(datos, ["snr"])
    frecuencia = Campo(datos, ["frequency", "freq"])

    # Los datos del satelite llegan en base64: los pasamos a hexadecimal
    datos_hex = "-"
    contenido = datos.get("data")
    if isinstance(contenido, str):
        try:
            datos_hex = base64.b64decode(contenido).hex(" ").upper()
        except Exception:
            datos_hex = contenido

    print("[SATELITE REAL] Paquete de", satelite, "| RSSI:", rssi, "| SNR:", snr)

    # Guardar en archivo y en el registro de eventos
    # (al abrir el programa se vuelven a cargar desde satelite_real.txt)
    GuardarDato("satelite_real.txt", "Satelite: " + satelite + "  RSSI: " + str(rssi)
                + "  SNR: " + str(snr) + "  Frecuencia: " + str(frecuencia)
                + "  Datos: " + datos_hex)
    RegistrarEvento("Satelite real", "Paquete recibido de " + satelite)

    fecha_hora = time.strftime("%d/%m/%Y %H:%M:%S")
    MostrarPaqueteReal(fecha_hora, satelite, rssi, snr, frecuencia, datos_hex)


# ------------------------------------------------------------
# SATELITE REAL: convertir los bytes de los paquetes en datos reales
# ------------------------------------------------------------
# Cada satelite usa su propio formato y casi ninguno lo publica. Aqui solo estan
# los campos que hemos comprobado: comparando los bytes con los valores que publica
# la web de TinyGS, o porque la hora coincide con la de recepcion.
# Lo que no conocemos se deja como "Recibido, datos sin identificar".

RADIO_TIERRA = 6371000      # metros
SEGUNDOS_2018 = 1514764800  # 01/01/2018 en segundos Unix: origen del reloj de Tianqi


# Pasa segundos Unix a fecha y hora local.
def HoraSatelite(segundos):
    return time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(segundos))


# Calcula latitud, longitud y altura a partir de los elementos de la orbita.
def PosicionOrbital(semieje, excentricidad, inclinacion, nodo, perigeo, anomalia, segundos):
    inclinacion, nodo, perigeo, anomalia = map(math.radians, (inclinacion, nodo, perigeo, anomalia))

    # Ecuacion de Kepler: se resuelve repitiendo el calculo
    e = anomalia
    for i in range(20):
        e = anomalia + excentricidad * math.sin(e)

    radio = semieje * (1 - excentricidad * math.cos(e))
    verdadera = 2 * math.atan2(math.sqrt(1 + excentricidad) * math.sin(e / 2),
                               math.sqrt(1 - excentricidad) * math.cos(e / 2))
    angulo = perigeo + verdadera
    x = math.cos(nodo) * math.cos(angulo) - math.sin(nodo) * math.sin(angulo) * math.cos(inclinacion)
    y = math.sin(nodo) * math.cos(angulo) + math.cos(nodo) * math.sin(angulo) * math.cos(inclinacion)
    latitud = math.degrees(math.asin(math.sin(angulo) * math.sin(inclinacion)))

    # La Tierra gira: hay que restar su rotacion (dias desde el 01/01/2000 a las 12 h)
    dias = (segundos - 946728000) / 86400
    giro = 280.46061837 + 360.98564736629 * dias
    longitud = (math.degrees(math.atan2(y, x)) - giro + 180) % 360 - 180

    return latitud, longitud, (radio - RADIO_TIERRA) / 1000


# Tianqi: hora del satelite y, en algunos paquetes, los elementos de su orbita.
def DescifrarTianqi(datos):
    segundos = SEGUNDOS_2018 + struct.unpack(">I", datos[3:7])[0]
    textos = ["Hora " + HoraSatelite(segundos)]

    if len(datos) >= 40 and datos[8:10] == b"\xF8\x04":
        orbita = struct.unpack(">6f", datos[16:40])
        if 6.5e6 < orbita[0] < 9e6 and 0 <= orbita[1] < 0.1:
            latitud, longitud, altura = PosicionOrbital(*orbita, segundos)
            textos.append(f"Lat {latitud:.1f}°")
            textos.append(f"Lon {longitud:.1f}°")
            textos.append(f"Altura {altura:.0f} km")
            textos.append(f"Inclinación {orbita[2]:.1f}°")
    return textos


# KOSAR: lista de campos "06 06 60 tipo 43 numero" + un decimal de 4 bytes.
def DescifrarKosar(datos):
    campos = {}
    for i in range(len(datos) - 9):
        if datos[i:i + 3] == b"\x06\x06\x60" and datos[i + 4] == 0x43:
            campos[(datos[i + 3], datos[i + 5])] = struct.unpack("<f", datos[i + 6:i + 10])[0]

    textos = []
    if (0x33, 1) in campos:
        textos.append(f"Lat {campos[(0x33, 1)]:.1f}°")
    if (0x33, 2) in campos:
        textos.append(f"Lon {campos[(0x33, 2)]:.1f}°")
    if (0x33, 3) in campos:
        textos.append(f"Altura {campos[(0x33, 3)] / 1000:.0f} km")
    if all((0x29, n) in campos for n in (1, 2, 3)):
        velocidad = math.sqrt(sum(campos[(0x29, n)] ** 2 for n in (1, 2, 3)))
        textos.append(f"Velocidad {velocidad / 1000:.2f} km/s")
    return textos


# MorSat-1: cuatro temperaturas en centesimas de grado (pueden ser negativas).
# Son las de sus circuitos de 3,3 V, 5 V, 4 V y 9 V, en este orden.
def DescifrarMorsat(datos):
    contador = struct.unpack("<H", datos[13:15])[0]
    grados = [valor / 100 for valor in struct.unpack("<4h", datos[15:23])]
    return ["Temp " + " / ".join(f"{g:.1f}" for g in grados) + " °C", "Contador " + str(contador)]


# CSTP-1.2: temperatura del satelite y de la bateria, tension y carga.
def DescifrarCstp(datos):
    temperatura = struct.unpack("b", datos[30:31])[0]
    minima, maxima = struct.unpack("2b", datos[35:37])
    return [f"Temp {temperatura} °C",
            f"Batería {datos[34]} %",
            f"{datos[31] * 50 / 1000:.2f} V",
            f"Temp batería {minima} a {maxima} °C"]


# Elige el formato segun el satelite y devuelve el texto que se muestra en la ventana.
def DescifrarPaquete(satelite, datos_hex):
    try:
        datos = bytes.fromhex(datos_hex)
        if datos == b"Error_CRC":
            return "Paquete dañado (error CRC)"

        textos = []
        if satelite.startswith("Tianqi") and datos[0] == 0xEB:
            textos = DescifrarTianqi(datos)
        elif satelite.startswith("KOSAR") and datos[:6] == b"TINYGS":
            textos = DescifrarKosar(datos)
        elif satelite == "MorSat-1" and len(datos) == 31 and datos[:2] == b"\x41\xA9":
            textos = DescifrarMorsat(datos)
        elif satelite == "CSTP-1.2" and len(datos) == 68 and datos[:4] == b"\x00\x02\x7E\xC0":
            textos = DescifrarCstp(datos)
        elif satelite.startswith("Surv_CSTP") and datos[:4] == b"\x00\x02\x7E\xC0":
            textos = ["Hora " + HoraSatelite(struct.unpack("<I", datos[6:10])[0])]

        if textos:
            return " | ".join(textos)
    except (ValueError, IndexError, struct.error, OverflowError, OSError):
        pass    # paquete incompleto o con un formato que no esperamos
    return "Recibido, datos sin identificar"


# Poner un paquete real en la ventana (tabla, grafica y resumen)
# Actualiza la tabla y los datos del último paquete del satélite real.
def MostrarPaqueteReal(fecha_hora, satelite, rssi, snr, frecuencia, datos_hex, dibujar=True):
    global paquetes_reales

    paquetes_reales += 1
    descifrado = DescifrarPaquete(satelite, datos_hex)

    # Actualizar el resumen del ultimo paquete
    etiqueta_ultimo_sat.config(text="Satélite: " + satelite)
    etiqueta_ultimo_hora.config(text="Fecha y hora: " + fecha_hora)
    etiqueta_ultimo_senal.config(text="RSSI: " + str(rssi) + " dBm   |   SNR: " + str(snr) + " dB")
    etiqueta_ultimo_freq.config(text="Frecuencia: " + str(frecuencia) + " MHz")
    etiqueta_ultimo_descifrado.config(text="Datos descifrados: " + descifrado)
    etiqueta_total.config(text="Paquetes recibidos: " + str(paquetes_reales))

    # Añadir el paquete a la tabla (el mas reciente arriba)
    tabla_reales.insert("", 0, values=(fecha_hora, satelite, rssi, snr, descifrado, datos_hex[:60]))

    # Añadir el RSSI a la grafica
    try:
        rssi_reales.append(float(rssi))
        horas_reales.append(paquetes_reales)
        if dibujar:
            DibujarGraficaRSSI()
    except (TypeError, ValueError):
        pass

    # Aviso en la ventana principal
    estado_satelite_real.config(text="🛰 Último paquete real: " + satelite + " (" + fecha_hora + ")")


# Doble clic en un paquete: abre en el navegador la ficha de su satelite en TinyGS.
def AbrirFichaSatelite(evento):
    fila = tabla_reales.identify_row(evento.y)
    if fila == "":
        return      # doble clic en la cabecera o en una zona vacia

    satelite = tabla_reales.set(fila, "Satelite")
    if satelite != "-":
        # quote cambia los espacios y simbolos del nombre para que sirvan en una direccion web
        webbrowser.open("https://app.tinygs.com/satellite/" + quote(satelite, safe=""))


# Actualiza la gráfica de intensidad de señal de los paquetes reales.
def DibujarGraficaRSSI():
    linea_rssi.set_data(horas_reales, rssi_reales)

    # Escala fijada a mano: con pocos puntos (p. ej. uno solo) matplotlib
    # hace tanto zoom que el eje sale de 0.945 a 1.05
    ax_rssi.set_xlim(0, max(10, len(horas_reales) + 1))
    ax_rssi.set_ylim(min(-140, min(rssi_reales) - 5), max(-80, max(rssi_reales) + 5))

    canvas_rssi.draw_idle()


# Cargar los paquetes guardados en satelite_real.txt al abrir el programa.
# Formato de cada linea (la Frecuencia solo esta en las lineas nuevas):
# 16/12/2026 09:41:07  Satelite: X  RSSI: -118  SNR: -5.5  Frecuencia: 436.5  Datos: 8A 44 ...
FORMATO_PAQUETE_GUARDADO = re.compile(
    r"^(\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2})  Satelite: (.*?)  RSSI: (.*?)  SNR: (.*?)"
    r"(?:  Frecuencia: (.*?))?  Datos: (.*)$")

# Recupera los paquetes de días anteriores del archivo de datos.
def CargarPaquetesGuardados():
    ruta = os.path.join(carpeta_datos, "satelite_real.txt")
    if not os.path.exists(ruta):
        return

    cargados = 0
    with open(ruta, encoding="utf-8") as archivo:
        for linea in archivo:
            trozos = FORMATO_PAQUETE_GUARDADO.match(linea.rstrip("\n"))
            if trozos is None:
                continue    # linea vacia o con otro formato: se ignora

            fecha_hora, satelite, rssi, snr, frecuencia, datos_hex = trozos.groups()
            MostrarPaqueteReal(fecha_hora, satelite, rssi, snr, frecuencia or "-", datos_hex, dibujar=False)
            cargados += 1

    if cargados > 0:
        DibujarGraficaRSSI()
        print("[TinyGS] Cargados", cargados, "paquetes guardados de otros dias")


# Procesa los mensajes MQTT pendientes desde el hilo de la interfaz.
def ProcesarTinyGS():
    global estado_tinygs

    while not cola_tinygs.empty():
        tipo, contenido = cola_tinygs.get()

        if tipo == "ESTADO":
            estado_tinygs = contenido
            etiqueta_estado_tinygs.config(text="Estado: " + estado_tinygs)

        elif tipo == "PAQUETE":
            ProcesarPaqueteReal(contenido)

        elif tipo == "INFO":
            # Si la estacion indica que satelite esta escuchando, mostrarlo
            satelite = Campo(contenido, ["satellite", "sat"], None)
            if satelite is not None:
                etiqueta_escuchando.config(text="Escuchando ahora: " + str(satelite))


# Procesa los mensajes recibidos, actualiza las gráficas y comprueba el latido.
# Bucle de la interfaz: procesa los mensajes pendientes, actualiza las graficas y comprueba el latido.
def ActualizarGrafica():

    global ultimo_latido, alarma_latido
    global distancias_sin_sensor
    global ultimas_temperaturas
    global contador_radar, ultimo_angulo_radar, sentido_radar

    # Actualizar el estado de los comandos
    estado_comandos.config(text=TextoEstadoComandos())

    # Procesar los mensajes recibidos
    # Maximo 50 mensajes por ciclo para no bloquear la ventana.
    # El resto se procesara en la siguiente llamada de after().
    lineas_leidas = 0

    while not cola_lineas.empty() and lineas_leidas < 50:

        lineas_leidas += 1
        linea = cola_lineas.get()

        if linea is not None:
            mensaje = linea

            if mensaje == "CORRUPTO":
                # No cuenta como latido: no es un mensaje valido.
                print("[ALARMA] Mensaje corrupto. Se descarta.")
                RegistrarAlarma("Mensaje corrupto (checksum incorrecto)")

            else:
                # Cualquier mensaje correcto demuestra que el satelite funciona
                ultimo_latido = time.time()
                alarma_latido = False

                trozos = mensaje.split(':')
                codigo = trozos[0]

                # ------------------------------------------------
                # TEMPERATURA Y HUMEDAD
                # ------------------------------------------------

                if codigo == "1":

                    if funcionando:
                        try:
                            temperatura = float(trozos[1])
                            humedad = float(trozos[2])

                            print("[DATOS] Temperatura:",temperatura,"ºC | Humedad:",humedad,"%")

                            GuardarDato("temperatura.txt",str(temperatura) + " ºC")
                            GuardarDato("humedad.txt",str(humedad) + " %")

                            tiempo = time.time() - tiempo_inicio

                            temperaturas.append(temperatura)
                            humedades.append(humedad)
                            eje_x.append(tiempo)

                            linea_grafica.set_data(eje_x, temperaturas)
                            linea_humedad.set_data(eje_x, humedades)
                            ax_temp.relim()
                            ax_temp.autoscale_view(scalex=False, scaley=True)
                            ActualizarEjes(tiempo)
                            canvas_temp.draw_idle()

                            # En modo tierra se usan las ultimas 10 temperaturas.
                            # Al llegar una nueva, se elimina la mas antigua si sobran datos.
                            if modo_calculo == 0:

                                ultimas_temperaturas.append(temperatura)

                                if len(ultimas_temperaturas) > 10:
                                    ultimas_temperaturas.pop(0)

                                if len(ultimas_temperaturas) == 10:

                                    media = sum(ultimas_temperaturas) / 10

                                    RegistrarMedia(media, tiempo)

                        except (ValueError, IndexError):

                            print("Dato de temperatura incorrecto:",mensaje)

                # ------------------------------------------------
                # DISTANCIA Y RADAR
                # ------------------------------------------------

                elif codigo == "2":
                    try:
                        angulo = float(trozos[1])
                        distancia = float(trozos[2])

                        GuardarDato("distancia.txt","Angulo: " + str(angulo)+ "  Distancia: " + str(distancia) + " cm")

                        if modoRadar == 0:
                            angulo = orientacionRadar

                        # La alarma se registra una sola vez por fallo; cualquier
                        # medida con respuesta reinicia el contador.
                        if distancia <= -2:
                            distancias_sin_sensor += 1

                            if distancias_sin_sensor == MEDIDAS_FALLO_DISTANCIA:
                                RegistrarAlarma("El sensor de distancia no responde")

                        else:
                            distancias_sin_sensor = 0

                        if distancia <= -2:
                            print("[RADAR] Angulo:",angulo,"º | El sensor de distancia no responde")

                        elif distancia < 0:
                            print("[RADAR] Angulo:",angulo,"º | Sin obstaculos detectados")

                        else:
                            print("[RADAR] Angulo:",angulo,"º | Distancia:",distancia,"cm")

                        if 0 <= angulo <= 180:

                            if modoRadar == 1:
                                # Rastreo: borrar cuando el barrido cambia de sentido,
                                # asi se ve el barrido entero (0-180 o 180-0)
                                if ultimo_angulo_radar is not None and angulo != ultimo_angulo_radar:
                                    sentido = 1 if angulo > ultimo_angulo_radar else -1

                                    if sentido_radar != 0 and sentido != sentido_radar:
                                        radar_angulos.clear()
                                        radar_distancias.clear()
                                        linea_traza_radar.set_data([], [])

                                    sentido_radar = sentido

                                ultimo_angulo_radar = angulo

                            else:
                                # Fijo: borrar el radar cada 3 mediciones
                                if contador_radar >= 3:
                                    radar_angulos.clear()
                                    radar_distancias.clear()
                                    linea_traza_radar.set_data([], [])
                                    contador_radar = 0

                                contador_radar += 1

                            # Ampliar el radar si el obstaculo esta mas lejos de lo que se ve
                            # (el sensor llega a unos 400 cm)
                            if distancia > ax_radar.get_ylim()[1]:
                                ax_radar.set_ylim(0, min(450, distancia * 1.2))

                        # Sin eco: no se detecta ningun obstaculo
                        if 0 <= angulo <= 180 and distancia < 0:

                            angulo_rad = angulo * 3.14159 / 180

                            linea_haz_radar.set_data([0, angulo_rad],[0, ax_radar.get_ylim()[1]])
                            punto_radar.set_data([], [])
                            canvas_radar.draw_idle()

                        elif 0 <= angulo <= 180:

                            angulo_rad = angulo * 3.14159 / 180

                            radar_angulos.append(angulo_rad)
                            radar_distancias.append(distancia)

                            if len(radar_angulos) > 100:

                                radar_angulos.pop(0)
                                radar_distancias.pop(0)

                            linea_traza_radar.set_data([0] + radar_angulos,[0] + radar_distancias)
                            linea_haz_radar.set_data([0, angulo_rad],[0, distancia])
                            punto_radar.set_data([angulo_rad],[distancia])

                            canvas_radar.draw_idle()

                    except (ValueError, IndexError):
                        print("Dato de distancia incorrecto:",mensaje)

                # ------------------------------------------------
                # ERROR DEL SENSOR
                # ------------------------------------------------

                elif codigo == "3":
                    print("[ALARMA] Error al capturar temperatura o humedad")
                    RegistrarAlarma("Error al capturar temperatura o humedad")

                # ------------------------------------------------
                # TEMPERATURA MEDIA ENVIADA POR ARDUINO
                # ------------------------------------------------

                elif codigo == "4":
                    try:
                        media = float(trozos[1])
                        print("[MEDIA] Temperatura media:",media,"ºC")

                        if funcionando and modo_calculo == 1:
                            tiempo = time.time() - tiempo_inicio
                            RegistrarMedia(media, tiempo)

                    except (ValueError, IndexError):
                        print("Dato de media incorrecto:",mensaje)

                # ------------------------------------------------
                # LATIDO DEL SATELITE
                # ------------------------------------------------

                elif codigo == "5":
                    ultimo_latido = time.time()
                    alarma_latido = False

                # ------------------------------------------------
                # CONFIRMACION DE COMANDOS
                # ------------------------------------------------

                elif codigo == "ACK":
                    pass

                # ------------------------------------------------
                # POSICION DE LA ORBITA
                # ------------------------------------------------

                elif codigo == "6":
                    try:
                        x = float(trozos[2])
                        y = float(trozos[3])
                        z = float(trozos[4])

                        posiciones_x.append(x)
                        posiciones_y.append(y)
                        posiciones_z.append(z)

                        linea_orbita.set_data_3d(posiciones_x, posiciones_y, posiciones_z)
                        punto_orbita._offsets3d = ([x], [y], [z])
                        texto_coordenadas.set_text(f"X: {x:.0f} | Y: {y:.0f} | Z: {z:.0f} m")
                        canvas_orbita.draw_idle()

                        # Vista 2D (plano X-Y)
                        linea_orbita_2d.set_data(posiciones_x, posiciones_y)
                        punto_orbita_2d.set_offsets([[x, y]])
                        canvas_orbita_2d.draw_idle()

                        print("[ORBITA] X =", x,"| Y =", y,"| Z =", z)

                    except (ValueError, IndexError):
                        print("Dato de orbita incorrecto:",mensaje)

                # ------------------------------------------------
                # ALARMA DEL SATELITE
                # ------------------------------------------------

                elif codigo == "ALARMA":
                    print("[ALARMA] Fallo persistente del sensor")
                    RegistrarAlarma("Fallo persistente del sensor")

                else:
                    print("Mensaje desconocido:", mensaje)

    # Comprobar el latido incluso cuando la grafica esta parada
    if monitor_activo:

        if (time.time() - ultimo_latido > tiempo_alarma_latido and not alarma_latido):
            alarma_latido = True
            RegistrarAlarma("No se reciben latidos del satelite")
            messagebox.showwarning("Alarma de comunicacion","No se reciben latidos del satelite.")

    # Procesar los mensajes del satelite real (TinyGS)
    ProcesarTinyGS()

    # Programar otra llamada: no se usa un bucle infinito en la ventana.
    window.after(20, ActualizarGrafica)


# 17. CREACION DE LA VENTANA PRINCIPAL

print("\n" + "=" * 45)
print("          ESTACION DE TIERRA")
print("=" * 45)
print("Sistema iniciado. Esperando datos del satelite...\n")

# 18. VENTANA PRINCIPAL
window = Tk()
window.title("Estacion de tierra")
window.geometry("1400x750")
window.minsize(600, 400)
window.configure(bg="#f2f4f7")
window.columnconfigure(0, weight=1)
window.rowconfigure(4, weight=1)  # La fila de las graficas crece al ampliar la ventana.

# 19. VENTANAS SECUNDARIAS
ventana_radar = Toplevel(window)
ventana_radar.title("Radar")
ventana_radar.geometry("500x450")
ventana_radar.withdraw()  # Se oculta al inicio; el boton la vuelve a mostrar.
ventana_radar.protocol("WM_DELETE_WINDOW", ventana_radar.withdraw)

ventana_orbita = Toplevel(window)
ventana_orbita.title("Orbita del satelite")
ventana_orbita.geometry("1150x550")
ventana_orbita.withdraw()
ventana_orbita.protocol("WM_DELETE_WINDOW", ventana_orbita.withdraw)

ventana_satelite = Toplevel(window)
ventana_satelite.title("Satélite real (TinyGS)")
ventana_satelite.geometry("1300x680")
ventana_satelite.configure(bg="#f2f4f7")
ventana_satelite.withdraw()
ventana_satelite.protocol("WM_DELETE_WINDOW", ventana_satelite.withdraw)

# 20. TITULO Y BOTONES
Label(window, text="ESTACIÓN DE TIERRA", font=("Arial", 20, "bold"), bg="#f2f4f7").grid(row=0, column=0, pady=10)

frame_botones = Frame(window, bg="#f2f4f7")
frame_botones.grid(row=1, column=0, pady=5, padx=10, sticky="ew")

# Las seis columnas de botones comparten el espacio disponible.
for i in range(6):
    frame_botones.columnconfigure(i, weight=1)

IniciarButton = Button(frame_botones, text="INICIAR", bg="#28a745", fg="white", command=IniciarClick).grid(row=0, column=0, padx=5, pady=5, sticky="ew")
PararButton = Button(frame_botones, text="PARAR", bg="#e32b44", fg="white", command=PararClick).grid(row=0, column=1, padx=5, pady=5, sticky="ew")
ReanudarButton = Button(frame_botones, text="REANUDAR", bg="#196ac7", fg="white", command=ReanudarClick).grid(row=0, column=2, padx=5, pady=5, sticky="ew")
VerEventosButton = Button(frame_botones,text="VER EVENTOS",bg="#8e44ad",fg="white",command=VerEventos).grid(row=0, column=3, padx=5, pady=5, sticky="ew")
Button(frame_botones, text="VER RADAR", bg="#d8b32d",fg="white",command=ventana_radar.deiconify).grid(row=0, column=4, padx=5, pady=5, sticky='ew')
Button(frame_botones, text="VER ÓRBITA", bg="#ca319c",fg="white",command=ventana_orbita.deiconify).grid(row=0, column=5, padx=5,  sticky='ew')
Label(frame_botones, text="Observación:", bg="#f2f4f7").grid(row=1, column=0, padx=5, sticky='ew')
Button(frame_botones, text="SATÉLITE REAL", bg="#0b7285", fg="white", command=ventana_satelite.deiconify).grid(row=1, column=5, padx=5, sticky='ew')
entrada_observacion = Entry(frame_botones, width=35)
entrada_observacion.grid(row=1, column=1, columnspan=3, padx=5, sticky='ew')
Button(frame_botones, text="GUARDAR", command=GuardarObservacion).grid(row=1, column=4, padx=5, sticky='ew')


# 21. CONFIGURACION
config_frame = LabelFrame(window, text="Configuración", bg="#f2f4f7", padx=10, pady=5)
config_frame.grid(row=2, column=0, padx=10, pady=5, sticky="ew")
config_frame.columnconfigure(4, minsize=125)
config_frame.columnconfigure(7, minsize=125)

Label(config_frame, text="Cálculo de media:", bg="#f2f4f7").grid(row=0, column=0, padx=5, pady=5)
modo_var = IntVar(value=modo_calculo)
Radiobutton(config_frame, text="Estación tierra", variable=modo_var, value=0, bg="#f2f4f7").grid(row=0, column=1)
Radiobutton(config_frame, text="Satélite", variable=modo_var, value=1, bg="#f2f4f7").grid(row=0, column=2)

Label(config_frame, text="Límite temperatura:", bg="#f2f4f7").grid(row=0, column=5, padx=5)
entrada_limite = Entry(config_frame, width=7)
entrada_limite.insert(0, str(limite))
entrada_limite.grid(row=0, column=6)

Label(config_frame, text="Periodo temperatura:", bg="#f2f4f7").grid(row=1, column=8, padx=5, pady=5)
entrada_periodo = Entry(config_frame, width=7)
entrada_periodo.insert(0, "5")
entrada_periodo.grid(row=1, column=9)

Label(config_frame, text="Orientación radar:", bg="#f2f4f7").grid(row=1, column=5, padx=5)
entrada_orientacion = Entry(config_frame, width=7)
entrada_orientacion.insert(0, str(orientacionRadar))
entrada_orientacion.grid(row=1, column=6)

Label(config_frame, text="Modo radar:", bg="#f2f4f7").grid(row=2, column=0, padx=5, pady=5)
radar_var = IntVar(value=modoRadar)
Radiobutton(config_frame, text="Rastreo", variable=radar_var, value=1, bg="#f2f4f7").grid(row=2, column=1)
Radiobutton(config_frame, text="Fijo", variable=radar_var, value=0, bg="#f2f4f7").grid(row=2, column=2)

Label(config_frame, text="Periodo distancia:", bg="#f2f4f7").grid(row=2, column=5, padx=5)
entrada_periodo_distancia = Entry(config_frame, width=7)
entrada_periodo_distancia.insert(0, "5")
entrada_periodo_distancia.grid(row=2, column=6)

Label(config_frame, text="Periodo posición:", bg="#f2f4f7").grid(row=0, column=8, padx=5)
entrada_periodo_posicion = Entry(config_frame, width=7)
entrada_periodo_posicion.insert(0, "15")
entrada_periodo_posicion.grid(row=0, column=9)

# Casillas para parar y reanudar cada dato por separado (actuan al momento)
activo_th = IntVar(value=1)
activo_distancia = IntVar(value=1)
activo_posicion = IntVar(value=1)

Label(config_frame, text="Datos activos:", bg="#f2f4f7").grid(row=1, column=0, padx=5, pady=5)
casilla_th = Checkbutton(config_frame, text="Temperatura", variable=activo_th, bg="#f2f4f7",
                         command=lambda: CambiarDatoActivo(activo_th, "temperatura"))
casilla_th.grid(row=1, column=1, columnspan=2, sticky="w")
casilla_distancia = Checkbutton(config_frame, text="Distancia", variable=activo_distancia, bg="#f2f4f7",
                                command=lambda: CambiarDatoActivo(activo_distancia, "distancia"))
casilla_distancia.grid(row=1, column=2)
casilla_posicion = Checkbutton(config_frame, text="Posición", variable=activo_posicion, bg="#f2f4f7",
                               command=lambda: CambiarDatoActivo(activo_posicion, "posicion"))
casilla_posicion.grid(row=1, column=3)

# 22. BOTON APLICAR Y ESTADO
Button(window, text="APLICAR CONFIGURACIÓN", command=AplicarTodo, bg="#343a40", fg="white").grid(row=3, column=0,pady=5, padx=20, sticky='ew')
estado_comandos = Label(window, text="Sin comandos pendientes", bg="#f2f4f7")
estado_comandos.grid(row=5, column=0, pady=5)

# Aviso del satelite real en la ventana principal
estado_satelite_real = Label(window, text="🛰 Satélite real: todavía no se ha recibido ningún paquete",bg="#f2f4f7", fg="#0b7285", font=("Arial", 10, "bold"))
estado_satelite_real.grid(row=6, column=0, pady=5)

# 23. GRAFICAS DE TEMPERATURA
frame_graficas = Frame(window, bg="#f2f4f7")
frame_graficas.grid(row=4, column=0, sticky="nsew", padx=10, pady=5)
frame_graficas.columnconfigure(0, weight=1)
frame_graficas.columnconfigure(1, weight=1)
frame_graficas.rowconfigure(0, weight=1)

# Gráfica de temperatura: se crea en Matplotlib y se integra en Tkinter.
fig_temp = Figure(figsize=(5, 3), dpi=100)
ax_temp = fig_temp.add_subplot(111)
linea_grafica, = ax_temp.plot([], [], "r-", label="Temperatura")
ax_temp.set_title("Temperatura y humedad")
ax_temp.set_xlabel("Tiempo (s)")
ax_temp.set_ylabel("Temperatura (°C)")
ax_temp.grid(True)
# La humedad comparte el eje del tiempo y tiene su propio eje a la derecha (0-100 %).
ax_hum = ax_temp.twinx()
linea_humedad, = ax_hum.plot([], [], "g-", label="Humedad")
ax_hum.set_ylabel("Humedad (%)")
ax_hum.set_ylim(0, 100)
ax_temp.legend(handles=[linea_grafica, linea_humedad], loc="upper left", fontsize=8)
fig_temp.subplots_adjust(left=0.12, right=0.86, top=0.83, bottom=0.3)
canvas_temp = FigureCanvasTkAgg(fig_temp, master=frame_graficas)
canvas_temp.get_tk_widget().grid(row=0, column=0, sticky="nsew", padx=5)

# Gráfica de temperatura media, situada junto a la anterior.
fig_media = Figure(figsize=(5, 3), dpi=100)
ax_media = fig_media.add_subplot(111)
linea_grafica_media, = ax_media.plot([], [], "b-", label="Media")
ax_media.set_title("Temperatura media")
ax_media.set_xlabel("Tiempo (s)")
ax_media.set_ylabel("Temperatura (°C)")
ax_media.grid(True)
ax_media.legend()
fig_media.subplots_adjust(left=0.12, right=0.97, top=0.83, bottom=0.3)
canvas_media = FigureCanvasTkAgg(fig_media, master=frame_graficas)
canvas_media.get_tk_widget().grid(row=0, column=1, sticky="nsew", padx=5)

# 24. GRAFICA DEL RADAR
# El radar usa coordenadas polares para representar ángulos y distancias.
fig_radar = Figure(figsize=(4, 3.5), dpi=100)
ax_radar = fig_radar.add_subplot(111, projection="polar")
ax_radar.set_theta_zero_location("W")
ax_radar.set_theta_direction(-1)
ax_radar.set_thetamin(0)
ax_radar.set_thetamax(180)
ax_radar.set_ylim(0, 100)
ax_radar.set_rlabel_position(90)
ax_radar.grid(True)
ax_radar.set_title("Radar")
ax_radar.set_position([0.08, 0.08, 0.84, 0.78])

linea_traza_radar, = ax_radar.plot([], [], "ro", markersize=4)
linea_haz_radar, = ax_radar.plot([], [], "g-", linewidth=1)
punto_radar, = ax_radar.plot([], [], "bo", markersize=6)
canvas_radar = FigureCanvasTkAgg(fig_radar, master=ventana_radar)
canvas_radar.get_tk_widget().pack(fill=BOTH, expand=True)


# 25. GRAFICA 3D DE LA ORBITA
from mpl_toolkits.mplot3d import Axes3D
import numpy as np

fig_orbita = Figure(figsize=(7, 6), dpi=100, facecolor="#071426")
ax_orbita = fig_orbita.add_subplot(111, projection="3d")
ax_orbita.set_facecolor("#071426")

# Dibujar la Tierra como una esfera
u = np.linspace(0, 2*np.pi, 50)
v = np.linspace(0, np.pi, 50)

x_tierra = R_EARTH*0.90 * np.outer(np.cos(u), np.sin(v))
y_tierra = R_EARTH*0.90 * np.outer(np.sin(u), np.sin(v))
z_tierra = R_EARTH*0.90 * np.outer(np.ones(np.size(u)), np.cos(v))

ax_orbita.plot_surface(x_tierra, y_tierra, z_tierra,color="#087ac1", alpha=0.85,edgecolor="#168cff", linewidth=0.15)

# Trayectoria del satélite
linea_orbita, = ax_orbita.plot([], [], [], color="#00e5ff",linewidth=2, label="Trayectoria")

# Posición actual del satélite
punto_orbita = ax_orbita.scatter([], [], [], color="#ff9d00",s=70, edgecolors="white", label="Satelite")

# Coordenadas en directo
texto_coordenadas = ax_orbita.text2D(0.02, 0.95, "X: -- | Y: -- | Z: --",transform=ax_orbita.transAxes,color="#00e5ff", fontsize=9)

# Configuración de los ejes
ax_orbita.set_xlim(-7.5e6, 7.5e6)
ax_orbita.set_ylim(-7.5e6, 7.5e6)
ax_orbita.set_zlim(-7.5e6, 7.5e6)
ax_orbita.set_box_aspect((1, 1, 1))

ax_orbita.set_xlabel("X (m)", color="white")
ax_orbita.set_ylabel("Y (m)", color="white")
ax_orbita.set_zlabel("Z (m)", color="white")
ax_orbita.set_title("SEGUIMIENTO ORBITAL 3D", color="white", fontweight="bold")

ax_orbita.tick_params(colors="white")
ax_orbita.grid(True)

ax_orbita.legend(loc="lower right")

fig_orbita.tight_layout()

canvas_orbita = FigureCanvasTkAgg(fig_orbita, master=ventana_orbita)
canvas_orbita.get_tk_widget().pack(side=LEFT, fill=BOTH, expand=True)


# 25b. GRAFICA 2D DE LA ORBITA (plano X-Y)
fig_orbita_2d = Figure(figsize=(5, 4), dpi=100)
ax_orbita_2d = fig_orbita_2d.add_subplot(111)
tierra_2d = Circle((0, 0), R_EARTH, color="blue", alpha=0.5, label="Tierra")
ax_orbita_2d.add_patch(tierra_2d)
linea_orbita_2d, = ax_orbita_2d.plot([], [], "r-", label="Trayectoria")
punto_orbita_2d = ax_orbita_2d.scatter([], [], color="red", label="Satelite")
ax_orbita_2d.set_xlim(-7e6, 7e6)
ax_orbita_2d.set_ylim(-7e6, 7e6)
ax_orbita_2d.set_aspect("equal")
ax_orbita_2d.set_xlabel("X (m)")
ax_orbita_2d.set_ylabel("Y (m)")
ax_orbita_2d.set_title("Orbita del satelite")
ax_orbita_2d.grid(True)
ax_orbita_2d.legend()
canvas_orbita_2d = FigureCanvasTkAgg(fig_orbita_2d, master=ventana_orbita)
canvas_orbita_2d.get_tk_widget().pack(side=LEFT, fill=BOTH, expand=True)


# 26. VENTANA DEL SATELITE REAL (TinyGS)
ventana_satelite.columnconfigure(0, weight=1)
ventana_satelite.rowconfigure(2, weight=1)

# Estado de la conexion y de la estacion
frame_estado_real = LabelFrame(ventana_satelite, text="Estación " + NOMBRE_ESTACION,bg="#f2f4f7", padx=10, pady=5)
frame_estado_real.grid(row=0, column=0, sticky="ew", padx=10, pady=5)

etiqueta_estado_tinygs = Label(frame_estado_real, text="Estado: " + estado_tinygs, bg="#f2f4f7")
etiqueta_estado_tinygs.grid(row=0, column=0, sticky="w")
etiqueta_escuchando = Label(frame_estado_real, text="Escuchando ahora: -", bg="#f2f4f7")
etiqueta_escuchando.grid(row=1, column=0, sticky="w")
etiqueta_total = Label(frame_estado_real, text="Paquetes recibidos: 0", bg="#f2f4f7")
etiqueta_total.grid(row=2, column=0, sticky="w")

# Resumen del ultimo paquete
frame_ultimo = LabelFrame(ventana_satelite, text="Último paquete recibido", bg="#f2f4f7", padx=10, pady=5)
frame_ultimo.grid(row=1, column=0, sticky="ew", padx=10, pady=5)

etiqueta_ultimo_sat = Label(frame_ultimo, text="Satélite: -", bg="#f2f4f7", font=("Arial", 11, "bold"))
etiqueta_ultimo_sat.grid(row=0, column=0, sticky="w")
etiqueta_ultimo_hora = Label(frame_ultimo, text="Fecha y hora: -", bg="#f2f4f7")
etiqueta_ultimo_hora.grid(row=1, column=0, sticky="w")
etiqueta_ultimo_senal = Label(frame_ultimo, text="RSSI: -   |   SNR: -", bg="#f2f4f7")
etiqueta_ultimo_senal.grid(row=2, column=0, sticky="w")
etiqueta_ultimo_freq = Label(frame_ultimo, text="Frecuencia: -", bg="#f2f4f7")
etiqueta_ultimo_freq.grid(row=3, column=0, sticky="w")
etiqueta_ultimo_descifrado = Label(frame_ultimo, text="Datos descifrados: -", bg="#f2f4f7", fg="#0b7285", font=("Arial", 10, "bold"))
etiqueta_ultimo_descifrado.grid(row=4, column=0, sticky="w")

# Tabla con el historial de paquetes y grafica del RSSI
frame_historial = Frame(ventana_satelite, bg="#f2f4f7")
frame_historial.grid(row=2, column=0, sticky="nsew", padx=10, pady=5)
frame_historial.columnconfigure(0, weight=3)
frame_historial.columnconfigure(1, weight=2)
frame_historial.rowconfigure(0, weight=1)

tabla_reales = ttk.Treeview(frame_historial, columns=("Fecha y hora", "Satelite", "RSSI", "SNR", "Datos descifrados", "Datos en hexadecimal"), show="headings")
for columna, ancho in (("Fecha y hora", 130), ("Satelite", 110), ("RSSI", 60), ("SNR", 50), ("Datos descifrados", 450), ("Datos en hexadecimal", 130)):
    tabla_reales.heading(columna, text=columna)
    tabla_reales.column(columna, width=ancho)
tabla_reales.grid(row=0, column=0, sticky="nsew")
tabla_reales.bind("<Double-1>", AbrirFichaSatelite)
Label(frame_historial, text="Doble clic en un paquete para ver la ficha de su satélite en TinyGS", bg="#f2f4f7", fg="#5f6b7a").grid(row=1, column=0, sticky="w")

# Gráfica de la intensidad de señal de los paquetes del satélite real.
fig_rssi = Figure(figsize=(3.5, 3), dpi=100)
ax_rssi = fig_rssi.add_subplot(111)
linea_rssi, = ax_rssi.plot([], [], "o-", color="#0b7285")
ax_rssi.set_title("Señal de cada paquete")
ax_rssi.set_xlabel("Nº de paquete")
ax_rssi.set_ylabel("RSSI (dBm)")
ax_rssi.xaxis.set_major_locator(MaxNLocator(integer=True))  # Solo numeros enteros
# Escala inicial mientras no hay paquetes (si no, sale de -0.045 a 0.045)
# RSSI tipico de un satelite LoRa: de -130 dBm (muy debil) a -90 dBm (muy bueno)
ax_rssi.set_xlim(0, 10)
ax_rssi.set_ylim(-140, -80)
ax_rssi.grid(True)
fig_rssi.subplots_adjust(left=0.22, right=0.95, top=0.88, bottom=0.18)
canvas_rssi = FigureCanvasTkAgg(fig_rssi, master=frame_historial)
canvas_rssi.get_tk_widget().grid(row=0, column=1, sticky="nsew", padx=5)


# 27. ACTUALIZACION Y EJECUCION
# Recuperar el historial, conectar MQTT y arrancar la comunicación y la interfaz.
CargarPaquetesGuardados()   # los paquetes reales de otros dias
IniciarMQTT()
window.after(20, ActualizarGrafica)
hilo = threading.Thread(target=HiloComunicacion, daemon=True)
hilo.start()
window.mainloop()

