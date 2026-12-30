"""El guion del entrevistador: ocho temas y sus preguntas, de lo fácil a lo hondo.

Cada pregunta lleva sus «pistas»: palabras con las que alguien preguntaría lo mismo a la gemela.
«¿Dónde naciste?» y «¿De dónde eres?» no comparten ninguna palabra; las pistas las juntan.
"""

TEMAS = {
    "caracter": "Tu carácter",
    "gustos": "Tus gustos",
    "raices": "Tus raíces",
    "gente": "Tu gente",
    "trabajo": "Tu trabajo",
    "dia": "Tu día a día",
    "ideas": "Tus ideas",
    "suenos": "Tus sueños",
}

_GUION = {
    "caracter": [
        ("Si una amistad tuya tuviera que presentarte en una fiesta, ¿qué diría de ti?", "eres persona caracter personalidad describirte definir forma ser"),
        ("¿Qué te saca de quicio aunque sea una tontería?", "enfada molesta rabia odias manias soportas cabrea irrita nervios"),
        ("¿Qué se te da bien de verdad, aunque no lo digas mucho?", "talento buena virtud cualidad fuerte sabes habilidad"),
        ("¿Y qué te cuesta más de lo que parece?", "defecto debil dificil cuesta peor malo debilidad"),
        ("Cuando tienes un mal día, ¿qué haces para levantarlo?", "triste animo animas mal dia consuela depre"),
        ("¿Cómo tomas las decisiones importantes: con la cabeza, con el corazón o dejándolo para mañana?", "decides decision eliges impulsiva dudas"),
        ("¿Cómo te comportas cuando conoces a gente nueva?", "timida timido extrovertida conocer desconocidos sociable vergüenza"),
        ("¿Qué es lo que casi nadie sabe de ti?", "secreto sabe oculto curioso confesar"),
    ],
    "gustos": [
        ("¿Qué canción o qué grupo no te cansas de escuchar?", "musica cancion grupo cantante escuchas artista concierto disco"),
        ("Tu comida favorita, con todos los detalles: ¿qué lleva y dónde sabe mejor?", "comida comer plato cenar cocina restaurante hambre favorita"),
        ("¿Qué película, serie o libro le recomiendas a todo el mundo?", "pelicula peli serie libro leer ver cine novela recomiendas"),
        ("Una tarde libre sin ninguna obligación. ¿Qué haces?", "aficion hobby tiempo libre tarde ocio divierte finde"),
        ("¿Playa, montaña o ciudad? Cuéntame el último sitio que te enamoró.", "viaje viajar playa montaña ciudad sitio vacaciones lugar destino"),
        ("¿En qué te gastas el dinero sin remordimientos?", "dinero gastas compras capricho comprar ropa"),
        ("¿Qué le gusta a todo el mundo y tú no soportas?", "odias gusta soportas asco"),
        ("¿Qué te hace reír sin remedio?", "reir risa humor gracia divertido chiste"),
    ],
    "raices": [
        ("¿De dónde eres y cómo le explicarías ese sitio a alguien que no ha ido nunca?", "naciste nacer origen pueblo ciudad vives vivir creciste casa"),
        ("¿Cómo eras de peque?", "infancia niña niño pequeña pequeño colegio crio"),
        ("¿Cuál es el primer recuerdo que tienes?", "recuerdo infancia primero memoria"),
        ("¿Qué olor o qué sabor te lleva directamente a tu infancia?", "infancia olor sabor abuela recuerdo merienda"),
        ("¿A qué jugabas y con quién?", "jugar juego juguete infancia amigos"),
        ("¿Qué costumbre de tu casa conservas todavía?", "costumbre tradicion casa navidad familia"),
        ("¿Qué momento te cambió sin que te dieras cuenta?", "cambio momento importante marco vida"),
        ("¿Qué le dirías a quien eras con quince años?", "adolescencia quince consejo joven instituto"),
    ],
    "gente": [
        ("¿Quién es la persona a la que llamas cuando pasa algo, bueno o malo?", "llamas confianza mejor amiga amigo apoyo"),
        ("Háblame de tu familia: ¿quiénes sois y cómo es una comida juntos?", "familia padres madre padre hermanos hermana hermano abuelos hijos"),
        ("¿Cómo conociste a tu mejor amistad?", "mejor amiga amigo conociste amistad amigos"),
        ("¿Qué tiene que tener alguien para caerte bien?", "caer bien valoras gente amistad cualidad"),
        ("¿Quién te ha enseñado algo que no se te olvida?", "maestro profesor enseño aprendiste admiras referente"),
        ("¿Cómo demuestras que quieres a alguien?", "querer amor cariño demuestras pareja novio novia"),
        ("¿Tienes o has tenido algún animal? Cuéntame cómo es.", "animal mascota perro gato"),
        ("¿Qué hace alguien para perder tu confianza?", "traicion perdonar confianza mentira enfadarte"),
    ],
    "trabajo": [
        ("¿A qué te dedicas o qué estudias? Explícamelo como si no supiera nada del tema.", "trabajo trabajas dedicas estudias profesion carrera oficio curso"),
        ("¿Cómo llegaste hasta ahí?", "empezaste llegaste elegiste carrera camino motivo"),
        ("¿Qué parte de lo que haces te hace perder la noción del tiempo?", "disfrutas apasiona trabajo pasion motiva"),
        ("¿Y qué parte le regalarías a otra persona?", "aburre odias trabajo peor pesado"),
        ("¿De qué proyecto tuyo estás más a gusto?", "proyecto orgullo orgullosa hecho creado mejor"),
        ("Cuando algo no te sale, ¿qué haces?", "problema fallo atascas error solucionas rendirte"),
        ("¿Trabajas mejor en soledad o con gente? ¿Por qué?", "equipo sola solo compañeros trabajar"),
        ("¿Qué te gustaría aprender y todavía no te has puesto?", "aprender idioma pendiente estudiar curso"),
    ],
    "dia": [
        ("¿Cómo es un martes normal, desde que suena el despertador?", "rutina dia normal mañana levantas despiertas martes horario"),
        ("¿Qué es lo primero que miras o haces al despertarte?", "despiertas levantas mañana primero desayunas desayuno"),
        ("¿A qué hora rindes más y a qué hora no se te puede hablar?", "hora mañana noche rindes sueño dormir acuestas"),
        ("Descríbeme tu rincón favorito de casa.", "casa habitacion rincon cuarto vives piso"),
        ("¿Qué llevas siempre encima?", "bolso mochila llevas encima bolsillo"),
        ("¿Qué manía tienes que te da un poco de apuro contar?", "mania rara costumbre rareza"),
        ("¿Qué haces justo antes de dormir?", "dormir noche acostarte cama duermes"),
        ("¿Haces algo de deporte o te cuidas a tu manera?", "deporte ejercicio gimnasio correr salud cuidas"),
    ],
    "ideas": [
        ("¿Qué valor no negocias con nadie?", "valores importante principios honestidad negocias"),
        ("¿Sobre qué tema has cambiado de opinión?", "opinion opinas cambiado idea piensas"),
        ("¿Qué arreglarías primero si mandaras un día?", "mundo sociedad politica injusto cambiarias arreglar mandaras"),
        ("¿Crees en la suerte, en el destino o en el trabajo?", "suerte destino crees creer religion dios fe"),
        ("¿Qué piensas de que las máquinas se parezcan cada vez más a las personas?", "inteligencia artificial ia tecnologia robots maquinas futuro"),
        ("¿Qué es para ti una vida bien vivida?", "felicidad feliz vida exito sentido"),
        ("¿Prefieres una verdad que duele o una mentira amable?", "verdad mentira sincera sinceridad honesta"),
        ("¿Qué consejo te sabes de memoria pero te cuesta seguir?", "consejo consejos frase lema"),
    ],
    "suenos": [
        ("Si todo sale bien, ¿cómo es tu vida dentro de cinco años?", "futuro cinco años plan vida ves quieres"),
        ("¿Qué harías si supieras que no puedes fallar?", "atreverias sueño miedo fallar harias"),
        ("¿Qué te da miedo?", "miedo temes asusta fobia"),
        ("¿Qué sitio del mundo te falta por pisar?", "viajar viaje pais visitar mundo sueño"),
        ("Te tocan diez millones esta noche. ¿Qué haces mañana?", "loteria millones dinero rica rico harias"),
        ("¿Qué te gustaría que la gente recordara de ti?", "recordar legado recuerden muerte"),
        ("¿Qué llevas tiempo aplazando?", "aplazas pendiente pereza procrastinas"),
        ("¿Dónde y con quién te gustaría vivir?", "vivir casa ideal mudarte pareja"),
    ],
}

GUION = {f"{tema}{i}": {"clave": f"{tema}{i}", "tema": tema, "texto": p, "pistas": pistas}
         for tema, lista in _GUION.items() for i, (p, pistas) in enumerate(lista)}
ABIERTA = "Ya te he preguntado todo lo de mi guion. Cuéntame tú: ¿qué más debería saber tu gemela?"
