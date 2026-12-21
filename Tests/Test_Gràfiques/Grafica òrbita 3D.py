import serial
import time
import os
import random
import threading
import queue
import struct
import json
import base64
import ssl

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

device = 'COM3'
mySerial = serial.Serial(device, 9600, timeout=0.05)

funcionando = False
monitor_activo = False

tiempo_inicio = time.time()
ultimo_latido = time.time()

alarma_latido = False
tiempo_alarma_latido = 30  # Segundos sin recibir mensajes


# ============================================================
# CONFIGURACION DEL SATELITE REAL (TinyGS)
# ============================================================
# Credenciales: pedirlas a @tinygs_personal_bot en Telegram con /mqtt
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


# ============================================================
# 4. VARIABLES DE TEMPERATURA Y ALARMAS
# ============================================================

temperaturas = []
eje_x = []

ultimas_temperaturas = []

medias = []
tiempos_medias = []

modo_calculo = 0  # 0: calculo en tierra, 1: calculo en satelite

limite = 30
medias_superiores = 0

alarma_temperatura_activa = False


# ============================================================
# 5. VARIABLES DEL RADAR
# ============================================================

modoRadar = 0  # 0: orientacion fija, 1: rastreo automatico

orientacionRadar = 90

radar_angulos = []
radar_distancias = []

contador_radar = 0


# ============================================================
# 6. VARIABLES DE LA ORBITA DEL SATELITE
# ============================================================

posiciones_x = []
posiciones_y = []
posiciones_z = []

R_EARTH = 6371000  # Radio de la Tierra en metros


# ============================================================
# 7. GESTION DE ARCHIVOS Y REGISTRO DE EVENTOS
# ============================================================

# Crear la carpeta donde se guardaran los datos
carpeta_datos = os.path.join(os.path.dirname(os.path.abspath(__file__)),"Datos")
os.makedirs(carpeta_datos, exist_ok=True)

# Archivo de registro de eventos
fichero_eventos = os.path.join(carpeta_datos, "eventos.txt")


# Guardar un dato en su archivo correspondiente
def GuardarDato(nombre_archivo, dato):

    ruta = os.path.join(carpeta_datos, nombre_archivo)
    fecha = time.strftime("%d/%m/%Y %H:%M:%S")

    with open(ruta, "a", encoding="utf-8") as archivo:
        archivo.write(fecha + "  " + str(dato) + "\n")


# Registrar un evento (comando, alarma u observacion)
def RegistrarEvento(tipo, descripcion):

    dia = time.strftime("%d/%m/%Y")
    hora = time.strftime("%H:%M:%S")

    with open(fichero_eventos, "a", encoding="utf-8") as archivo:
        archivo.write(dia + ";" + hora + ";" + tipo + ";" + descripcion + "\n")


# Guardar las alarmas en el archivo correspondiente
def RegistrarAlarma(descripcion):

    GuardarDato("alarmas.txt", descripcion)
    RegistrarEvento("Alarma", descripcion)


# ============================================================
# 8. GESTION DE COMANDOS Y CONFIRMACIONES
# ============================================================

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

def CerrarPrograma():
    EnviarComando("PARAR", "Detener envio de datos")
    window.after(100, ComprobarCierre)

def ComprobarCierre():
    if comando_actual == "PARAR" or cola_comandos:
        window.after(100, ComprobarCierre)
    else:
        mySerial.close()
        window.destroy()

# Identificar el tipo de comando
def TipoComando(comando):
    if comando in ("INICIAR", "PARAR", "REANUDAR"):
        return "ESTADO"
    return comando.split(":")[0]


# Introducir un comando en la cola de envio
def EnviarComando(comando, descripcion):
    with lock_comandos:
        cola_comandos.append(comando)

    RegistrarEvento("Comando", descripcion)


# Enviar un parametro solamente si ha cambiado
def EnviarParametro(codigo, valor, descripcion):
    if config_enviada.get(codigo) == str(valor):
        return

    config_enviada[codigo] = str(valor)

    EnviarComando(codigo + ":" + str(valor), descripcion)


# Confirmar que Arduino ha recibido un comando
def ConfirmarComando(comando):
    global comando_actual

    if comando == comando_actual:
        comando_actual = None


