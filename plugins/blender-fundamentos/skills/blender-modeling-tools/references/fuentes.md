# Fuentes: blender-modeling-tools

Esta skill es autocontenida: los hechos que usa están copiados aquí. Etiquetas de `SKILL.md`: `[API 5.3]` = introspección local
de Blender 5.3 (o `bl_rna`/ejecución real); `[medido: lab E3b]` = experimento propio; `[fuente: nombre]` = una fila de abajo;
`[derivado]` = cálculo o lectura directa de la API; `[consenso]` = práctica común sin fuente verificada.

## URLs

| Etiqueta | Qué respalda | URL |
|---|---|---|
| wikibooks Noob to Pro | Box modeling para formas con proporción clara; poly-by-poly para detalle orgánico local (oreja) | página `Polygonal_Modeling` de Blender 3D: Noob to Pro en en.wikibooks.org (URL exacta no capturada) |
| steveyang | Mirror primero en el stack; orden del stack | https://steveyang.readthedocs.io/Modeling/Non-destructive/ND-Beginning/Modifier_Stack_Order/ (ruta tal como la dio la investigación; el esquema `https://` se asume) |
| manual 2.82 example | Ejemplo de stack con Mirror arriba | manual de Blender 2.82, sección de modificadores (URL no capturada) |
| cgcookie | Bevel arriba/abajo del Boolean según la intención (fuente en conflicto con steveyang) | artículo de cgcookie sobre orden de modificadores (URL no capturada) |
| gamedev.tv | Subdivisión casi siempre al final de la geometría (FedPete) | curso/foro de gamedev.tv (URL no capturada) |
| issues 116395 / 121620 | Smooth by Angle (nodo) por encima de Weighted Normal en 4.1+ | repositorio `blender/blender` en projects.blender.org, números 116395 y 121620 (URL exacta no capturada) |
| issues 64582 / 37916 | Bevel con Mirror puede fallar en el lado espejado | repositorio `blender/blender`, números 64582 y 37916 (URL exacta no capturada) |
| T64523 / T69269 | `clamp_overlap` es global y a veces recorta biseles que no se tocan | reportes antiguos del tracker de Blender, T64523 y T69269 (URL exacta no capturada) |
| manual 5.1 snippet | Aplicar un modificador que no está arriba ignora el orden anterior | manual de Blender 5.1, introducción a modificadores (URL no capturada) |

## Hechos de la API 5.3 usados en las reglas (verificados en local)

- Defaults de bmesh.ops, bpy.ops y modificadores: tabla completa en `bmesh-vs-ops.md`, con la línea del volcado de cada entrada.
- El volcado local no lista `use_pin_to_last`; se confirmó con `bl_rna` y ejecución: `shade_auto_smooth` deja el modificador "Smooth by Angle" con `use_pin_to_last=True` y, al añadir después un Weighted Normal, queda **debajo** de él (orden `[WeightedNormal, Smooth by Angle]`). Con `use_pin_to_last=False` y `bpy.ops.object.modifier_move_to_index(modifier=…, index=…)` se reordena.
- `bmesh.ops.extrude_face_region` deja la cara original como cara interna (cubo: 11 caras, 4 aristas con 3+ caras). `bmesh.ops.spin` con `steps=32`, `angle=2π`, `use_merge=True` produce 96 verts / 64 caras para un perfil de 3 verts; sin merge, 99 verts. `bmesh.ops.bridge_loops` con lazos de 16 y 8 aristas devuelve 24 caras sin error. `bmesh.ops.grid_fill` sobre un solo lazo cerrado devuelve 0 caras. `bmesh.ops.delete(geom=caras)` con `context='VERTS'` (default) no borra nada.
- Receta de tapa E6 `[medido: lab E6]`: cilindro de 16 lados (r=1, alto 2) con anillo de soporte 0.1 bajo el borde y Subsurf nivel 3. Región con z>0.9 y r<0.8. n-gon directo: desviación de normal 7.56°, hoyuelo 13.2 mm; abanico de triángulos: 4.88°, 3.9 mm; inset ×0.5 + rejilla de quads: 3.25°, 0.5 mm; inset ×0.5 + aro de 16 quads + n-gon central de 16 lados: 2.95°, 1.0 mm (`cap_ring_ngon` implementa la última).
- Crease vs `quality` `[medido: lab E3b]`: radio del canto de un cubo (semilado 1, nivel 3). quality 3: 0.2134 en crease 0.5; 0.1423 para cualquier valor de 0.6 a 0.99; 0 en 1.0. quality 10: 0.0996 (0.6), 0.0391 (0.7), 0.0245 (0.75), 0.0142 (0.8), 0.0042 (0.9), 0.0013 (0.99).
- Mirror modificador: `use_mirror_merge=True`, `merge_threshold=0.001`. Array: `use_merge_vertices=False`. Solidify: `offset=-1`, `use_rim=True`. Subsurf: `levels=1`, `render_levels=2`, `quality=3`. Screw: `steps=16`. Boolean: `solver=EXACT`.
