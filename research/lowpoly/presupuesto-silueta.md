# Low poly para juegos: presupuestos de polígonos y economía de silueta

Investigación del 2026-11-29. Etiquetas: [leído] = leí la página; [snippet] = solo resultado de búsqueda.
Polycount (foro y wiki) y O'Reilly devolvieron 403, así que de ellos solo hay snippets.
Ojo: "polígonos", "caras" y "tris" se mezclan en las fuentes. Un quad = 2 tris. Las cifras de marketing suelen decir "polígonos" sin aclarar.

---

## 1. Presupuestos de triángulos

### 1a. Por frame (totales de escena)
- Unity (manual 2019.2): móvil ≤ 100 000 vértices por frame; PC de 200 k a 3 M según la GPU. El conteo de Unity es mayor que el del DCC porque divide vértices con varias normales, UV o colores. https://docs.unity3d.com/2019.2/Documentation/Manual/OptimizingGraphicsPerformance.html [leído]
- Unity, guía antigua para iPhone 3GS: ≤ 40 000 vértices visibles; < 10 000 en GPUs MBX (histórico). https://docs.unity3d.com/2017.3/Documentation/Manual/MobileOptimisation.html [snippet]
- Android/Arm, demo "Armies" (Unity, móvil 64 bit): ~210 000 tris por frame a ~30 fps estables. https://developer.android.com/games/optimize/geometry [leído]
- Azur Games, móvil midcore en dispositivos débiles: de 100 000 a 150 000 tris por frame. https://azurgames.com/blog/optimizing-midcore-games-balancing-high-quality-graphics-and-performance-polygon-management [leído]
- Meta, VR standalone: de 300 000 a 500 000 tris por frame en Quest 1 y de 750 000 a 1 000 000 en Quest 2. Son totales de frame, no por personaje: nivel, personajes, partículas y UI comparten el presupuesto. https://developers.meta.com/horizon/blog/art-direction-for-all-in-one-vr-performance/ [leído]
- Meta, PC-VR (Rift): de 1 a 2 M tris o vértices por frame, y de 500 a 1000 draw calls. https://developers.meta.com/horizon/documentation/native/pc/dg-performance-guidelines/ [snippet]
- En VR cada draw call y cada malla se dibujan 2 veces, una por ojo. https://developers.meta.com/horizon/documentation/web/webxr-perf-workflow/ [snippet]
- CryEngine 3 (PC/consola de la época de Crysis), presupuesto por frame: total 1 042 000 tris y 1940 draw calls. Desglose: terreno 50 k, vegetación 40 k, "brushes" (arquitectura estática) 600 k, entidades 300 k, personaje en primera persona 75 k, carreteras 30 k, decals 20 k, partículas 2 k. Máximo 2000 draw calls; cada material cuesta ≥ 2 draw calls, o 3 con sombras. https://www.cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/1310836 [leído]

### 1b. Personaje héroe / jugador
**Era PS1/N64 (estilizado)**
- Cloud (FFVII, PS1), modelo de batalla: ~900 polígonos; la Buster Sword, 50–100. Fuente: Square Enix en el PlayStation Blog. https://blog.playstation.com/?p=390251 [snippet]
- La cara de Sir Daniel (MediEvil, PS1) tenía ~60 polígonos; la de Kazuya (Tekken, PS1), ~100 (estimado). https://blog.playstation.com/2019/12/16/the-polygonal-evolution-of-5-iconic-playstation-characters/ [leído]
- Snake en MGS1: ~690 polígonos (foro, sin fuente). https://steamcommunity.com/discussions/forum/12/1489992713700886120 [snippet]
- Mario en SM64: entre 800 y ~1213 tris; las dos fuentes son flojas y se contradicen. https://itch.io/post/7783302 [snippet]
- Gran Turismo 1: ~300 polígonos por coche. https://www.gtplanet.net/?p=115114 [snippet]
- Packs comerciales de estilo PSX: humanos de 952 a 1248 tris. [snippet, itch.io, sin URL estable]