# Gestionar el envio y los reintentos de los comandos
def GestionarEnvioComandos(ahora):
    global comando_actual
    global intentos_comando
    global momento_envio
    global espera_ack

    # Coger el siguiente comando de la cola
    if comando_actual is None and cola_comandos:
        comando_actual = cola_comandos.pop(0)
        intentos_comando = 0

    if comando_actual is None:
        return

    toca_enviar = (intentos_comando == 0 or ahora - momento_envio >= espera_ack)

    if not toca_enviar:
        return

    # Comprobar si se han agotado los intentos
    if intentos_comando >= MAX_INTENTOS:
        RegistrarAlarma("Comando no confirmado por el satelite: " + comando_actual)
        print("[ERROR] Comando perdido:", comando_actual)

        config_enviada.pop(TipoComando(comando_actual), None)

        comando_actual = None
        return

    silencio = ahora - ultimo_mensaje_recibido

    if silencio < 0.3 or silencio > 6.0:
        mySerial.write(CodificarComando(comando_actual))

        intentos_comando += 1
        momento_envio = ahora

        espera_ack = random.uniform(4.0, 6.0)


# Mostrar el estado de los comandos en la interfaz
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


# ============================================================
# 9. COMUNICACION BINARIA
# ============================================================

# Buffer para reconstruir los paquetes binarios recibidos
buffer_recepcion = bytearray()


# Convertir los comandos en paquetes binarios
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

        # Buscar el inicio del paquete
        if buffer_recepcion[0] != 0xAA:
            del buffer_recepcion[0]
            continue

        tipo = buffer_recepcion[1]

        if tipo not in longitudes:
            del buffer_recepcion[0]
            continue

        longitud = longitudes[tipo]
        total = longitud + 3

        if len(buffer_recepcion) < total:
            return None

        paquete = buffer_recepcion[:total]
        del buffer_recepcion[:total]

        # Comprobar checksum
        checksum = sum(paquete[1:-1]) & 0xFF

        if checksum != paquete[-1]:
            print("Paquete corrupto. Se descarta.")
            continue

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


# ============================================================
# 10. HILO DE COMUNICACION
# ============================================================

# Recibir mensajes y gestionar los comandos en segundo plano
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

        time.sleep(0.01)


# ============================================================
# 10b. COMUNICACION CON EL SATELITE REAL (TinyGS por MQTT)
# ============================================================
# El hilo MQTT no toca la ventana: solo deja los mensajes en cola_tinygs.
# La ventana los procesa en ActualizarGrafica, igual que los del Arduino.

def AlConectarMQTT(cliente, userdata, flags, codigo, properties=None):
    if codigo == 0:
        tema = "tinygs/" + MQTT_USUARIO + "/#"
        cliente.subscribe(tema)
        cola_tinygs.put(("ESTADO", "Conectado a TinyGS"))
        print("[TinyGS] Conectado. Escuchando:", tema)
    else:
        cola_tinygs.put(("ESTADO", "Error de conexion (codigo " + str(codigo) + ")"))
        print("[TinyGS] No se pudo conectar. Codigo:", codigo)


def AlDesconectarMQTT(cliente, userdata, *args):
    cola_tinygs.put(("ESTADO", "Desconectado (reintentando...)"))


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
        cliente.tls_set(cert_reqs=ssl.CERT_REQUIRED)

    cliente.on_connect = AlConectarMQTT
    cliente.on_disconnect = AlDesconectarMQTT
    cliente.on_message = AlRecibirMQTT

    try:
        cliente.connect_async(MQTT_SERVIDOR, MQTT_PUERTO, keepalive=60)
        cliente.loop_start()   # Crea su propio hilo en segundo plano
        cola_tinygs.put(("ESTADO", "Conectando..."))
    except Exception as error:
        cola_tinygs.put(("ESTADO", "Error: " + str(error)))


# ============================================================
# 11. OBSERVACIONES Y REGISTRO DE EVENTOS
# ============================================================

# Guardar una observacion escrita por el usuario
def GuardarObservacion():

    observacion = entrada_observacion.get().strip()

    if observacion == "":
        messagebox.showwarning("Aviso","Escribe una observacion antes de guardar.")
        return

    RegistrarEvento("Observacion", observacion)
    entrada_observacion.delete(0, END)

    messagebox.showinfo("Observacion","Observacion guardada correctamente.")


