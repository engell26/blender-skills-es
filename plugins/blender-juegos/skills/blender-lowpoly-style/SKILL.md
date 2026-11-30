---
name: blender-lowpoly-style
description: Estilo low poly para juegos en Blender — facetado (flat) frente a suave y su coste en vértices GPU, color por atlas de paleta (celdas, mips, un material), vertex color, look PS1/retro (texturas 64–256, nearest, sin mips, warping afín), lenguaje de formas legible y kits modulares (rejilla, múltiplos, pivote, juntas, métricas de jugabilidad en metros y en studs de Roblox, trim sheets, densidad de texel). Incluye ruido de color y estructura de valores en personajes. Úsala al elegir el estilo de un asset, colorear sin texturas por objeto, montar un kit de entorno o auditarlo. Incluye scripts headless.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Estilo low poly: facetado, paleta, PS1 y kits

**Principio:** el estilo se decide con números: vértices GPU, tamaño de celda de la paleta, rejilla del kit. Cada regla lleva su etiqueta de origen (`references/fuentes.md`). Las medidas son de Blender 5.3 y de la exportación a glTF; lo que solo se ve en un motor (Roblox incluido) se marca como no verificado.

**Cuándo usar otra skill:**
- Vértices GPU, Smooth by Angle, UV, texel density, export a Unity/Unreal/Godot: `blender-game-mesh`.
- Presupuestos, píxeles en pantalla, lados de cilindros: `blender-lowpoly-modeling`.
- Personajes (bucles, manos, cara): `blender-lowpoly-characters`.
- Exportar a Roblox (escala en studs, MeshPart.Color, UGC): `blender-roblox`.
- Silueta y proporciones: `blender-form-blockout`. Mid-poly con bevel: `blender-hard-surface`. Revisión final: `blender-asset-qa`.

## 1. Facetado o suave

1. **Elige flat solo si el estilo lo pide: cuesta ~×3 vértices GPU en mallas de muchos triángulos.** `[medido: lab L1]` Cubo: 24 flat frente a 8 suave. Cilindro de 16 lados: 96 flat, 32 suave. Smooth by Angle 30° da facetas en los giros duros por 64 (×2). Porque cada cara plana duplica los vértices que antes compartía. Un foro de Unity dice que el coste real es despreciable (sin benchmark): no lo medimos, solo contamos vértices. `[fuente: Unity forum 673982]` Look facetado = normales no compartidas, fijado en Blender antes de exportar. `[fuente: Game Developer]`
   - Flat y exportación: en FBX las normales por esquina viajan con el default `mesh_smooth_type='OFF'` (reimportadas, máx. 0.015° de diferencia) `[medido: lab M5]`; en glTF activa `export_apply=True` o las aristas duras se pierden `[probado: export 5.3]`. Detalle en `blender-game-mesh`.

## 2. Color por paleta

2. **Atlas de paleta: 1 textura de 64–256 px, UV de cada cara colapsadas al centro de su celda, 1 material para todo el set.** Hazlo con `palette_atlas.py`. `[fuente: Low Poly Palette; itch 15447703 (snippet)]`
   - **Celda de c px queda limpia hasta el mip log2(c): 8 px → mip 3; 16 px → mip 4; 1 px se mezcla desde el mip 1.** Porque cada mip promedia bloques 2×2 y sangra al vecino cuando la celda es menor que 2^k. `[medido: lab M3]`
   - Nearest sobre el mip 0 es limpio a cualquier tamaño (cuando se muestrea el centro de la celda). `[medido: lab M3]`
   - **Nearest no apaga los mips en glTF:** Blender exporta la interpolación Closest como magFilter NEAREST y minFilter NEAREST_MIPMAP_NEAREST, así que el motor sigue eligiendo mips a distancia. Usa celdas ≥ 8 px, o apaga los mips en el motor. `[probado: export 5.3]`
   - El add-on Low Poly Palette (64 px de alto, 8 tiras de 8 px, tira ≥ 2 px, filtro Point) y el consejo de apagar mips si sangra coinciden con M3. `[fuente: Low Poly Palette]`
   - Pon las UV de cada cara en el centro de su celda, no en el borde, y con área > 0: un punto único es una cara UV degenerada que el QA marca y que rompe las tangentes. `palette_atlas.py` conserva la forma de la cara reducida a ±1 % de la celda. `[consenso]` `[medido: prueba a ciegas #3]`
   - Draw calls: 1 material compartido = 1 draw call al unir los objetos (o instanciar). Sin luz horneada en el atlas. `[fuente: Low Poly Palette; itch 15447703 (snippet)]`
   - Roblox: mismo TextureID en todas las mallas mantiene el instancing y el tinte va por `SurfaceAppearance.Color` (no verificado en Studio). `[fuente: Roblox art/blender, performance-optimization/improve]`