**Era PS2/Xbox**
- Kratos (PS2): 5700 polígonos en total, de los que 1200 son de la cara (21 %). https://blog.playstation.com/2019/12/16/the-polygonal-evolution-of-5-iconic-playstation-characters/ [leído]
- Snake en MGS2: > 4000 (GamingBolt); ~3800 según un foro. https://gamingbolt.com/metal-gear-solid-2-a-technical-retrospective-of-hideo-kojimas-masterpiece [snippet]
- Ratchet en el primer juego (PS2): 6856 tris (conteo de un usuario). https://polycount.com/discussion/comment/2546781/ [snippet]
- GT3/GT4: ~3000 polígonos por coche. https://www.gtplanet.net/?p=115114 [snippet]
- Half-Life 2: de 2500 a 5000 tris por personaje. Fuente: Unity 4.6 "Modeling optimized characters". https://docs.unity3d.com/460/Documentation/Manual/ModelingOptimizedCharacters.html [leído]

**Era PS3/360**
- La misma doc de Unity: AAA de PS3/360 con 5000–7000 tris por personaje. [leído, misma URL]
- CryEngine 3: personaje principal de 9 500 a 11 500 tris en PC y consola, con todas las partes y accesorios pero sin armas. En consola carga el LOD1, ~50 % del de PC. https://cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/1310905 [leído]
- Kratos (PS3): 64 000 en total y 5700 en la cara. Ratchet en Tools of Destruction: 23 869. [leído / snippet]

**Moderno (PS4/PC)**
- Overwatch: 30 000 tris en el LOD0 del héroe, más 15 000 del arma (7500 por arma si lleva dos). 4 LODs, cada uno a la mitad del anterior. Textura de 2048² para el héroe y 1024² para el arma. https://www.gosugamers.net/overwatch/news/35188-interesting-insight-into-overwatch-tech-art [snippet]
  - **Contradicción:** el 3D Artist's Handbook da 45k/22k/11k/5.5k. https://sidney-eliot.github.io/3d-artists-handbook/theory/optimization [leído]. La fuente más cercana al estudio original da 30k.
- Hunt: Showdown (CryEngine 5): cazadores con LOD0 de 35 000 a 70 000 tris, grunts de 25 000 a 35 000, jefes de 25 000 a 45 000. https://www.cryengine.com/docs/static/engines/cryengine-5/categories/23756816/pages/23307976 [snippet; la página no se pudo leer entera]
- Recopilación del 3D Artist's Handbook (sin fuentes primarias en su mayoría): Fortnite 2017 con LOD0 de 23k, CoD Ghosts 23k, Rainbow Six Siege 40k, The Order 1886 100k, FFXV 100k (20k de pelo), SF5 80k (más de la mitad en la cabeza), Lady Dimitrescu 350k. https://sidney-eliot.github.io/3d-artists-handbook/theory/optimization [leído]
- Kratos (PS4): 80 000 en total y 32 000 en la cara (40 %). [leído]
- FFVII Remake/Rebirth, Cloud: ~110 000 / ~220 000. [snippet]

**Móvil**
- Unity 4.6: de 300 a 1500 polígonos por malla en móvil y de 1500 a 4000 en escritorio; ≤ 30 huesos en móvil; 2–3 materiales por personaje; una sola SkinnedMeshRenderer por personaje. [leído]
- Azur Games, shooter AAA móvil: personaje de 5000–8000 tris. Railroad Empire: personaje de 1000 tris. [leído]
- Android/Arm: el robot de CircuitVR (un único personaje en escena) tiene 11 000 tris; los soldados de Armies (cientos en pantalla), 360 tris cada uno. https://developer.android.com/games/optimize/geometry [leído]
- Foro de Polycount: unos 1500 tris como punto de partida para un personaje móvil, o < 1000 tris en low poly. [snippet]
- Adobe: personaje móvil de ~500 polígonos y objeto de fondo de ~100. https://www.adobe.com/uk/products/substance3d/discover/how-to-create-low-poly-3d-models-and-characters.html [snippet]
- Las guías de IA o SaaS (Tripo, neural4d, Sloyd) dan de 1.5k a 30k para un héroe móvil. Las descarto como fuente: se contradicen entre sí, y 15k–30k es un outlier. [snippet]

**NPC / personajes secundarios**
- CryEngine 3: no principales de 3 500 a 16 500 tris en PC y de 1 200 a 8 000 en consola. [leído]
- Regla de Android: más objetos en pantalla → menos tris por modelo (11 000 vs 360). [leído]

