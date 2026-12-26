---
name: blender-roblox
description: Roblox desde Blender 5.x. Cubre exportar FBX/glTF a Studio con la escala correcta en studs (el error ×100), ejes y opciones del exportador; límites de MeshPart (20k triángulos, 65.535 vértices GPU, 2.048 studs, un material, un UV); SurfaceAppearance, texturas y normal maps; paleta con vertex color o atlas; CollisionFidelity, RenderFidelity y rendimiento móvil; avatares R15, accesorios UGC y layered clothing; kits modulares en studs. Incluye auditoría previa y exportador que verifica el archivo escrito. Úsala al preparar o exportar cualquier malla para Roblox.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Roblox: de Blender a Studio

**Principio:** Studio no convierte unidades. Lo que mide el archivo es lo que mide el MeshPart, y los límites se cuentan en triángulos y vértices GPU, no en caras de Blender. Mide con `scripts/roblox_check.py` antes de exportar y deja que `scripts/roblox_export.py` verifique el archivo escrito. Cada regla lleva su fuente (`references/fuentes.md`). Lo que solo se ve dentro de Studio está en la regla 31.

**Cuándo usar otra skill:** normales, transforms y limpieza → `blender-mesh-hygiene`. Mid-poly con Bevel + Weighted Normal → `blender-hard-surface`. Proporciones y dimensiones reales → `blender-form-blockout`. Topología y polos → `blender-topology`. Malla de juego genérica (UV, texel, Unity/Unreal/Godot) → `blender-game-mesh`. Revisión final → `blender-asset-qa`.

## 1. Unidades y escala

1. **1 unidad de Blender = 1 stud.** Studio sustituye las unidades que llegan por studs: 2 en Blender son 2 studs. Porque no hay conversión de metros. `[fuente: beyond-the-dark]` `[probado: export 5.3]`
2. **Tamaños humanos en studs:** Rthro Normal 5,75–6,5; classic 4,75–5; caja máxima de un cuerpo 8×10×4. La doc fija 1 stud = 0,28 m (3,57 studs/m); "1 m = 20 studs" es una cuenta antigua de la comunidad: usa 0,28. `[fuente: physics-units]` `[fuente: rigid-accessories]` `[fuente: character-bodies]`
3. **Modela directamente a escala stud** con la escena en 1:1 y aplica escala y rotación (`Ctrl+A > All Transforms`) antes de exportar. Unit System = None lo pide la doc pero no cambia el FBX: es cosmético. `[probado: export 5.3]` `[fuente: art-blender]`

## 2. Exportar FBX (formato recomendado por la doc)

4. **Fija `apply_scale_options='FBX_SCALE_UNITS'` con `global_scale=1.0`.** Con los defaults (`FBX_SCALE_NONE`) el FBX lleva `Lcl Scaling` = 100 en cada Model y Studio lo lee ×100. Con `FBX_SCALE_UNITS` el escalado queda en 1 y las dimensiones del archivo son las del objeto. `[probado: export 5.3]` `[fuente: art-blender]`
5. **Alternativa equivalente:** `FBX_SCALE_NONE` + `global_scale=0.01` (la elección del plugin oficial). Elige una de las dos y deja la otra en su valor neutro: al reimportar en Blender, la segunda sale 100 veces más pequeña. `[fuente: roblox-blender-plugin]` `[fuente: art-blender]`
6. **Eje: modela el frente mirando a −Y en Blender (vista Front) y exporta con `axis_forward='-Z'`, `axis_up='Y'`.** Así el frente queda en el −Z del MeshPart (su LookVector, el "Front" de Roblox), con el Importer en World Forward = Front. Porque en Studio un cofre exportado así mostró la cerradura hacia el frente, y otro con el frente a +Y en Blender (más `bake_space_transform`) quedó al revés. La doc pide `'Z'`; el plugin oficial y el default de Blender usan `'-Z'`, y la prueba da la razón a `'-Z'`. `[probado: Studio 2026-11-30, prueba a ciegas #3]` `[fuente: roblox-blender-plugin]`
7. **Resto de ajustes** (tabla completa en `references/ajustes-exportacion.md`):
   - `use_selection=True`, `object_types={'MESH','ARMATURE','EMPTY'}`.
   - `use_triangles=True`: la triangulación es la tuya. `use_tspace=True` si hay normal map (necesita UV).
   - `add_leaf_bones=False` (el default es True), `bake_anim=False` en props (el default es True).
   - `path_mode='COPY'` + `embed_textures=True`, y la textura conectada al Principled BSDF. `[API 5.3]` `[probado: export 5.3]` `[fuente: assign-textures]`