3. **Vertex color como alternativa: sin textura, pero cada borde de color nítido exige vértices separados.** `palette_atlas.py --vertex-color` separa esas aristas y escribe un atributo POINT FLOAT_COLOR. `[API 5.3]`
   - Roblox: el color se multiplica por `MeshPart.Color` (pon 255,255,255) y la validación de UGC rechaza vertex color. `[fuente: Roblox devforum 3050119; validation-system]`
   - glTF: `export_vertex_color` vale `MATERIAL` por defecto; usa `ACTIVE` si el color no está en el material. FBX: `colors_type='SRGB'` (default). `[probado: export 5.3]`

## 3. Look PS1 / retro

4. **Texturas ≤ 128² (256² máximo), paletas de 4 bit (16 colores) u 8 bit (256), filtro nearest, sin mips, render ~320×240.** Porque la VRAM era de 1 MB compartida, la página de textura fija 256×256 y no había filtrado bilineal ni mips. `[fuente: Wikipedia PS1 specs; Pikuma; Polycount retro FAQ (snippet); Unity PS1 thread]`
   - Hay conflicto: un usuario propone 32 px máximo; 128 común / 256 máximo cuadra con el hardware PS1 y 32 px parece N64 (64×64 en 4 bit). `[fuente: Unity PS1 thread; Polycount retro FAQ]`
   - Snapping de vértices y warping afín son efectos de shader/motor, no de Blender. El rasterizador solo aceptaba coordenadas enteras y no corregía la perspectiva: **subdivide los polígonos grandes (suelos, paredes)** para limitar el warping. `[fuente: Pikuma; Unity PS1 thread]`
   - Personaje: 300–800 tris y, en el original, 6 huesos como mucho con 1 vértice por hueso (`blender-lowpoly-characters`). `[fuente: Unity PS1 thread]`

## 4. Lenguaje de formas

5. **Exagera las formas clave y mantén proporciones robustas; lo que no se lee a la resolución objetivo no existe.** Comprueba la silueta a pocos píxeles: `blender-form-blockout/silhouette.py --res 64` (y 128). Porque en pantallas pequeñas los detalles finos se pierden (manos más grandes en móvil). `[fuente: Android/Arm; Game Developer; rocketbrush (snippet)]`
   - Densidad proporcional al tamaño: a mitad de tamaño, mitad de subdivisión; haz variantes S/M/L en vez de escalar una. `[fuente: Game Developer]`
   - No hay ninguna fuente con ratios numéricos de cabeza/manos para low poly: es un hueco. En facetado, alinea las aristas con los planos de la forma (cada cara = un plano de luz). `[consenso]`

## 5. Kits modulares

