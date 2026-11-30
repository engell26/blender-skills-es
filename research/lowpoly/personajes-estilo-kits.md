# Low poly: personajes, estilo y kits modulares — notas de investigación

Fecha: 2026-11-29. Etiquetas: **[leído]** = página abierta y leída; **[snippet]** = solo resultado de búsqueda (sin verificar en la página).
Varias fuentes clave dieron 403 (polycount.com, bistudio wiki, pcgames.de, medium, opengameart); de ellas solo hay snippets.
Las cifras de blogs de vendedores (Tripo3D, Coohom, StudyRaid, Neural4D) se marcan como **(vendedor)**: baja fiabilidad.

---

## 1. Personajes low poly para juego

### 1.1 Presupuestos de triángulos (personaje completo)
- Soldado de multitud móvil (demo "Armies", Arm/Google): **360 tris**; robot protagonista único de CircuitVR: **11 000 tris**. Escena entera ≈ **210 000 tris/frame a ~30 FPS** en móvil; torres de cañón ≈ 3 000 tris por ocupar mucha pantalla. — https://developer.android.com/games/optimize/geometry [leído]
- Ninja low poly de Tuts+ (Blender): **≈1 200 tris** finales. — https://design.tutsplus.com/tutorials/creating-a-low-poly-ninja-game-character-using-blender-part-1--cg-16132 [leído]
- Kila (serie de Antony Ward, Tuts+): presupuesto **≈10 000 polígonos** para personaje "moderno" con normal maps. — https://design.tutsplus.com/articles/game-character-creation-series-kila-chapter-2-low-resolution-modeling--cg-25788 [leído]
- PS1: Snake (MGS1) **≈600 tris** (afirmación de un foro, sin verificar); un dev apunta a 350–400 para su personaje estilo PS1. — https://itch.io/jam/32-bit-jam/topic/981913/texture-resolution-polygon-count [leído]
- PS1: Crash Bandicoot 1 citado como **532 caras** o **732 tris** según el post (contradicción entre posts). — https://polycount.com/discussion/comment/2546781/ [snippet]
- "Estilo PS1": **"500 es generoso por personaje"**, **3 000 tris en pantalla para toda la escena**; Tekken 3 ≈ **2 000 tris** para los 2 luchadores + suelo + FX; PS2 ≈ 3 000 por personaje, juegos de lucha hasta 8 000; Nintendo DS límite duro **2 048 tris/frame**. — https://discussions.unity.com/t/where-to-start-if-i-want-create-ps1-style-game-art/714305 [leído]
- FAQ retro de Polycount: **200–400 tris de media por personaje** y **2 048 tris por frame con backface culling (límite duro)** — el snippet no deja claro la consola (cuadra con DS). — https://polycount.com/discussion/226167/retro-3d-art-faq-everything-you-need-to-know-to-create-ps1-n64-dreamcast-etc-3d-art [snippet]
- Guía de comunidad low poly: "mantén los modelos **por debajo de 1 000 tris**". — https://polycount.com/discussion/comment/2705636/ [snippet]
- NPCs de un juego de iPhone: **918 y 856 tris**. — https://polycount.com/discussion/comment/1977384 [snippet]
- Un revisor de Polycount propone **2–3k tris** como objetivo razonable para un personaje. — https://polycount.com/discussion/comment/2642414/ [snippet]
- (vendedor) Héroe móvil **1 500–5 000 tris**, héroe consola/PC **15 000–50 000**; estilizado flat-shaded 300–3 000 en escritorio. — https://www.tripo3d.ai/blog/poly-count-for-game-assets-how-to-prepare-ai-3d-models [snippet]
- (vendedor) Animal low poly 3.ª persona móvil 1 200–2 000 tris; multitudes 800–1 200. — https://www.coohom.com/article/low-poly-dog-model [snippet]
- Dota 2 Workshop (Valve, oficial), Legion Commander por slot LoD0/LoD1: cabeza 3 000/1 200 (512²), hombros 3 000/1 200 (256×512), brazos 1 500/600 (256²), espalda 3 000/1 200, arma 2 500/1 000, piernas 2 500/1 000 (256×512). Suma slots estándar: **15 500 LoD0 / 6 200 LoD1**. → **LoD1 = 40 % de LoD0** en todos los slots estándar (cálculo propio). — https://www.dota2.com/workshop/requirements/legion_commander?l=english [leído]
- Dota 2: cola de Centaur 500 tris (256²); Tiny "Large" 15 000 tris (2048²). — https://www.dota2.com/workshop/requirements/tiny?l=english [snippet]

