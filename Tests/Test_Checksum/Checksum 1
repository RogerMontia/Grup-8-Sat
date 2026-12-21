import serial
import time
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from tkinter import *
from tkinter import messagebox
from tkinter import ttk
import re
import os

# Abrir comunicacion con Arduino de tierra
device = 'COM3'
mySerial = serial.Serial(device, 9600, timeout=0.1)

# Variables generales
funcionando = False
monitor_activo = False
temperaturas = []
eje_x = []
ultimas_temperaturas = []
medias = []
tiempos_medias = []
tiempo_inicio = time.time()
ultimo_latido = time.time()
alarma_latido = False
modo_calculo = 0  # Modo 0: calculo en tierra  Modo 1: calculo en satelite
limite = 30   
medias_superiores = 0  # Para el calculo de las medias de temperatura
alarma_temperatura_activa = False
modoRadar = 0  # 1: Rastreo, 0: Orientacion fija
orientacionRadar = 90  # Angulo seleccionado para la orientacion fija
radar_angulos = []
radar_distancias = []

# Variables para la orbita del satelite
posiciones_x = []
posiciones_y = []
posiciones_z = []

R_EARTH = 6371000  # Radio de la Tierra en metros
# Carpeta donde se guardan los datos
carpeta_datos = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Datos")
os.makedirs(carpeta_datos, exist_ok=True)

# FUNCION CHECKSUM 
def verificar_checksum(mensaje_recibido):
    # Comprobar que el mensaje contiene el checksum
    if "*" not in mensaje_recibido:
        return None
    # Separar el mensaje original del checksum
    mensaje, checksum_recibido = mensaje_recibido.rsplit("*", 1)

    try:
        checksum_recibido = int(checksum_recibido)
    except ValueError:
        return None

    # Calcular checksum del mensaje recibido
    suma = sum(mensaje.encode("utf-8"))
    checksum_calculado = suma & 0xFF

    # Comprobar si coincide
    if checksum_calculado == checksum_recibido:
        return mensaje

    return None


# FUNCION PARA GUARDAR UN DATO EN SU ARCHIVO
def GuardarDato(nombre_archivo, dato):
    ruta = os.path.join(carpeta_datos, nombre_archivo)
    fecha = time.strftime("%d/%m/%Y %H:%M:%S")

    with open(ruta, "a", encoding="utf-8") as archivo:
        archivo.write(fecha + "  " + str(dato) + "\n")

# REGISTRO DE EVENTOS
fichero_eventos = os.path.join(carpeta_datos, "eventos.txt")

def RegistrarEvento(tipo, descripcion):
    dia = time.strftime("%d/%m/%Y")
    hora = time.strftime("%H:%M:%S")

    with open(fichero_eventos, "a", encoding="utf-8") as archivo:
        archivo.write(dia + ";" + hora + ";" + tipo + ";" + descripcion + "\n")

# FUNCION PARA GUARDAR LAS ALARMAS
def RegistrarAlarma(descripcion):
    GuardarDato("alarmas.txt", descripcion)
    RegistrarEvento("Alarma", descripcion)

# FUNCION PARA ENVIAR COMANDOS AL SATELITE
'''
def EnviarComando(comando, descripcion):
    mySerial.write((comando + "\n").encode("utf-8"))
    RegistrarEvento("Comando", descripcion)
'''
def EnviarComando(comando, descripcion):
    mySerial.write((comando + "\n").encode("utf-8"))
    print("Comando enviado:", comando)
    RegistrarEvento("Comando", descripcion)

# FUNCION PARA GUARDAR OBSERVACIONES
def GuardarObservacion():
    observacion = entrada_observacion.get().strip()

    if observacion == "":
        messagebox.showwarning("Aviso", "Escribe una observacion antes de guardar.")
        return

    RegistrarEvento("Observacion", observacion)

    entrada_observacion.delete(0, END)
    messagebox.showinfo("Observacion", "Observacion guardada correctamente.")

# FUNCION PARA LEER Y FILTRAR LOS EVENTOS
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

