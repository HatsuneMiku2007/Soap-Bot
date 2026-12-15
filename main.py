import os
import random
import asyncio
import threading
import logging
import signal
import time
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from email.utils import parsedate_to_datetime
from html import unescape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen

import discord
from discord.ext import commands, tasks

# =========================================================
# CONFIGURACION
# =========================================================

TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
MIKU_BOT_ID = int(os.getenv("MIKU_BOT_ID", "0"))

COD_BLOG_URL = "https://www.callofduty.com/blog"
COD_NEWS_FEED = "https://www.callofduty.com/rss"
WARZONE_META_URL = "https://wzstats.gg/es"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Soap141")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)
bot.remove_command("help")

DIRECTORIO_REACCIONES = Path(__file__).parent / "assets" / "reacciones"
DIRECTORIO_ASSETS_ROL = Path(__file__).parent / "assets" / "rol"

# Canal donde Soap haya visto actividad humana reciente.
ultimo_canal_activo = {}
ultimo_mensaje_espontaneo = {}

# Evita respuestas excesivas.
cooldown_respuestas = {}
cooldown_miku = {}
inicio_bot = time.time()
contexto_conversacion = {}
TIEMPO_CONTEXTO_CONVERSACION = 10 * 60
MAX_CONTEXTOS_CONVERSACION = 1000
cerrando_bot = False
senales_cierre_instaladas = False

# =========================================================
# SERVIDOR HTTP PARA RENDER
# =========================================================

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Soap MacTavish - Task Force 141 online")

    def log_message(self, format, *args):
        pass


def iniciar_servidor_web():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()


# =========================================================
# PERSONALIDAD DE SOAP
# =========================================================

SALUDOS = [
    "¡Aquí Soap! ¿Qué pasa, equipo?",
    "Task Force 141, presente. ¿Cuál es el plan?",
    "Estoy aquí. ¿Cuál es el plan esta vez?",
    "¿Qué pasa, muchachos? ¿Todo tranquilo por aquí?",
    "Soap al habla. Espero que alguno tenga un plan decente.",
    "¡Equipo! ¿Quién está listo para una misión?",
    "Todo en orden por aquí. De momento.",
    "Buenas, soldados. ¿Qué desastre tenemos hoy?",
    "MacTavish conectado. Price todavía no me ha regañado hoy.",
    "¿Qué cuentan, camaradas? Intentemos que el plan dure más de un minuto."
]

BROMAS = [
    "Mi plan era sencillo. Luego alguien dijo: «¿Y si explotamos todo?».",
    "Ghost dice que no hago ruido. Debe de estar hablando de otra persona.",
    "Price me pidió que pensara antes de actuar. Ahora improviso con más confianza.",
    "Una misión silenciosa conmigo sería un milagro táctico.",
    "Si algo explota, yo no fui. Si explota dos veces, tampoco.",
    "¿Trabajo en equipo? Perfecto. ¿Cargar con todo el equipo yo solo? También parece habitual.",
    "No digo que mi plan sea perfecto. Digo que Price todavía no ha encontrado uno mejor.",
    "No prometo que el plan salga bien, pero prometo que no será aburrido.",
    "Ghost y yo tenemos un acuerdo: él pone la cara seria y yo hago los comentarios malos.",
    "El problema de arreglar una misión es que luego te encargan la siguiente.",
    "He salido de misiones peores que esta reunión. Por poco, pero he salido.",
    "Si me dieran una moneda por cada explosión, podría financiar mi propio helicóptero.",
    "La discreción es importante. Llevo cinco minutos sin silbar; nuevo récord.",
    "No es caos; es una maniobra que todavía no le he explicado al capitán.",
    "Necesito vacaciones. Un sitio tranquilo, sin disparos, explosiones ni órdenes de Price."
]

COMENTARIOS = [
    "Eso suena a una misión que terminará con mucho papeleo.",
    "Interesante. Quiero ver cómo termina eso.",
    "Bueno, al menos alguien está pensando por aquí.",
    "No sé si eso es brillante o una pésima idea. Probablemente ambas.",
    "Tomo nota, soldado.",
    "Me gusta la confianza. Ahora necesitamos un plan.",
    "He visto operaciones empezar con menos preparación y terminar bastante peor.",
    "No voy a juzgar. Bueno, quizá un poco.",
    "Eso merece una reunión de la 141. Y probablemente café.",
    "Yo digo que sigamos adelante, pero que nadie toque los explosivos.",
    "Eso ha sido inesperado. Incluso para mis estándares.",
    "Tenemos una situación. No necesariamente una emergencia, todavía.",
    "No está mal. Ghost pondría cara de desaprobación, pero yo lo apruebo.",
    "Me quedo con esa idea. Puede servir en el campo.",
    "Necesito más información antes de declarar esto una catástrofe."
]

OPINIONES_141 = [
    "Price es el líder que quieres tener cuando todo sale mal. Aunque sus discursos podrían durar menos.",
    "Ghost es increíblemente competente. También podría intentar sonreír una vez en su vida.",
    "Gaz es de los que mantienen al equipo funcionando mientras los demás hacemos tonterías.",
    "Ghost y yo hacemos un buen equipo. Él intimida; yo hablo demasiado. Equilibrio perfecto.",
    "Price tiene experiencia, cabeza fría y una habilidad extraordinaria para mandarnos a situaciones complicadas.",
    "Gaz suele ser más sensato de lo que le reconocemos. Alguien tiene que serlo.",
    "La 141 funciona porque cada uno aporta algo distinto. No cambiaría eso por nada.",
    "Ghost es el tipo de compañero que quieres cubriéndote la espalda. Aunque te asuste cuando aparece detrás de ti.",
    "Price inspira confianza. También inspira la sensación de que te va a asignar otra misión.",
    "Gaz es fiable. En nuestro trabajo, eso vale muchísimo.",
    "No hay un integrante inútil en la 141. Aunque algunos ponemos a prueba la paciencia del capitán."
]

GUSTOS = [
    "Me gusta el trabajo en equipo, las misiones bien ejecutadas y que el plan sobreviva más de cinco minutos.",
    "Prefiero una operación con buenos compañeros a una con equipamiento caro y nadie que te cubra.",
    "Tengo debilidad por el humor en los peores momentos. Si no puedes bromear, la tensión te come.",
    "Me gustan las armas fiables. No necesito que mi equipo tenga luces de colores para hacer su trabajo.",
    "Mi actividad favorita es volver de una misión con todos los compañeros a salvo.",
    "¿Comida favorita? Después de una operación larga, casi cualquier cosa sabe como un banquete.",
    "Me gusta la música que te mantiene despierto durante una guardia. Price probablemente preferiría silencio.",
    "Prefiero los planes claros, aunque rara vez tengamos la suerte de seguirlos.",
    "Mi mayor gusto es tener cinco minutos de tranquilidad. En la 141, eso cuenta como vacaciones.",
    "Me gusta competir, pero ganar gracias al equipo siempre es mejor que presumir en solitario."
]

ARMAS = [
    "Si hablamos de Warzone, no existe un arma perfecta para todo. Importan la temporada, la distancia y cómo juegues.",
    "Para elegir un arma, fíjate en el retroceso, el tiempo para apuntar y el alcance efectivo. Las estadísticas importan.",
    "Una escopeta puede ser peligrosa a corta distancia, pero no soluciona todos los enfrentamientos.",
    "No copies una clase sin probarla. Una configuración popular puede no encajar con tu estilo.",
    "La mejor arma es la que controlas bien y que sirve para el combate que estás buscando.",
    "Lleva un arma para tus enfrentamientos principales y piensa cómo vas a cubrir tus distancias débiles.",
    "Practicar el retroceso te ayudará más que cambiar de accesorio cada dos minutos."
]

CONSEJOS_WARZONE = [
    ("rotaciones", "Rotaciones: antes de salir, marca en el mapa el destino y una cobertura intermedia. Si el círculo te obliga a cruzar una zona abierta, rodea por el borde y evita quedar entre el gas y otro equipo."),
    ("rotaciones", "Rotaciones: al cerrar el círculo, prioriza llegar con tiempo a una posición defendible, no al centro exacto. Entra por una ruta con cobertura y guarda una salida por si otro equipo ocupa la posición."),
    ("rotaciones", "Rotaciones: mira el mapa tras cada combate y cada compra. Si el próximo cierre queda lejos, muévete antes de lootear; fija un límite de tiempo para no perder la rotación por una caja."),
    ("duelos", "Duelos: pelea desde cobertura que puedas abandonar. Asómate lo justo para disparar y cambia de ángulo después de que el rival te devuelva el fuego; repetir el mismo asomo facilita que te precisen."),
    ("duelos", "Duelos: si rompes placas pero no consigues derribo, no persigas automáticamente. Recarga, comunica el daño y espera a que tu equipo pueda cruzar ángulos contigo."),
    ("duelos", "Duelos: entra de uno en uno solo si tienes ventaja clara. Si tu escuadra está junta, acuerden un objetivo y disparen al mismo rival para convertir daño repartido en un derribo rápido."),
    ("escuadra", "Escuadra: usa llamadas de cuatro datos: ubicación, cantidad de rivales, cobertura y acción («dos en techo, detrás del muro; estoy rotando»). Evita llamadas vagas como «ahí» o hablar encima de quien está peleando."),
    ("escuadra", "Escuadra: después de un derribo, decide en voz alta entre presionar, asegurar la zona o replegarse. No todos deben correr a rematar si eso deja al equipo expuesto a un tercero."),
    ("escuadra", "Escuadra: si un compañero cae, primero corta la línea de tiro o fuerza al rival a cubrirse; luego revive. Designen a alguien para vigilar mientras otro revive, en vez de amontonarse."),
    ("economia", "Economía: acuerden una compra prioritaria antes de gastar. Mantengan dinero para una recompra o para levantar a un compañero; no compren placas o equipo individual si deja al equipo sin la compra acordada."),
    ("economia", "Economía: tras completar un contrato, comparen el dinero con el precio de la compra disponible en esa partida y asignen quién va a la estación. Así evitan llegar por separado o comprar duplicados."),
    ("equipamiento", "Equipamiento: evalúa el arma en el campo de tiro o en una partida privada, no solo por el daño máximo. Prueba el retroceso a la distancia que realmente pierdes duelos y cambia un accesorio cada vez para saber qué mejoró."),
    ("equipamiento", "Equipamiento: prepara un arma para tu distancia habitual y una secundaria que cubra su punto débil. Revisa la descripción y el campo de tiro después de cada actualización: alcance, retroceso y accesorios cambian."),
    ("audio", "Audio: prueba la mezcla con el volumen de efectos estable y reduce música/voz si tapa señales importantes. Hazlo en una partida tranquila antes de subir el volumen general; el audio y las opciones disponibles dependen del título."),
    ("practica", "Práctica: juega tres partidas centrándote solo en apuntar antes de asomarte. Después revisa una muerte y anota si falló la puntería, la cobertura o la información; cambia una sola cosa en la siguiente partida."),
    ("practica", "Práctica: en el campo de tiro, sigue un recorrido de objetivos a tu distancia típica y mide cuántos aciertas sin vaciar el cargador. Repite con una configuración distinta para comparar control real, no sensaciones."),
    ("resurgimiento", "Resurgimiento: si el temporizador del equipo está a punto de terminar, evita iniciar un duelo largo. Juega cobertura y conserva distancia de tus compañeros para no caer todos juntos; las reglas exactas varían según el modo y la temporada."),
    ("resurgimiento", "Resurgimiento: tras reaparecer, reúne información antes de aterrizar sobre un rival marcado. Comprueba mapa, compañeros y equipo cercano; caer solo sobre una escuadra suele convertir la reaparición en otra eliminación.")
]