**Contradicción:** "PS1" va de 200–400 (FAQ) a 500 "generoso" (Unity) a ~600–732 (Snake/Crash). Los rangos del brief (300–1.5k PS1/móvil) son razonables pero el techo real PS1 está más cerca de 500–800.
**Contradicción LOD:** Android recomienda **−50 % por nivel**; Dota 2 usa **−60 %** (LoD1 = 40 %).

### 1.2 Bucles de deformación en presupuesto bajo
- Ninja (1 200 tris): **3 bucles en el codo**, **3 en la muñeca**, **1 bucle extra en el hombro**, 1 para bíceps y 1 para tríceps; rodilla con un bucle en el centro y otro en la punta (+1 opcional encima). Se aceptan **triángulos en el cuello**. — https://design.tutsplus.com/tutorials/creating-a-low-poly-ninja-game-character-using-blender-part-1--cg-16132 [leído]
- "Todas las articulaciones deberían tener **3 bucles** para deformar bien" (Polycount). — https://polycount.com/discussion/comment/2642421 [snippet]
- Otro revisor: añadir un bucle en el codo para tener **2 bucles sólidos** alrededor. — https://polycount.com/discussion/comment/1635141 [snippet]
- Profesionales: en rodillas y codos usan **"double diamond patches"** o **parches insertados aislados**. — https://polycount.com/discussion/comment/1835879 [snippet]
- "Una sola arista donde colapsar solo funciona si la articulación (hueso) está en la posición óptima." — https://polycount.com/discussion/comment/828560 [snippet]
- Mala flexión a menudo es **pesos** (weights), no falta de bucles. — https://blenderartists.org/t/how-do-i-fix-this-knee-topology/1653202 [snippet]
- Se pueden **terminar bucles** en zonas que no se ven ni deforman para bajar tris. — https://polycount.com/discussion/comment/856730 [snippet]
- Hombro de personaje de ~500 tris con 1 hueso por vértice: los bucles colapsan al rotar 180° y los vértices superiores entran en el torso; la axila es el punto crítico; recomiendan 1–2 bucles extra. — https://polycount.com/discussion/comment/1975780 , https://polycount.com/discussion/comment/1210451 [snippet]
- PS1: "**6 huesos por personaje** como mucho", "1 vértice por hueso" (pesos rígidos). — https://discussions.unity.com/t/where-to-start-if-i-want-create-ps1-style-game-art/714305 [leído]
- Kila/Ward: bucles siguiendo grupos musculares; en dedos y rodillas (1 pivote) usar el patrón de la figura; "si dudas, añade huesos y prueba mientras modelas". — https://design.tutsplus.com/articles/game-character-creation-series-kila-chapter-2-low-resolution-modeling--cg-25788 [leído]

**Contradicción:** 3 bucles por articulación (Ninja, Polycount) vs 2 bucles (otro Polycount). No encontré fuente sobre "2 bucles + cuña (wedge)"; queda para laboratorio.

### 1.3 Lados por sección de miembro
- Ninja: piernas y brazos con **cilindro de 8 vértices**, sin tapas. — Tuts+ Ninja [leído]
- Polycount: **7–8 lados para cuerpo**, **4–6 para miembros**. — https://polycount.com/discussion/comment/1381136 [snippet]
- (vendedor) Perro: muslo 8–10 lados → pata inferior 6. — https://www.coohom.com/article/low-poly-dog-model [snippet]

### 1.4 Manos
- Ninja: **sin dedos separados** (mitón), dedos **pintados en la textura**, pulgar extruido de la palma. — Tuts+ Ninja [leído]
- Personaje "verdadero low poly" (<2k tris total): mano **150–250 tris**. — https://polycount.com/discussion/comment/2058074 [snippet]
- Guante cartoon 3 dedos: **226 polígonos**; versión 4 dedos: **306 polígonos** (TurboSquid/CGTrader; polígonos ≠ tris). — https://www.turbosquid.com/3d-models/gloved-hand-3-fingers-3d-model-1395948 [snippet]
- Mano 5 dedos low poly riggeada: **424 tris**; otra en Sketchfab 393 tris; mano FPS 833 tris. — https://www.cgtrader.com/3d-models/character/human-anatomy/hands-rigged [snippet]
- Exagerar manos en móvil para que se lean ("personajes con manos más grandes"). — https://developer.android.com/games/optimize/geometry [leído]