**VR**
- Meta no publica cifras por personaje, solo el total por frame. Recomienda LOD jerárquico de personaje y de huesos faciales. [leído]

### 1c. Armas
- Arma en primera persona, AAA: tope de 30 000 tris y objetivo de 20 000 ("visto en varios estudios"). https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ [leído]
- Foros de Polycount: 40k "no es raro" en un FPS AAA moderno, o 15k en otro hilo. [snippet]
- Overwatch: 15 000 por arma (tercera persona con cámara en primera). [snippet]
- Buster Sword (PS1): 50–100. [snippet]
- **Contradicción en móvil:** Tripo dice 10–20k en un artículo y < 5k en otro. [snippet; fuente poco fiable]
- El modelo de mundo del arma se reduce respecto al de primera persona. https://80.lv/articles/production-of-3d-weapons-for-video-games/ [leído]

### 1d. Props y edificios (Fortnite/UEFN, oficial de Epic)
Fuente: https://dev.epicgames.com/documentation/fortnite/fortniteready-assets-best-practices-in-fortnite [leído]
- LOD0 máximo en polígonos:

  | Complejidad | Pequeño | Mediano | Grande |
  |---|---|---|---|
  | Simple | 400 | 900 | 2500 |
  | Media | 700 | 2000 | 6000 |
  | Compleja | 1200 | 4000 | 9000 |

- Vértices por tamaño relativo al jugador (que mide 192 cm): pequeño (≤ medio personaje) ≤ 1000; mediano (≤ un personaje) ≤ 3000; grande (> un personaje) ≤ 5000.
- Ejemplos LOD0/LOD3 en vértices: árboles 1700/150, 5000/1200 y 15000/2000; rocas 600/50, 1200/100 y 2500/150; props 900/60, 1500/150 y 3200/250; vehículos 1200/200, 6000/400 y 9000/1000.
- Cuidado por encima de 20 000 vértices sin LODs. 3 LODs, cada uno a la mitad de polígonos que el anterior. Texturas ≤ 2048, y 512² en Switch y móvil. Un material por malla, sobre todo en Switch y móvil.
- Android/Arm, demo Armies: la torre-cañón es el objeto más grande (~3000 tris) "porque ocupa mucha pantalla". [leído]
- Azur Games, rascacielos móvil: LOD0 ~7000, LOD1 2000/1500, LOD2 700/300. [leído]
- Kits modulares indie (no AAA): una pared lisa de 3×3 m tiene 24 tris; con puerta, 56. Un muro de 2×3 m con ventana tiene 250 tris (foro). [snippet]

### 1e. Vehículos
- Fortnite: de 1200 a 9000 vértices en LOD0 según tamaño (tabla anterior). [leído]
- Gran Turismo: ~300 (GT1), ~3000 (GT3/4) y ~500 000 (GT7, cifra de marketing). [snippet]
- Forza (Simplygon): más detalle en la parte trasera del coche, porque es lo que más ve el jugador. Los coches rápidos aceptan LOD más agresivo. https://developer.microsoft.com/en-us/games/articles/2025/12/level-of-detail-vehicle-models-simplygon/ [leído]

### 1f. Switch / handheld
- No encontré presupuestos oficiales por asset. Epic trata Switch como móvil: texturas de 512² y un material por malla. [leído]
- The Witcher 3 en Switch: 720p en dock y 540p en portátil. A menor resolución, menos píxeles por triángulo, así que conviene bajar la densidad. https://www.nintendolife.com/news/2019/06/the_witcher_3_on_switch_runs_at_540p_portable_720p_docked [snippet]

---

## 2. Dónde gastar polígonos