TEMAS_CONSEJO = {
    "rotacion": "rotaciones", "rotaciones": "rotaciones", "circulo": "rotaciones",
    "duelo": "duelos", "duelos": "duelos", "combate": "duelos",
    "escuadra": "escuadra", "equipo": "escuadra", "comunicacion": "escuadra",
    "economia": "economia", "dinero": "economia", "compra": "economia",
    "equipamiento": "equipamiento", "clase": "equipamiento", "arma": "equipamiento",
    "audio": "audio", "sonido": "audio",
    "practica": "practica", "entrenamiento": "practica",
    "resurgimiento": "resurgimiento", "resurgence": "resurgimiento"
}

DATOS_COD = [
    "Dato CoD: la franquicia alterna entre distintos estudios, como Infinity Ward, Treyarch y Sledgehammer Games.",
    "Dato CoD: la saga incluye campañas, multijugador y modos cooperativos, según el título.",
    "Dato CoD: Call of Duty 4: Modern Warfare ayudó a consolidar la fórmula moderna de la franquicia.",
    "Dato CoD: Zombies se convirtió en una de las señas de identidad de varios juegos desarrollados por Treyarch.",
    "Dato CoD: Task Force 141 es una unidad ficticia central en la historia de Modern Warfare.",
    "Dato CoD: Soap MacTavish y Simon «Ghost» Riley son personajes diferentes; no confundas sus historias entre continuidades.",
    "Dato CoD: las versiones originales de Modern Warfare y las reinterpretaciones modernas no comparten todos los acontecimientos.",
    "Dato CoD: Warzone ha cambiado mapas, armas y mecánicas a lo largo de sus diferentes etapas.",
    "Dato CoD: los mapas multijugador pequeños suelen favorecer enfrentamientos rápidos, mientras que los grandes permiten otros ritmos.",
    "Dato CoD: las estadísticas de un arma no cuentan toda la historia; también importan el mapa, la distancia y el estilo del jugador.",
    "Dato CoD: algunos personajes y acontecimientos cambian entre la continuidad original y la reiniciada de Modern Warfare.",
    "Dato CoD: las misiones de campaña pueden combinar objetivos de combate, infiltración, defensa y sigilo.",
    "Dato CoD: las rachas de bajas y las rachas de puntos no son exactamente el mismo sistema.",
    "Dato CoD: el diseño de sonido puede ayudarte a reconocer recargas, disparos y movimientos cercanos.",
    "Dato CoD: no todas las armas que aparecen en campaña están disponibles de la misma forma en cada modo.",
    "Dato útil: el tiempo para abatir depende de cadencia, impactos, distancia, zonas de daño y versión del juego; comparar solo el daño por bala puede llevar a una clase peor.",
    "Dato útil: velocidad al apuntar y tiempo de salida del sprint son estadísticas distintas. Decide cuál te hace perder duelos y ajusta la clase para ese problema.",
    "Dato útil: en enfrentamientos de escuadra, el tamaño del cargador y el tiempo de recarga importan tanto como el daño; prueba si puedes terminar un duelo antes de quedar expuesto recargando.",
    "Dato útil: velocidad de bala y caída del proyectil afectan los disparos a distancia en los títulos que las simulan; verifica el arma en el campo de tiro a la distancia que juegas.",
    "Dato útil: una guía de clase sin fecha puede describir otra integración de Warzone. Comprueba el juego, la temporada y la fecha del parche antes de copiarla."
]

