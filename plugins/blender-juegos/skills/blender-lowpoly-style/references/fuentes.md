# Fuentes de blender-lowpoly-style

Etiquetas como en SKILL.md. "Leído" = el investigador abrió la página; "snippet" = solo se vio el fragmento del buscador (sin verificar en la página). Las URLs se copian tal como están en las notas de investigación.

## Medido o probado por nosotros (Blender 5.3.0)

- **lab L1** — vértices GPU = (posición, normal por esquina, UV) únicos. Cubo: smooth 8, flat 24, Smooth by Angle 30° 24. Cilindro de 16 lados: smooth 32, flat 96, Smooth by Angle 30° 64.
- **lab M3** — atlas de celdas cuadradas de 1, 2, 4, 8 y 16 px (atlas de 64 y 256 px), cadena de mips con caja 2×2, muestreo bilineal en el centro de cada celda, limpio = error RGB < 0.02. Una celda de c px es limpia hasta el mip log2(c); las de 1 px se mezclan desde el mip 1; nearest sobre el mip 0 no sangra.
- **lab M5** — FBX reimportado con los defaults (`mesh_smooth_type='OFF'`): normales por esquina conservadas, diferencia máxima 0.015°.
- **probado: export 5.3** — con `palette_atlas.py --demo` exportado a GLB: 3 cajas → 1 material y 1 imagen; sampler con magFilter 9728 (NEAREST), minFilter 9984 (NEAREST_MIPMAP_NEAREST) y wrap CLAMP_TO_EDGE para la interpolación Closest y la extensión EXTEND. `export_scene.gltf` `export_vertex_color` ∈ {MATERIAL (default), ACTIVE, NAME, NONE}; `export_scene.fbx` `colors_type` ∈ {NONE, SRGB (default), LINEAR}. glTF con `export_apply=False` (default) pierde las aristas duras de Smooth by Angle: dato de la investigación de Roblox, comprobado en 5.3.
- **palette_atlas.py / kit_check.py --demo** — comprobaciones de los scripts (relectura del PNG, color por cara y por vértice, detección de piezas fuera de rejilla, de pivote y de caras coplanares).

## Fuentes citadas con `[fuente: ...]`