8. **Aristas duras y normales custom.** `use_mesh_modifiers=True` (default) aplica Smooth by Angle, Weighted Normal y Mirror al exportar. El FBX lleva normales por esquina `[probado: export 5.3]`. La doc no dice si Studio respeta las normales custom: un hilo resolvió transiciones feas con normales custom (sugiere que sí) `[fuente: devforum-smooth-flat]`, y otros comentarios de la comunidad (sin enlace verificado) dicen que no. **En Studio las normales por esquina llegan intactas:** en las 8 piezas de la prueba #3 (Smooth by Angle + flat) los triángulos y las posiciones coinciden 1:1 con el FBX, y la partición en (posición, normal, UV) también (tapa del cofre: 414 en Blender, 414 en Studio; el resto difiere ≤ 8 % por redondeo). Studio no recalcula las normales. `[probado: Studio 2026-11-30, EditableMesh]` **Weighted Normal también sobrevive:** cubo biselado + WN, caras grandes con 36/36 esquinas planas (desviación media 0,14° en Studio frente a 0,00° en Blender); el mismo cubo sin WN, 10,43° frente a 10,56°. `[probado: Studio 2026-11-30, 3D Importer]`

## 3. Exportar glTF/GLB

9. **GLB con `export_apply=True`.** El default es False y entonces se pierden las aristas duras de Smooth by Angle. `export_tangents=True` solo si hay normal map (default False); `export_animations=False` en props (default True); vertex color: `export_vertex_color='ACTIVE'` (default `'MATERIAL'`). `[probado: export 5.3]` `[fuente: devforum-gltf-normals]`
10. **glTF no pide corrección de escala:** sale en unidades de Blender, con Y arriba ya horneado en los vértices (un cubo 2×3×4 da POSITION min (−1, −2, −1.5) y max (1, 2, 1.5)). Deja Scale Unit = Stud en el Importer; Meter da tamaño erróneo. La jerarquía llega como `Model > Model > MeshPart`, distinta de FBX. `[probado: export 5.3]` `[fuente: art-blender]` `[fuente: universal-importer]` `[fuente: importer]`

## 4. Límites de malla

11. **≤ 20.000 triángulos por MeshPart** (aviso a 10.000). `[fuente: onboarding-artists]` **El importador no rechaza: decima a 20.000 justos.** Una esfera de 19.000 llega intacta; una de 21.000 y otra de 30.000 llegan las dos con 20.000 triángulos y 10.002 vértices. En una esfera lisa el error es pequeño (radio 1,5: ±0,06 % con 21k, ±0,3 % con 30k), pero en un modelo con detalle no eliges qué se pierde. Reduce tú en Blender o parte la malla. `[probado: Studio 2026-11-30, 3D Importer]`
12. **< 65.535 vértices GPU:** únicos por (posición, normal, UV, color). Una arista dura, una costura UV o el shade flat los duplican: un cubo son 8 en Blender y 24 en Roblox. Un cilindro de 16 lados da 32 liso, 64 con Smooth by Angle 30° y 96 flat. Los 20k triángulos en flat son 60k, así que 20k–21k triángulos flat ya rozan el techo. `[fuente: devforum-gltf-beta]` `[medido: lab L1]` **Deja margen:** Studio guarda más vértices que las tuplas únicas, de 1,00× (mallas flat) a 1,58× (antorcha con Smooth by Angle) en la prueba #3. Con normales suaves, mantén el recuento de `roblox_check.py` por debajo de ~41.000. `[probado: Studio 2026-11-30, EditableMesh]`
13. **Tamaño:** ≤ 2.048 studs por eje (Studio reduce lo que pasa) y ≥ 0,05 en piezas con física (por debajo se simula como 0,05). `[fuente: onboarding-artists]` `[fuente: BasePart]`
14. **Geometría y datos:** 1 material por malla (separa con `P > By Material`), 1 UV set con UV en 0..1 (pueden solaparse), 0 n-gons, malla cerrada (watertight), normales hacia fuera (Shift+N), sin grosor 0. `[fuente: onboarding-artists]` `[fuente: texture-specs]` `[fuente: modeling-specs]` **Un objeto con 2 materiales llega como 1 MeshPart y pierde los dos colores** (queda gris 163,162,165, sin SurfaceAppearance). Los colores planos de material (Base Color sin textura) no viajan con el 3D Importer: colorea con atlas (22) o vertex color (21), o separa por material y pon `Color` a mano. `[probado: Studio 2026-11-30, 3D Importer]`
15. **Nombres:** ≤ 50 caracteres, únicos y estables. Studio trunca los largos por el medio y Reimport empareja por `path/nombre`; renombrar crea un MeshPart nuevo. `[fuente: devforum-import-recap]` `[fuente: reimport]`
16. **Los límites viejos (5k, 10k, 21k) están desfasados.** El valor vigente es 20k; un empleado dijo "21K I think" en 2023. `[fuente: devforum-gltf-beta]` `[fuente: modeling-specs]`