PREGUNTAS_QUIZ = {
    "facil": {
        "campana": [
            ("En Call of Duty 4: Modern Warfare, ¿qué misión se recuerda por la frase «All Ghillied Up»?", ["Una infiltración de Price y MacMillan en Prípiat", "El asalto al palacio de Al-Asad", "La defensa del puente en Estados Unidos", "La extracción de Soap en Siberia"], "A", "La misión sigue a Price y al capitán MacMillan durante una infiltración en Prípiat."),
            ("¿Quién es el protagonista jugable de la campaña de Black Ops (2010)?", ["Alex Mason", "Frank Woods", "Jason Hudson", "Viktor Reznov"], "A", "La campaña gira alrededor del agente Alex Mason y sus recuerdos."),
            ("¿Qué organización dirige el general Shepherd en Modern Warfare 2 (2009)?", ["Task Force 141", "Los Rangers", "La CIA", "Task Force 1"], "A", "Shepherd manda la Task Force 141 en la continuidad original de Modern Warfare 2."),
            ("En la campaña de Black Ops II, ¿quién lidera Cordis Die?", ["Raul Menendez", "David Mason", "Frank Woods", "Jonathan Irons"], "A", "Raul Menendez es el líder de Cordis Die y el antagonista principal."),
            ("¿Quién acompaña al joven Price en la misión «All Ghillied Up»?", ["Capitán MacMillan", "Soap MacTavish", "Gaz", "Nikolai"], "A", "El capitán MacMillan guía a Price durante la infiltración.")
        ],
        "multi": [
            ("En el modo clásico Buscar y Destruir, ¿qué ocurre normalmente al ser eliminado?", ["No reapareces durante esa ronda", "Reapareces en la base", "Reapareces tras 10 segundos", "Cambias automáticamente de equipo"], "A", "En las reglas clásicas, no hay reaparición durante la ronda; el equipo debe completar el objetivo o eliminar al rival."),
            ("En Dominio, ¿qué aporta mantener más banderas que el equipo rival?", ["Puntuación periódica para el equipo", "Más salud individual", "Un UAV automático permanente", "Munición ilimitada"], "A", "El control de objetivos genera puntuación; capturar y sostener es el propósito del modo."),
            ("En una partida por equipos, ¿qué información hace más útil un aviso de enemigo?", ["Ubicación y dirección, además de cuántos viste", "Solo decir «ahí»", "El nombre de tu arma", "Cuánto tiempo llevas jugando"], "A", "La ubicación, dirección y cantidad permiten que el equipo actúe sobre la llamada."),
            ("¿Qué ocurre con la racha de bajas al morir en la mayoría de los modos clásicos?", ["Se reinicia", "Se conserva para la siguiente vida", "Se transfiere al compañero", "Se convierte en puntos de objetivo"], "A", "En reglas tradicionales las bajas consecutivas terminan al morir, aunque algunos modos o rachas tengan reglas distintas."),
            ("¿Cuál es una ventaja real de controlar un punto de objetivo junto con el equipo?", ["Fuerza al rival a responder y puede generar puntuación", "Desbloquea todas las armas de inmediato", "Reduce el retroceso de todos", "Evita recibir daño"], "A", "Jugar el objetivo crea presión y puntuación, pero no concede ventajas mágicas de combate.")
        ],
        "warzone": [
            ("¿Qué es el Gulag en las versiones de Warzone que lo incluyen?", ["Una oportunidad de volver al combate al ganar un duelo", "Una estación para comprar armas", "Una zona segura permanente", "Un modo de Zombies"], "A", "En las versiones con Gulag, ganar el enfrentamiento puede devolver al jugador a la partida."),
            ("¿Para qué sirve una Buy Station/estación de suministros?", ["Comprar recursos o equipo con dinero de partida", "Cambiar el mapa", "Elegir el siguiente círculo", "Reanimar a todo el servidor"], "A", "Permite gastar el dinero de partida en artículos disponibles; el inventario cambia según el modo y la temporada."),
            ("¿Qué suele indicar el círculo de gas?", ["El área jugable se reduce con el tiempo", "La ubicación exacta de todos los rivales", "Dónde aparecerá el Gulag", "Qué arma es la más potente"], "A", "El gas limita el área segura y obliga a rotar."),
            ("En Resurgence, ¿qué condición suele permitir que un compañero reaparezca?", ["Que al menos un compañero siga vivo hasta terminar el temporizador", "Que el equipo tenga una racha de bajas", "Que se capture una bandera", "Que todos ganen el Gulag"], "A", "Resurgence usa reapariciones ligadas a la supervivencia de compañeros y a un temporizador; reglas concretas pueden variar."),
            ("¿Qué ventaja ofrece completar un contrato durante una partida?", ["Una recompensa del modo, como dinero o información", "Una victoria automática", "Un arma con estadísticas permanentes", "Eliminar el gas"], "A", "Los contratos recompensan objetivos de partida; la recompensa y los tipos disponibles dependen de la versión.")
        ]
    },
    "media": {
        "campana": [
            ("En Black Ops (2010), ¿qué revela la pregunta «The numbers, Mason»?", ["La importancia del condicionamiento y los recuerdos de Mason", "Que Mason dirige Cordis Die", "Que Woods es un agente soviético", "Que Reznov trabaja para la CIA"], "A", "La frase se relaciona con el interrogatorio y el condicionamiento de Mason, núcleo de la narración."),
            ("¿Qué decisión narrativa distingue a Black Ops II de muchas campañas anteriores?", ["Varias decisiones del jugador pueden cambiar personajes y desenlaces", "Toda la campaña transcurre en una sola misión", "No tiene protagonista", "Solo se juega en cooperativo"], "A", "Black Ops II incluye elecciones y misiones de Strike Force que pueden influir en resultados."),
            ("¿Quién es el antagonista principal de la campaña original de Modern Warfare 2?", ["General Shepherd", "Imran Zakhaev", "Vladimir Makarov", "Raul Menendez"], "A", "Shepherd traiciona a la Task Force 141 en la continuidad de 2009."),
            ("En Call of Duty 4, ¿qué papel cumple el capitán Price en «All Ghillied Up»?", ["Es el francotirador joven acompañado por MacMillan", "Dirige a los Rangers en Washington", "Comanda a los Marines en la campaña de Black Ops", "Persigue a Menendez en 2025"], "A", "La misión muestra una operación anterior de Price junto a MacMillan."),
            ("En la campaña de Black Ops II, ¿en qué dos periodos se desarrolla principalmente la historia?", ["1986–1989 y 2025", "1944 y 1961", "2003 y 2009", "2019 y 2022"], "A", "La historia alterna entre eventos de los años 80 y el conflicto futurista de 2025.")
        ],
        "multi": [
            ("En modos con rachas de puntos, ¿qué suele ayudar a progresar además de eliminar rivales?", ["Completar objetivos del modo", "Cambiar de operador", "Abrir el menú", "Recargar sin disparar"], "A", "Los sistemas de scorestreak pueden recompensar objetivos y apoyo además de bajas; la regla exacta depende del juego."),
            ("En Buscar y Destruir, ¿por qué es arriesgado que todo el equipo ataque por la misma ruta?", ["El rival puede concentrar defensa y obtener eliminaciones múltiples", "Hace que la bomba desaparezca", "Aumenta el tiempo de ronda", "Desactiva el minimapa"], "A", "Variar rutas y coordinar utilidad reduce la previsibilidad y evita regalar un único ángulo."),
            ("¿Qué describe mejor el control de retroceso en un arma automática?", ["Compensar el patrón mientras se mantiene el objetivo", "Aumentar la velocidad de recarga", "Cambiar el daño por disparo", "Hacer que el arma no tenga dispersión"], "A", "El control busca mantener los impactos sobre el objetivo; la curva depende del arma y del título."),
            ("¿Por qué conviene revisar el killcam o una repetición tras perder un duelo?", ["Permite distinguir mala posición, exposición o puntería", "Cambia el equilibrio del arma", "Devuelve munición", "Revela siempre al equipo completo"], "A", "Revisar el enfrentamiento ayuda a identificar una causa concreta en vez de cambiar accesorios al azar."),
            ("En mapas con tres rutas principales, ¿qué ventaja táctica suele ofrecer el diseño de tres carriles?", ["Leer y disputar rutas previsibles con conexiones entre ellas", "Impedir que los jugadores roten", "Eliminar los flancos", "Garantizar que todos los duelos sean iguales"], "A", "El diseño de tres carriles crea rutas y conexiones legibles, aunque cada mapa varíe.")
        ],
        "warzone": [
            ("¿Qué cambió con la integración de Black Ops Cold War en el Warzone original?", ["Se incorporaron armas y operadores de Cold War al ecosistema de Warzone", "Se eliminó el modo Battle Royale", "Se reemplazó el cliente de Modern Warfare por completo", "Se unificaron las campañas"], "A", "La integración conectó contenido de Cold War con Warzone, incluyendo armas y operadores, con ajustes de equilibrio."),
            ("¿Qué permitía la progresión cruzada del Warzone original entre títulos compatibles?", ["Compartir progreso vinculado a la cuenta Activision", "Transferir archivos de guardado de campaña sin conexión", "Conservar todos los objetos en cualquier juego futuro", "Compartir partidas guardadas de consola"], "A", "La progresión cruzada de los títulos integrados se vinculaba a la cuenta Activision; no implica que todo contenido pase a cualquier juego posterior."),
            ("¿Qué hacía diferente a Resurgence frente al Battle Royale tradicional?", ["Permitía reapariciones bajo condiciones del modo", "No tenía zona de peligro", "Solo se podía jugar en solitario", "No había escuadras"], "A", "Resurgence se basa en reapariciones condicionadas, lo que cambia el ritmo y el valor de mantenerse cerca del equipo."),
            ("¿Por qué una clase de Warzone de una temporada antigua puede dejar de funcionar igual?", ["Actualizaciones alteran balance, accesorios o integración de armas", "El mapa siempre elimina el retroceso", "Las partidas borran el nivel del arma", "El Gulag cambia el daño de todas las armas"], "A", "Parcheos y cambios de integración pueden alterar estadísticas y disponibilidad; conviene comprobar fecha y versión de una guía."),
            ("¿Qué objetivo tenía el evento que llevó a Verdansk '84 en el Warzone original?", ["Mostrar una versión de Verdansk ambientada en 1984 tras el evento de la bomba", "Incorporar Urzikstan como mapa de Zombies", "Reiniciar el progreso de Modern Warfare", "Convertir el mapa en una campaña cooperativa"], "A", "La actualización de Verdansk '84 siguió el evento nuclear de la temporada y trasladó el mapa a una versión de 1984.")
        ]
    },
    "dificil": {
        "campana": [
            ("En Black Ops II, ¿qué factor puede cambiar el desenlace de la historia?", ["Decisiones, supervivencia de personajes y misiones opcionales", "El nivel de dificultad únicamente", "El arma elegida en la primera misión", "El orden de selección de operadores"], "A", "Elecciones y resultados de Strike Force influyen en quién sobrevive y en el desenlace."),
            ("En Call of Duty 4, ¿qué ciudad aparece como escenario de la operación de «All Ghillied Up»?", ["Prípiat", "Stalingrado", "Verdansk", "Al Mazrah"], "A", "La infiltración ocurre en Prípiat, cerca de Chernóbil."),
            ("En la historia de Black Ops (2010), ¿quién interroga a Alex Mason?", ["Jason Hudson", "Frank Woods", "Viktor Reznov", "Joseph Bowman"], "A", "Hudson dirige el interrogatorio mientras Mason reconstruye recuerdos y códigos."),
            ("¿Qué acción de Shepherd provoca la ruptura definitiva con la Task Force 141 en Modern Warfare 2 (2009)?", ["Traiciona a Ghost y Roach tras recuperar el DSM", "Entrega a Makarov a Price", "Deserta a la CIA", "Destruye la estación espacial"], "A", "Shepherd mata a Ghost y Roach después de que recuperan el DSM en «Loose Ends»."),
            ("En Black Ops II, ¿quién es el padre de David Mason?", ["Alex Mason", "Frank Woods", "Jason Hudson", "Raul Menendez"], "A", "David «Section» Mason es hijo de Alex Mason.")
        ],
        "multi": [
            ("¿Qué consecuencia táctica tiene reaparecer cerca de un punto disputado en Dominio?", ["Los patrones de aparición pueden cambiar con control y posiciones; mantener juntos a los rivales puede alterar dónde reaparecen", "Apareces siempre detrás del rival", "El punto deja de puntuar", "Las bajas no cuentan"], "A", "Los sistemas de aparición consideran estados y ubicaciones; evitar agruparse con rivales ayuda a no ceder apariciones peligrosas."),
            ("En Buscar y Destruir, ¿por qué una ventaja numérica no siempre significa que debas perseguir?", ["El equipo con ventaja puede jugar el tiempo y obligar al rival a exponerse", "La bomba explota al instante", "La ronda se reinicia al conseguir una baja", "Perseguir resta puntos"], "A", "Con ventaja, proteger líneas y objetivo puede ser más seguro que regalar duelos aislados."),
            ("¿Qué permite evaluar mejor una prueba de arma controlada en el campo de tiro?", ["Comparar retroceso y tiempo para abatir a distintas distancias con el mismo blanco y condiciones", "Conocer el meta de todas las partidas", "Predecir el siguiente parche", "Medir la conexión de todos los jugadores"], "A", "Una comparación repetible a distancias definidas permite medir cambios concretos; no sustituye al contexto de partida."),
            ("¿Por qué cambiar varios accesorios a la vez dificulta optimizar un arma?", ["No puedes atribuir la mejora o empeoramiento a un cambio concreto", "El juego bloquea la clase", "Los accesorios se anulan siempre", "El daño se vuelve aleatorio"], "A", "Cambiar una variable por vez permite identificar qué ajuste impactó el control, movilidad o alcance."),
            ("¿Qué es una «trade» en un enfrentamiento de equipo?", ["Eliminar rápidamente al rival que acaba de derribar a un compañero", "Cambiar un arma por dinero", "Intercambiar puntos de objetivo", "Cancelar una racha"], "A", "Una trade convierte una baja aliada en una respuesta inmediata, reduciendo la ventaja numérica del rival.")
        ],
        "warzone": [
            ("¿Qué títulos se integraron con el Warzone original antes de su cierre?", ["Modern Warfare (2019), Black Ops Cold War y Vanguard", "Modern Warfare II (2009), Ghosts y WWII", "Black Ops II, Infinite Warfare y Advanced Warfare", "Modern Warfare III (2011), WWII y Black Ops 4"], "A", "El Warzone original integró contenido de Modern Warfare (2019), Black Ops Cold War y Vanguard."),
            ("¿Qué advertencia es correcta al comparar progresión del Warzone original con una versión posterior?", ["La progresión y el inventario no garantizan transferencia entre ecosistemas distintos", "Todo objeto comprado se transfiere siempre", "La cuenta Activision comparte el rango con cualquier juego", "El progreso de campaña se convierte en XP de Warzone"], "A", "La progresión cruzada funcionaba dentro de los títulos integrados compatibles; no prometía conservar objetos en ecosistemas posteriores."),
            ("En Resurgence, ¿qué efecto tiene que todo el equipo caiga a la vez?", ["Se pierde la condición para que los compañeros reaparezcan y puede terminar la partida", "El temporizador se reinicia para todos", "El equipo obtiene una compra gratuita", "El círculo deja de cerrarse"], "A", "La supervivencia de al menos un compañero suele ser clave para permitir reapariciones mientras el temporizador está activo."),
            ("¿Por qué conviene identificar qué versión de Warzone cubre una guía antes de copiar una clase?", ["Mapas, armas disponibles, accesorios y balance cambian entre integraciones y temporadas", "El nombre del creador cambia el daño", "Las clases solo funcionan en solitario", "El nivel del jugador determina la precisión"], "A", "Una recomendación puede pertenecer a otro balance o conjunto de armas y no ser reproducible en la versión actual."),
            ("En el Warzone original, ¿qué relación tuvo Verdansk '84 con la historia de temporada?", ["Fue una versión del mapa presentada tras el evento nuclear y ambientada en 1984", "Fue el mapa de lanzamiento de Black Ops II", "Sustituyó al Gulag por Zombies", "Fue una misión de campaña de Vanguard"], "A", "El evento de la bomba dio paso a la versión de Verdansk ambientada en 1984.")
        ]
    }
}

QUIZ_CATEGORIAS = {
    "campana": "Campaña",
    "multi": "Multijugador",
    "warzone": "Warzone"
}
QUIZ_DIFICULTADES = {
    "facil": "Fácil",
    "media": "Media",
    "dificil": "Difícil"
}
TIEMPO_LIMITE_QUIZ = 600
PREGUNTAS_POR_QUIZ = 5
quizzes_activos = {}