### 1.5 Cara
- Ninja: cabeza = cubo subdividido 2 veces + To Sphere, con Mirror + Clipping; sin rasgos modelados. — Tuts+ Ninja [leído]
- Ward/Kila: se puede quitar bastante topología de oreja, boca y nariz; "mantener las zonas **alrededor de los ojos lo más curvas posible**". — Tuts+ Kila [leído]
- Consenso de foros: bucles de ojos/boca solo si la cara **se anima**; NPC lejano con ojos pintados y boca cerrada puede ir casi sin bucles; con poca geometría la textura carga la cara; o rasgos por sprites/texturas animadas. — https://polycount.com/discussion/comment/1666258 , https://blenderartists.org/t/low-poly-character-modeling/623607 [snippet]
- Cabeza Dota 2 (slot completo con pelo/casco): 3 000 tris LoD0. — Dota 2 [leído]

### 1.6 Distribución por partes (%)
- (vendedor) Ejemplo: **40 % cabeza, 30 % manos/arma, 30 % cuerpo/ropa**. — https://www.tripo3d.ai/blog/explore/polycount-budgeting-for-realtime-assets [snippet]
- (fuente poco fiable) Torso 35–45 %, brazos 15–20 %, piernas 10–15 %. — https://app.studyraid.com/en/read/98272/4419317/triangle-budget-distribution-for-main-characters [snippet]
- Dota 2 Legion Commander (ratio real de un juego): cabeza 19 %, hombros 19 %, espalda 19 %, arma 16 %, piernas 16 %, brazos 10 % de los 15 500 (cálculo propio; incluye ropa/armadura). — Dota 2 [leído]
- **Contradicción:** cabeza 40 % (Tripo) vs torso 35–45 % (StudyRaid). Ninguna es fiable → medir sobre modelos CC0.

### 1.7 Reglas generales de malla de personaje
- Quitar geometría oculta (bajo camisa, pantalón, zapatos) y soldar; personaje "single skinned" donde se pueda; borrar lo que no afecta a forma ni deformación. — Tuts+ Kila [leído]
- **El normal map no arregla la silueta**: la silueta se corrige a mano (test: luces del viewport apagadas y girar el modelo). — Tuts+ Kila [leído]
- Triángulos > **10 px de área** en pantalla; evitar tris largos y finos (<10 px en una dimensión); preferir casi equiláteros. — Android [leído]
- Límite por malla en móvil **65 535 vértices** (índices de 16 bits). — Android [leído]

---

## 2. Estilo low poly / facetado

### 2.1 Facetado vs suave
- Look facetado = **normales no compartidas** ("no shared vertices"); fijarlo en el DCC antes de exportar. — https://www.gamedeveloper.com/design/how-to-make-low-poly-look-good [leído]
- Malla 100 % facetada: **vértices = caras × 3** (tris); coste de rendimiento considerado despreciable por varios usuarios (sin benchmark). — https://discussions.unity.com/t/smooth-vs-flat-performance-which-answer-is-right/673982 [leído]
- Unity legacy: un vértice se divide si tiene varias normales, UVs o colores → minimizar aristas duras y costuras UV. — https://docs.unity3d.com/462/Documentation/Manual/OptimizeForIntegratedCards.html [snippet]
- Densidad proporcional: **si reduces el tamaño a la mitad, reduce la subdivisión a la mitad**; hacer variantes S/M/L en vez de escalar una. — Game Developer [leído]
- Color plano, la complejidad la pone **la iluminación** (2–3 rebotes de GI bastan); cuidar saturación; contraste cálido/frío entre sol y sombra. — Game Developer [leído]

### 2.2 Color: atlas de paleta/gradiente vs vertex color vs materiales
- Atlas de paleta: una textura pequeña, islas UV colapsadas sobre la celda de color; **sin luz horneada** en el atlas. — https://itch.io/post/15447703 [snippet]
- Add-on "Low Poly Palette": textura de **64 px de alto**, **8 tiras × 8 px**, 2 tiras planas (16 colores) + 6 de gradiente; **ancho de tira ≥ 2 px** (con 1 px el filtrado mezcla vecinos); en motor usar filtro **Point/Nearest**; desactivar mipmaps/compresión si sangra a distancia; **1 paleta = 1 material = 1 draw call**. — https://superhivemarket.com/products/low-poly-palette/docs [leído]
- 80.lv gradient texturing: UV de cada isla sobre una fila de gradiente (modos path/proyección/radial); afirmación: **1 textura 1K ≈ memoria de >40 000 vértices**. — https://80.lv/articles/elevating-gradient-texturing-to-a-standard-workflow-in-blender [leído]
- (vendedor) Paleta compartida de 128 px reduce memoria de textura >95 % por asset. — https://itch.io/blog/797457/optimiz [snippet]
- Vertex color: evita la textura; caja de 150 tris ~1,3 MB con 1024² vs ~4 KB con vertex color (anecdótico); exige dividir vértices/aristas para bordes de color nítidos. — https://www.tripo3d.ai/blog/explore/smart-mesh-vertex-color-workflows-for-low-poly-meshes (vendedor) , https://simplygon.com/features/vertexcolorcasting [snippet]
- Synty POLYGON: variantes de color como **texturas de paleta alternativas** ("x10 alternative texture colors"), no texturas por asset. — https://assetstore.unity.com/packages/3d/environments/urban/polygon-battle-royale-low-poly-3d-art-by-synty-128513 [snippet]