### 2a. Silueta frente a interior
- Android/Arm: un ejemplo de 584 tris se ve igual que uno de 704 en sombreado tras quitar "aristas que no contribuyen a la silueta" (−17 %). Recomienda centrarse en las formas grandes de la silueta, no en detalles finos. [leído]
- Para LOD: reducir primero las zonas planas y conservar la silueta. [leído]
- Epic/Fortnite: reducir según la silueta, de modo que sea consistente desde todos los ángulos entre LODs. https://dev.epicgames.com/documentation/fortnite/level-of-detail-lod-best-practices-in-fortnite [snippet]
- Meta: comprobar si la silueta sigue siendo distinta al quitar aristas por optimización, y cómo quedará el detalle horneado en el normal map. https://developers.meta.com/horizon/design/art-and-performance/ [leído]
- Polycount: la regla para modelar un detalle es que cambie la silueta o, si es cóncavo, que proyecte una sombra visible. Si no cumple ninguna, va al normal map. https://polycount.com/discussion/comment/2259707 [snippet]
- Overwatch: la geometría se concentra en manos, cara y armas, mucho más densas que piernas o espalda. https://80.lv/articles/overwatch-technical-overview [leído]
- Kratos: la cara pasa de ~21 % del total (PS2) a ~9 % (PS3) y a ~40 % (PS4). Street Fighter 5 pone más del 50 % en la cabeza. La fracción para la cara depende del juego; no es universal. [leído]
- Arma en primera persona: gasta más tris en lo más cercano a la cara (la mira trasera con ADS) y dobla los lados de cañones que se vean poligonales. [leído]
- Android: exagerar formas pequeñas (manos más grandes, por ejemplo) para que se lean en pantallas pequeñas. [leído]

### 2b. Curvatura: lados de cilindros y esferas
- No hay regla publicada por píxeles en ninguna fuente de juegos que encontré. [búsquedas sin resultado]
- Defaults de herramientas: ProBuilder 6 lados (rango 4–64; versiones antiguas, 8 lados con rango 4–48). Blender `primitive_cylinder_add` usa 32. https://docs.unity3d.com/Packages/com.unity.probuilder@5.1/manual/Cylinder.html [snippet]
- Derivado (ya en nuestra skill blender-hard-surface, lab E4): la sagita es 1 − cos(π/N). N mínimo para un error de silueta < tol px con diámetro H px: N = ⌊π / acos(1 − 2·tol/H)⌋ + 1.

  | H px | tol 0.5 | tol 1 | tol 2 | tol 4 |
  |---|---|---|---|---|
  | 10 | 7 | 5 | 4 | 3 |
  | 20 | 10 | 7 | 5 | 4 |
  | 50 | 16 | 12 | 8 | 6 |
  | 100 | 23 | 16 | 12 | 8 |
  | 200 | 32 | 23 | 16 | 12 |
  | 500 | 50 | 36 | 25 | 18 |

- Tolerancia razonable: Simplygon da por buenos ~1 px de error por defecto y a menudo de 2 a 4 px en saltos de LOD. Godot usa 1 px por defecto ("perceptualmente sin pérdida"). Para low poly estilizado, tol de 2–4 px es defendible. Ver §4.
- Nota de Polycount: pasar la sección de un miembro de 6 a 10 lados añade solo ~10 tris, porque los lados extra son baratos frente a lo que aportan a la silueta. https://polycount.com/discussion/comment/1559950 [snippet]

### 2c. Caras ocultas, traseras e inferiores
- Android/Arm: menos tris en zonas poco vistas (bajo del coche, trasera del armario). Si una parte nunca se ve, se borra. Con cuidado: una mesa sin la cara de abajo no se puede volcar. [leído]
- CryEngine 3: separar del mesh principal las partes grandes de edificios que quedan fuera de vista, para que funcionen LOD y occlusion culling. [leído]
- Matices de foros (Unreal, Polycount, Blender Artists) [snippet]:
  - Las caras ocultas pueden ser necesarias para bloquear luz o sombra; una caja sin fondo deja pasar la luz.
  - Borrarlas libera espacio de lightmap UV.
  - El ahorro de tris en un prop suele ser marginal ("hay que quitar decenas o cientos de miles para notarlo").
  - Hornear el normal map después de borrarlas.
  - https://forums.unrealengine.com/t/deleting-undersides-good-or-bad/16931 · https://blenderartists.org/t/game-model-optimization-deleting-hidden-faces/1214617
- **Contradicción:** Android dice "borra lo que nunca se ve"; los foros dicen que el ahorro es marginal salvo en móvil o con props instanciados cientos de veces, y que a veces hay que conservarlo para la luz. Resolución: depende de la plataforma y de si el objeto se puede mover o voltear.