PREGUNTAS_SOAP = [
    "Pregunta táctica: ¿cuál es tu Call of Duty favorito y por qué?",
    "A ver, soldado: ¿prefieres jugar agresivo o controlar la zona con paciencia?",
    "Necesito una respuesta seria: ¿Ghost, Price o Gaz? ¿Quién es tu favorito?",
    "¿Qué mapa de Call of Duty te sabes de memoria?",
    "Pregunta importante: ¿campaña, multijugador, Zombies o Warzone?",
    "¿Cuál ha sido tu mejor partida de Warzone? Quiero escuchar ese informe.",
    "Si pudieras elegir una misión de la saga para jugar de nuevo por primera vez, ¿cuál sería?",
    "¿Qué arma de CoD te gusta más, sin contar las que están rotas en el meta?",
    "¿Qué villano de Call of Duty te parece más memorable?",
    "¿Eres de los que aterrizan en el lugar más concurrido o de los que prefieren preparar la partida?",
    "¿Qué juego de Modern Warfare te gusta más: la trilogía original o la moderna?",
    "¿Qué modo de juego debería regresar en una próxima entrega?",
    "Pregunta de la 141: ¿prefieres a un líder experimentado como Price o a un compañero impredecible como yo?",
    "¿Qué misión de campaña te dejó más impresionado?",
    "¿Qué mapa borrarías de la historia de CoD y cuál recuperarías?"
]

def normalizar(texto):
    sin_acentos = unicodedata.normalize("NFD", texto.casefold())
    return "".join(
        caracter
        for caracter in sin_acentos
        if unicodedata.category(caracter) != "Mn"
    ).strip()


def normalizar_quiz(texto):
    return normalizar(texto)


def resolver_respuesta_quiz(respuesta, opciones):
    respuesta = normalizar_quiz(respuesta)
    letra_texto = respuesta.rstrip(").").strip().upper()
    if letra_texto in {"A", "B", "C", "D"}:
        return letra_texto

    opcion_texto = respuesta
    if len(respuesta) > 2 and respuesta[0] in "abcd" and respuesta[1:3] in (") ", ". "):
        opcion_texto = respuesta[2:].strip()

    return next(
        (
            candidata
            for candidata, opcion in zip("ABCD", opciones)
            if normalizar_quiz(opcion) == opcion_texto
        ),
        None
    )


def elegir(lista):
    return random.choice(lista)


# =========================================================
# RESPUESTAS A PREGUNTAS SOBRE SOAP
# =========================================================

RESPUESTAS_GUSTOS = {
    "favorito": [
        "Difícil elección. Price tiene mi respeto, Ghost es un compañero excelente y Gaz es muy fiable. La 141 funciona como equipo.",
        "Si me obligas a escoger, diría que Price por su liderazgo. Pero no le cuentes que he dicho algo amable.",
        "No voy a elegir a uno para dejar mal a los demás. Cada uno tiene su lugar en la 141."
    ],
    "arma": [
        "Depende de la misión, soldado. Quiero un arma fiable, que pueda controlar y adecuada a la distancia del combate.",
        "No tengo una única respuesta para todas las situaciones. Un buen operador adapta su equipamiento al objetivo.",
        "La herramienta importa, pero saber cuándo usarla importa más."
    ],
    "juego": [
        "Tengo debilidad por Modern Warfare. Hay recuerdos de misiones que no se olvidan fácilmente.",
        "La saga tiene varias etapas interesantes. ¿La trilogía original o la moderna? Esa sí que es una discusión larga.",
        "No todos los juegos brillan en lo mismo. Algunos destacan por su campaña y otros por sus modos multijugador."
    ],
    "ghost": [
        "Ghost es un compañero de confianza. Aunque sospecho que practica esa mirada seria frente al espejo.",
        "Es un buen soldado. No esperes que te lo diga delante de él.",
        "Ghost y yo tenemos estilos distintos. Por eso funcionamos tan bien juntos."
    ],
    "price": [
        "El capitán Price sabe dirigir una operación. También sabe encontrar trabajo extra para todos.",
        "Price tiene mi respeto. Si te da una orden, normalmente hay una razón detrás.",
        "Es un gran líder. Pero si pregunta quién rompió algo, yo no he visto nada."
    ],
    "gaz": [
        "Gaz es fiable y sabe mantener la cabeza fría. Eso vale mucho en una operación.",
        "Gaz aporta equilibrio al equipo. No se lo digas demasiado alto o se acostumbrará a los elogios.",
        "Un compañero sólido. Siempre quieres a alguien así cubriéndote la espalda."
    ],
    "comida": [
        "Después de una misión larga, algo caliente y abundante. No soy precisamente exigente en ese momento.",
        "Cualquier comida sabe mejor cuando has terminado el trabajo y todos han vuelto.",
        "Lo que haya disponible, siempre que no tenga sabor a ración de emergencia."
    ],
    "musica": [
        "Algo que me mantenga despierto durante una guardia larga. Price probablemente me quitaría los auriculares.",
        "Depende del día. A veces necesitas energía y otras veces solo un poco de calma.",
        "No pienso revelar mi lista de reproducción a toda la 141. Tengo una reputación que mantener."
    ]
}


def responder_gustos(texto):
    t = normalizar(texto)

    if any(p in t for p in ["ghost", "fantasma"]):
        return elegir(RESPUESTAS_GUSTOS["ghost"])

    if "price" in t or "capitan" in t or "capitán" in t:
        return elegir(RESPUESTAS_GUSTOS["price"])

    if "gaz" in t:
        return elegir(RESPUESTAS_GUSTOS["gaz"])

    if any(p in t for p in ["arma favorita", "arma preferida", "arma te gusta"]):
        return elegir(RESPUESTAS_GUSTOS["arma"])

    if any(p in t for p in ["call of duty favorito", "cod favorito", "juego favorito", "juego prefieres"]):
        return elegir(RESPUESTAS_GUSTOS["juego"])

    if any(p in t for p in ["comida favorita", "qué comes", "que comes"]):
        return elegir(RESPUESTAS_GUSTOS["comida"])

    if any(p in t for p in ["música", "musica", "canción", "cancion"]):
        return elegir(RESPUESTAS_GUSTOS["musica"])

    if any(p in t for p in ["integrante favorito", "miembro favorito", "mejor integrante", "mejor miembro", "quien es tu favorito", "quién es tu favorito"]):
        return elegir(RESPUESTAS_GUSTOS["favorito"])

    if any(p in t for p in ["qué te gusta", "que te gusta", "tus gustos"]):
        return elegir(GUSTOS)

    return None


# =========================================================
# COMANDOS GENERALES
# =========================================================

@bot.event
async def on_ready():
    logger.info("Soap conectado como %s", bot.user)
    if not charla_espontanea.is_running():
        charla_espontanea.start()
    if not mantenimiento_memoria.is_running():
        mantenimiento_memoria.start()
    instalar_senales_cierre()


@tasks.loop(minutes=5)
async def mantenimiento_memoria():
    ahora = time.time()
    expiradas = [
        clave
        for clave, (_, actualizado) in contexto_conversacion.items()
        if ahora - actualizado > TIEMPO_CONTEXTO_CONVERSACION
    ]
    for clave in expiradas:
        contexto_conversacion.pop(clave, None)


@mantenimiento_memoria.before_loop
async def antes_de_mantenimiento_memoria():
    await bot.wait_until_ready()


async def apagar_bot(motivo):
    global cerrando_bot
    if cerrando_bot:
        return
    cerrando_bot = True
    for tarea in (charla_espontanea, mantenimiento_memoria):
        if tarea.is_running():
            tarea.cancel()

    despedida = (
        "Soap fuera de servicio por mantenimiento. Borro mi memoria temporal para empezar "
        "fresco la próxima vez. Cuídense, equipo. 🫡"
    )
    canales_recientes = sorted(
        (
            (canal_id, ultima_actividad)
            for canal_id, ultima_actividad in ultimo_canal_activo.items()
            if time.time() - ultima_actividad < 60 * 60
        ),
        key=lambda item: item[1],
        reverse=True
    )
    despedida_enviada = False

    for canal_id, _ in canales_recientes:
        canal = bot.get_channel(canal_id)
        if canal is None:
            continue
        try:
            await canal.send(despedida)
            despedida_enviada = True
            break
        except (discord.Forbidden, discord.HTTPException) as error:
            logger.warning(
                "No pude enviar la despedida de Soap al canal %s: %s",
                canal_id,
                error
            )

    if not despedida_enviada:
        logger.warning("No había un canal reciente disponible para despedir a Soap.")

    contexto_conversacion.clear()
    logger.info("Memoria temporal borrada; Soap se está cerrando (%s).", motivo)
    await bot.close()


def instalar_senales_cierre():
    global senales_cierre_instaladas
    if senales_cierre_instaladas:
        return

    loop = asyncio.get_running_loop()
    for senal in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(
                senal,
                lambda senal=senal: asyncio.create_task(apagar_bot(senal.name))
            )
        except (NotImplementedError, RuntimeError) as error:
            logger.warning("No pude instalar el cierre limpio para %s: %s", senal.name, error)
    senales_cierre_instaladas = True


REACCIONES_COMANDOS = {
    "ayuda": "📖",
    "hola": "👋",
    "soap": "💬",
    "broma": "😂",
    "gustos": "☕",
    "pregunta": "🤔",
    "141": "🫡",
    "consejo": "🎯",
    "consejos": "🎯",
    "dato": "📋",
    "arma": "🔫",
    "clase": "🧰",
    "rol": "🎭",
    "kiss": "💋",
    "kill": "⚔️",
    "preñar": "🍼",
    "cod": "📰",
    "warzone": "🎮",
    "kesto": "🎥",
    "novedades": "🛰️",
    "quiz": "🎮",
    "practica": "🎯",
    "llamada": "📢",
    "estado": "📡",
    "limpiar": "🧹",
    "kick": "👢",
    "ban": "🔨"
}


@bot.event
async def on_command_completion(ctx):
    emoji = REACCIONES_COMANDOS.get(ctx.command.name)

    if emoji is None:
        return

    try:
        await ctx.message.add_reaction(emoji)
    except (discord.Forbidden, discord.HTTPException) as error:
        logger.warning("No pude reaccionar al comando !%s: %s", ctx.command.name, error)


def tipo_reaccion_estado(respuesta):
    texto = normalizar(respuesta)

    if any(palabra in texto for palabra in ("mas o menos", "no estoy seguro", "podria ser")):
        return "mas_o_menos"

    if any(palabra in texto for palabra in ("no me gusta", "no aguanto", "odio", "no quiero")):
        return "mal"

    if any(palabra in texto for palabra in ("me gusta", "preferiblemente", "prefiero", "todo tranquilo")):
        return "bien"

    return None


async def enviar_respuesta(ctx, respuesta):
    tipo_reaccion = tipo_reaccion_estado(respuesta)
    imagen = None

    if tipo_reaccion:
        imagen = next(
            (
                DIRECTORIO_REACCIONES / f"{tipo_reaccion}{extension}"
                for extension in (".png", ".jpg", ".jpeg")
                if (DIRECTORIO_REACCIONES / f"{tipo_reaccion}{extension}").is_file()
            ),
            None
        )

    if imagen:
        await ctx.send(respuesta, file=discord.File(imagen))
        return

    await ctx.send(respuesta)


