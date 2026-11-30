# Fuente: "¿Cómo hacer un personaje 3D? | Tutorial de Modelado en Blender"

- Autor: Germán Coronel (YouTube) — https://www.youtube.com/watch?v=eFowqayoSKc
- Duración: 25:40. Parte 2 de su serie de Blender ("Modelando al personaje").
- Análisis hecho el 2026-11-27 con el plugin `watch` (motor local). Se usaron 54 frames por escena, 270 frames del viewport (sin la cámara de la esquina) cada ~4 s donde había cambios, 57 frames del timelapse final a 4 fps y los subtítulos automáticos en español.

## Mapa del video → reglas de la skill

| Tiempo | Qué pasa | Regla / sección |
|---|---|---|
| 00:20–01:00 | Un modelo es vértices, bordes y caras; extruir un cubo da "gradas" | Intro |
| 01:20–02:20 | Su método es el movimiento de vértices, no la escultura: controlas el conteo y no hay retopología | Intro, "no la uses para" |
| 02:30–05:00 | Modos: Object, Edit, Sculpt, Vertex/Weight/Texture Paint | Fuera de alcance |
| 05:20 | `1/2/3` cambian entre selección de vértice, arista y cara (fila superior) | Atajos |
| 05:40–07:10 | `Ctrl+R`: la preview cae en el centro de los 2 vértices más cercanos; la rueda agrega más cortes (pesa más) | Tabla de herramientas |
| 07:30–08:30 | `E` extruye; `E` + `S` crea una cara hacia adentro y luego se puede hundir o sacar | Tabla (inset) |
| 08:40–09:40 | Si borras en edit mode queda un objeto fantasma; hay que borrar en Object mode | Reglas duras |
| 10:00 | `Tab` mantenido abre el menú circular de modos | Atajos |
| 10:40–12:40 | Mirror: espeja respecto al centro, se trabaja solo una mitad, corte en el centro y se borra la mitad izquierda | Flujo 1, reglas duras |
| 13:00–13:30 | Dos cortes dejan la cara del brazo; si extruyes la cara inferior completa sale una sola pierna, así que primero se corta | Flujo 2–3 |
| 13:40–14:05 | Cuello muy largo, corte, y caras frontal, trasera y lateral extruidas para la cabeza | Flujo 4 |
| 14:15 | Subdivision Surface | Flujo 5 |
| 14:40–15:30 | Seleccionar en Wireframe; Smooth Vertices abre un corte en la mitad → Clipping del Mirror | Flujo 6, problemas |
| 16:20–16:50 | La cabeza suavizada sale rara porque falta geometría en el medio: 2 cortes | Flujo 6, face-features §1 |
| 17:00 | Hendidura del cuello: mover bordes en Z e Y | — |
| 17:30–18:05 | "Ala" entre cadera y brazo → corte pegado a la axila y hombro hacia la cabeza | Flujo 7, problemas |
| 18:05–18:45 | Extremidades en pico → corte cerca del final; pie extruido hacia adelante; suela con corte bajo | Flujo 7 |
| 18:45–19:20 | Cortes en codo y rodilla + 2 a cada lado, pensando en el esqueleto | Flujo 7, checklist |
| 19:40–20:15 | Aceleración de "6 minutos de trabajo": mano que señala, refinado | face-features §7 |
| 20:20–21:30 | `Shift+A` en edit mode → el cubo hereda Mirror y Subsurf; se le borra la mitad si es centrado | face-features (islas) |
| 21:30–22:05 | `Shift+clic derecho` = cursor 3D; si los objetos se acercan, se unen; `Shift+S` → Cursor to World Origin | face-features (laterales) |
| 22:15–22:40 | `L` selecciona el objeto o isla completa | Tabla |
| 22:40–23:30 | Juegos: no subir niveles de Subsurf (multiplican caras); usar Shade Smooth | Reglas duras |
| 23:40–24:25 | Línea rara en la mitad = caras duplicadas en el centro; apagar el Mirror, borrar caras, interior hueco | Reglas duras, problemas |
| 25:05–25:36 | Timelapse: cejas, nariz, bigote en herradura, orejas con cavidad, puños, camisa, botas | face-features §2–7 |

## Notas de la observación

- El video usa una versión anterior de Blender (interfaz de la serie 2.8+). Los conceptos y atajos siguen igual en 5.x. Los scripts de la skill usan bmesh y no dependen de la UI.
- La mayor parte del detalle facial ocurre en el timelapse acelerado, que es ~30 s comprimiendo varios minutos. Las recetas de face-features combinan lo que se ve ahí con práctica estándar de box modeling. Donde el video no lo muestra explícito (ojos integrados), se remite a `character-artist`.
