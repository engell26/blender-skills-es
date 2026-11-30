# Fuentes de blender-lowpoly-characters

Etiquetas como en SKILL.md. "Leído" = el investigador abrió la página; "snippet" = solo se vio el fragmento del buscador (sin verificar en la página). Las cifras de blogs de vendedores van marcadas (vendedor): baja fiabilidad. Las URLs se copian tal como están en las notas de investigación.

## Medido por nosotros

- **lab M2** — Blender 5.3.0, experimento propio de bucles de codo bajo un armature (tubo de 8 y 6 lados, 1/2/3 bucles y cuña, giros de 90° y 135°). Cifras completas y límites en `mediciones-m2.md`.
- **pose_test.py --demo** — reproduce M2 con el giro sobre el X local del hueso.

## Fuentes citadas con `[fuente: ...]`

- **Android/Arm** — https://developer.android.com/games/optimize/geometry (leído). Soldado de multitud móvil de 360 tris frente a 11 000 del protagonista único; escena ≈ 210 000 tris por frame a ~30 FPS; exagerar las manos en móvil; triángulos > 10 px² y mallas ≤ 65 535 vértices.
- **Unity PS1 thread** — https://discussions.unity.com/t/where-to-start-if-i-want-create-ps1-style-game-art/714305 (leído). "500 es generoso por personaje"; 3 000 tris en pantalla para toda la escena; 6 huesos por personaje como mucho con 1 vértice por hueso.
- **itch 32-bit jam** — https://itch.io/jam/32-bit-jam/topic/981913/texture-resolution-polygon-count (leído). Snake (MGS1) ≈ 600 tris (afirmación de un foro, sin verificar); un desarrollador apunta a 350–400 para su estilo PS1.
- **Polycount retro FAQ** — https://polycount.com/discussion/226167/retro-3d-art-faq-everything-you-need-to-know-to-create-ps1-n64-dreamcast-etc-3d-art (snippet). 200–400 tris de media por personaje.
- **Tuts+ Ninja** — https://design.tutsplus.com/tutorials/creating-a-low-poly-ninja-game-character-using-blender-part-1--cg-16132 (leído). ≈ 1 200 tris; cilindros de 8 vértices sin tapas en brazos y piernas; 3 bucles en el codo y en la muñeca, 1 extra en el hombro; mano sin dedos separados (dedos pintados); cabeza sin rasgos modelados.
- **Tuts+ Kila** — https://design.tutsplus.com/articles/game-character-creation-series-kila-chapter-2-low-resolution-modeling--cg-25788 (leído). ≈ 10 000 polígonos para un personaje moderno con normal maps; el normal map no arregla la silueta (se prueba con luces apagadas); mantener curvas las zonas alrededor de los ojos; bucles siguiendo grupos musculares.
- **Polycount 2642421** — https://polycount.com/discussion/comment/2642421 (snippet). "Todas las articulaciones deberían tener 3 bucles."
- **Polycount 1635141** — https://polycount.com/discussion/comment/1635141 (snippet). Un bucle en el codo para tener 2 bucles sólidos alrededor.
- **Polycount 1975780 y 1210451** — https://polycount.com/discussion/comment/1975780 , https://polycount.com/discussion/comment/1210451 (snippets). Hombro de ~500 tris con 1 hueso por vértice: los bucles colapsan a 180°, la axila es el punto crítico, 1–2 bucles extra.
- **Polycount 1381136** — https://polycount.com/discussion/comment/1381136 (snippet). 7–8 lados para el cuerpo, 4–6 para miembros.
- **Polycount 2058074** — https://polycount.com/discussion/comment/2058074 (snippet). Personaje < 2k tris: mano de 150–250 tris.
- **Polycount 1666258** — https://polycount.com/discussion/comment/1666258 (snippet). Bucles de ojos y boca solo si la cara se anima.
- **blenderartists 1653202** — https://blenderartists.org/t/how-do-i-fix-this-knee-topology/1653202 (snippet). La mala flexión suele ser de los pesos.
- **blenderartists 623607** — https://blenderartists.org/t/low-poly-character-modeling/623607 (snippet). Ojos y boca en textura si la cara no se anima.
- **TurboSquid guante** — https://www.turbosquid.com/3d-models/gloved-hand-3-fingers-3d-model-1395948 (snippet). Guante de 3 dedos: 226 polígonos; versión de 4 dedos: 306 (polígonos, no tris).
- **CGTrader manos** — https://www.cgtrader.com/3d-models/character/human-anatomy/hands-rigged (snippet). Mano de 5 dedos riggeada: 424 tris; otra de 393; mano FPS de 833.
- **Tripo3D (vendedor)** — https://www.tripo3d.ai/blog/explore/polycount-budgeting-for-realtime-assets (snippet). Ejemplo 40 % cabeza, 30 % manos/arma, 30 % cuerpo/ropa.
- **StudyRaid (poco fiable)** — https://app.studyraid.com/en/read/98272/4419317/triangle-budget-distribution-for-main-characters (snippet). Torso 35–45 %, brazos 15–20 %, piernas 10–15 %.
- **Dota 2 workshop** — https://www.dota2.com/workshop/requirements/legion_commander?l=english (leído). Presupuesto por slot de Legion Commander: 15 500 tris en total en LoD0; porcentajes calculados por nosotros a partir de la tabla (incluye ropa y armadura).
- **Roblox character-bodies** — https://create.roblox.com/docs/en-us/avatar/character-bodies/specifications (leído). Cuerpo de avatar: cabeza 4 000, torso 1 750, cada brazo 1 248, cada pierna 1 248, total 10 742; 15 mallas `_Geo`; hasta 8×10×4 studs.
- **Roblox modeling specifications** — https://create.roblox.com/docs/en-us/art/modeling/specifications (leído). Máximo 4 influencias por vértice; sin influencias en el Root; bones con escala 1 y rotación 0.

## Conflictos entre fuentes

- Techo PS1: 200–400 (FAQ Polycount) / 500 "generoso" (Unity) / ~600–732 (Snake, Crash) / 350–400 (itch). SKILL.md da 300–800 y dice que el techo está más cerca de 500–800.
- Bucles de articulación: 3 (Ninja, Polycount 2642421) frente a 2 (Polycount 1635141). Nuestro M2 da 2 bucles a ±0.4 r como mejor sección y 3 como mejor volumen.
- Reparto por parte: vendedor (40 % cabeza) frente a StudyRaid (torso 35–45 %) frente a Dota 2 (cabeza 19 %). Ninguna fiable. Pendiente: medir modelos CC0.

## Sin fuente (consenso)

- Número par de lados por miembro para que el espejo caiga en aristas; bucle de hombro inclinado desde la axila.
- Unity móvil con 4 influencias por defecto.
- Cabeza + manos ≤ ~40 %.