- **Game Developer** — https://www.gamedeveloper.com/design/how-to-make-low-poly-look-good (leído). Facetado = normales no compartidas, fijado en el DCC antes de exportar; densidad proporcional al tamaño (mitad de tamaño, mitad de subdivisión; variantes S/M/L); color plano con la complejidad en la iluminación; la forma se lee desde todos los ángulos.
- **Unity forum 673982** — https://discussions.unity.com/t/smooth-vs-flat-performance-which-answer-is-right/673982 (leído). Malla 100 % facetada: vértices = caras × 3; coste de rendimiento considerado despreciable por varios usuarios, sin benchmark.
- **Low Poly Palette** — https://superhivemarket.com/products/low-poly-palette/docs (leído). Textura de 64 px de alto con 8 tiras de 8 px (2 planas y 6 de gradiente); ancho de tira ≥ 2 px (con 1 px el filtrado mezcla vecinos); filtro Point/Nearest; desactivar mipmaps/compresión si sangra a distancia; 1 paleta = 1 material = 1 draw call.
- **itch 15447703** — https://itch.io/post/15447703 (snippet). Atlas de paleta: una textura pequeña, islas UV colapsadas sobre la celda de color, sin luz horneada.
- **Wikipedia PS1 specs** — https://en.wikipedia.org/wiki/PlayStation_technical_specifications (leído). VRAM de 1 MB compartida; resolución de 256×224 a 640×240; CLUT de 4 bit (16 colores) y 8 bit (256); caché de textura de 2 KB.
- **Pikuma** — https://pikuma.com/blog/how-to-make-ps1-graphics (leído). Rasterizador de coordenadas enteras, mapeo afín sin corrección de perspectiva, sin z-buffer; subdividir polígonos grandes reduce el warping.
- **Polycount retro FAQ** — https://polycount.com/discussion/226167/retro-3d-art-faq-everything-you-need-to-know-to-create-ps1-n64-dreamcast-etc-3d-art (snippet). PS1: 256×256 máximo absoluto y 128×128 máximo común; N64: 64×64 (4 bit), 64×32, 32×32.
- **Unity PS1 thread** — https://discussions.unity.com/t/where-to-start-if-i-want-create-ps1-style-game-art/714305 (leído). Sin filtrado bilineal, sin mipmaps, sin compresión; resolución ~320×240 con escalado nearest; snapping de vértices en shader; 6 huesos por personaje como mucho; propuesta de 32 px máximo.
- **Android/Arm** — https://developer.android.com/games/optimize/geometry (leído). Exagerar formas en pantallas pequeñas (manos más grandes).
- **rocketbrush** — https://rocketbrush.com/blog/shape-language-in-game-character-design-how-to-make-characters-readable-and-consistent (snippet). Legibilidad por encima del realismo; probar siluetas en gris a varias distancias.
- **Skyrim GDC** — https://www.slideshare.net/JoelBurgess/gdc2013-kit-buildingfinal (leído). 128 unidades ≈ 2 m; huella común 512×512×512; sub-kits múltiplos (256³ casa con 512³, no con 384³); pivote por defecto abajo-centro; no suelo y techo coplanares; 7 kits → 400+ celdas.
- **Game Developer Skyrim** — https://www.gamedeveloper.com/design/skyrim-s-modular-approach-to-level-design (leído). Snap = ½ huella; pasillos teselan en 1 eje y salas en 2; no teselar en los 6 ejes; rampas de 30–45° para kits; espacio transitable mínimo de 2 anchos de personaje.
- **Ian London** — https://ianlondon.github.io/posts/modular-level-kit-geometry (leído). Huella 3×3×3 m, múltiplos 6×6×6; subrejilla de 0.25 m; origen en el centro del bbox de la huella; grosor de muro 0.125 m; 2048 px por pared de 3 m = 682.66 px/m con tolerancia ±25 %.
- **80.lv gótico** — https://80.lv/articles/making-of-a-modular-gothic-environment-with-procedural-systems-trim-sheets-custom-shaders (snippet). ~512 px/m en casi todos los assets.
- **Level Design Book** — https://book.leveldesignbook.com/process/blockout/metrics (leído). Tabla de métricas (jugador, ojos, pasillo, puerta, peldaño), grosor de muro, rellano cada 12–16 peldaños, pendiente 30–35°, pasillo ≥ 2 anchos; potencias de 2 en Source 1, 1 y 10 en Unity.
- **WoLD** — https://www.worldofleveldesign.com/categories/ue5/guide-to-scale-dimensions-proportions.php (leído). Personaje 180 uu; puerta 110–140 × 210–230; peldaño 15 × 30; muro de 20 uu de grosor.
- **Unreal forum 283070** — https://forums.unrealengine.com/t/modular-environments-and-the-grid/283070 (snippet). Rejilla de 100 cm por defecto; las piezas deben encajar perfecto o solapar un poco para evitar el edge bleeding.
- **Morphic** — https://morphic.com/3d-glossary/trim-sheet (snippet). Trim sheet: fijar primero las alturas de las tiras.
- **Patreon trim sheets** — https://www.patreon.com/posts/lets-talk-about-94999921 (snippet). El trim sheet debe respetar la texel density del proyecto.
- **gamedev.net** — https://gamedev.net/forums/topic/706491-need-advices-on-creating-modular-environment/5424309/ (snippet). Trims en superficies curvas grandes dejan costuras visibles.
- **Packt UE Physics Essentials** — https://packtpub.com/en-ie/product/unreal-engine-physics-essentials-9781784394905/chapter/1-math-and-physics-primer-1/section/common-measurements-in-unreal-engine-4-ch01lvl1sec05 (snippet). Puerta 210–230 × 110–140; peldaño 15 × 30.
- **Roblox art/blender** — https://create.roblox.com/docs/en-us/art/blender (leído). Vertex painting reduce memoria de textura y draw calls (Domain Vertex, Data Type Color); trim sheets con textura compartida.
- **Roblox devforum 3050119** — https://devforum.roblox.com/t/3050119 (leído). El vertex color se multiplica por `MeshPart.Color`; una malla nueva sale en Medium Stone Grey (163,162,165), pon 255,255,255.
- **Roblox validation-system** — https://create.roblox.com/docs/en-us/marketplace/validation-system (leído). La validación de UGC rechaza vertex colors.
- **Roblox performance-optimization/improve** — https://create.roblox.com/docs/en-us/performance-optimization/improve (leído). Una textura con tintes por `SurfaceAppearance.Color` en vez de una textura por color.
- **Roblox assemble-modular-environments** — https://create.roblox.com/docs/en-us/tutorials/use-case-tutorials/modeling/assemble-modular-environments (leído). Rejilla de 7.5 studs (Modern City), snap de movimiento 7.5, pivote en la esquina inferior frontal; con varias mallas seleccionadas Studio promedia los pivotes.
- **Roblox beyond-the-dark** — https://create.roblox.com/docs/en-us/resources/beyond-the-dark/building-architecture (leído). Rejilla de 16 studs, "arbitraria pero consistente".
- **Roblox rigid-accessories** — https://create.roblox.com/docs/en-us/avatar/rigid-accessories/specifications (leído). Alturas: clásico ~4.75, Rthro Normal ~5.75–6.5, Rthro Slender ~5.25–6.25.
- **Roblox avatar-settings** — https://create.roblox.com/docs/en-us/studio/avatar-settings (leído). "Classic... around 5 studs tall... 6 to 6.5 studs".
- **Roblox onboarding/artists** — https://create.roblox.com/docs/en-us/onboarding/artists (leído). Voxels de terreno de 4×4×4 studs.
- **Roblox devforum 103417** — https://devforum.roblox.com/t/how-many-studs-is-there-in-a-meter/103417 (snippet). Las cuentas de comunidad "1 m = 20 studs" y "VR 1 m ≈ 3 studs"; la cifra oficial vigente es 28 cm por stud.
- **Roblox devforum 2200910** — https://devforum.roblox.com/t/what-should-be-the-ideal-door-size/2200910 (snippet). Puertas de la comunidad 7.5–8 × 5–6 o 10 × 5; R6/R15 clásico 5.125 × 4 (no oficial).

## Conflictos entre fuentes

- Texturas PS1: 32 px máximo (Unity PS1 thread) frente a 128 común / 256 máximo (FAQ Polycount, itch). Se sigue el hardware PS1 (página de textura 256×256).
- Coste del facetado: ×3 vértices (medido, L1) frente a "despreciable" (foro Unity, sin benchmark).
- Pivote del kit: abajo-centro (Bethesda) frente a centro de la huella (Ian London) frente a esquina inferior frontal (Roblox). Todos válidos si el kit es consistente.
- Grosor de muro: 0.1 / 0.125 / 0.2 m.
- Encaje de piezas: exactas (Skyrim) frente a solapar un poco (foro de Unreal).
- Métricas: ver `metricas.md`.

## Sin fuente (consenso)

- Colapsar las UV al centro de la celda de la paleta; aristas alineadas con los planos de la forma; piezas mínimas de un kit.
- Hueco: no hay fuente con ratios de cabeza/manos para low poly ni con alturas de tira de trim sheet.
- Tolerancias de `kit_check.py` (1 mm; espesor de muro 0.1–0.2 m aceptado en un eje) y su correspondencia en studs son nuestras.