# FUNCION PARA MOSTRAR LOS EVENTOS
def VerEventos():
    ventana_eventos = Toplevel(window)
    ventana_eventos.title("Registro de eventos")
    ventana_eventos.geometry("850x500")
    ventana_eventos.configure(bg="#f2f4f7")

    # Filtros
    Label(ventana_eventos, text="Fecha (DD/MM/AAAA):").grid(row=0, column=0, padx=5, pady=10)
    entrada_dia = Entry(ventana_eventos)
    entrada_dia.grid(row=0, column=1, padx=5)

    Label(ventana_eventos, text="Desde (HH:MM:SS):").grid(row=0, column=2, padx=5)
    entrada_desde = Entry(ventana_eventos)
    entrada_desde.grid(row=0, column=3, padx=5)

    Label(ventana_eventos, text="Hasta (HH:MM:SS):").grid(row=1, column=0, padx=5)
    entrada_hasta = Entry(ventana_eventos)
    entrada_hasta.grid(row=1, column=1, padx=5)

    Label(ventana_eventos, text="Tipo:").grid(row=1, column=2, padx=5)
    tipo_var = StringVar(value="Todos")

    tipo_menu = ttk.Combobox(
        ventana_eventos,
        textvariable=tipo_var,
        values=["Todos", "Comando", "Alarma", "Observacion"],
        state="readonly"
    )
    tipo_menu.grid(row=1, column=3, padx=5)

    # Tabla de eventos
    tabla = ttk.Treeview(
        ventana_eventos,
        columns=("Fecha", "Hora", "Tipo", "Descripcion"),
        show="headings"
    )

    tabla.heading("Fecha", text="Fecha")
    tabla.heading("Hora", text="Hora")
    tabla.heading("Tipo", text="Tipo")
    tabla.heading("Descripcion", text="Descripcion")

    tabla.column("Fecha", width=100)
    tabla.column("Hora", width=100)
    tabla.column("Tipo", width=120)
    tabla.column("Descripcion", width=450)

    tabla.grid(row=2, column=0, columnspan=4, padx=10, pady=10, sticky="nsew")

    # Barra de desplazamiento
    scrollbar = ttk.Scrollbar(ventana_eventos, orient="vertical", command=tabla.yview)
    scrollbar.grid(row=2, column=4, sticky="ns")
    tabla.configure(yscrollcommand=scrollbar.set)

    ventana_eventos.columnconfigure(3, weight=1)
    ventana_eventos.rowconfigure(2, weight=1)

    # Aplicar filtros
    def Filtrar():
        for elemento in tabla.get_children():
            tabla.delete(elemento)

        eventos = LeerEventos(
            entrada_dia.get(),
            entrada_desde.get(),
            entrada_hasta.get(),
            tipo_var.get()
        )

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
    Button(ventana_eventos, text="FILTRAR", command=Filtrar).grid(row=3, column=1, pady=10)
    Button(ventana_eventos, text="LIMPIAR FILTROS", command=Limpiar).grid(row=3, column=2, pady=10)

    Filtrar()



# FUNCION PARA ACTUALIZAR LOS EJES
def ActualizarEjes(tiempo):
    if tiempo > 10:
        ax_temp.set_xlim(0, tiempo + 1)
        ax_media.set_xlim(0, tiempo + 1)
    else:
        ax_temp.set_xlim(0, 10)
        ax_media.set_xlim(0, 10)


# FUNCION PARA REGISTRAR Y COMPROBAR CADA MEDIA
def RegistrarMedia(media, tiempo):
    global medias_superiores, alarma_temperatura_activa
    # Guardar la temperatura media en el archivo
    GuardarDato("media.txt", str(round(media, 2)) + " ºC")
    medias.append(media)
    tiempos_medias.append(tiempo)
    linea_grafica_media.set_data(tiempos_medias, medias) # Actualizar la grafica de temperatura media
    ActualizarEjes(tiempo)
    canvas_media.draw_idle()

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


# FUNCION PARA EL BOTON INICIAR
def IniciarClick():
    global funcionando, monitor_activo
    global temperaturas, eje_x
    global ultimas_temperaturas, medias, tiempos_medias
    global tiempo_inicio, ultimo_latido, alarma_latido
    global medias_superiores, alarma_temperatura_activa
    global modo_calculo

    if funcionando:
        return

    # Reiniciar datos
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

    # Enviar modo de calculo y reanudar temperatura
    EnviarComando("5:" + str(modo_calculo), "Cambiar modo de calculo")
    EnviarComando("INICIAR\n", "Iniciar envio de temperatura")

    funcionando = True