### 2.3 PS1 (hardware real → reglas de estilo)
- VRAM **1 MB** (1024×512 × 16 bit) compartida entre framebuffers, texturas y CLUTs; resolución progresiva **256×224 a 640×240**; CLUT **4 bit (16 colores)**, **8 bit (256)**, directo 15 bit; cache de textura 2 KB; 90 000 polys/s con textura+luz+Gouraud, 180 000 solo textura, 360 000 flat. — https://en.wikipedia.org/wiki/PlayStation_technical_specifications [leído]
- Página de textura fija **256×256** (en 4 bit ocupa 64 halfwords de ancho). — https://psdevwiki.com/ps1/GPU , https://gist.github.com/jbreckmckye/8a900ed1cfea0654f2e0a13aaa0da95a [snippet]
- Rasterizador **solo acepta coordenadas enteras** (sin subpíxel) → vértices saltan a la rejilla de píxeles; **mapeo afín** (sin corrección de perspectiva) → texturas que nadan; **sin z-buffer** (ordering tables con Z medio por polígono); dithering por hardware; **subdividir polígonos grandes** reduce el warping. — https://pikuma.com/blog/how-to-make-ps1-graphics [leído]
- Texturas PS1: **256×256 máximo absoluto, 128×128 máximo común**, 128×256 raro. N64: 64×64 (4 bit), 64×32, 32×32 (hasta 16 bit); textura + mips en **4 KB de TMEM**. — FAQ Polycount [snippet]; https://hackaday.com/2023/09/19/implementing-megatextures-on-real-nintendo-64-hardware [snippet]
- Twisted Metal: 128×128 en vehículos. Con 15 bit, 1 MB ≈ 550 000 texels ≈ 30 texturas de 128². — itch.io 32-bit jam [leído]
- Emulación: sin filtrado bilineal, sin mipmaps, sin compresión, resolución ~320×240 con escalado nearest; snapping de vértices en shader (redondeo en espacio de pantalla o menor precisión). — Unity PS1 thread [leído]; https://www.3daistudio.com/blog/ps1-graphics-how-to-make-ps1-style-3d-models [snippet]
- **Contradicción:** "textura 32 px máx." (neoshaman, Unity) vs "128 común / 256 máx." (FAQ Polycount, itch). La de 256/128 cuadra con el hardware (página 256²); 32 px es más bien N64.

### 2.4 Proporciones exageradas / legibilidad
- Exagerar formas para pantallas pequeñas, p.ej. manos más grandes. — Android [leído]
- Estilo: legibilidad > realismo; probar siluetas en gris a varias distancias. — https://rocketbrush.com/blog/shape-language-in-game-character-design-how-to-make-characters-readable-and-consistent [snippet]
- La forma debe leerse "desde todos los ángulos". — Game Developer [leído]
- No encontré ninguna fuente con ratio numérico de cabezas/manos para low poly (hueco).

### 2.5 Tamaños de textura típicos
- PS1 128² (máx. 256²); N64 32²–64²; Dota 2 por pieza 256²–512² (hasta 2048² para modelos grandes); paletas 64 px de alto (add-on) o 128 px (vendedor). — fuentes arriba.

---

## 3. Kits modulares de entorno