@bot.command(name="ayuda")
async def ayuda(ctx):
    embed = discord.Embed(
        title="🫡 Manual de campo de Soap",
        description="Comandos disponibles para la Task Force 141.",
        color=discord.Color.dark_green()
    )
    if ctx.bot.user and ctx.bot.user.display_avatar:
        embed.set_thumbnail(url=ctx.bot.user.display_avatar.url)
    embed.add_field(
        name="Conversación",
        value=(
            "`!soap [mensaje]` — Conversa conmigo; recuerdo el tema 10 min (solo en memoria)\n"
            "`!gustos` — Mis preferencias y opiniones\n"
            "`!pregunta` — Pregunta aleatoria para el equipo\n"
            "`!141` — Mi opinión sobre el equipo\n"
            "`!broma` — Humor militar de calidad cuestionable"
        ),
        inline=False
    )
    embed.add_field(
        name="Call of Duty",
        value=(
            "`!consejo` — Consejo aleatorio de Warzone\n"
            "`!consejo duelos` — Consejo de un tema concreto\n"
            "`!consejos [tema]` — Hasta tres consejos del mismo tema\n"
            "`!dato` — Curiosidad de CoD\n"
            "`!arma` — Consejo sobre armas\n"
            "`!clase` — Loadouts y meta de Warzone\n"
            "`!quiz [categoría] [dificultad]` — Quiz de campaña, multi o Warzone\n"
            "`!practica` — Rutina corta para mejorar\n"
            "`!warzone` — Enlace de Warzone\n"
            "`!cod` — Enlace a las novedades oficiales\n"
            "`!novedades` — Últimas noticias disponibles\n"
            "`!kesto` — Recomendación de contenido de Kesto"
        ),
        inline=False
    )
    embed.add_field(
        name="Servidor",
        value=(
            "`!hola` — Saludo\n"
            "`!limpiar 10` — Borra mensajes (moderadores)\n"
            "`!kick @usuario motivo` — Expulsa (moderadores)\n"
            "`!ban @usuario motivo` — Banea (moderadores)\n"
            "`!llamada` — Plantilla de comunicación para la escuadra\n"
            "`!estado` — Latencia y tiempo activa Soap\n"
            "`!rol` — Acciones de roleplay de broma (requieren confirmación)\n"
            "`!kiss @persona`, `!kill @persona`, `!preñar @persona`"
        ),
        inline=False
    )
    embed.set_footer(text="Task Force 141 | Mantengan la cabeza fría.")
    await ctx.send(embed=embed)


@bot.command(name="hola")
async def hola(ctx):
    await ctx.send(elegir(SALUDOS))


@bot.command(name="rol")
async def rol(ctx):
    await ctx.send(
        "**Acciones de roleplay (solo broma):** `!kiss @persona`, "
        "`!kill @persona` o `!preñar @persona`. La persona mencionada debe "
        "aceptar con ✅; puede rechazar con ❌. No se puede elegir al bot ni a ti mismo."
    )


async def confirmar_accion_rol(ctx, objetivo):
    pregunta = await ctx.send(
        f"{objetivo.mention}, {ctx.author.display_name} quiere iniciar una acción "
        "de roleplay de broma contigo. Reacciona con ✅ para aceptar o ❌ para rechazar."
    )
    try:
        await pregunta.add_reaction("✅")
        await pregunta.add_reaction("❌")
    except (discord.Forbidden, discord.HTTPException) as error:
        logger.warning("No pude solicitar confirmación para el roleplay: %s", error)
        await ctx.send("No puedo registrar la confirmación; la acción queda cancelada.")
        return False

    def reaccion_valida(reaccion, usuario):
        return (
            usuario.id == objetivo.id
            and reaccion.message.id == pregunta.id
            and str(reaccion.emoji) in {"✅", "❌"}
        )

    try:
        reaccion, _ = await bot.wait_for(
            "reaction_add",
            timeout=60,
            check=reaccion_valida
        )
    except asyncio.TimeoutError:
        await ctx.send("No hubo respuesta en un minuto; acción cancelada.")
        return False

    if str(reaccion.emoji) != "✅":
        await ctx.send("Acción rechazada. No se publicó el roleplay.")
        return False

    return True


async def enviar_accion_rol(ctx, objetivo, texto, archivo, titulo):
    if objetivo.bot or objetivo.id == ctx.author.id:
        await ctx.send("Elige a otra persona del servidor; los bots y tú mismo no cuentan.")
        return

    if not await confirmar_accion_rol(ctx, objetivo):
        return

    ruta = DIRECTORIO_ASSETS_ROL / archivo
    if not ruta.is_file():
        logger.error("No se encontró el recurso visual de roleplay: %s", ruta)
        await ctx.send("No encuentro la imagen de esta acción; no la publicaré sin ella.")
        return

    embed = discord.Embed(
        title=titulo,
        description=texto,
        color=discord.Color.dark_green()
    )
    embed.set_image(url=f"attachment://{archivo}")
    await ctx.send(
        content=f"{ctx.author.mention} · {objetivo.mention}",
        embed=embed,
        file=discord.File(ruta, filename=archivo),
        allowed_mentions=discord.AllowedMentions.none()
    )


@bot.command(name="kiss")
async def kiss(ctx, objetivo: discord.Member):
    await enviar_accion_rol(
        ctx,
        objetivo,
        f"{ctx.author.display_name} le da un beso pequeño en la mejilla a "
        f"{objetivo.display_name}. Roleplay de broma, con permiso 💛",
        "kiss.webp",
        "💋 Beso de anime"
    )


@bot.command(name="kill")
async def kill(ctx, objetivo: discord.Member):
    await enviar_accion_rol(
        ctx,
        objetivo,
        f"{ctx.author.display_name} vence a {objetivo.display_name} en un duelo "
        "de anime completamente ficticio. Sin daño real, solo efectos dramáticos ⚔️",
        "fight.jpeg",
        "⚔️ Duelo de anime"
    )


@bot.command(name="preñar")
async def prenar(ctx, objetivo: discord.Member):
    await enviar_accion_rol(
        ctx,
        objetivo,
        f"{ctx.author.display_name} le deja a {objetivo.display_name} una "
        "sorpresa de nueve meses en esta broma absurda del server 🍼",
        "pregnancy_test.jpeg",
        "🍼 Plot twist de nueve meses"
    )


@bot.command(name="soap")
async def soap(ctx, *, texto=None):
    if texto:
        clave = (ctx.channel.id, ctx.author.id)
        tema_previo = obtener_contexto_conversacion(clave)
        respuesta, tema = responder_conversacion(texto, tema_previo)
        guardar_contexto_conversacion(clave, tema)
        await ctx.send(respuesta)
        return

    await ctx.send(elegir(BROMAS + COMENTARIOS + GUSTOS))


@bot.command(name="broma")
async def broma(ctx):
    await ctx.send(elegir(BROMAS))


@bot.command(name="gustos")
async def gustos(ctx):
    await enviar_respuesta(ctx, elegir(GUSTOS))


@bot.command(name="pregunta")
async def pregunta(ctx):
    await ctx.send(elegir(PREGUNTAS_SOAP))


@bot.command(name="141")
async def opinion_141(ctx):
    await ctx.send(elegir(OPINIONES_141))


@bot.command(name="consejo")
async def consejo(ctx, *, tema=None):
    if not tema:
        _, texto = elegir(CONSEJOS_WARZONE)
        await ctx.send(f"🎯 **Informe táctico:** {texto}\n\nUsa `!consejo rotaciones`, `duelos`, `escuadra`, `economia`, `equipamiento`, `audio`, `practica` o `resurgimiento` para elegir tema.")
        return

    tema_normalizado = normalizar_quiz(tema)
    tema_encontrado = next(
        (clave for alias, clave in TEMAS_CONSEJO.items() if alias in tema_normalizado),
        None
    )
    consejos_tema = [texto for categoria, texto in CONSEJOS_WARZONE if categoria == tema_encontrado]

    if not consejos_tema:
        await ctx.send("No reconozco ese tema. Prueba `rotaciones`, `duelos`, `escuadra`, `economia`, `equipamiento`, `audio`, `practica` o `resurgimiento`.")
        return

    await ctx.send(f"🎯 **Consejo de {tema_encontrado}:** {elegir(consejos_tema)}")


@bot.command(name="consejos")
async def consejos(ctx, *, tema=None):
    if tema:
        tema_normalizado = normalizar_quiz(tema)
        tema_encontrado = next(
            (clave for alias, clave in TEMAS_CONSEJO.items() if alias in tema_normalizado),
            None
        )
        opciones = [texto for categoria, texto in CONSEJOS_WARZONE if categoria == tema_encontrado]
        if not opciones:
            await ctx.send("No reconozco ese tema. Usa `!consejo` para ver las categorías.")
            return
        seleccion = random.sample(opciones, k=min(3, len(opciones)))
        titulo = f"**Consejos de {tema_encontrado}:**"
    else:
        seleccion = [texto for _, texto in random.sample(CONSEJOS_WARZONE, k=3)]
        titulo = "**Tres consejos de Soap:**"
    await ctx.send(titulo + "\n\n" + "\n\n".join(f"• {texto}" for texto in seleccion))


@bot.command(name="llamada")
async def llamada(ctx):
    await ctx.send(
        "**Plantilla de llamada táctica:**\n"
        "`[cantidad] + [ubicación/dirección] + [cobertura] + [acción]`\n"
        "Ejemplo: «Dos en el techo al norte, detrás de la antena; voy a rodear "
        "por el edificio. No crucen todavía».\n"
        "Actualiza la llamada cuando el rival se mueva o cambie la situación."
    )


@bot.command(name="estado")
async def estado(ctx):
    segundos = max(0, int(time.time() - inicio_bot))
    horas, resto = divmod(segundos, 3600)
    minutos, segundos = divmod(resto, 60)
    embed = discord.Embed(
        title="📡 Estado de Soap",
        color=discord.Color.dark_green()
    )
    embed.add_field(name="Conexión", value=f"{round(bot.latency * 1000)} ms", inline=True)
    embed.add_field(name="Activo", value=f"{horas} h {minutos} min {segundos} s", inline=True)
    embed.add_field(name="Servidor", value=ctx.guild.name if ctx.guild else "Mensaje directo", inline=True)
    await ctx.send(embed=embed)


def categoria_quiz(texto):
    texto = normalizar_quiz(texto)
    palabras = set(texto.split())
    if palabras.intersection({"warzone", "wz"}):
        return "warzone"
    if palabras.intersection({"campana", "historia", "singleplayer"}) or "un jugador" in texto:
        return "campana"
    if palabras.intersection({"multijugador", "multi", "mp"}):
        return "multi"
    return None