# FUNCION PARA EL BOTON PARAR
def PararClick():
    global funcionando
    if not funcionando:
        return
    funcionando = False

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
    EnviarComando("PARAR", "Parar envio de temperatura")


# FUNCION PARA EL BOTON REANUDAR
def ReanudarClick():
    global funcionando
    if funcionando:
        return
    EnviarComando("REANUDAR", "Reanudar envio de temperatura")
    funcionando = True


# FUNCIONES DE CONFIGURACION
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
            messagebox.showerror("Error", "Los periodos deben ser mayores que cero.")
            return

        if not 0 <= nueva_orientacion <= 180:
            messagebox.showerror("Error", "La orientacion debe estar entre 0 y 180 grados.")
            return

        limite = nuevo_limite

        # Guardar el modo y la orientacion que usara el radar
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

        # Enviar configuracion al satelite
        EnviarComando("5:" + str(modo_calculo), "Cambiar modo de calculo")
        EnviarComando("1:" + str(nuevo_periodo), "Cambiar periodo de temperatura")
        EnviarComando("2:" + str(nueva_orientacion), "Cambiar orientacion")
        EnviarComando("7:" + str(modo_radar), "Cambiar modo del radar")
        EnviarComando("8:" + str(nuevo_periodo_distancia), "Cambiar periodo de distancia")

        print("Configuracion aplicada")
        print("Limite:", limite)
        print("Modo de calculo:", modo_calculo)
        print("Periodo temperatura:", nuevo_periodo)
        print("Orientacion:", nueva_orientacion)
        print("Modo radar:", modo_radar)
        print("Periodo distancia:", nuevo_periodo_distancia)

    except ValueError:
        messagebox.showerror("Error", "Introduce valores numericos validos.")


# FUNCION PARA RECIBIR Y PROCESAR MENSAJES