### 2d. Densidad consistente en la escena
- Android: más tris en primer plano y menos en el fondo, sobre todo con cámara fija. Con muchos objetos en pantalla, menos tris por modelo. [leído]
- Simplygon recomienda reducir por error máximo (max deviation / screen size), no por % de triángulos, para llevar los assets a una calidad consistente. Ejemplo: un barril de 2k tris aguanta −70 %, pero una caja de 12 tris al 30 % se queda en 4 y se destruye. Ejemplo de LOD0 con error máximo de 1 mm. https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307 [leído]
- Texel density: elegir una densidad para la distancia de vista más común, o una por clase de asset. Un hilo señala que lo que cuenta es la densidad de triángulos en pantalla. https://polycount.com/discussion/comment/2783005 [snippet]
- Meta: el presupuesto por frame lo comparten todos los assets; recortes agresivos en lo que no importa. [leído]

### 2e. Detalle que va a textura o normal map
- Android: no modelar detalles pequeños con mallas densas; usar texturas y normal maps. El fondo lleva el detalle horneado en superficies planas. [leído]
- Azur: en móvil, algunos assets ni necesitan normal map; AO en el canal alfa del albedo para sugerir volumen. [leído]
- Overwatch: biseles grandes horneados en vez de modelados, y se evitan las esquinas a 90°. [leído]
- VR: el normal map se nota plano en estéreo, así que las formas macro van en geometría (tornillos grandes, juntas de paneles) y el normal map queda para el micro detalle. Estudio VRST 2019: la disparidad binocular no cambia la tasa de error al detectar geometría con normal map, pero acorta el tiempo de detección. https://forums.unrealengine.com/t/normal-maps-dont-look-good-in-vr-yet-every-single-demo-is-using-them/66185 · https://cg.web.th-koeln.de/the-impact-of-stereo-rendering-on-the-perception-of-normal-mapped-geometry-in-virtual-reality/ [snippet]
- En mallas muy low poly sin curvatura, el normal map puede verse plano o "nadar". [snippet, Polycount]