### 3.1 Rejilla y tamaño de módulo
- Skyrim (GDC 2013, Burgess/Purkeypile): **128 unidades ≈ 6 pies ≈ 2 m** (personaje); huella equilátera común **512×512×512**; proporcionales 256×256×768, 256×256×1024; los sub-kits deben ser **múltiplos** (256³ casa con 512³; **256³ no casa con 384³**). — https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal [leído]
- Skyrim: **snap de rejilla = ½ de la huella**, preferir snaps grandes; pasillos teselan en 1 eje, salas en 2; **no teselar en los 6 ejes**; sub-kit aparte para apilar en vertical. — https://www.gamedeveloper.com/design/skyrim-s-modular-approach-to-level-design [leído]
- Huella = límites completos de la pieza (incl. espacio negativo), no el espacio transitable; solo las caras de unión tocan el borde. — Slides + Game Developer [leído]
- Kit métrico (Ian London): personaje 2 m, **huella 3×3×3 m**, múltiplos 6×6×6, 3×6×6; pilares 6 o 9 m; snap 1,5 m; subrejilla **0,25 m** (1/12 de huella: divide en 1/2, 1/3, 1/4, 1/6); media-subrejilla 0,125 m. — https://ianlondon.github.io/posts/modular-level-kit-geometry [leído]
- Unreal: rejilla por defecto de **100 cm**, muros 400–600 cm; potencia de 2 opcional ("Use Power of Two Snap Size"); Epic: ambas válidas; UEFN/Fortnite: rejilla **512 cm**. — https://forums.unrealengine.com/t/modular-environments-and-the-grid/283070 , https://forums.unrealengine.com/t/what-dimensions-should-grid-structure-pieces-be/833724 [snippet]
- Potencia de 2: divide limpio (100 → 25 → 12,5 es incómodo); 384 no es potencia de 2 pero es múltiplo de 128. — https://forums.unrealengine.com/t/base-10-or-power-of-2-grid-snaps-and-sizes-which-do-you-prefer/145166 [snippet]
- Convención: potencias de 2 en Source 1 y motores antiguos; 1 y 10 en Unity. — https://book.leveldesignbook.com/process/blockout/metrics [leído]

### 3.2 Pivote
- Skyrim: por defecto **centro del plano del suelo (abajo-centro)**; excepciones: tuberías → pivote en el borde (bisagra), plataformas → base de la plataforma, alcobas → borde. Cambiar pivote tarde obliga a actualizar muchas instancias. — Slides + Game Developer [leído]
- Ian London: origen = **centro del bounding box de la huella** (no del volumen ni media de vértices); greebles: centro de la cara que toca la pared/suelo; escaleras: huella desplazada media altura. — Ian London [leído]
- **Contradicción:** abajo-centro (Bethesda) vs centro de la huella (Ian London). Ambas válidas si son consistentes en todo el kit.

### 3.3 Grosor de muro, juntas y costuras
- Ian London: grosor **0,125 m**; superficies 0,125 m dentro del plano de la huella (1,375 m desde el centro en huella de 3 m); margen 0,125 m alrededor de paneles para que piezas perpendiculares no se crucen; huecos (puertas/ventanas) llegan al borde de la huella para que el marco case. — Ian London [leído]
- WoLD (UE5): muro de **20 uu** de grosor, 300–400 uu de alto. — https://www.worldofleveldesign.com/categories/ue5/guide-to-scale-dimensions-proportions.php [leído]
- Level Design Book: muro interior Unreal **20×300 cm**, Unity 0,1×3,0 m, Source 16×128 in, real EE.UU. 6×96 in. — Level Design Book [leído]
- **Contradicción grosor:** 0,1 m (Unity/LDB), 0,125 m (Ian London), 0,2 m (UE/WoLD).
- Skyrim: predeterminar grosor de suelo; **nunca suelo y techo coplanares** (z-fighting); dejar hueco para "agujeros, particiones, triggers". — Slides [leído]
- Ocultar costuras: arco que sigue paredes/techo/suelo ("Pivot and Flange"), buena iluminación y AO. — Game Developer [leído]
- Costuras de lightmap: ~**2 px de padding por isla (4 px entre islas)**; ajustar UVs de lightmap a la rejilla de texels; poner cortes en las esquinas y taparlos con columnas; combinar mallas en el DCC elimina la costura; Unity "Stitch Seams". — https://polycount.com/discussion/comment/1393625 [snippet]; https://docs.unity3d.com/Manual/troubleshooting-lightmapping-quality [snippet]; foros UE [snippet]
- Las piezas deben encajar perfecto o **solapar un poco** para evitar "edge bleeding". — https://forums.unrealengine.com/t/modular-environments-and-the-grid/283070 [snippet]

