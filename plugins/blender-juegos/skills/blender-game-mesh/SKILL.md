---
name: blender-game-mesh
description: Malla técnica game-ready en Blender 5.x para cualquier motor. Cubre vértices GPU frente a vértices de Blender (costuras, aristas duras, flat shading), arista dura ⇒ costura UV, shading de low poly con Smooth by Angle, triangular antes de hornear y exportar, texel density, padding y mips, solapes UV, materiales y draw calls, y exportar a Unity, Unreal, Godot y glTF (escala, ejes, pivote, nombres, MikkTSpace, canal verde). Incluye auditoría de malla/UV y exportador que relee el archivo. Úsala al preparar mallas de juego. Roblox: blender-roblox.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Malla de juego: vértices GPU, UV y export

**Principio:** el motor no ve tus vértices de Blender, ve vértices GPU: cada normal, UV o color distinto parte un vértice. Mide con `scripts/game_mesh_audit.py`, arregla y exporta con `scripts/export_check.py`, que relee el archivo. Cada regla lleva su fuente (`references/fuentes.md`). Presupuestos en **triángulos y vértices GPU**, no en caras de Blender.

**Cuándo usar otra skill:** Roblox → `blender-roblox`. Normales, transforms y limpieza → `blender-mesh-hygiene`. Mid-poly con Bevel + Weighted Normal y cilindros por píxeles → `blender-hard-surface`. Polos y bucles → `blender-topology`. Silueta y dimensiones → `blender-form-blockout`. Revisión final → `blender-asset-qa`.

## 1. Vértices GPU

1. **Cuenta vértices GPU = tuplas únicas (posición, normal, UV de cada canal, color).** Una arista dura, una costura UV o shade flat duplican el vértice; las divisiones no se suman: un borde que es a la vez duro y costura se duplica una vez. Medido `[medido: lab L1]`: cubo flat 24 contra liso 8; cilindro de 16 lados liso 32, flat 96, Smooth by Angle 30° 64; costuras marcadas justo sobre las aristas duras suman 0 (cilindro 64 con costuras, 72 con Smart UV Project 66° que corta en otros sitios); en un prop con inset (32 verts) 98 sin UV y 108 con costuras, por las islas en anillo. El recuento POSITION de un GLB iguala esta cuenta (108) `[medido: lab M5]`. Un 2.º UV map (lightmap) corta además donde caen sus bordes `[fuente: godot-qa]` (snippet, no medido).
2. **Objetivo: GPU/tris ≤ 1,0 en props low poly con UV; alarma > 2,0; techo 65.535 por malla.** Un cubo flat es 2,0 y una sopa de triángulos flat 3,0. meshoptimizer da el ACMR real en 0,5–1,5 según las divisiones; los umbrales 1,0 y 2,0 son nuestros `[fuente: meshoptimizer]` `[consenso]`. 65.535 porque los índices de 16 bits son los únicos garantizados en móvil; Unity parte en trozos de < 64k, y el dynamic batching pide ≤ 300 vértices `[fuente: android-geometry]` `[fuente: unity-fbximporter]` `[fuente: unity-batching]`.
3. **Arista dura ⇒ costura UV.** Marcar costura en toda arista sharp no cuesta vértices; lo inverso no hace falta. Sin ella, el bake de normales sangra en la arista dura (cada cara hornea hacia la línea). Hay una contradicción: con un cage de proyección promediada los bordes duros serían irrelevantes para el bake, pero Marmoset los defiende por calidad en mips y LODs. Elección segura: hazlos coincidir. `[fuente: marmoset]` `[fuente: artists-handbook]` `[fuente: polycount-hardedges]`

## 2. Shading y triangulación