# Leer y filtrar los eventos guardados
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
def VerEventos():

    ventana_eventos = Toplevel(window)

    ventana_eventos.title("Registro de eventos")
    ventana_eventos.geometry("850x500")
    ventana_eventos.configure(bg="#f2f4f7")

    # Filtros
    Label(ventana_eventos,text="Fecha (DD/MM/AAAA):").grid(row=0, column=0, padx=5, pady=10)

    entrada_dia = Entry(ventana_eventos)
    entrada_dia.grid(row=0, column=1, padx=5)

    Label(ventana_eventos,text="Desde (HH:MM:SS):").grid(row=0, column=2, padx=5)

    entrada_desde = Entry(ventana_eventos)
    entrada_desde.grid(row=0, column=3, padx=5)

    Label(ventana_eventos,text="Hasta (HH:MM:SS):").grid(row=1, column=0, padx=5)

    entrada_hasta = Entry(ventana_eventos)
    entrada_hasta.grid(row=1, column=1, padx=5)

    Label(ventana_eventos,text="Tipo:").grid(row=1, column=2, padx=5)

    tipo_var = StringVar(value="Todos")

    tipo_menu = ttk.Combobox(ventana_eventos,textvariable=tipo_var,values=["Todos", "Comando", "Alarma", "Observacion", "Satelite real"],state="readonly")

    tipo_menu.grid(row=1, column=3, padx=5)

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
    def Filtrar():

        for elemento in tabla.get_children():
            tabla.delete(elemento)

        eventos = LeerEventos(entrada_dia.get(),entrada_desde.get(),entrada_hasta.get(),tipo_var.get())

        for evento in eventos:
            tabla.insert("", END, values=evento)

    # Limpiar filtros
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


# ============================================================
# 12. FUNCIONES DE LAS GRAFICAS
# ============================================================

# Actualizar los ejes horizontales de temperatura y media
def ActualizarEjes(tiempo):

    if tiempo > 10:

        ax_temp.set_xlim(0, tiempo + 1)
        ax_media.set_xlim(0, tiempo + 1)

    else:

        ax_temp.set_xlim(0, 10)
        ax_media.set_xlim(0, 10)


# Registrar una media y comprobar si supera el limite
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

    # Comprobar el limite de temperatura
    if media > limite:

        medias_superiores += 1

        if medias_superiores >= 3 and not alarma_temperatura_activa:
            alarma_temperatura_activa = True
            RegistrarAlarma("Tres medias consecutivas superiores al limite")
            messagebox.showwarning("Alarma de temperatura","¡ALERTA! Se han detectado tres medias consecutivas superiores al limite.")

    else:

        medias_superiores = 0
        alarma_temperatura_activa = False


# ============================================================
# 13. FUNCIONES DE LOS BOTONES PRINCIPALES
# ============================================================

# Boton INICIAR
def IniciarClick():

    global funcionando, monitor_activo
    global temperaturas, eje_x
    global ultimas_temperaturas, medias, tiempos_medias
    global tiempo_inicio, ultimo_latido, alarma_latido
    global medias_superiores, alarma_temperatura_activa
    global modo_calculo

    if funcionando:
        return

    # Reiniciar los datos
    temperaturas = []
    eje_x = []

    ultimas_temperaturas = []

    medias = []
    tiempos_medias = []

    medias_superiores = 0
    alarma_temperatura_activa = False

    tiempo_inicio = time.time()
    ultimo_latido = time.time()

    alarma_latido = False
    monitor_activo = True

    modo_calculo = modo_var.get()

    # Limpiar las dos graficas
    linea_grafica.set_data([], [])
    linea_grafica_media.set_data([], [])

    ax_temp.set_xlim(0, 10)
    ax_media.set_xlim(0, 10)

    canvas_temp.draw_idle()
    canvas_media.draw_idle()

    EnviarComando("INICIAR","Iniciar envio de temperatura")

    funcionando = True

    print("\n[COMANDO] Envio de datos iniciado\n")