### 3.4 Métricas de jugabilidad
| Medida | Unreal (cm) | Unity (m) | Source (in) | Real EE.UU. | Fuente |
|---|---|---|---|---|---|
| Jugador (ancho×alto) | 60×176 (cápsula half-height 88) | 1,0×1,8–2,0 | 32×72 | 20×69 in | LDB [leído] |
| Altura de ojos | 152 | 1,5–1,7 | 64 | 66 in | LDB [leído] |
| Pasillo mínimo | 150 | 2,0 | 64 | 48 in | LDB [leído] |
| Puerta (ancho×alto) | 110×220 | 1,25×2,5 | 56×112 | 36×80 in | LDB [leído] |
| Peldaño (alto×fondo) | 15×25 | 0,1×0,15 | 8×12 | 7×11 in | LDB [leído] |
- WoLD UE5: personaje **180 uu**; puerta **110–140 × 210–230 uu** (+10–20 de marco); peldaño **15 uu de alto × 30 de fondo**; muro de 300 uu = 20 peldaños de 15. — WoLD [leído]
- Packt (UE Physics Essentials): puerta 210–230 × 110–140; peldaño 15 alto, 30 largo, 200 ancho. — https://packtpub.com/en-ie/product/unreal-engine-physics-essentials-9781784394905/chapter/1-math-and-physics-primer-1/section/common-measurements-in-unreal-engine-4-ch01lvl1sec05 [snippet]
- Pasillo mínimo = **≥ 2 anchos de jugador** (LDB); Skyrim: "espacio transitable más estrecho = mínimo **2 anchos de personaje**". — LDB [leído], Game Developer [leído]
- Escaleras: rellano cada **12–16 peldaños**, pendiente **30–35°**. — LDB [leído]
- Skyrim: IA navega hasta **60°**; para kits, rampas de **30–45°**; un único tamaño de marco de puerta en todos los kits. — Game Developer [leído]
- TF2 (unidades Source): caída máx. sin daño 256; muros 128 o 256 de alto; plataformas sin barandilla 64 o 128. — LDB [leído]
- Salto: hueco de 3 m = 0 % dificultad, 10 m = 100 % (ejemplo de diseño racional). — LDB [leído]
- Prototipo 3.ª persona: cobertura **0,85 m**, agachado 0,65 m, gatear 0,75 m, puerta mínima 3 m (unidades inconsistentes en el post). — https://coreydelorenzo.squarespace.com/designblog/2019/6/22/level-design-metrics [snippet]
- Clase de LD: pasillos/salas 2,7–3,6 m; distancia entre coberturas 2–3 m; camino principal ~5 m, secundario ~3 m. — https://sites.google.com/carthage.edu/game-design/lessons/level-design-iii [snippet]
- **Contradicciones:** puerta UE 110×220 (LDB) vs 110–140×210–230 (WoLD); peldaño UE fondo 25 (LDB) vs 30 (WoLD); Unity peldaño 0,1×0,15 (LDB, inusualmente corto) vs real 7×11 in (17,8×27,9 cm); pasillo mínimo 1,5 m (UE) vs 2,0 m (Unity) vs 2,7 m (clase).

### 3.5 Texturas tileables, trim sheets, texel density
- Ian London: **2048 px por pared de 3 m → 682,66 px/m**; tolerancia **±25 %** por escalado; panel de 1 m a 512 px/m → 512²; mapear la rejilla UV de texturas tileables a la huella. — Ian London [leído]
- 80.lv gótico (vista cenital): **512 px/m** en casi todos los assets. — https://80.lv/articles/making-of-a-modular-gothic-environment-with-procedural-systems-trim-sheets-custom-shaders [snippet]
- 80.lv estación espacial: 2048 px en plano de 4×4 m (= 512 px/m) como referencia de densidad para el trim sheet. — https://80.lv/articles/see-how-to-set-up-a-space-station-modular-environment-with-maya-unreal-engine-5 [snippet]
- Trim sheet: fijar **primero las alturas de las tiras**, luego dimensionar biseles y paneles a ellas. — https://morphic.com/3d-glossary/trim-sheet [snippet]
- Trim sheet bien hecho tiene en cuenta la texel density del proyecto (misma moldura en varios tamaños). — https://www.patreon.com/posts/lets-talk-about-94999921 [snippet]
- Beneficio: ahorra memoria y draw calls. — https://polycount.com/discussion/comment/2703410 [snippet]
- Trims en superficies curvas grandes dejan costuras visibles. — https://gamedev.net/forums/topic/706491-need-advices-on-creating-modular-environment/5424309/ [snippet]
- No encontré fuente con alturas de tira concretas (64/128/256 px) → hueco.