4. **Smooth by Angle según el destino.** 30° (default de Blender) para low poly estilizado; 80–88° para props horneados (el Hard Angle de Unity es 88°; Modo usa 80° para cantos de ~90°). Todo-smooth en una caja deja las normales a 54,7° de la cara; Smooth by Angle 30° da 0°. Un cilindro de 12 lados queda justo en 30° y no se parte (las caras laterales se desvían 15°): usa 31–35° para ver facetas; a 6 y 8 lados sí parte. Mid-poly sin normal map: Weighted Normal en `blender-hard-surface`. `[medido: lab L4]` `[fuente: unity-lightmap-uvs]` `[fuente: modo-vertex-normals]` (snippet)
5. **Triangula antes de hornear y exporta la misma triangulación.** Los bakers y el motor no triangulan igual, y si cambia después del bake salen artefactos. Usa un modificador Triangulate al final del stack. Defaults 5.3: `quad_method=SHORTEST_DIAGONAL`, `ngon_method=BEAUTY`, `keep_custom_normals=False`: ponlo en True si hay normales custom. El bug de FBX con custom normals + Triangulate Faces (T100334) no se reproduce en 5.3 (0,015°). En tapas de cilindro el abanico desde el centro es mala triangulación; el método de área máxima es casi óptimo (Blender no trae ese modo: revisa las tapas). `[API 5.3]` `[medido: lab M5]` `[fuente: adobe-triangulating]` `[fuente: marmoset]` `[fuente: humus]`
6. **Triángulos ≥ 10 px² y ≥ 10 px en su lado menor a la distancia típica.** La GPU sombrea en quads de 2×2 píxeles, así que los triángulos pequeños y finos cuestan de más y parpadean. Medirlo en pantalla es de `blender-lowpoly-modeling`. `[fuente: android-geometry]` `[fuente: unrealartoptimization]`

## 3. UV y texturas

7. **Texel density:** 512 px/m en entorno o tercera persona, 1024 en primera persona o hero, 256 en top-down o móvil bajo; escalones ×2. Tolerancia ±10 % dentro de un asset y ±25 % entre assets de un kit (propuesta nuestra). Se mide con la escala aplicada: px/m = √(área UV × tex² / área 3D). Las fuentes discrepan sobre "FPS" (1024 o 1024–2048); toma 512 como base. `[fuente: maxon]` `[fuente: cryengine]` `[consenso]`
8. **Padding:** una celda o hueco de c px queda limpio hasta el mip log2(c): para k mips limpios, hueco ≥ 2^k px (8 px → mip 3); entre islas ≥ 2 × el padding; al borde, la mitad. Las fuentes dan 2 px al borde y 4 entre islas (Maya) o 16 px a 1024 para bajar a 128² (Polycount). El bake de Blender trae `margin=16` px (ADJACENT_FACES): corto en 4K, usa ≥ ancho/128. `[medido: lab M3]` `[fuente: maya-uv]` `[fuente: polycount-padding]` (snippet) `[API 5.3]` `[derivado]`
9. **Islas:** endereza las islas de caras planas y rota en pasos de 90°. Los UV espejados se apilan y se desplazan +1 en U durante el bake, nunca en el canal de lightmap. Lightmap (UV2): sin solapes y ≥ 2 texels entre islas. Defaults 5.3 que hay que fijar: `uv.smart_project` `island_margin=0` (ángulo 66°), `uv.unwrap` `margin=0.001`, `uv.pack_islands` `margin=0.001`; escribe el margen. `[fuente: beamng]` `[fuente: artists-handbook]` `[fuente: unity-lightmap-uvs]` `[API 5.3]`
10. **Materiales:** 1 por prop, 2–3 por personaje (más solo si cambia el shader). Cada slot es al menos una draw call (con sombras, más). Fortnite cuenta 1 por slot; un foro de UE cuenta malla + 1 por material: prima la fuente oficial. `[fuente: fortnite-drawcalls]` `[fuente: unity-character-opt]` (snippet)

## 4. Exportar por motor (tabla completa en `references/motores.md`)