6. **Una unidad base y todo múltiplo de ella; pivote único; juntas sin caras coplanares.** Verifica con `kit_check.py`.
   - Huellas múltiplos de una unidad: 2/4/8 m; 3 m con subrejilla de 0.25 m (1/12 de huella); Unreal 128/256/512; Roblox 4 studs (coincide con el voxel de terreno), 7.5 (Modern City) o 16 (Beyond the Dark, "arbitraria pero consistente"). Mezclar tamaños no múltiplos rompe el encaje (256³ casa con 512³; 256³ no casa con 384³). `[fuente: Skyrim GDC; Ian London; Roblox assemble-modular-environments, beyond-the-dark]`
   - **Snap = ½ huella.** Los pasillos teselan en 1 eje y las salas en 2; no teselar en los 6 ejes. `[fuente: Skyrim GDC; Game Developer Skyrim]`
   - **Un solo pivote en todo el kit:** abajo-centro de la huella o esquina inferior. Bethesda usa abajo-centro, Ian London el centro de la huella y el ejemplo de Roblox la esquina inferior frontal: son válidas si el kit es consistente. `kit_check.py` entiende `bottom_center` y `corner` (esquina mínima x, y, z: la delantera-izquierda vista desde −Y; la correspondencia con "frontal" de Studio no está verificada). `[fuente: Skyrim GDC; Ian London; Roblox assemble-modular-environments]`
   - **Muros de 0.1–0.2 m dentro de la huella** (0.1 Unity/Level Design Book, 0.125 Ian London, 0.2 Unreal/WoLD: las fuentes difieren). Huecos de puerta hasta el borde de la huella. `[fuente: Ian London; WoLD; Level Design Book]`
   - **Sin caras coplanares solapadas:** suelo y techo nunca coplanares (z-fighting). `[fuente: Skyrim GDC]` Las piezas deben encajar exactas o solapar un poco para evitar el edge bleeding `[fuente: Unreal forum (snippet)]`: solapa por volumen, no por caras coplanares.
   - **Texel density de todo el kit dentro de ±25 %** de una sola cifra (512 px/m o 682.66 px/m). `[fuente: Ian London; 80.lv]`
   - Piezas mínimas: muro, esquina interior, esquina exterior, muro con puerta, muro con ventana, suelo, techo, remate. `[consenso]`
7. **Métricas de jugabilidad** (tabla completa con Unreal, Unity, Source y Roblox en `references/metricas.md`). `[fuente: Level Design Book; WoLD; Skyrim]`
   - Jugador 176–180 cm; puerta 110–140 × 210–230 cm; pasillo ≥ 150 cm y ≥ 2 anchos de jugador; peldaño 15 × 25–30 cm; rampa 30–45°; rellano cada 12–16 peldaños.
   - **Roblox** a 1 stud = 0.28 m `[derivado]`: puerta de 2.1 m ≈ 7.5 studs; jugador 5–6.5 studs. Los personajes de Roblox son más achaparrados que un humano: usa las alturas R15 (clásico 4.75–5, Rthro 5.75–6.5) y no el equivalente real. `[fuente: Roblox rigid-accessories, avatar-settings]` Puertas de la comunidad (no oficial): 7.5–8 × 5–6, o 10 × 5 con Rthro.
8. **Trim sheets: fija primero las alturas de las tiras y dimensiona biseles y molduras a ellas, a la densidad del kit.** No hay fuente con alturas concretas (64/128/256 px): es un hueco. Las trims en superficies curvas grandes dejan costuras visibles. `[fuente: Morphic (snippet); Patreon (snippet); gamedev.net (snippet)]`

## 6. Color en personajes y props

9. **Sin ruido de color: ≤ 1 % de las caras en manchas de 1–3 caras, salvo los detalles a propósito (ojos, nariz, cicatrices).**
   - Las manchas sueltas de otro tono se leen como suciedad a distancia de juego.
   - Fúndelas con el color vecino. Las islas pequeñas (≤ 8 caras) van de un solo tono.
   - Medido en un personaje: la v1 tenía 1,04 % de caras aisladas y 3,96 % en manchas de ≤ 3 y se veía "ruidosa"; la v2, con 0 % y 0 %, se ve limpia.
   - Mídelo con `color_noise.py`.
   - `[derivado: prueba oso v1→v2]`