# Boton PARAR
def PararClick():
    global funcionando

    if not funcionando:
        return

    funcionando = False

    print("\n[COMANDO] Envio de datos detenido\n")

    # Crear un espacio en blanco en las graficas
    tiempo = time.time() - tiempo_inicio

    eje_x.append(tiempo)
    temperaturas.append(float('nan'))

    tiempos_medias.append(tiempo)
    medias.append(float('nan'))

    linea_grafica.set_data(eje_x, temperaturas)
    linea_grafica_media.set_data(tiempos_medias, medias)

    canvas_temp.draw_idle()
    canvas_media.draw_idle()

    # Parar solamente el envio de temperatura
    EnviarComando("PARAR","Parar envio de temperatura")


# Boton REANUDAR
def ReanudarClick():
    global funcionando

    if funcionando:
        return

    EnviarComando("REANUDAR","Reanudar envio de temperatura")
    funcionando = True

    print("\n[COMANDO] Envio de datos reanudado\n")


# ============================================================
# 14. CONFIGURACION DE LOS PARAMETROS DEL SATELITE
# ============================================================

def AplicarTodo():

    global modo_calculo, limite
    global ultimas_temperaturas
    global medias_superiores, alarma_temperatura_activa
    global modoRadar, orientacionRadar
    global radar_angulos, radar_distancias

    try:

        nuevo_limite = float(entrada_limite.get())
        nuevo_periodo = int(entrada_periodo.get())
        nueva_orientacion = int(entrada_orientacion.get())
        nuevo_periodo_distancia = int(entrada_periodo_distancia.get())

        nuevo_modo = modo_var.get()
        modo_radar = radar_var.get()

        if nuevo_periodo <= 0 or nuevo_periodo_distancia <= 0:
            messagebox.showerror("Error","Los periodos deben ser mayores que cero.")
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

            canvas_radar.draw_idle()

        modoRadar = modo_radar
        orientacionRadar = nueva_orientacion

        # Comprobar si cambia el modo de calculo
        if nuevo_modo != modo_calculo:

            ultimas_temperaturas = []

            medias_superiores = 0
            alarma_temperatura_activa = False

            modo_calculo = nuevo_modo

        # Enviar solamente los parametros que han cambiado
        EnviarParametro("5",modo_calculo,"Cambiar modo de calculo")
        EnviarParametro("1",nuevo_periodo,"Cambiar periodo de temperatura")
        EnviarParametro("2",nueva_orientacion,"Cambiar orientacion")
        EnviarParametro("7",modo_radar,"Cambiar modo del radar")
        EnviarParametro("8",nuevo_periodo_distancia,"Cambiar periodo de distancia")

        print("[CONFIGURACION] Parametros actualizados")

    except ValueError:
        messagebox.showerror("Error","Introduce valores numericos validos.")


# ============================================================
# 15. RECEPCION Y PROCESAMIENTO DE DATOS
# ============================================================

# ------------------------------------------------------------
# SATELITE REAL: procesar los mensajes que llegan de TinyGS
# ------------------------------------------------------------

# Buscar un campo probando varios nombres posibles
def Campo(datos, nombres, defecto="-"):
    for nombre in nombres:
        if nombre in datos and datos[nombre] not in (None, ""):
            return datos[nombre]
    return defecto


def ProcesarPaqueteReal(datos):
    global paquetes_reales

    paquetes_reales += 1
    hora = time.strftime("%H:%M:%S")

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
    GuardarDato("satelite_real.txt", "Satelite: " + satelite + "  RSSI: " + str(rssi)
                + "  SNR: " + str(snr) + "  Datos: " + datos_hex)
    RegistrarEvento("Satelite real", "Paquete recibido de " + satelite)

    # Actualizar el resumen del ultimo paquete
    etiqueta_ultimo_sat.config(text="Satélite: " + satelite)
    etiqueta_ultimo_hora.config(text="Hora: " + hora)
    etiqueta_ultimo_senal.config(text="RSSI: " + str(rssi) + " dBm   |   SNR: " + str(snr) + " dB")
    etiqueta_ultimo_freq.config(text="Frecuencia: " + str(frecuencia) + " MHz")
    etiqueta_total.config(text="Paquetes recibidos: " + str(paquetes_reales))

    # Añadir el paquete a la tabla (el mas reciente arriba)
    tabla_reales.insert("", 0, values=(hora, satelite, rssi, snr, datos_hex[:60]))

    # Añadir el RSSI a la grafica
    try:
        rssi_reales.append(float(rssi))
        horas_reales.append(paquetes_reales)
        linea_rssi.set_data(horas_reales, rssi_reales)
        ax_rssi.relim()
        ax_rssi.autoscale_view()
        canvas_rssi.draw_idle()
    except (TypeError, ValueError):
        pass

    # Aviso en la ventana principal
    estado_satelite_real.config(text="🛰 Último paquete real: " + satelite + " a las " + hora)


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