## 5. Materiales y texturas

17. **SurfaceAppearance:** ColorMap, NormalMap, RoughnessMap, MetalnessMap (flujo metalness/roughness) y EmissiveMask. Úsala en props únicos y héroes; materiales built-in o MaterialVariant en muros y suelos que se repiten. `[fuente: surface-appearance]` `[fuente: onboarding-artists]`
18. **Tamaño de textura: usa 1024.** Desde 2026-01 se admite 4K con mips en streaming, pero la propia página de specs se contradice (4096 arriba, 1024 en la sección UV y en la tabla PBR); `roblox_check` avisa > 1024 y da error > 4096. Marketplace/UGC: 2048. `[fuente: devforum-4k]` `[fuente: texture-specs]`
19. **Normal map en OpenGL (Y+), tangent space MikkTSpace, imagen en Non-Color** (la plantilla de avatar a veces la deja en sRGB). Blender hornea en Y+ `[API 5.3]`. Exporta tangentes: sin ellas el mapa no hace nada. `[fuente: onboarding-artists]` `[fuente: MaterialVariant]` `[fuente: blender-configurations]`
20. **Texel:** 256² por cada 2×2×2 studs (PBR); 64–128² en 1³, 512² en 4³, 1024² en 8³. Varía el color con `SurfaceAppearance.Color` (tinte multiplicativo gratis; ColorMap casi blanco) en vez de subir una textura por color. `[fuente: texture-specs]` `[fuente: surface-appearance]` `[fuente: improve]`

## 6. Low poly con paleta

21. **Vertex color:** Color Attribute con Domain Point (Vertex) y Data Type Color; en Studio `MeshPart.Color` = 255,255,255, porque se multiplica por el gris 163,162,165 de una malla nueva. No sirve en UGC (la validación lo rechaza). Si el staff y un feature request discrepan sobre su efecto con SurfaceAppearance, no lo mezcles: usa uno u otro. `[fuente: devforum-vertexcolor]` `[fuente: validation-system]` `[fuente: art-blender]`
22. **Alternativa: atlas de paleta** (64–256 px, una textura y un material para todo el set). Una celda de c px queda limpia hasta el mip log2(c): celdas ≥ 2^k px para k mips limpios (8 px → mip 3). Nearest en mip 0 no sangra nunca. Mantiene el instancing. `[medido: lab M3]` `[derivado]` En GLB, el atlas embebido llega como `MeshPart.TextureID` (sin SurfaceAppearance) y se ve bien. `[probado: Studio 2026-12-21, farol de la prueba sculta-props]`
    - Vertex color en GLB: Studio lo muestra sin convertir de lineal a sRGB, así que sale más oscuro; la corrección está en `sculta-props` regla 13. `[probado: Studio 2026-12-21]`

## 7. Rendimiento

23. **Escena:** techo oficial 1.000.000 triángulos y 1.000 draw calls en un dispositivo base de gama baja; objetivo prudente de la comunidad 500k y 500. Shift+F2 muestra Render Stats. `[fuente: design]` `[fuente: devforum-optimization]`
24. **Importa cada asset único una vez** y duplícalo en Studio (o usa packages). El Importer no deduplica y las copias con distinto asset ID rompen el instancing. Mallas con el mismo MeshContent y la misma apariencia hacen un draw call. Importa en lotes de ~10: con 50 o más algunas llegan vacías. `[fuente: improve]` `[fuente: universal-importer]`
25. **Fidelity:** RenderFidelity Automatic (calidad alta < 250 studs, media 250–500, baja > 500); Precise solo en piezas héroe. CollisionFidelity: Box en lo pequeño y decorativo, Hull en lo convexo, Default solo con concavidad jugable, Precise solo si hace falta; si no colisiona, `CanCollide`/`CanTouch`/`CanQuery` en false y Box. `[fuente: RenderFidelity]` `[fuente: improve]`
26. **StreamingEnabled** ON (MinRadius 64, TargetRadius 1.024, ModelStreamingBehavior Improved); SLIM para modelos estáticos grandes. `[fuente: streaming]` `[fuente: slim]`