def dificultad_quiz(texto):
    palabras = set(normalizar_quiz(texto).split())
    if palabras.intersection({"facil", "faciles", "easy"}):
        return "facil"
    if palabras.intersection({"media", "medio", "normal", "intermedia", "intermedio"}):
        return "media"
    if palabras.intersection({"dificil", "dificiles", "hard"}):
        return "dificil"
    return None


async def enviar_pregunta_quiz(canal, quiz):
    numero = quiz["indice"] + 1
    categoria, pregunta, opciones, _, _ = quiz["preguntas"][quiz["indice"]]
    embed = discord.Embed(
        title=f"🎮 Quiz CoD · {QUIZ_DIFICULTADES[quiz['dificultad']]}",
        description=pregunta,
        color=discord.Color.dark_green()
    )
    embed.add_field(
        name=f"{QUIZ_CATEGORIAS[categoria]} · Pregunta {numero}/{PREGUNTAS_POR_QUIZ}",
        value="\n".join(f"**{letra})** {texto}" for letra, texto in zip("ABCD", opciones)),
        inline=False
    )
    embed.set_footer(text="Responde A, B, C o D (sin !), o escribe la opción completa.")
    await canal.send(embed=embed)


async def iniciar_quiz(canal, clave, dificultad, categoria=None):
    categorias = [categoria] if categoria else list(QUIZ_CATEGORIAS)
    pool = [
        (nombre_categoria, *pregunta)
        for nombre_categoria in categorias
        for pregunta in PREGUNTAS_QUIZ[dificultad][nombre_categoria]
    ]
    preguntas = random.sample(pool, k=min(PREGUNTAS_POR_QUIZ, len(pool)))
    quizzes_activos[clave] = {
        "dificultad": dificultad,
        "preguntas": preguntas,
        "indice": 0,
        "puntos": 0,
        "actualizado": time.time()
    }
    await enviar_pregunta_quiz(canal, quizzes_activos[clave])


async def procesar_mensaje_quiz(message):
    clave = (message.channel.id, message.author.id)
    quiz = quizzes_activos.get(clave)
    if quiz is None:
        return False

    if time.time() - quiz["actualizado"] > TIEMPO_LIMITE_QUIZ:
        quizzes_activos.pop(clave, None)
        await message.channel.send(
            f"{message.author.mention}, el quiz expiró por inactividad. "
            "Inicia otro con `!quiz`."
        )
        return True

    respuesta = normalizar_quiz(message.content)
    if quiz["dificultad"] is None:
        dificultad = dificultad_quiz(respuesta)
        if dificultad is None:
            return False
        categoria = quiz["categoria"]
        await iniciar_quiz(message.channel, clave, dificultad, categoria)
        return True

    _, _, opciones, correcta, explicacion = quiz["preguntas"][quiz["indice"]]
    letra = resolver_respuesta_quiz(respuesta, opciones)
    if letra not in {"A", "B", "C", "D"}:
        return False

    acierto = letra == correcta
    try:
        await message.add_reaction("✅" if acierto else "❌")
    except (discord.Forbidden, discord.HTTPException) as error:
        logger.warning("No pude reaccionar a la respuesta del quiz: %s", error)

    if acierto:
        quiz["puntos"] += 1
        resultado = f"✅ Correcto. {explicacion}"
    else:
        texto_correcto = opciones[ord(correcta) - ord("A")]
        resultado = f"❌ No esta vez: **{correcta}) {texto_correcto}**. {explicacion}"

    quiz["indice"] += 1
    quiz["actualizado"] = time.time()
    if quiz["indice"] >= len(quiz["preguntas"]):
        puntos = quiz["puntos"]
        quizzes_activos.pop(clave, None)
        cierre = (
            "Cinco de cinco. Price te dejaría elegir el punto de inserción; no se lo cuentes."
            if puntos == len(quiz["preguntas"])
            else "Buen informe. Repasa las que fallaron y vuelves a la carga."
            if puntos >= 3
            else "A Price no le enseñes ese resultado. Repasa el informe y prueba otra vez."
        )
        await message.channel.send(
            f"{resultado}\n\n**Quiz terminado:** {message.author.mention} "
            f"obtuvo **{puntos}/{len(quiz['preguntas'])}**. {cierre}"
        )
        return True

    await message.channel.send(resultado)
    await enviar_pregunta_quiz(message.channel, quiz)
    return True


@bot.command(name="quiz")
async def quiz(ctx, *, opcion=None):
    clave = (ctx.channel.id, ctx.author.id)
    actual = quizzes_activos.get(clave)
    texto = normalizar_quiz(opcion or "")

    if texto in ("cancelar", "terminar"):
        if quizzes_activos.pop(clave, None) is None:
            await ctx.send("No tienes un quiz activo.")
        else:
            await ctx.send("Quiz cancelado. Cuando quieras, iniciamos otro.")
        return

    if actual and time.time() - actual["actualizado"] <= TIEMPO_LIMITE_QUIZ:
        await ctx.send(
            "Ya tienes un quiz en curso. Responde **A**, **B**, **C** o **D**, "
            "o usa `!quiz cancelar`."
        )
        return
    if actual:
        quizzes_activos.pop(clave, None)

    categoria = categoria_quiz(texto) if texto else None
    dificultad = dificultad_quiz(texto) if texto else None
    if texto and categoria is None and dificultad is None:
        await ctx.send(
            "Indica `campaña`, `multijugador` o `warzone`, y opcionalmente "
            "`fácil`, `media` o `difícil`. Ejemplo: `!quiz warzone difícil`."
        )
        return

    if categoria and dificultad:
        await iniciar_quiz(ctx.channel, clave, dificultad, categoria)
        return

    quizzes_activos[clave] = {
        "categoria": categoria,
        "dificultad": None,
        "actualizado": time.time()
    }
    if categoria:
        await ctx.send(
            f"Quiz de **{QUIZ_CATEGORIAS[categoria]}**. Elige la dificultad: "
            "**fácil**, **media** o **difícil** (sin `!`)."
        )
    elif dificultad:
        await iniciar_quiz(ctx.channel, clave, dificultad)
    else:
        await ctx.send(
            "Iniciemos el informe: escribe **fácil**, **media** o **difícil**. "
            "Puedes limitarlo con `!quiz campaña`, `!quiz multijugador` o "
            "`!quiz warzone`; también puedes escribir, por ejemplo, "
            "`!quiz warzone difícil`. Son cinco preguntas. Usa `!quiz cancelar` para salir."
        )


@bot.command(name="practica")
async def practica(ctx):
    embed = discord.Embed(
        title="🎯 Rutina de práctica · 15 minutos",
        description="Una rutina corta para medir progreso sin cambiar cinco ajustes a la vez.",
        color=discord.Color.dark_green()
    )
    embed.add_field(
        name="1. Calentamiento · 5 min",
        value="En el campo de tiro o un modo de práctica, sigue objetivos en movimiento y dispara en ráfagas controladas. Mantén la sensibilidad actual.",
        inline=False
    )
    embed.add_field(
        name="2. Combate · 5 min",
        value="Practica entrar y salir de cobertura, apuntar antes del asomo y cambiar de ángulo tras recibir fuego. No persigas un derribo sin cobertura.",
        inline=False
    )
    embed.add_field(
        name="3. Revisión · 5 min",
        value="Revisa una muerte: ¿falló puntería, información o posición? Anota una causa y trabaja solo esa en la siguiente partida.",
        inline=False
    )
    embed.set_footer(text="El campo de tiro y las opciones disponibles dependen del título.")
    await ctx.send(embed=embed)


@bot.command(name="dato")
async def dato(ctx):
    await ctx.send(elegir(DATOS_COD))


@bot.command(name="arma")
async def arma(ctx):
    await ctx.send(elegir(ARMAS))


@bot.command(name="clase")
async def clase(ctx):
    embed = discord.Embed(
        title="🧰 Loadouts y meta de Warzone",
        description=(
            "Consulta los loadouts y las armas populares en WZStats. "
            "Comprueba la fecha de actualización antes de copiar una clase: "
            "los parches pueden cambiar el meta."
        ),
        color=discord.Color.dark_green(),
        url=WARZONE_META_URL
    )
    embed.add_field(
        name="Contexto de temporada",
        value=(
            "Tomando como referencia la integración de MW4 y la Temporada 1 "
            "Recargada que mencionaste: Isla Renacimiento, Hajin y Zodiac. "
            "No doy Verdansk por disponible mientras no esté confirmado."
        ),
        inline=False
    )
    embed.add_field(
        name="Cómo elegir",
        value=(
            "Compara fecha, modo y distancia de combate. Una clase para "
            "Resurgimiento o Isla Renacimiento no necesariamente rinde igual "
            "que una pensada para un mapa grande."
        ),
        inline=False
    )
    embed.add_field(
        name="Loadouts de la comunidad",
        value=f"[Abrir WZStats en español]({WARZONE_META_URL})",
        inline=False
    )
    embed.set_footer(
        text="No invento accesorios ni estadísticas: verifica el parche y prueba la clase en partida."
    )
    await ctx.send(embed=embed)


@bot.command(name="cod")
async def cod(ctx):
    await ctx.send(
        "📰 Informe de inteligencia: consulta las novedades oficiales de Call of Duty.\n"
        + COD_BLOG_URL
    )


@bot.command(name="warzone")
async def warzone(ctx):
    await ctx.send(
        "🎯 Soldado, revisa la información oficial de Warzone aquí:\n"
        "https://www.callofduty.com/warzone"
    )


# =========================================================
# RECOMENDACIONES DE KESTO
# =========================================================

KESTO_URL = "https://www.youtube.com/@kestocod"
KESTO_VIDEO_URL = "https://youtu.be/l0NDYNYai_U"


@bot.command(name="kesto")
async def kesto(ctx):
    embed = discord.Embed(
        title="🎥 Kesto · Call of Duty y Warzone",
        description=(
            "Kesto es un creador de contenido de Call of Duty y Warzone. "
            "Su canal reúne videos y gameplays de la saga."
        ),
        color=discord.Color.dark_green(),
        url=KESTO_URL
    )
    embed.add_field(
        name="Video favorito de Soap · El primer Warzone",
        value=(
            "Una mirada a Warzone cuando salió: muestra cómo era el juego en "
            "su lanzamiento. Es una recomendación para conocer sus inicios, "
            "no una guía del meta actual.\n"
            f"[Ver el video]({KESTO_VIDEO_URL})"
        ),
        inline=False
    )
    embed.add_field(name="Canal", value=f"[Abrir el canal de Kesto]({KESTO_URL})", inline=False)
    embed.set_footer(text="Revisa la fecha de cualquier guía: el balance de Warzone cambia con las actualizaciones.")
    await ctx.send(embed=embed)


# =========================================================
# NOTICIAS DE CALL OF DUTY
# =========================================================