11. **Escala, ejes y pivote.** 1 BU = 1 m. glTF va en metros, +Y arriba y el frente en +Z (un cubo 2×3×4 da POSITION (−1, −2, −1.5) a (1, 2, 1.5), con la Z de Blender en la Y de glTF). Unity: 1 unidad = 1 m. Unreal: centímetros `[fuente: ue-fbx-options]`. El FBX de Blender con `apply_scale_options='FBX_SCALE_NONE'` (default) escribe `Lcl Scaling` 100 en cada Model y el motor muestra una raíz escalada: usa `'FBX_SCALE_UNITS'` con `global_scale=1.0`; con él, tamaño en metros = extensión × `UnitScaleFactor`/100. Los ejes de Unity se discuten (Y/Z up, −Y/Z up, o girar −90° y aplicar): elección segura = defaults de Blender `axis_forward='-Z'`, `axis_up='Y'`, `bake_space_transform=False`, y mide el tamaño en el motor. Pivote = origen del objeto (0,0,0 del archivo): base para props de suelo, bisagra para puertas. Aplica escala y rotación antes. `[fuente: gltf-spec]` `[fuente: unity-fbximporter]` `[fuente: ue-fbx-static]` `[probado: export 5.3]` `[medido: lab M5]`
12. **Nombres.** Unreal: `UCX_/UBX_/USP_/UCP_<MallaRender>_NN`, idéntico al render y en el mismo FBX. Unity: `<Malla>_LOD0..n` bajo un padre. Godot: sufijos `-col`, `-convcol`, `-colonly`, `-convcolonly`, `-noimp`; la doc estable dice insensible a mayúsculas y la 4.2 sensible: escribe siempre minúsculas. Roblox → `blender-roblox`. `[fuente: ue-fbx-static]` `[fuente: unity-lod]` `[fuente: godot-suffixes]`
13. **Tangent space: MikkTSpace en todo el pipeline.** Exporta tangentes (FBX `use_tspace=True`, glTF `export_tangents=True`), importa sin recalcular (Unreal "Import Normals and Tangents"; Unity Tangents=Import o Mikktspace). Canal verde Y+ (OpenGL) en Unity, Blender, glTF y Godot; Unreal usa Y− `[fuente: bf-committers-normals]` (snippet; un blog dice que Unity voltea solo los DirectX y un usuario de Polycount lo niega: no cuentes con ello). Blender hornea Y+ (`normal_g=POS_Y`). Para que cuadre en Unreal, voltea el verde. Un mapa sincronizado exige también la misma triangulación. `[fuente: gltf-spec]` `[fuente: unity-fbximporter]` `[fuente: ue-fbx-options]` `[fuente: adobe-tangent-space]` `[API 5.3]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| El motor cuenta el doble de vértices | Flat o costuras que no coinciden con las duras | Reglas 1–3; mira `gpu_over_tris` |
| Línea o sangrado en el bake de normales | Arista dura sin costura | Marca costura en toda arista dura (3) |
| Mancha en una cara plana | Todo-smooth en planos | Smooth by Angle 30°–88° (4) |
| Normal map distinto en el motor | Triangulación o tangent space distintos | Reglas 5 y 13 |
| Color de una celda sangra en mips lejanos | Hueco < 2^k px | Regla 8 |
| Textura borrosa o dura según el objeto | Densidades distintas | Regla 7 |
| Modelo 100× en Unity o Unreal | `FBX_SCALE_NONE` | Regla 11 |
| La colisión de Unreal no se importa | Nombre distinto al de la malla render | Regla 12 |
| Normal map con relieve invertido en Unreal | Verde Y+ en un motor Y− | Voltea el verde (13) |

## Cómo verifico (scripts)

Todos imprimen `@@JSON@@{...}` (`run(**kw) -> dict`). `S` = carpeta `scripts/` de esta skill.

```bash
blender -b f.blend -P S/game_mesh_audit.py -- --obj A B [--tex 1024] [--target-density 512] [--mips 4]
blender -b f.blend -P S/export_check.py -- --obj A B --engine unity|unreal|godot|gltf --out /ruta/a.fbx   # .glb para godot y gltf
blender -b --factory-startup -P S/game_mesh_audit.py -- --demo     # prop limpio + 6 casos adversarios
blender -b --factory-startup -P S/export_check.py -- --demo        # caja + flecha en los 4 motores, y nombres
```

- **`game_mesh_audit.py`:** sobre la malla evaluada. `verdict` lista `[R<n>] ERROR|WARN|INFO objeto: texto` con el número de regla. Mide vértices GPU y su ratio, aristas duras que no son borde UV, desviación de normales en caras planas (copia `_planar_faces` de `blender-hard-surface`), n-gons y estado de triangulación, y por isla la texel density (mín, mediana, máx, desviación frente al objetivo). También UV fuera de 0..1, anisotropía (estiramiento), solapes (raster de 256², en el centro del píxel; el solape dentro de una isla se ignora), hueco mínimo entre islas en px (distancia exacta entre bordes, hasta 4.000 segmentos) frente a 2^mips, y slots de material.
- **`export_check.py`:** exporta con el preset y relee el archivo. FBX: `parse_fbx`, `Lcl Scaling` ≠ 1, tamaño en metros y en cm (1e-4), ejes de GlobalSettings, tris y vértices de render. GLB: POSITION min/max contra (x, z, y), NORMAL, TANGENT. Nombres: UCX/UBX/USP/UCP sin malla render, `_LODn` sin `_LOD0`, sufijos de Godot en mayúscula.
- **Límites:** no sustituye mirar el modelo en el motor. Los presets de Unity y Unreal salen de fuentes que discrepan (`references/motores.md`); confirma escala y eje una vez por proyecto. No mide la hornada ni el tamaño en pantalla de los triángulos.
- Mediciones L1, L4 y M3 y defaults de 5.3: `references/mediciones.md`. Fuentes: `references/fuentes.md`.