# FUNCION PARA RECIBIR Y PROCESAR MENSAJES
def ActualizarGrafica():
    global ultimo_latido, alarma_latido
    global ultimas_temperaturas

    if mySerial.is_open and mySerial.in_waiting > 0:

        # Leer una unica linea del puerto serie
        # linea = mySerial.readline().decode("utf-8").strip()
        linea = mySerial.readline().decode("utf-8", errors="replace").strip()

        if linea != "":
            # Comprobar si es un mensaje de posicion
            if "Position:" in linea:

                # Buscar las coordenadas X, Y y Z
                match = re.search(
                    r"Position: \(X: ([-\d.]+) m, Y: ([-\d.]+) m, Z: ([-\d.]+) m\)",
                    linea
                )

                if match:
                    x = float(match.group(1))
                    y = float(match.group(2))
                    z = float(match.group(3))

                    posiciones_x.append(x)
                    posiciones_y.append(y)
                    posiciones_z.append(z)

                    linea_orbita.set_data(posiciones_x, posiciones_y)
                    punto_orbita.set_offsets([[x, y]])
                    canvas_orbita.draw_idle()

            else:
                # Verificar el checksum del mensaje
                mensaje = verificar_checksum(linea)

                # Descartar mensajes incorrectos
                if mensaje is None:
                    print("Contenido recibido:", repr(linea))
                    print("Mensaje corrupto. Se descarta.")

                else:
                    print("Mensaje correcto:", mensaje)

                    # Procesar el mensaje validado
                    trozos = mensaje.split(':')
                    codigo = trozos[0]

                    # Temperatura y humedad
                    if codigo == "1":
                        if funcionando:
                            try:
                                temperatura = float(trozos[1])
                                humedad = float(trozos[2])

                                print("Temperatura:", temperatura, "Humedad:", humedad)

                                GuardarDato("temperatura.txt", str(temperatura) + " ºC")
                                GuardarDato("humedad.txt", str(humedad) + " %")

                                tiempo = time.time() - tiempo_inicio
                                temperaturas.append(temperatura)
                                eje_x.append(tiempo)

                                linea_grafica.set_data(eje_x, temperaturas)
                                ActualizarEjes(tiempo)
                                canvas_temp.draw_idle()

                                if modo_calculo == 0:
                                    ultimas_temperaturas.append(temperatura)

                                    if len(ultimas_temperaturas) > 10:
                                        ultimas_temperaturas.pop(0)

                                    if len(ultimas_temperaturas) == 10:
                                        media = sum(ultimas_temperaturas) / 10
                                        RegistrarMedia(media, tiempo)

                            except (ValueError, IndexError):
                                print("Dato de temperatura incorrecto:", mensaje)

                    # Distancia
                    elif codigo == "2":
                        try:
                            angulo = float(trozos[1])
                            distancia = float(trozos[2])

                            GuardarDato(
                                "distancia.txt",
                                "Angulo: " + str(angulo) +
                                "  Distancia: " + str(distancia) + " cm"
                            )

                            if modoRadar == 0:
                                angulo = orientacionRadar

                            print("Angulo:", angulo, "Distancia:", distancia)

                            if 0 <= angulo <= 180 and distancia >= 0:
                                angulo_rad = angulo * 3.14159 / 180

                                radar_angulos.append(angulo_rad)
                                radar_distancias.append(distancia)

                                if len(radar_angulos) > 100:
                                    radar_angulos.pop(0)
                                    radar_distancias.pop(0)

                                linea_traza_radar.set_data(
                                    [0] + radar_angulos,
                                    [0] + radar_distancias
                                )

                                linea_haz_radar.set_data(
                                    [0, angulo_rad],
                                    [0, distancia]
                                )

                                punto_radar.set_data([angulo_rad], [distancia])
                                canvas_radar.draw_idle()

                        except (ValueError, IndexError):
                            print("Dato de distancia incorrecto:", mensaje)

                    # Error de temperatura
                    elif codigo == "3":
                        print("Error al capturar temperatura o humedad")
                        RegistrarAlarma("Error al capturar temperatura o humedad")

                    # Temperatura media
                    elif codigo == "4":
                        if funcionando and modo_calculo == 1:
                            try:
                                media = float(trozos[1])

                                print("Temperatura media:", media)

                                tiempo = time.time() - tiempo_inicio
                                RegistrarMedia(media, tiempo)

                            except (ValueError, IndexError):
                                print("Dato de media incorrecto:", mensaje)

                    # Latido
                    elif codigo == "5":
                        ultimo_latido = time.time()
                        alarma_latido = False

                    # Alarma del satelite
                    elif codigo == "ALARMA":
                        print("ALARMA: Fallo persistente del sensor")
                        RegistrarAlarma("Fallo persistente del sensor")

                    else:
                        print("Mensaje desconocido:", mensaje)

    # Comprobar el latido incluso cuando la grafica esta parada
    if monitor_activo:
        if time.time() - ultimo_latido > 5 and not alarma_latido:
            alarma_latido = True

            RegistrarAlarma("No se reciben latidos del satelite")

            messagebox.showwarning(
                "Alarma de comunicacion",
                "No se reciben latidos del satelite."
            )

    # Continuar leyendo mensajes
    window.after(20, ActualizarGrafica)



window = Tk()
window.title("Estacion de tierra")
window.geometry("1400x750")
window.minsize(600, 400)   # Tamaño minimo de la 
window.configure(bg="#f2f4f7") # Color de fondo

# Ajustamos la distribucion de filas y columnas al cambiar el tamaño de la ventana
window.columnconfigure(0, weight=1)
window.rowconfigure(4, weight=1) 


# TITULO 
titulo = Label(window,text="ESTACION DE TIERRA",font=("Arial",20,"bold"),bg="#f2f4f7",fg="#263445")
titulo.grid(row=0,column=0,pady=10,padx=10)


# BOTONES PRINCIPALES
frame_botones = Frame(window, bg="#f2f4f7")
frame_botones.grid(row=1, column=0, padx=15, pady=10, sticky="ew")
for columna in range(4):
    frame_botones.columnconfigure(columna, weight=1, minsize=150) # Damos el mismo espacio a las tres columnas

IniciarButton = Button(frame_botones, text="INICIAR", bg="#28a745", fg="white", command=IniciarClick).grid(row=0, column=0, padx=5, pady=5, sticky="ew")
PararButton = Button(frame_botones, text="PARAR", bg="#e32b44", fg="white", command=PararClick).grid(row=0, column=1, padx=5, pady=5, sticky="ew")
ReanudarButton = Button(frame_botones, text="REANUDAR", bg="#196ac7", fg="white", command=ReanudarClick).grid(row=0, column=2, padx=5, pady=5, sticky="ew")
VerEventosButton = Button(frame_botones,text="VER EVENTOS",bg="#8e44ad",fg="white",command=VerEventos)
VerEventosButton.grid(row=0, column=3, padx=5, pady=5, sticky="ew")