def ActualizarGrafica():

    global ultimo_latido, alarma_latido
    global ultimas_temperaturas
    global contador_radar

    # Actualizar el estado de los comandos
    estado_comandos.config(text=TextoEstadoComandos())

    # Procesar los mensajes recibidos
    # Maximo 50 mensajes por ciclo para no bloquear la ventana
    lineas_leidas = 0

    while not cola_lineas.empty() and lineas_leidas < 50:

        lineas_leidas += 1
        linea = cola_lineas.get()

        if linea is not None:
            mensaje = linea

            if mensaje is None:
                print("Mensaje corrupto. Se descarta.")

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
                            eje_x.append(tiempo)

                            linea_grafica.set_data(eje_x, temperaturas)
                            ax_temp.relim()
                            ax_temp.autoscale_view(scalex=False, scaley=True)
                            ActualizarEjes(tiempo)
                            canvas_temp.draw_idle()

                            # Calcular la media en Python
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

                        if distancia < 0:
                            print("[RADAR] Angulo:",angulo,"º | Sin obstaculos detectados")

                        else:
                            print("[RADAR] Angulo:",angulo,"º | Distancia:",distancia,"cm")

                        # Borrar el radar cada 3 mediciones
                        if 0 <= angulo <= 180:

                            if contador_radar >= 3:
                                radar_angulos.clear()
                                radar_distancias.clear()
                                linea_traza_radar.set_data([], [])
                                contador_radar = 0

                            contador_radar += 1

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

    # Continuar leyendo mensajes cada 20 milisegundos
    window.after(20, ActualizarGrafica)


# ============================================================
# 16. CREACION DE LA VENTANA PRINCIPAL
# ============================================================

print("\n" + "=" * 45)
print("          ESTACION DE TIERRA")
print("=" * 45)
print("Sistema iniciado. Esperando datos del satelite...\n")

# 17. VENTANA PRINCIPAL
window = Tk()
window.title("Estacion de tierra")
window.geometry("1400x750")
window.minsize(600, 400)
window.configure(bg="#f2f4f7")
window.columnconfigure(0, weight=1)
window.rowconfigure(4, weight=1)

# 18. VENTANAS SECUNDARIAS
ventana_radar = Toplevel(window)
ventana_radar.title("Radar")
ventana_radar.geometry("500x450")
ventana_radar.withdraw()
ventana_radar.protocol("WM_DELETE_WINDOW", ventana_radar.withdraw)

ventana_orbita = Toplevel(window)
ventana_orbita.title("Orbita del satelite")
ventana_orbita.geometry("600x500")
ventana_orbita.withdraw()
ventana_orbita.protocol("WM_DELETE_WINDOW", ventana_orbita.withdraw)

ventana_satelite = Toplevel(window)
ventana_satelite.title("Satélite real (TinyGS)")
ventana_satelite.geometry("900x650")
ventana_satelite.configure(bg="#f2f4f7")
ventana_satelite.withdraw()
ventana_satelite.protocol("WM_DELETE_WINDOW", ventana_satelite.withdraw)

# 19. TITULO Y BOTONES
Label(window, text="ESTACIÓN DE TIERRA", font=("Arial", 20, "bold"), bg="#f2f4f7").grid(row=0, column=0, pady=10)

frame_botones = Frame(window, bg="#f2f4f7")
frame_botones.grid(row=1, column=0, pady=5, padx=10, sticky="ew")

for i in range(7):
    frame_botones.columnconfigure(i, weight=1)

