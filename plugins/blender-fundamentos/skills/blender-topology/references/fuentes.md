# Fuentes de blender-topology

Cada fuente lleva la etiqueta que usa SKILL.md. "Leído" = el investigador abrió la página; "snippet" = solo se vio el fragmento del buscador. Las URLs se copian tal como están en las notas de investigación; donde la nota no trae URL completa, se dice y no se inventa.

## Fuentes citadas con `[fuente: ...]`

- **learning-wiki** — michael-vl.github.io/learning-wiki/blender/topology/ (leído)
  - Quads > 98 % para subdivisión o rigging; n-gons solo en planos de blockout.
  - Polo = vértice con ≠ 4 aristas. Un 3-polo desvía bucles. Evitar 6+.
  - Polos en zonas planas, nunca sobre una línea de deformación.
  - Redirección "4 bucles → 2" con un 3-polo y un 5-polo contiguos en la fila de transición, todo en quads.
  - Esquina en L: 3-polo en la cara interior y 5-polo en la exterior giran el flujo 90°.
  - Codo y rodilla: >= 3 bucles que cruzan la flexión, más para poses extremas.
  - Cara: bucles concéntricos que siguen el orbicularis oculi y oris; una arista nasolabial del ala de la nariz a la comisura; el flujo de las cejas sale de los bucles del ojo y el del mentón de los de la boca. No da número de anillos.
  - Corrección registrada en la investigación: el "3→1" de esta página es una forma de **densificar** (leído de abajo hacia arriba), no de reducir; usa un 3-polo y un 5-polo.
- **Sidney** — sidney-eliot.github.io/3d-artists-handbook/theory/topology-and-retopology (leído)
  - N-pole = 3 aristas, E-pole = 5+. Ambos con moderación; 6+ solo en zonas planas sin deformación.
  - Los tris no siempre son malos.
  - Quad ideal = lados iguales; bucles con espaciado parejo.
  - Bucles extra en zonas que deforman; terminar los bucles al salir del área.
- **Pixar mod_notes** — OpenSubdiv `mod_notes.rst`, sources.debian.org/src/opensubdiv/3.6.0-3/documentation/mod_notes.rst (leído; sección "Edge-Loop Transitions")
  - Un vértice de valencia 5 lleva 3 bucles a 5.
  - Los non-quads se usan con moderación para reunir 3+ bucles divergentes; ejemplo: un pentágono en la silla del codo o del hombro-torso.
  - Evitar valencia > 4.
  - Los tris van con Loop subdivision; los quads, con Catmull-Clark.
  - Límite de valencia en GPU: ~27 (no se usa en las reglas).
- **polycount 2807682** — polycount.com/discussion/comment/2807682: espaciado consistente para evitar artefactos de shading.
- **polycount 179197** — [snippet] hilo de polycount sobre un cilindro: un 6-polo encogió tras subdividir; partirlo en dos 5-polos lo arregló. URL completa no registrada en las notas.
- **Wikipedia Edge loop** — artículo "Edge loop" de Wikipedia (URL no registrada en las notas): un bucle continúa en cruces de 4 aristas y termina en cruces de 3 o 5. Término de Bay Raitt, 1999.
- **Autodesk Maya help** — Autodesk Maya help, GUID-9006A1BA… (el identificador está truncado en las notas): un n-gon de 8 lados se parte en 3 quads con dos multi-cuts para terminar un bucle.
- **Mindrones/Blender wiki mirror** — wiki.blender.jp, Mindrones "Subdivision modelling/The pole" (URL completa no registrada)
  - Quitar un E-pole: cortar alrededor, dejar 3 pares de triángulos y unir cada par en un quad.
  - Mesh rip: abre un hueco en rombo con un par N-pole + E-pole.
  - Spin edge sobre una rejilla: crea 2 N-poles y 2 E-poles.
- **cgcookie community snippet** — [snippet] cgcookie community 18712 (URL completa no registrada): las reducciones 5-3, 4-2 o 3-1 terminan necesitando una 2-1.
- **snippet (dedos)** — [snippet] fuente anónima de la ronda 2: ~3 bucles por articulación de dedo.

## Sin fuente (se usan solo con etiqueta `[consenso]` o `[derivado]`)

- Aspect ratio numérico, ángulos 45/135, distancia entre polos y número de anillos en la cara: las notas dicen "sin fuente". Los umbrales de `topo_audit.py` (4:1, 45°/135°; en `--deform` 3:1, 50°/130°) son nuestros. El ajuste de `--deform` es una decisión de diseño, no una medición.

## Verificación propia (no es experimento del lab)

`scripts/patterns.py` construye cada patrón en un bmesh nuevo, comprueba que todo sea quad, manifold y sin caras volteadas, y calcula las valencias reales. Los resultados (en `references/patrones.md`) son derivaciones topológicas verificadas por ese script; llevan la etiqueta `[derivado]`.

Identidad usada en las reglas (`[derivado]`): en un parche de quads con bordes rectos, `Σ(4 − valencia) sobre los vértices interiores = 4 − (esquinas convexas) + (esquinas cóncavas)`. Sale de V − E + F = 1 con todas las caras de 4 lados. Un vértice de borde recto (2 caras) tiene valencia 3 dentro del parche y no cuenta. Una esquina (1 cara) tiene valencia 2. Comprobado con los 5 patrones de `patterns.py`.