10. **Tres masas de valor claramente distintas y dos tonos por material base.**
    - Valores: claro, medio y oscuro, separados por ≥ 15 de L* y con ≥ 10 % del área cada uno. En el oso: pelo blanco, chaleco azul y shorts azul marino.
    - Cada color base lleva un segundo tono ~15 % más oscuro en las caras que miran hacia abajo y en las zonas metidas (oclusión falsa). Esto da volumen con paleta plana.
    - La paleta total queda en ~24 celdas.
    - Los artistas citan 3–4 colores principales con al menos un neutro `[fuente: Natacha Nielsen / ImagineFX (snippet)]`.
    - Comprueba en escala de grises que las 3 masas se separan.
    - `color_noise.py` reporta los grupos de valor.
    - `[derivado: prueba oso v1→v2]` `[consenso]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| El modelo se ve sucio o ruidoso | Manchas de 1–3 caras de otro tono | Fúndelas con el vecino; ≤ 1 % de caras en manchas pequeñas (9) |
| Se ve plano aunque el color sea correcto | Una sola masa de valor o un tono por material | 3 masas de valor y un tono −15 % abajo (10) |
| El color sangra a distancia con la paleta | Celda < 2^k para el mip que se usa | Celdas ≥ 8 px o mips apagados (2) |
| Colores mezclados aun con Closest | glTF exporta NEAREST_MIPMAP_NEAREST | Misma solución: celda ≥ 8 px (2) |
| Vértices GPU ×3 | Flat shading en todo | Smooth by Angle 30° o suave si el estilo lo permite (1) |
| Roblox muestra gris con vertex color | `MeshPart.Color` por defecto 163,162,165 | Ponlo en 255,255,255 (3) |
| UGC rechazado por vertex color | La validación no lo admite | Atlas de textura en vez de vertex color (3) |
| Texturas que "nadan" en suelos grandes (PS1) | Mapeo afín sin corrección | Subdivide los polígonos grandes (4) |
| Las piezas no encajan al hacer snap | Dimensiones no múltiplos de unit/2 | `kit_check.py`, corrige el bbox (6) |
| Parpadeo entre dos piezas | Caras coplanares con la misma normal | Retranquea o solapa por volumen (6) |
| Una pieza se ve más borrosa que las demás | Texel density fuera de ±25 % | Reescala sus UV (6) |
| Puertas o escaleras con la escala equivocada en Roblox | Se usó el metro, no el stud | Convierte a 0.28 m/stud y usa alturas R15 (7) |

## Cómo verifico (scripts)

Cada script imprime una línea `@@JSON@@{...}`; `verdict` trae líneas ERROR/WARN/INFO con el nº de regla. `S` = carpeta `scripts/`.

```bash
# Atlas de paleta: UV de cada cara al centro de su celda (±1 %), 1 material, mide el mip limpio y relee el PNG (reglas 2, 3)
blender -b f.blend -P S/palette_atlas.py -- --obj A B C [--cell 8] [--cols 8] [--from materials|face_colors] [--out atlas.png] [--vertex-color] [--save]
blender -b --factory-startup -P S/palette_atlas.py -- --demo [clean|adv_materials|adv_colors] [--vertex-color] --out atlas.png
# Kit: rejilla, pivote, caras coplanares, mezcla de pivotes, densidad de texel (regla 6)
blender -b f.blend -P S/kit_check.py -- --objs P1 P2 P3 --unit 2.0 [--pivot bottom_center|corner] [--studs] [--tex 1024]
blender -b --factory-startup -P S/kit_check.py -- --demo [clean|adversarial]
```

- `palette_atlas.py` **modifica las mallas**: sustituye todos los UV por un mapa `Palette` y todos los materiales por uno. Trabaja sobre una copia del .blend. Sin `--out` el atlas solo vive en memoria; `--save` empaqueta la imagen y guarda el .blend en su sitio (sin ruta, solo avisa).
- `kit_check.py` mide la malla evaluada en espacio mundo. Un muro de 0.1–0.2 m en un eje se acepta como espesor (INFO). Con `--studs` la tolerancia de 1 mm pasa a 0.001/0.28 studs. Las caras opuestas en contacto son INFO (piezas contiguas); solo la misma normal es ERROR.
- `color_noise.py`: ruido y grupos de valor (reglas 9 y 10). Los grupos son bandas de 15 L*, contando desde el color más claro de cada grupo. Excluye los detalles a propósito por su hex.
  `blender -b f.blend -P S/color_noise.py -- --obj A_Geo B_Geo ... [--exclude F7F8FA 1D1F25] [--island-max 3]` · `--demo clean|noisy`