IniciarButton = Button(frame_botones, text="INICIAR", bg="#28a745", fg="white", command=IniciarClick).grid(row=0, column=0, padx=5, pady=5, sticky="ew")
PararButton = Button(frame_botones, text="PARAR", bg="#e32b44", fg="white", command=PararClick).grid(row=0, column=1, padx=5, pady=5, sticky="ew")
ReanudarButton = Button(frame_botones, text="REANUDAR", bg="#196ac7", fg="white", command=ReanudarClick).grid(row=0, column=2, padx=5, pady=5, sticky="ew")
VerEventosButton = Button(frame_botones,text="VER EVENTOS",bg="#8e44ad",fg="white",command=VerEventos).grid(row=0, column=3, padx=5, pady=5, sticky="ew")
Button(frame_botones, text="VER RADAR", bg="#d8b32d",fg="white",command=ventana_radar.deiconify).grid(row=0, column=4, padx=5, pady=5, sticky='ew')
Button(frame_botones, text="VER ÓRBITA", bg="#ca319c",fg="white",command=ventana_orbita.deiconify).grid(row=0, column=5, padx=5,  sticky='ew')
Label(frame_botones, text="Observación:", bg="#f2f4f7").grid(row=1, column=1, padx=5, sticky='ew')
Button(frame_botones, text="SATÉLITE REAL", bg="#0b7285", fg="white", command=ventana_satelite.deiconify).grid(row=1, column=6, padx=5, sticky='ew')
entrada_observacion = Entry(frame_botones, width=35)
entrada_observacion.grid(row=1, column=2, columnspan=2, padx=5, sticky='ew')
Button(frame_botones, text="GUARDAR", command=GuardarObservacion).grid(row=1, column=4, padx=5, sticky='ew')


# 20. CONFIGURACION
config_frame = LabelFrame(window, text="Configuración", bg="#f2f4f7", padx=10, pady=5)
config_frame.grid(row=2, column=0, padx=10, pady=5, sticky="ew")

Label(config_frame, text="Cálculo de media:", bg="#f2f4f7").grid(row=0, column=0, padx=5, pady=5)
modo_var = IntVar(value=modo_calculo)
Radiobutton(config_frame, text="Estación tierra", variable=modo_var, value=0, bg="#f2f4f7").grid(row=0, column=1)
Radiobutton(config_frame, text="Satélite", variable=modo_var, value=1, bg="#f2f4f7").grid(row=0, column=2)

Label(config_frame, text="Límite temperatura:", bg="#f2f4f7").grid(row=0, column=3, padx=5)
entrada_limite = Entry(config_frame, width=7)
entrada_limite.insert(0, str(limite))
entrada_limite.grid(row=0, column=4)

Label(config_frame, text="Periodo temperatura:", bg="#f2f4f7").grid(row=1, column=0, padx=5, pady=5)
entrada_periodo = Entry(config_frame, width=7)
entrada_periodo.insert(0, "5")
entrada_periodo.grid(row=1, column=1)

Label(config_frame, text="Orientación radar:", bg="#f2f4f7").grid(row=1, column=2, padx=5)
entrada_orientacion = Entry(config_frame, width=7)
entrada_orientacion.insert(0, str(orientacionRadar))
entrada_orientacion.grid(row=1, column=3)

Label(config_frame, text="Modo radar:", bg="#f2f4f7").grid(row=2, column=0, padx=5, pady=5)
radar_var = IntVar(value=modoRadar)
Radiobutton(config_frame, text="Rastreo", variable=radar_var, value=1, bg="#f2f4f7").grid(row=2, column=1)
Radiobutton(config_frame, text="Fijo", variable=radar_var, value=0, bg="#f2f4f7").grid(row=2, column=2)

Label(config_frame, text="Periodo distancia:", bg="#f2f4f7").grid(row=2, column=3, padx=5)
entrada_periodo_distancia = Entry(config_frame, width=7)
entrada_periodo_distancia.insert(0, "5")
entrada_periodo_distancia.grid(row=2, column=4)

# 21. BOTON APLICAR Y ESTADO
Button(window, text="APLICAR CONFIGURACIÓN", command=AplicarTodo, bg="#343a40", fg="white").grid(row=3, column=0,pady=5, padx=20, sticky='ew')
estado_comandos = Label(window, text="Sin comandos pendientes", bg="#f2f4f7")
estado_comandos.grid(row=5, column=0, pady=5)