## 8. Avatares y UGC (detalle en `references/avatar-ugc.md`)

27. **R15:** 15 mallas `*_Geo`, 10.742 triángulos en total (cabeza 4.000, torso 1.750, cada brazo y cada pierna 1.248). La doc dice "de pie en +Y mirando a +Z" (ejes de la plantilla); en Blender, modela el frente a −Y como en la regla 6. **Verificado en Studio con el oso de prueba** (5.128 tris, 15 `*_Geo` con skinning, frente −Y, `roblox_export.py --avatar`, subido por Open Cloud):
    - Llega como Model con Humanoid `RigType` R15, 15 AnimationConstraint y HumanoidRootPart, a 1:1 (6,51 studs).
    - El atlas embebido llega como `SurfaceAppearance.ColorMap` en las 15 piezas.
    - El hocico apunta al LookVector del HumanoidRootPart. Con la animación R15 de caminar (507777826), las rotaciones relativas de hombro, codo, cadera y rodilla salieron iguales a las de un R15 estándar en el mismo fotograma.
    - Al insertarlo llega girado 180° en Y, por debajo del suelo y sin anclar. Gíralo, apóyalo en el suelo y ancla el HumanoidRootPart si es decorado.
    `[probado: Studio 2026-11-30]` **Skinning:** ≤ 4 influencias por vértice, ningún peso en Root, bones con escala 1 y rotación 0, `add_leaf_bones=False`. `[fuente: character-bodies]` `[fuente: modeling-specs]`
28. **Accesorios (rígidos y en capas):** una sola malla, ≤ 4.000 triángulos, textura ≤ 2048, sin vertex color, cages `<Malla>_InnerCage` / `<Malla>_OuterCage` desde la plantilla. `[fuente: rigid-accessories]` `[fuente: layered-accessories]`

## 9. Construcción modular en studs

29. **Rejilla constante, piezas en múltiplos.** 4 studs coincide con el voxel de terreno; los ejemplos oficiales usan 7,5 (Modern City) y 16 (Beyond the Dark, "arbitrario pero consistente"). Puertas (comunidad, no oficial): 7,5–8 de alto × 5–6 de ancho, o 10 × 5 con avatares Rthro `[fuente: devforum-door-size]`. `[fuente: assemble-modular]` `[fuente: beyond-the-dark]` `[fuente: onboarding-artists]`
30. **Pivote:** esquina inferior frontal en piezas modulares, base centrada en props. Con varias mallas seleccionadas Studio promedia los pivotes; en el Importer activa Insert Using Scene Position para conservar la posición de Blender. `[fuente: assemble-modular]` `[fuente: importer]`

## 10. Solo se verifica en Studio