# Campo para escribir observaciones
Label(frame_botones, text="Observacion:", bg="#f2f4f7").grid(row=1, column=0, padx=5, pady=5, sticky="e")
entrada_observacion = Entry(frame_botones)
entrada_observacion.grid(row=1, column=1, columnspan=2, padx=5, pady=5, sticky="ew")

GuardarObservacionButton = Button(frame_botones,text="Guardar observacion",command=GuardarObservacion)
GuardarObservacionButton.grid(row=1, column=3, padx=5, pady=5, sticky="ew")


# CONFIGURACION DE DATOS
 
# Agrupamos la configuracion en una cajita
config_frame = LabelFrame(window,text=" CONFIGURACIÓN ",font=("Arial", 12, "bold"),padx=15,pady=12)
config_frame.grid(row=2, column=0, sticky=E+W, padx=20, pady=10)

# Seleccionar donde calcular la media
Label(config_frame, text="Calculo de la media:").grid(row=0, column=0, pady=5, sticky=E+W)
modo_var = IntVar(value=0)
Radiobutton(config_frame, text="En tierra (Python)", variable=modo_var, value=0).grid(row=0, column=1)
Radiobutton(config_frame, text="En el satelite (Arduino)",variable=modo_var, value=1).grid(row=0, column=2)

# Introducir limite de temperatura
Label(config_frame, text="Limite de temperatura (ºC):").grid(row=0, column=4, padx=5, pady=5)
entrada_limite = Entry(config_frame)
entrada_limite.insert(0, "30")
entrada_limite.grid(row=0, column=5)

# Cambiar periodo de temperatura
Label(config_frame, text="Periodo de temperatura (segundos):").grid(row=1, column=4, padx=5, pady=5)
entrada_periodo = Entry(config_frame)
entrada_periodo.insert(0, "5")
entrada_periodo.grid(row=1, column=5)

# Cambiar orientacion
Label(config_frame, text="Orientacion del sensor(grados):").grid(row=2, column=0, padx=5, pady=5)
entrada_orientacion = Entry(config_frame)
entrada_orientacion.insert(0, "90")
entrada_orientacion.grid(row=2, column=1)

# Seleccionar modo del radar
Label(config_frame, text="Modo del radar:").grid(row=1, column=0, padx=5, pady=5)
radar_var = IntVar(value=0)
Radiobutton(config_frame, text="Rastreo automatico",variable=radar_var, value=1).grid(row=1, column=2)
Radiobutton(config_frame, text="Orientacion fija",variable=radar_var, value=0).grid(row=1, column=1)

# Cambiar periodo de distancia
Label(config_frame, text="Periodo de distancia (segundos):").grid(row=2, column=4, padx=5, pady=5)
entrada_periodo_distancia = Entry(config_frame)
entrada_periodo_distancia.insert(0, "5")
entrada_periodo_distancia.grid(row=2, column=5)

# Botón para aplicar todos los cambios
AplicarButton = Button(window, text="Aplicar configuracion", bg="#bb2dee", command=AplicarTodo)
AplicarButton.grid(row=3, column=0, padx=10, pady=10,sticky=E+W)


# ESPACIO PARA LAS GRAFICAS
frame_graficas = Frame(window)
frame_graficas.grid(row=4,column=0,columnspan=5,padx=10,pady=10,sticky=N+S+E+W)
frame_graficas.columnconfigure(0, weight=1, uniform="graficas")
frame_graficas.columnconfigure(1, weight=1, uniform="graficas")
frame_graficas.columnconfigure(2, weight=1, uniform="graficas")
frame_graficas.columnconfigure(3, weight=1, uniform="graficas")

# GRAFICA DE TEMPERATURA
fig_temp = Figure(figsize=(4, 3.5), dpi=100)
fig_temp.subplots_adjust(left=0.22,right=0.97,top=0.83,bottom=0.23)
ax_temp = fig_temp.add_subplot(111)