### 2f. Costo de triángulos pequeños o finos (por qué no subdividir de más)
- Android/Arm: micro triángulo = 1–10 px en la imagen final. **"Keep triangles above 10 pixels in area."** Evitar triángulos de < 10 px en una dimensión que cruzan mucha pantalla; los biseles largos de columnas lejanas son el caso típico. Mantenerlos cerca de equiláteros; los finos y brillantes parpadean. [leído]
- Arm (blog 2014): 10 fragmentos por triángulo como cobertura mínima ("low-water mark"); rasterizar un triángulo cuesta ~8–10 ciclos. https://community.arm.com/groups/arm-mali-graphics/blog/2014/03/03/better-living-through-appropriate-geometry [snippet]
- La GPU sombrea en quads de 2×2 px (o tiles de 8×8). Triángulos pequeños o finos desperdician trabajo; mantener los polígonos "grandes y parejos en pantalla". El número de tris en sí "rara vez es el problema". https://unrealartoptimization.github.io/book/pipelines/pixel [leído]
- **Contradicción aparente:** Nanite apunta a ~1 triángulo por píxel con error de 1 px (https://advances.realtimerendering.com/s2021/Karis_Nanite_SIGGRAPH_Advances_2021_final.pdf [snippet]). Se resuelve así: Nanite usa un rasterizador por software para micro triángulos; en el pipeline clásico, sobre todo en móvil, vale ≥ 10 px.
- Unity: minimizar costuras UV y aristas duras, porque duplican vértices. [leído]
- Android: límite de 65 535 vértices por malla para índices de 16 bits. [leído]

---

## 3. Flujo de trabajo

- Orden típico [snippet]:
  1. Blockout grande → mediano → pequeño, con los detalles mínimos al final. https://80.lv/articles/low-poly-scenes-with-blender/ · https://gamesartist.co.uk/stylized-wagon/
  2. La etapa low poly conserva solo el detalle que cambia la silueta general. https://cgcookie.com/posts/beginner-s-overview-of-3d-game-asset-creation
  3. Retopo o reducción al presupuesto.
- Flujo de silueta (Lin Chou Cheng, Sketchfab) [leído] https://sketchfab.com/blogs/community/a-silhouette-workflow-for-game-asset-modeling/:
  1. Vista lateral limpia.
  2. Trazar la silueta en un plano ortográfico, con quads y espaciado de loops ya pensado.
  3. Recortar agujeros antes de extruir.
  4. Extruir sin optimizar todavía.
  5. Mirror y merge.
  6. Duplicar para el high poly.
  7. Optimizar después.
- El blockout de un arma ya incluye "toda la información de silueta y las partes móviles". https://80.lv/articles/production-of-3d-weapons-for-video-games/ [leído]
- Antony Ward: empezar con cilindros simples y añadir polígonos donde importan (sombrero grande, cara si se verá de cerca). https://www.creativebloq.com/how-create-character-models-games-18-top-tips-9113050 [snippet]
- Revisión de silueta [snippet, fuentes de calidad desigual]:
  - Relleno negro sólido sin líneas interiores, visto al tamaño en que lo verá el jugador o al más pequeño en que aparecerá.
  - Material unlit o flat en 3D.
  - El contraste debe estar en el contorno exterior, no solo en los ángulos internos.
  - Prueba de escala de grises o entrecerrar los ojos.
- Revisión del artista de armas: bajar la luz de entorno a ~5 % para ver el modelo negro y añadir luces de borde (rim). https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ [leído]
- Android: probar siempre en el dispositivo destino, no en el monitor del PC. Revisar el LOD3 de cerca y a su distancia prevista. [leído]
- LOD (para decidir cuánto vale cada nivel) [leído]:
  - Android: −50 % por nivel, sin LOD en objetos ya simples ni con cámara estática.
  - Epic: LOD1 al 50 % y LOD2 al 25 %. Screen size inicial en props de 1.0 / 0.2 / 0.08 / 0.02 y en arquitectura de 1.0 / 0.4 / 0.1 / 0.03. El validador marca mallas de ≥ 500 vértices con un solo LOD.
  - CryEngine: cada LOD ≥ 50 % menos tris y menos materiales.
  - MetaHuman: LOD1 a screen size 0.2 (el mesh ocupa < 20 % de la pantalla). https://dev.epicgames.com/documentation/metahuman/lodsync-component-for-unreal-engine [snippet]

---

## 4. ¿Cuándo un detalle merece geometría? (números)

- **Simplygon:** deviation (m) = diámetro de la esfera envolvente (m) / tamaño en pantalla (px). Es el tamaño de 1 px en metros a esa distancia. https://documentation.simplygon.com/SimplygonSDK_9.1.42900.0/concepts/deviationscreensize.html [leído]
  - Ejemplo derivado: un personaje de 1.8 m que ocupa 450 px tiene 1 px ≈ 4 mm. Un relieve de 2 mm no cambia la silueta, así que va al normal map.
- Tolerancia: 1 px por defecto en Simplygon/Unreal y en Godot; 2–4 px "a menudo aceptables" (multiplicador 0.5–0.25); 3–5 px sin pops visibles (blog de Simplygon). https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307 [leído] · https://docs.godotengine.org/en/latest/tutorials/3d/mesh_lod.html [leído] · https://simplygon.com/posts/dd10914d-b7a4-4a78-9b3c-35eec441495d [snippet]
- Punto de partida de Simplygon para el LOD0 de personajes o props importantes: ~1000 px en pantalla (1080p), luego 750 y 500 si resulta denso. Ejemplo: un barril de 36k tris queda en 30k a 1000 px y en 19k a 500 px. [leído]
- Triángulo mínimo: ≥ 10 px de área (Android/Arm) y ≥ 10 fragmentos (Arm 2014). Un detalle que a la distancia típica genera triángulos de < 10 px es candidato a textura o a LOD. [leído/snippet]
- Bisel legible: ≥ 2 px en pantalla (ya en nuestra skill blender-hard-surface, regla 4, derivado).
- Unity/Simplygon: tamaño mínimo en pantalla de 20 px en su ejemplo de LODGroup (por debajo se oculta o se usa impostor). [snippet]
- Regla cualitativa de Polycount: modelar si cambia la silueta o si proyecta una sombra visible. [snippet]

---

## Contradicciones (resumen)

1. **Overwatch LOD0:** 30k (GosuGamers, cita del estudio) frente a 45k (3D Artist's Handbook).
2. **Héroe en móvil:** 300–1500 (Unity 4.6, por malla) / ~1500 (Polycount) / 5000–8000 (Azur, AAA móvil) / 11 000 (robot único de Arm) / 15–30k (Tripo, descartado). El rango real depende de cuántos personajes hay en pantalla.
3. **Borrar caras ocultas:** Android las borra si nunca se ven; los foros dicen que el ahorro es marginal y pueden hacer falta para la luz.
4. **Tamaño de triángulo:** ≥ 10 px en el pipeline clásico (Arm) frente a ~1 tri/px en Nanite (rasterizador por software).
5. **LOD por %:** 50 % por nivel (Android, Epic, Unity, CryEngine, Overwatch) frente a Simplygon, que desaconseja el % y prefiere el error en píxeles.
6. **Arma FP en móvil:** Tripo da 10–20k y también < 5k (fuente poco fiable).
7. **Mario 64:** 800 frente a 1213 (ambas flojas).
8. **Cloud en Rebirth:** 120k frente a 220k en la misma nota (error de transcripción).

## Consenso sin fuente
- 8–12 lados para cilindros pequeños de props y 16+ para grandes o muy visibles (sugerido por el buscador, sin fuente).
- Lados de cilindro en múltiplos de 4 u 8 para alinear con Mirror y con cortes perpendiculares (derivado en nuestra skill hard-surface).
- Cilindros que se cruzan, con el mismo N.
- La silueta se revisa en 3 vistas (frente, perfil, 3/4) más la vista de juego; ya está en blender-form-blockout.
- Tapas de cilindro sin vértice central (n-gon o patrón de quads) para ahorrar tris. Hay un snippet de Polycount donde critican un vértice central innecesario.
- En low poly estilizado se usan pocos lados a propósito (5–8) como lenguaje visual, no por presupuesto.
- Hornear AO o el detalle en el albedo para móvil o estilizado sin normal map.

---

## Candidatos a regla

1. **Presupuesto por frame, luego por asset.** Fija el total por plataforma y repártelo. Móvil 100–210k tris (Unity ≤ 100k vértices; Arm 210k a 30 fps; Azur 100–150k). Quest 2: 0.75–1 M. PC-VR: 1–2 M (Meta). [Unity, Android, Azur, Meta]
2. **Tabla de props por tamaño y complejidad (Epic):** LOD0 de 400–1200 polígonos para pequeño, 900–4000 para mediano y 2500–9000 para grande. En vértices: pequeño ≤ 1000, mediano ≤ 3000, grande ≤ 5000. Escala: jugador de 192 cm. [Epic Fortnite]
3. **Personaje por era/plataforma:** PS1 ~500–1000; PS2 ~4–7k; PS3/360 5–12k; PS4+ 25–80k; móvil 300–8000 según cuántos haya en pantalla. [PlayStation Blog, Unity 4.6, CryEngine 3, Hunt, Overwatch, Azur]
4. **Escala por número en pantalla:** un único personaje puede llevar ~30× los tris de un personaje de multitud (Arm: 11 000 frente a 360). Usa presupuesto ≈ total_personajes / N visibles. [Android]
5. **Arma en primera persona:** objetivo 20k, tope 30k en AAA PC/consola. Arma de mundo/tercera persona ≈ la mitad o menos (Overwatch 15k). [80.lv, GosuGamers]
6. **Triángulo mínimo ≥ 10 px de área** a la distancia típica, y ningún triángulo de < 10 px de ancho que cruce mucha pantalla (biseles largos). Si no se cumple, quita el detalle o usa LOD. [Android/Arm]
7. **Modela un detalle solo si a la distancia de juego más cercana su desviación de silueta es ≥ 1–2 px o proyecta sombra visible.** 1 px en metros = diámetro / px en pantalla. Si no llega, va al normal map o a la textura. [Simplygon, Polycount]
8. **Lados de cilindro según los píxeles:** N = ⌊π/acos(1 − 2·tol/H)⌋ + 1, redondeado a múltiplo de 4. Con tol 1 px: H=20 → 8, 50 → 12, 100 → 16, 200 → 24. Low poly estilizado: tol 2–4 px (100 px → 8–12). [derivado, lab E4; tolerancia de Simplygon/Godot]
9. **Quitar aristas que no tocan la silueta:** cada loop interior debe justificarse por silueta, deformación o sombreado. Ejemplo de Arm: −17 % sin cambio visible. [Android]
10. **Reduce primero las zonas planas y protege el contorno** en LOD y en optimización manual. [Android, Epic]
11. **Concentra densidad donde mira el jugador:** cara, manos y arma en personajes; mira trasera en armas FP; parte trasera del coche en carreras. La parte baja y trasera recibe menos. [Overwatch/80.lv, 80.lv armas, Simplygon/Forza]
12. **Caras nunca visibles:** bórralas en props estáticos o instanciados en móvil. Consérvalas si el prop puede voltearse o si bloquean luz o sombra; hornea después de borrar. [Android; foros Unreal/Blender Artists]
13. **LOD:** −50 % de tris por nivel, 3 niveles. Sin LOD para mallas < ~500 vértices o con cámara fija. Screen size inicial en props 1.0 / 0.2 / 0.08 (/ 0.02). [Android, Epic, Unity, CryEngine]
14. **Mejor por error que por %:** fija el LOD por error ≤ 1 px (o 2–4 px si se acepta) en vez de un % ciego; una caja de 12 tris no baja. [Simplygon, Godot]
15. **Minimiza costuras UV y aristas duras:** cada una duplica vértices en el motor, así que el conteo real puede ser mayor que el de Blender. Límite de 65 535 vértices por malla en móvil. [Unity, Android]
16. **Materiales:** 1 por malla en móvil/Switch; 2–3 por personaje; cada material ≥ 2 draw calls (3 con sombras). [Epic, Unity 4.6, CryEngine]
17. **VR:** formas macro (tornillos, juntas, relieves > ~1–2 px de profundidad a la distancia de agarre) en geometría; normal map solo para el micro detalle. [foros VR, VRST 2019]
18. **Exagera formas pequeñas importantes** (manos, armas) en pantallas pequeñas en vez de añadir tris. [Android]

## Para medir en laboratorio
- **L1 — siluetas.** Fórmula de lados frente a percepción: renderizar un cilindro de N = 6, 8, 12, 16, 24 a H = 20, 50, 100, 200 px. Medir la diferencia de silueta en px frente a un cilindro de 128 lados (IoU o desviación máxima del contorno). Confirmar qué tol (1, 2 o 4 px) se nota a simple vista.
- **L2 — "quitar aristas interiores".** Tomar un prop y disolver loops que no tocan el contorno de las 3 vistas. Medir el % de tris ahorrado y el cambio de IoU de silueta (debe ser ~0) y de sombreado (diferencia de render en px).
- **L3 — ¿umbral de detalle?** Un relieve de profundidad d sobre una superficie. Comparar el render con geometría frente a normal map horneado a distintas distancias. Medir a qué px de profundidad aparece diferencia en silueta (> 1 px) y en sombra.
- **L4 — triángulos < 10 px.** Script que, dada una cámara y una resolución, calcule el área en pantalla de cada triángulo y reporte el % < 10 px y los "finos" (< 10 px de ancho, razón de aspecto alta). Útil como auditor de densidad.
- **L5 — deviation.** Verificar la fórmula 1 px = diámetro / px_pantalla con la cámara de Blender (FOV, resolución) y crear la calculadora "distancia → mm por píxel".
- **L6 — LOD −50 %.** Aplicar Decimate (collapse) al 50/25/12.5 % y medir el error de silueta en px a los screen size de Epic (0.2, 0.08, 0.02). ¿El 50 % por nivel coincide con ≤ 1–2 px de error a esos tamaños?
- **L7 — costuras.** Contar vértices de Blender frente a vértices exportados (glTF/FBX) con distintas cantidades de costuras UV y aristas sharp. Cuantificar la inflación (Unity dice que "suele ser mayor").
- **L8 — caras ocultas.** Prop con y sin cara inferior: diferencia de tris (%), de espacio de lightmap UV, y si la sombra o la luz cambian en un render con Cycles/EEVEE.
- **L9 — reparto de densidad.** En un personaje low poly, medir el % de tris por zona (cabeza, manos, torso, piernas) y compararlo con las referencias (Kratos: cara 21 % en PS2 y 40 % en PS4). ¿Mejora la silueta si se mueven tris de piernas a manos o cabeza con el total fijo?
- **L10 — normal map en estéreo.** Fuera de alcance en headless; anotar solo como pendiente.