### 3.6 Producción, nomenclatura, kitbashing
- Skyrim: 2 artistas de kit + 8 level designers, **7 kits → 400+ celdas** en ~30 meses; Cueva usado 200 veces, Nórdico 150, Ratway 2; sub-kit de pasillo de cueva ≈ 50 piezas; Ratway hall 7 piezas. — Slides + Game Developer [leído]
- Fases: concepto ~1 semana, prueba 1–3 semanas, graybox 1–4 semanas (empezando por el sub-kit más usado), build-out meses; **terminar una pieza al 100 % antes de hacer variantes**. — Game Developer [leído]
- Nomenclatura: sufijo **01/02** = variantes, **L/R** = espejadas; pasillos 1Way/2way/3way/4way; decidir nombres pronto. Ian London: `[Kit].[Subkit].[Tipo].[Desc].[Versión].[L/R]`. — Game Developer, Ian London [leído]
- Kitbashing / "kit mashup": mezclar kits contra la fatiga visual; kits "Platform" y "Glue" de transición; "abolir copiar/pegar"; stress test: hacer bucles, apilar, salas con pilares; evitar piezas parche. — Slides + Game Developer [leído]

---

## Consenso sin fuente
- Personaje low poly en **T-pose o A-pose**, simétrico con Mirror; número par de lados por miembro para que el espejo caiga en aristas.
- Pies low poly como bloque único sin dedos; dedos de pie solo si se ven descalzos.
- Triángulos permitidos en zonas que no deforman (cuello, costados, interior de muslos), no en el pliegue de la articulación.
- Bucle de hombro inclinado (diagonal desde axila) en vez de anillo vertical, para elevar el brazo.
- En facetado, alinear las aristas con los planos de la forma (cada cara = un plano de luz), y triángulos de tamaño similar en todo el modelo.
- Paleta: escalar las islas UV a casi cero en el centro de la celda (no en el borde) para que el filtrado/mips no mezclen colores.
- Kits: piezas mínimas = muro, esquina interior, esquina exterior, muro con puerta, muro con ventana, suelo, techo, remate.
- Snapping en Blender: Increment/Absolute Grid Snap con la unidad de la rejilla del kit; aplicar escala antes de exportar.
- Kitbashing con assets de distinta procedencia requiere igualar texel density y paleta para que no se note.

---

## Candidatos a regla
1. **Presupuesto por tier (tris totales):** retro PS1 300–800 (media histórica 200–600); móvil/estilizado 1 000–3 000 (héroe hasta 5 000); multitud móvil ~360; moderno con normal map ≥10 000. — Android, Unity PS1, itch, Tuts+ Kila/Ninja, Polycount.
2. **LOD:** cada nivel = 40–50 % del anterior (Android −50 %, Dota 2 LoD1 = 40 %). No hacer LOD de objetos ya muy bajos. — Android, Dota 2.
3. **Tamaño mínimo de triángulo:** ≥10 px² en la distancia de cámara objetivo; ningún lado <10 px proyectado. — Android.
4. **Miembros:** 8 lados en brazos y piernas a ~1 200 tris; 6 (o 4) en antebrazo/pantorrilla si el presupuesto es <800; 7–8 en torso. — Tuts+ Ninja, Polycount 1381136.
5. **Articulaciones de bisagra (codo, rodilla, muñeca):** 3 bucles en presupuesto ≥1 000 tris; 2 bucles como mínimo absoluto, con el bucle central exactamente en el pivote del hueso. — Ninja, Polycount 2642421 / 1635141 / 828560.
6. **Hombro y axila:** al menos 1–2 bucles extra y probar la pose de brazo elevado 90° y 180° antes de dar por buena la malla. — Ninja, Polycount 1975780/1210451.
7. **Mano según presupuesto:** <2k tris → mitón + pulgar (150–250 tris por mano, dedos pintados); estilizado 3–4 dedos ≈ 230–310 polígonos; 5 dedos riggeable ≈ 400 tris. — Polycount 2058074, TurboSquid, CGTrader, Ninja.
8. **Cara:** si no hay animación facial, ojos/boca en textura y 0 bucles faciales; si se animan, bucles cerrados de ojo y boca y flujo nariz-boca. — Foros Polycount/BA, Kila.
9. **Silueta primero:** la silueta se arregla con geometría; normal map o textura no la salvan; revisarla con luces apagadas desde ≥3 vistas. — Kila, Game Developer.
10. **Densidad proporcional al tamaño:** a mitad de tamaño, mitad de subdivisiones; variantes S/M/L en lugar de escalar. — Game Developer.
11. **Paleta/atlas:** 1 textura pequeña (64–256 px), celdas ≥2 px (mejor 8 px), filtro Nearest, sin mipmaps si sangra, 1 material por asset (1 draw call). — Low Poly Palette, itch, 80.lv.
12. **Facetado:** vértices finales ≈ tris × 3; usar Flat Shading por cara (aristas duras) solo si el estilo lo pide; contar vértices exportados, no los del viewport. — Unity forum, Unity docs.
13. **PS1 auténtico:** textura ≤128² (máx. 256²) en 4 bit (16 colores) u 8 bit (256); nearest, sin mipmaps; render a ~320×240; subdividir polígonos grandes del suelo/paredes para limitar el warping afín. — Wikipedia, Pikuma, FAQ Polycount, itch.
14. **Rejilla del kit:** todas las huellas múltiplos de una unidad base (p.ej. 2/4/8 m, 3/6/9 m o 256/512 uu); snap = ½ huella; subrejilla 1/12 de huella si hace falta detalle. — Skyrim, Ian London.
15. **Pivote único por kit:** abajo-centro de la huella (o centro de la huella), consistente en todas las piezas; excepciones documentadas (bisagra en tuberías). — Skyrim, Ian London.
16. **Juntas:** muros 0,1–0,2 m de grosor colocados dentro de la huella; huecos de puerta llegan al borde; suelo y techo nunca coplanares. — Ian London, WoLD, LDB, Skyrim.
17. **Métricas base (cm):** jugador 176–180; puerta 110–140 × 210–230; pasillo ≥150 y ≥2 anchos de jugador; peldaño 15 × 25–30; rampa 30–45°; rellano cada 12–16 peldaños. — LDB, WoLD, Skyrim.
18. **Texel density del kit:** fija una (p.ej. 512 px/m o 682,66 px/m) y mantén todas las piezas dentro de ±25 %. — Ian London, 80.lv.
19. **Trim sheet:** decidir alturas de tira antes de modelar y dimensionar biseles/molduras para que caigan en esas tiras a la texel density del kit. — Morphic, Patreon.
20. **Costuras de lightmap:** ≥2 px de padding por isla, cortes en esquinas tapados por columnas/molduras, o combinar mallas antes de exportar. — Polycount 1393625, Unity docs, foros UE.