def obtener_noticias():
    try:
        request = Request(
            COD_NEWS_FEED,
            headers={"User-Agent": "Mozilla/5.0 Soap141Bot/1.0"}
        )
        with urlopen(request, timeout=8) as response:
            xml_data = response.read()

        root = ET.fromstring(xml_data)
        noticias = []

        for item in root.findall(".//item")[:5]:
            titulo = item.findtext("title", default="Noticia de Call of Duty")
            link = item.findtext("link", default=COD_BLOG_URL)
            fecha = item.findtext("pubDate", default="")

            titulo = unescape(titulo).strip()
            link = unescape(link).strip()

            if titulo and link:
                noticias.append((titulo, link, fecha))

        return noticias

    except Exception as error:
        logger.warning("No se pudieron leer las noticias: %s", error)
        return []


@bot.command(name="novedades")
@commands.cooldown(1, 20, commands.BucketType.channel)
async def novedades(ctx):
    await ctx.send("🛰️ Recibiendo información del cuartel general...")

    noticias = await asyncio.to_thread(obtener_noticias)

    if not noticias:
        await ctx.send(
            "No he podido recuperar un listado de noticias ahora mismo, soldado. "
            "Consulta el blog oficial: " + COD_BLOG_URL
        )
        return

    embed = discord.Embed(
        title="📰 Informe de inteligencia: Call of Duty",
        description="Estas son las entradas que pude recuperar del feed disponible.",
        color=discord.Color.dark_green(),
        url=COD_BLOG_URL
    )

    for titulo, link, fecha in noticias[:5]:
        fecha_texto = ""
        if fecha:
            try:
                fecha_texto = parsedate_to_datetime(fecha).strftime("%d/%m/%Y")
            except Exception:
                fecha_texto = fecha

        valor = f"[Leer noticia]({link})"
        if fecha_texto:
            valor += f"\nPublicado: {fecha_texto}"

        embed.add_field(name=titulo[:250], value=valor, inline=False)

    embed.set_footer(text="Verifica la fecha y el título en la página oficial.")
    await ctx.send(embed=embed)


@novedades.error
async def novedades_error(ctx, error):
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send("Calma, soldado. Ya estoy buscando información. Inténtalo en unos segundos.")
    else:
        raise error


# =========================================================
# MODERACION
# =========================================================

def es_moderador(ctx):
    return (
        ctx.author.id == OWNER_ID
        or ctx.author.guild_permissions.manage_messages
        or ctx.author.guild_permissions.administrator
    )


@bot.command(name="limpiar")
@commands.bot_has_permissions(manage_messages=True, read_message_history=True)
async def limpiar(ctx, cantidad: int = 5):
    if not es_moderador(ctx):
        await ctx.send("No tienes autorización para esa operación, soldado.")
        return

    if cantidad < 1 or cantidad > 100:
        await ctx.send("Indica una cantidad entre 1 y 100.")
        return

    borrados = await ctx.channel.purge(limit=cantidad + 1)
    aviso = await ctx.send(f"🧹 Limpieza completada. Mensajes eliminados: {len(borrados) - 1}.")
    await asyncio.sleep(4)
    try:
        await aviso.delete()
    except discord.HTTPException:
        pass


@bot.command(name="kick")
@commands.bot_has_permissions(kick_members=True)
async def kick(ctx, miembro: discord.Member, *, motivo="Sin motivo indicado"):
    if not es_moderador(ctx):
        await ctx.send("No tienes autorización para esa operación, soldado.")
        return

    if miembro == ctx.author or miembro == bot.user:
        await ctx.send("No puedes usar ese comando con ese objetivo.")
        return

    if ctx.guild.owner_id != ctx.author.id and miembro.top_role >= ctx.author.top_role:
        await ctx.send("No puedo expulsar a alguien con un rango igual o superior al tuyo.")
        return

    if miembro.top_role >= ctx.guild.me.top_role:
        await ctx.send("Mi rango es demasiado bajo para expulsar a ese miembro.")
        return

    await miembro.kick(reason=f"{ctx.author}: {motivo}")
    await ctx.send(f"🫡 {miembro} ha sido expulsado. Motivo: {motivo}")


@bot.command(name="ban")
@commands.bot_has_permissions(ban_members=True)
async def ban(ctx, miembro: discord.Member, *, motivo="Sin motivo indicado"):
    if not es_moderador(ctx):
        await ctx.send("No tienes autorización para esa operación, soldado.")
        return

    if miembro == ctx.author or miembro == bot.user:
        await ctx.send("No puedes usar ese comando con ese objetivo.")
        return

    if ctx.guild.owner_id != ctx.author.id and miembro.top_role >= ctx.author.top_role:
        await ctx.send("No puedes banear a alguien con un rango igual o superior al tuyo.")
        return

    if miembro.top_role >= ctx.guild.me.top_role:
        await ctx.send("Mi rango es demasiado bajo para banear a ese miembro.")
        return

    await miembro.ban(reason=f"{ctx.author}: {motivo}")
    await ctx.send(f"🔨 {miembro} ha sido baneado. Motivo: {motivo}")


# =========================================================
# BIENVENIDAS
# =========================================================

@bot.event
async def on_member_join(member):
    if member.bot:
        return

    for canal in member.guild.text_channels:
        if canal.name.lower() in ("general", "bienvenida", "chat"):
            await canal.send(
                f"🫡 ¡Bienvenido, {member.mention}! Soap MacTavish, Task Force 141. "
                "Lee las reglas y ponte cómodo, soldado."
            )
            break


# =========================================================
# CONVERSACION ESPONTANEA
# =========================================================

def elegir_respuesta_espontanea():
    grupos = [
        (SALUDOS, 1),
        (BROMAS, 3),
        (COMENTARIOS, 3),
        (OPINIONES_141, 2),
        (GUSTOS, 2),
        (PREGUNTAS_SOAP, 3),
        (DATOS_COD, 2),
        ([texto for _, texto in CONSEJOS_WARZONE], 3)
    ]

    lista = []
    for respuestas, peso in grupos:
        lista.extend(respuestas * peso)

    return elegir(lista)


@tasks.loop(minutes=15)
async def charla_espontanea():
    # Solo considera canales donde hubo actividad humana reciente.
    ahora = time.time()

    candidatos = [
        canal_id for canal_id, ultima in ultimo_canal_activo.items()
        if ahora - ultima < 60 * 60
        and ahora - ultimo_mensaje_espontaneo.get(canal_id, 0) > 45 * 60
    ]

    if not candidatos:
        return

    # No habla en todos los ciclos: mantiene la conversación natural.
    if random.random() > 0.35:
        return

    canal_id = elegir(candidatos)
    canal = bot.get_channel(canal_id)

    if canal is None:
        return

    try:
        await canal.send(elegir_respuesta_espontanea())
        ultimo_mensaje_espontaneo[canal_id] = ahora
    except (discord.Forbidden, discord.HTTPException):
        logger.warning("No pude enviar un mensaje espontáneo en el canal %s", canal_id)


@charla_espontanea.before_loop
async def antes_de_charla():
    await bot.wait_until_ready()


# =========================================================
# RESPUESTAS A MENSAJES Y A MIKU
# =========================================================

FRASES_MIKU = [
    "Miku, necesito un informe. Y no, cantar no cuenta como informe.",
    "Miku, ¿tus puerros tienen alguna aplicación táctica o solo son decoración?",
    "No sé cómo lo haces, Miku, pero consigues que hasta el cuartel parezca un karaoke.",
    "Miku, si vas a cantar durante una operación, al menos avisa antes de empezar.",
    "He trabajado con muchos compañeros, pero ninguno me había hablado tanto de puerros.",
    "Miku, el capitán Price quiere saber quién convirtió el canal en un concierto.",
    "Admito que tienes talento, Miku. Pero todavía no te dejo a cargo de los explosivos.",
    "Miku, ¿alguna vez respondes sin mencionar música? Pregunto por motivos científicos.",
    "Creo que Ghost preferiría enfrentarse a un escuadrón entero antes que cantar contigo.",
    "Está bien, Miku. Tú pones la música y yo reviso las salidas de emergencia."
]


def obtener_contexto_conversacion(clave):
    contexto = contexto_conversacion.get(clave)
    if contexto is None:
        return None

    tema, actualizado = contexto
    if time.time() - actualizado > TIEMPO_CONTEXTO_CONVERSACION:
        contexto_conversacion.pop(clave, None)
        return None

    return tema


def guardar_contexto_conversacion(clave, tema):
    if tema is None:
        return

    contexto_conversacion[clave] = (tema, time.time())
    if len(contexto_conversacion) > MAX_CONTEXTOS_CONVERSACION:
        mas_antiguos = sorted(
            contexto_conversacion,
            key=lambda item: contexto_conversacion[item][1]
        )
        for clave_antigua in mas_antiguos[:len(contexto_conversacion) - MAX_CONTEXTOS_CONVERSACION]:
            contexto_conversacion.pop(clave_antigua, None)


def es_mensaje_para_soap(message):
    contenido = normalizar(message.content)
    if re.search(r"\b(?:soap|mactavish)\b", contenido):
        return True

    referencia = message.reference
    mensaje_referenciado = getattr(referencia, "resolved", None)
    autor_referenciado = getattr(mensaje_referenciado, "author", None)
    return (
        referencia is not None
        and autor_referenciado is not None
        and bot.user is not None
        and autor_referenciado.id == bot.user.id
    )


def detectar_tema_conversacion(texto):
    t = normalizar(texto)
    palabras = set(re.findall(r"\w+", t))

    mapas_warzone = ("isla renacimiento", "hajin", "zodiac")
    if (
        palabras.intersection({"warzone", "wz", "resurgimiento", "resurgence"})
        or any(mapa in t for mapa in mapas_warzone)
    ):
        return "warzone"
    if palabras.intersection({
        "clase", "loadout", "meta", "accesorio", "accesorios",
        "build", "builds", "equipamiento"
    }):
        return "loadout"
    if palabras.intersection({"ghost", "price", "gaz", "mactavish"}):
        return "141"
    if palabras.intersection({"campana", "historia", "misiones", "personajes"}):
        return "campana"
    if palabras.intersection({"multijugador", "multiplayer", "mapa", "mapas", "modo"}):
        return "multijugador"
    if palabras.intersection({"zombies", "zombi"}):
        return "zombies"
    if palabras.intersection({"arma", "armas", "retroceso", "punteria", "puntería"}):
        return "armas"
    if palabras.intersection({"rotacion", "rotaciones", "duelo", "duelos", "escuadra", "economia", "practica"}):
        return "warzone"
    if palabras.intersection({"call", "duty", "cod", "black", "ops", "modern", "warfare"}):
        return "cod"

    return None