ax_temp.set_title("Temperatura", fontsize=11, fontweight="bold", pad=25, loc='center')
ax_temp.set_xlabel("Tiempo (s)", fontsize=9)
ax_temp.set_ylabel("Temperatura (ºC)", fontsize=9)
ax_temp.set_ylim(0, 50)
ax_temp.set_xlim(0, 10)
ax_temp.grid(True, alpha=0.3)

linea_grafica, = ax_temp.plot([], [],linewidth=2,color="#e67e22")
canvas_temp = FigureCanvasTkAgg(fig_temp,master=frame_graficas)
canvas_temp.get_tk_widget().grid(row=0, column=0,padx=8, pady=5,sticky=N+S+E+W)

# GRAFICA DE TEMPERATURA MEDIA
fig_media = Figure(figsize=(4, 3.5), dpi=100)
fig_media.subplots_adjust(left=0.22,right=0.97,top=0.83,bottom=0.23)
ax_media = fig_media.add_subplot(111)

ax_media.set_title("Temperatura media (10 medidas)",fontsize=9, fontweight="bold",pad=25, loc='center')
ax_media.set_xlabel("Tiempo (s)", fontsize=9)
ax_media.set_ylabel("Temperatura media (ºC)", fontsize=9)
ax_media.set_ylim(0, 50)
ax_media.set_xlim(0, 10)
ax_media.grid(True, alpha=0.3)
linea_grafica_media, = ax_media.plot([], [])

canvas_media = FigureCanvasTkAgg(fig_media, master=frame_graficas)
canvas_media.get_tk_widget().grid(row=0, column=1, padx=8, pady=5, sticky=N+S+E+W)


# GRAFICA DEL RADAR
fig_radar = Figure(figsize=(4, 3.5), dpi=100)
ax_radar = fig_radar.add_subplot(111, projection='polar')
ax_radar.set_title("Radar", fontsize=12, fontweight="bold", pad=25, loc='center')

# Mantenemos la orientacion del primer codigo:
# 0 grados a la izquierda, 90 arriba y 180 a la derecha
ax_radar.set_theta_zero_location('W')
ax_radar.set_theta_direction(-1)
ax_radar.set_thetamin(0)
ax_radar.set_thetamax(180)
ax_radar.set_ylim(0, 100)
ax_radar.set_rlabel_position(90)
ax_radar.grid(True, alpha=0.4)

# Lineas del radar
linea_traza_radar, = ax_radar.plot([], [], color="y", linewidth=1.5)
linea_haz_radar, = ax_radar.plot([], [], color="g", linewidth=1.5)
punto_radar, = ax_radar.plot([], [], "go")

# Aprovechar mejor el espacio disponible
ax_radar.set_position([0.08, 0.08, 0.84, 0.78])
ax_radar.set_title("Radar", fontsize=13, fontweight="bold")

canvas_radar = FigureCanvasTkAgg(fig_radar, master=frame_graficas)
canvas_radar.get_tk_widget().grid(row=0, column=2,padx=5, pady=5,sticky="nsew")

# GRAFICA DE LA ORBITA DEL SATELITE
fig_orbita = Figure(figsize=(4, 3.5), dpi=100)
ax_orbita = fig_orbita.add_subplot(111)

ax_orbita.set_title("Orbita del satelite", fontsize=12, fontweight="bold")
ax_orbita.set_xlabel("X (metros)")
ax_orbita.set_ylabel("Y (metros)")

# Representar la Tierra como un circulo naranja
from matplotlib.patches import Circle

tierra = Circle((0, 0), R_EARTH, color="orange", fill=False, label="Tierra")
ax_orbita.add_patch(tierra)

# Representar la trayectoria del satelite
linea_orbita, = ax_orbita.plot([], [], 'bo-', markersize=2, label="Orbita")

# Representar la ultima posicion del satelite
punto_orbita = ax_orbita.scatter([], [], color="red", s=50, label="Posicion actual")

# Configurar los ejes
ax_orbita.set_xlim(-7e6, 7e6)
ax_orbita.set_ylim(-7e6, 7e6)
ax_orbita.set_aspect("equal", "box")
ax_orbita.grid(True)
ax_orbita.legend()

canvas_orbita = FigureCanvasTkAgg(fig_orbita, master=frame_graficas)
canvas_orbita.get_tk_widget().grid(row=0, column=3, padx=5, pady=5, sticky="nsew")

# Iniciar lectura de mensajes
window.after(20, ActualizarGrafica)
window.mainloop()