# Aviso del satelite real en la ventana principal
estado_satelite_real = Label(window, text="🛰 Satélite real: todavía no se ha recibido ningún paquete",bg="#f2f4f7", fg="#0b7285", font=("Arial", 10, "bold"))
estado_satelite_real.grid(row=6, column=0, pady=5)

# 22. GRAFICAS DE TEMPERATURA
frame_graficas = Frame(window, bg="#f2f4f7")
frame_graficas.grid(row=4, column=0, sticky="nsew", padx=10, pady=5)
frame_graficas.columnconfigure(0, weight=1)
frame_graficas.columnconfigure(1, weight=1)
frame_graficas.rowconfigure(0, weight=1)

fig_temp = Figure(figsize=(5, 3), dpi=100)
ax_temp = fig_temp.add_subplot(111)
linea_grafica, = ax_temp.plot([], [], "r-", label="Temperatura")
ax_temp.set_title("Temperatura")
ax_temp.set_xlabel("Tiempo (s)")
ax_temp.set_ylabel("Temperatura (°C)")
ax_temp.grid(True)
ax_temp.legend()
fig_temp.subplots_adjust(left=0.12, right=0.97, top=0.83, bottom=0.3)
canvas_temp = FigureCanvasTkAgg(fig_temp, master=frame_graficas)
canvas_temp.get_tk_widget().grid(row=0, column=0, sticky="nsew", padx=5)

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

# 23. GRAFICA DEL RADAR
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


# 24. GRAFICA 3D DE LA ORBITA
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
canvas_orbita.get_tk_widget().pack(fill=BOTH, expand=True)


# 24b. VENTANA DEL SATELITE REAL (TinyGS)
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
etiqueta_ultimo_hora = Label(frame_ultimo, text="Hora: -", bg="#f2f4f7")
etiqueta_ultimo_hora.grid(row=1, column=0, sticky="w")
etiqueta_ultimo_senal = Label(frame_ultimo, text="RSSI: -   |   SNR: -", bg="#f2f4f7")
etiqueta_ultimo_senal.grid(row=2, column=0, sticky="w")
etiqueta_ultimo_freq = Label(frame_ultimo, text="Frecuencia: -", bg="#f2f4f7")
etiqueta_ultimo_freq.grid(row=3, column=0, sticky="w")

# Tabla con el historial de paquetes y grafica del RSSI
frame_historial = Frame(ventana_satelite, bg="#f2f4f7")
frame_historial.grid(row=2, column=0, sticky="nsew", padx=10, pady=5)
frame_historial.columnconfigure(0, weight=3)
frame_historial.columnconfigure(1, weight=2)
frame_historial.rowconfigure(0, weight=1)

tabla_reales = ttk.Treeview(frame_historial, columns=("Hora", "Satelite", "RSSI", "SNR", "Datos"), show="headings")
for columna, ancho in (("Hora", 70), ("Satelite", 110), ("RSSI", 60), ("SNR", 50), ("Datos", 260)):
    tabla_reales.heading(columna, text=columna)
    tabla_reales.column(columna, width=ancho)
tabla_reales.grid(row=0, column=0, sticky="nsew")

fig_rssi = Figure(figsize=(3.5, 3), dpi=100)
ax_rssi = fig_rssi.add_subplot(111)
linea_rssi, = ax_rssi.plot([], [], "o-", color="#0b7285")
ax_rssi.set_title("Señal de cada paquete")
ax_rssi.set_xlabel("Nº de paquete")
ax_rssi.set_ylabel("RSSI (dBm)")
ax_rssi.xaxis.set_major_locator(MaxNLocator(integer=True))  # Solo numeros enteros
ax_rssi.grid(True)
fig_rssi.subplots_adjust(left=0.22, right=0.95, top=0.88, bottom=0.18)
canvas_rssi = FigureCanvasTkAgg(fig_rssi, master=frame_historial)
canvas_rssi.get_tk_widget().grid(row=0, column=1, sticky="nsew", padx=5)


# 25. ACTUALIZACION Y EJECUCION
IniciarMQTT()
window.after(20, ActualizarGrafica)
hilo = threading.Thread(target=HiloComunicacion, daemon=True)
hilo.start()
window.mainloop()