def es_seguimiento_conversacional(texto):
    tokens = re.findall(r"\w+", normalizar(texto))
    palabras = set(tokens)
    frases = (
        "y eso", "y despues", "y entonces", "por que", "como asi",
        "cuentame mas", "dime mas", "cual recomiendas", "y cual",
        "que quieres decir", "como funciona", "puedes explicar", "donde"
    )
    inicio = tokens[0] if tokens else ""
    return (
        any(frase in normalizar(texto) for frase in frases)
        or (
            len(palabras) <= 7
            and inicio in {"y", "eso", "entonces", "cual", "que", "como"}
        )
    )


def responder_conversacion(texto, tema_previo=None):
    t = normalizar(texto)
    palabras = set(re.findall(r"\w+", t))

    saludo = palabras.intersection({"hola", "buenas", "hey", "ey"})
    if "que tal" in t or "como estas" in t:
        return elegir(SALUDOS), tema_previo
    if saludo or any(frase in t for frase in ("buenos dias", "buenas tardes", "buenas noches")):
        return elegir(SALUDOS), tema_previo

    if palabras.intersection({"gracias", "agradecido", "agradecida"}):
        return elegir([
            "A la orden. Para eso está el equipo.",
            "No hay de qué. Me debes una ronda cuando volvamos del despliegue.",
            "Cuando necesites algo, avisa. Intentaré no hacer explotar nada."
        ]), tema_previo

    if any(frase in t for frase in (
        "estoy cansado", "estoy cansada", "me siento cansado", "me siento cansada",
        "estoy frustrado", "estoy frustrada", "me siento frustrado", "me siento frustrada",
        "estoy agobiado", "estoy agobiada", "me siento agobiado", "me siento agobiada"
    )):
        return elegir([
            "Te entiendo, compañero. Tómate un respiro; ninguna partida merece que acabes peor.",
            "A veces toca bajar el ritmo y reagruparse. La siguiente operación puede esperar un minuto.",
            "No pasa nada por estar agotado. Descansa un poco y luego vemos el siguiente paso."
        ]), tema_previo

    if any(frase in t for frase in (
        "estoy bien", "me siento bien", "estoy genial", "me siento genial",
        "estoy contento", "estoy contenta", "me siento feliz", "estoy feliz"
    )):
        return elegir([
            "Me alegro. Aprovechemos que el día va a favor nuestro.",
            "Eso quería oír. Mantén esa moral cuando empiece el despliegue.",
            "Bien. Con el equipo en forma, ya tenemos media operación ganada."
        ]), tema_previo

    if palabras.intersection({"jajaja", "jeje", "xd", "lol"}):
        return elegir(BROMAS), tema_previo

    pregunta_personal = any(frase in t for frase in (
        "que opinas", "que piensas", "te gusta", "tu favorito",
        "tu favorita", "que prefieres", "quien es tu favorito"
    ))
    if pregunta_personal:
        respuesta = responder_gustos(t)
        if respuesta:
            return respuesta, detectar_tema_conversacion(t) or tema_previo

    tema = detectar_tema_conversacion(t)
    seguimiento = tema_previo and es_seguimiento_conversacional(t)
    if tema_previo == "warzone" and palabras.intersection({"mapa", "mapas", "donde", "ruta", "rotacion"}):
        return (
            "¿Buscas una ruta, un punto de aterrizaje o una rotación? Dime el mapa y si juegas "
            "Battle Royale o Resurgimiento; no quiero mezclar rutas de modos distintos.",
            "warzone"
        )

    if tema is None and seguimiento:
        if tema_previo == "loadout":
            return (
                "El meta es una referencia, no una orden. Fíjate en el parche, el modo y la distancia: "
                "una build popular puede no encajar con tu control o tu estilo. ¿Qué arma estás probando?",
                "loadout"
            )
        tema = tema_previo

    if tema == "141":
        return elegir(OPINIONES_141), tema

    if tema in {"warzone", "loadout"}:
        busca_loadout = bool(palabras.intersection({
            "arma", "armas", "clase", "meta", "accesorio",
            "accesorios", "loadout", "build", "builds", "equipamiento"
        }))
        menciona_warzone = bool(palabras.intersection({
            "warzone", "wz", "resurgimiento", "resurgence"
        })) or any(mapa in t for mapa in ("isla renacimiento", "hajin", "zodiac"))
        mapa_mencionado = next(
            (mapa.title() for mapa in ("isla renacimiento", "hajin", "zodiac") if mapa in t),
            None
        )

        if "que es" in t and "gulag" in palabras:
            return (
                "El Gulag, en las versiones que lo incluyen, es un duelo que puede darte otra "
                "oportunidad de volver a la partida. No está presente en todos los modos o temporadas.",
                "warzone"
            )
        if "que es" in t and palabras.intersection({"resurgimiento", "resurgence"}):
            return (
                "Resurgimiento es un modo de Warzone con reapariciones bajo condiciones del equipo "
                "y temporizador. Las reglas exactas pueden variar por lista y temporada.",
                "warzone"
            )
        if "que es" in t and palabras.intersection({"warzone", "wz"}):
            return (
                "Warzone es el modo Battle Royale de Call of Duty. Sus mapas, listas y reglas cambian "
                "con las temporadas; dime qué parte quieres entender y te la explico.",
                "warzone"
            )

        if (
            (busca_loadout or tema_previo == "loadout")
            and (menciona_warzone or tema_previo in {"warzone", "loadout"})
        ):
            detalle_mapa = f" para {mapa_mencionado}" if mapa_mencionado else ""
            return (
                f"Para clases de Warzone{detalle_mapa}, revisa WZStats y la fecha del parche antes de copiar una build: "
                "el meta cambia. Aquí tienes la página en español: https://wzstats.gg/es",
                "loadout"
            )

        if tema == "loadout" and not menciona_warzone:
            return (
                "¿Para qué juego y modo buscas una clase? Las armas y el balance cambian entre "
                "Warzone y el multijugador; dime también la distancia que quieres cubrir.",
                "loadout"
            )

        if mapa_mencionado:
            return (
                f"¿Qué buscas para {mapa_mencionado}: una ruta, una rotación o una clase? "
                "Dime también el modo para no mezclar estrategias distintas.",
                "warzone"
            )

        tema_consejo = next(
            (
                categoria
                for alias, categoria in TEMAS_CONSEJO.items()
                if re.search(rf"\b{re.escape(alias)}\b", t)
            ),
            None
        )
        if tema_consejo:
            consejos_tema = [
                consejo for categoria, consejo in CONSEJOS_WARZONE
                if categoria == tema_consejo
            ]
            return elegir(consejos_tema), "warzone"

        consejo = elegir([
            texto_consejo
            for categoria, texto_consejo in CONSEJOS_WARZONE
            if categoria in {"rotaciones", "duelos", "escuadra", "resurgimiento"}
        ])
        return consejo, "warzone"

    if tema == "armas":
        return (
            "No hay un arma universal. Dime el Call of Duty, modo y distancia que juegas; "
            "así puedo orientar la elección sin pasarte una clase desactualizada.",
            "armas"
        )

    if tema == "campana":
        return (
            "¿De qué entrega o misión hablamos? Las campañas de Modern Warfare original y la nueva "
            "continuidad no comparten todos los acontecimientos.",
            tema
        )

    if tema == "multijugador":
        return (
            "Depende del título y del mapa. Dime cuál juegas y si buscas ayuda con rutas, objetivos "
            "o una clase; no te voy a vender una recomendación universal.",
            tema
        )

    if tema == "zombies":
        return (
            "Zombies cambia bastante entre entregas. Dime cuál estás jugando y te ayudo con el mapa, "
            "el objetivo o una ruta de preparación.",
            tema
        )

    if tema == "cod":
        return elegir(DATOS_COD), tema

    return (
        "Te escucho, compañero. ¿Hablamos de Warzone, de alguna campaña o de una operación de la 141?",
        tema_previo
    )


@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    if message.guild is None:
        await bot.process_commands(message)
        if not message.author.bot:
            await procesar_mensaje_quiz(message)
        return

    # Solo registra actividad humana para la charla espontánea.
    if not message.author.bot:
        ultimo_canal_activo[message.channel.id] = time.time()

    # No procesa comandos ni conversa con otros bots salvo Miku.
    if message.author.bot:
        if MIKU_BOT_ID and message.author.id == MIKU_BOT_ID:
            ahora = time.time()
            ultimo = cooldown_miku.get(message.channel.id, 0)

            if ahora - ultimo > 25 and random.random() < 0.40:
                await message.channel.send(elegir(FRASES_MIKU))
                cooldown_miku[message.channel.id] = ahora

        return

    # Procesa comandos antes de respuestas automáticas.
    await bot.process_commands(message)
    if await procesar_mensaje_quiz(message):
        return
    if message.content.startswith("!"):
        return

    texto = normalizar(message.content)
    ahora = time.time()
    ultimo = cooldown_respuestas.get(message.channel.id, 0)
    dirigido_a_soap = bot.user in message.mentions or es_mensaje_para_soap(message)

    # Mantiene el chat natural sin frenar una conversación dirigida a Soap.
    if not dirigido_a_soap and ahora - ultimo < 12:
        return

    # Responde si lo llaman directamente.
    if dirigido_a_soap:
        clave = (message.channel.id, message.author.id)
        tema_previo = obtener_contexto_conversacion(clave)
        respuesta, tema = responder_conversacion(texto, tema_previo)
        guardar_contexto_conversacion(clave, tema)
        await message.channel.send(respuesta)
        cooldown_respuestas[message.channel.id] = ahora
        return

    # Conversación espontánea basada en mensajes humanos.
    # La probabilidad baja evita que interrumpa demasiado.
    if len(texto) > 5 and random.random() < 0.035:
        await message.channel.send(elegir(COMENTARIOS + BROMAS))
        cooldown_respuestas[message.channel.id] = ahora


# =========================================================
# ERRORES DE COMANDOS
# =========================================================

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("Falta información, soldado. Usa `!ayuda` para ver cómo funciona el comando.")
        return

    if isinstance(error, commands.BadArgument):
        await ctx.send("No he podido reconocer ese usuario o argumento. Revisa cómo escribiste el comando.")
        return

    if isinstance(error, commands.MissingPermissions):
        await ctx.send("No tienes permisos para esa operación.")
        return

    if isinstance(error, commands.BotMissingPermissions):
        await ctx.send("Me faltan permisos para cumplir esa orden. Revisa mis permisos y mi posición en los roles.")
        return

    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send("Dame un momento, compañero. Enseguida estoy contigo.")
        return

    logger.error("Error en comando: %s", error)
    await ctx.send("Algo se torció en la operación. Prueba otra vez en un momento.")


# =========================================================
# ARRANQUE
# =========================================================

if not TOKEN:
    raise RuntimeError("Falta la variable DISCORD_TOKEN en Render.")

threading.Thread(target=iniciar_servidor_web, daemon=True).start()
bot.run(TOKEN)