---

## Para medir en laboratorio (Blender 5.x)
- **Codo 2 vs 3 bucles vs 2 + cuña:** cilindro de 8 lados con armature de 2 huesos, doblar 90° y 135°; medir pérdida de volumen (área de la sección en el pliegue) y autointersección. Repetir con 6 lados.
- **Hombro:** pose 90° y 180° de elevación con 1, 2 y 3 bucles; medir vértices que entran en el torso.
- **Coste real de manos:** construir mitón+pulgar, 3 dedos y 5 dedos (dedos de 4 y 6 lados, 2–3 segmentos) y contar tris; verificar los rangos 150–250 / ~300 / ~400.
- **Distribución por partes:** medir % de tris por grupo de vértices (cabeza, torso, brazos, manos, piernas) en 5–10 personajes CC0 (p.ej. Quaternius, Kenney) para sustituir las cifras de vendedores.
- **Facetado ×3:** exportar a glTF el mismo modelo smooth y flat y contar vértices en el archivo; comprobar vértices = tris × 3.
- **Sangrado de paleta:** atlas de 64 px con celdas de 1, 2, 4 y 8 px; render a distancia con Linear vs Closest y con/sin mipmaps (en EEVEE y en un visor glTF); ver qué tamaño mínimo de celda no mezcla.
- **Regla de 10 px:** script que proyecta cada tri a la cámara objetivo (p.ej. 1080p, personaje a 10 m) y reporta % de tris <10 px²; usar para decidir presupuesto/LOD.
- **Silueta vs presupuesto:** decimar un personaje a 300, 800, 1 500, 3 000 tris y medir IoU de silueta contra el original a 64, 128 y 256 px de alto; encontrar el codo de la curva.
- **LOD 40 % vs 50 %:** misma métrica de IoU para LoD1 al 40 % y 50 %.
- **Warping afín PS1:** shader/compositor que emule mapeo afín; medir cuánto hay que subdividir un plano de suelo (1, 4, 16 quads) para que el error sea <N px.
- **Encaje de kit:** generar piezas de 256/512/384 y comprobar huecos/solapes al combinarlas por snap; script que verifica que bounding boxes son múltiplos de la unidad base y que el origen está en abajo-centro.
- **Texel density:** script que calcula px/m por cara para un kit y marca piezas fuera de ±25 % del objetivo.
- **Coplanaridad:** detectar caras coplanares solapadas entre piezas de kit apiladas (z-fighting) con un test de distancia <0,001 m y normales opuestas/iguales.