31. **No se puede probar desde Blender.** Todo lo de esta regla ya se verificó en Studio el 2026-11-30: Forward (regla 6), rotación (paso 5), normales por esquina y Weighted Normal (regla 8), decimado a 20.000 (regla 11), multi-material (regla 14). Repite los 6 pasos si cambia la versión de Studio o del exportador:
    1. `roblox_export.py --demo` deja `props_fwdmZ.fbx` y `props_fwdZ.fbx` (caja 2×3×4 + flecha asimétrica, la punta apunta a −Y en Blender); fija el directorio con la variable de entorno `RBX_DEMO_DIR`, si no usa uno temporal.
    2. File > Import: Scale Unit = Stud, World Forward = Front, World Up = Top, Upload to Roblox OFF.
    3. Tamaño: la caja debe medir 2×4×3 en `Size` (Y arriba). Si mide 200×400×300, quedó el default de la regla 4.
    4. Frente: ¿la punta apunta al −Z del MeshPart (su LookVector, "Front" de Roblox) `[consenso]`? El archivo que lo cumpla fija tu `axis_forward`; anótalo.
    5. Rotación: con los ajustes de la regla 7 cada pieza lleva `Lcl Rotation` (−90, 0, 0) en el FBX, y Studio la absorbe en la malla: `Orientation` = 0, 0, 0 y LookVector = −Z en las 8 piezas de la prueba #3 `[probado: Studio 2026-11-30]`. Si alguna sale girada, reexporta con `bake_space_transform=True` (rotación 0 en el archivo, tamaño 1:1 intacto). `[probado: export 5.3]`
    6. Un cubo con Smooth by Angle y otro con Weighted Normal, y una esfera de ~21.000 triángulos: mira el sombreado y mira Render Stats (Shift+F2); si el recuento baja de 20.000, Studio decimó.

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Malla ×100 enorme | `Lcl Scaling` 100 por `FBX_SCALE_NONE` | Regla 4 o 5 |
| Malla 100 veces pequeña al volver a Blender | Export con `global_scale=0.01` | Reimporta con escala 100 o usa la regla 4 |
| Tamaño raro en glTF | Scale Unit = Meter | Stud (10) |
| Caras invisibles | Normales hacia dentro o escala negativa | Shift+N, aplicar escala (14, 3) |
| Aristas duras suavizadas (glTF) | `export_apply=False` | Regla 9 |
| Normal map sin efecto o invertido | Sin tangentes, o mapa DirectX | Reglas 7, 19 |
| Vertex color oscuro | Se multiplica por 163,162,165 | `MeshPart.Color` blanco (21) |
| Malla simplificada al importar | > 20k triángulos (Studio la deja en 20.000 justos) o > 65.535 vértices GPU | Reducir o partir; vigilar el recuento GPU (11, 12) |
| Textura ausente | Sin Copy + Embed o fuera del Principled | Regla 7 |
| Pivote o posición desplazados | Set Pivot to Scene Origin, Scene Position OFF | Origen bien puesto (30) |
| Objeto gris o de un solo color (multi-material o Base Color plano) | 1 MeshPart por objeto; los colores de material no viajan | Atlas o vertex color, o separar y poner `Color` (14, 21, 22) |
| Draw calls disparados | Escena importada entera | Regla 24 |

## Cómo verifico (scripts)

Todos imprimen `@@JSON@@{...}` (`run(**kw) -> dict`). `S` = carpeta `scripts/` de esta skill.

```bash
blender -b f.blend -P S/roblox_check.py -- --obj A B [--ugc] [--avatar]     # o --all
blender -b f.blend -P S/roblox_export.py -- --obj A B --out /ruta/p.fbx [--forward -Z|Z] [--per-object] [--prove-default]
blender -b f.blend -P S/roblox_export.py -- --obj A --out /ruta/p.glb
blender -b --factory-startup -P S/roblox_check.py -- --demo      # limpio + adversarial (dispara cada regla)
blender -b --factory-startup -P S/roblox_export.py -- --demo     # prueba ×100, 1:1 en studs y GLB Y-up
```

- **`roblox_check.py`:** sobre la malla evaluada. `verdict` lista `[R<n>] ERROR|WARN|INFO objeto: texto` con el número de regla de este documento. Cuenta triángulos, vértices GPU, dimensiones, transforms, material, UV, n-gons, aristas abiertas, volumen firmado, nombres, color, imágenes, influencias, y el total de escena. `--ugc` endurece color, 4k y 2048; `--avatar` mide el presupuesto R15 por nombre.
- **`roblox_export.py`:** exporta con los ajustes de las reglas 4–10 y relee el archivo. FBX: `Lcl Scaling` ≠ 1, extensiones por eje contra el objeto (1e-4), triángulos y vértices de render por geometría, leaf bones. GLB: POSITION min/max contra (x, z, y), NORMAL, triángulos. `--prove-default` exporta también con los defaults y marca `default_would_be_x100`.
- **Límites de la verificación:** solo lee el archivo; no sustituye la prueba de la regla 31. El FBX solo comprueba la escala de la cadena de padres, no sus rotaciones. En glTF se omite la comparación si el nodo tiene rotación.
- Tablas de ajustes por formato, import de Studio y OBJ: `references/ajustes-exportacion.md`. Avatar y UGC: `references/avatar-ugc.md`. Fuentes: `references/fuentes.md`.
