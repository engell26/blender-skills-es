# Fuentes de blender-lod-collision

`[leído]` = página abierta al investigar (2026-11-29). `[snippet]` = solo resultado de búsqueda, sin abrir. docs.blender.org (manual y API), polycount.com, developer.valvesoftware.com y shaderbits.com devolvieron 403 o página vacía: de ellos solo hay snippets, o nada. Los defaults de Blender se midieron en local. No se inventa ninguna URL.

## Medido o verificado en local (Blender 5.3.0)
- **lab L2 / L3:** error de Decimate y altura de cambio (`references/mediciones.md`).
- **lab M1:** Decimate frente a costuras UV. **lab M4:** hull convexo frente a 255 tris. **lab L5:** bake de normales. Tablas en `references/mediciones.md`.
- **lab M6 y API 5.3:** `DecimateModifier` (`decimate_type` COLLAPSE / UNSUBDIV / DISSOLVE, `ratio=1.0`, `iterations=0`, `angle_limit=5°`, `delimit` vacío con NORMAL / MATERIAL / SEAM / SHARP / UV, `use_collapse_triangulate=False`, `use_symmetry=False`, `symmetry_axis=X`, `vertex_group`, `vertex_group_factor`). `scene.render.bake`: `margin=16`, `margin_type=ADJACENT_FACES` (o EXTEND), `use_cage=False`, `cage_extrusion=0`, `max_ray_distance=0`, `normal_space=TANGENT`, `normal_r/g/b=POS_X/POS_Y/POS_Z` (también NEG_*). `scene.cycles.samples=4096`. `bpy.ops.object.bake(type='NORMAL')`. `bmesh.ops.convex_hull`, `BVHTree.FromPolygons`, `Mesh.corner_normals`, `bpy.ops.object.shade_smooth_by_angle(angle=0.5236, keep_sharp_edges=True)` comprobados por introspección.
- **`make_collision.py --demo`, `make_lods.py --demo`, `bake_normals.py --demo`:** reproducen M4, M1 y L5 (cifras en `references/mediciones.md`).

## LODs
- **Unreal, LOD Groups** [leído]: https://dev.epicgames.com/documentation/en-us/unreal-engine/static-mesh-automatic-lod-generation-in-unreal-engine (`LODPercentTriangles=50`, PixelError 6–12).
- **Unity Mesh LOD** [leído]: https://docs.unity3d.com/6000.2/Documentation/Manual/lod/mesh-lod-generator.html (½ de índices por nivel, ≥ 256 tris, para en ~64) y https://docs.unity3d.com/6000.2/Documentation/Manual/lod/mesh-lod-quality.html.
- **Unity LODGroup** [leído]: https://docs.unity.com/en-us/engine/current/manual/analysis/graphics-performance-profiling/lod/lod-group/class-lodgroup (umbral = altura del objeto como % de pantalla; los 60/30/10 % habituales no se confirmaron). Nombres `_LOD0`, `_LOD1`: https://docs.unity3d.com/6/Documentation/Manual/importing-lod-meshes.html [leído].
- **Unity, problemas de Mesh LOD** [snippet]: https://docs.unity3d.com/Manual/lod/mesh-lod-troubleshooting.html
- **Unreal, screen size** [snippet]: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/ComputeBoundsScreenSize (diámetro de la esfera envolvente).
- **Epic, LOD en Fortnite** [snippet en la lista de URLs; los números de screen size y el validador de 500 vértices vienen de las notas como [leído]]: https://dev.epicgames.com/documentation/fortnite/level-of-detail-lod-best-practices-in-fortnite
- **Simplygon, transiciones de LOD** [leído]: https://simplygon.com/posts/51aba9d5-bafd-459d-94b8-718273fdf092 (50 % de tris, distancia ×2; ~1 k tris).
- **Simplygon, objetivo de reducción** [leído]: https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307 (no usar % ciego; caja de 12 tris al 30 %; 2–4 px de pop).
- **Simplygon, deviation y screen size** [leído]: https://documentation.simplygon.com/SimplygonSDK_9.1.42900.0/concepts/deviationscreensize.html
- **Simplygon, vegetación y billboard cloud** [leído]: https://simplygon.com/posts/04a89922-2cd3-4ea6-84af-19cf453c05c2 (≈ 117 tris frente a 15 k).
- **Godot, Mesh LOD** [leído]: https://docs.godotengine.org/en/4.5/tutorials/3d/mesh_lod.html (meshoptimizer, 1 px). **Godot, Visibility Ranges** [leído]: https://docs.godotengine.org/en/stable/tutorials/3d/visibility_ranges.html (materiales simples en LODs lejanos).
- **meshoptimizer** [leído]: https://cdn.jsdelivr.net/npm/meshoptimizer@1.3.0/README.md (`target_error` normalizado; preserva discontinuidades). Atasco con muchas costuras [snippet]: https://docs.rs/meshopt/0.6.2/src/meshopt/simplify.rs.html
- **Garland–Heckbert 1997** [leído]: https://www.cs.princeton.edu/courses/archive/fall06/cos526/papers/garland97.pdf

## Decimate de Blender
- **Manual** [snippet; 403 al abrirlo]: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/decimate.html
- **Cuádricas** [snippet]: https://lists.blender.org/pipermail/bf-blender-cvs/2015-May/077606.html; cómo preserva costuras UV: issue abierto https://projects.blender.org/blender/blender/issues/129601. Planar: https://projects.blender.org/blender/blender/issues/44780 [snippet].

## Bake
- **Marmoset, tutorial de bake** [leído]: https://marmoset.co/posts/toolbag-baking-tutorial/ (cage, aristas duras = costuras, triangular, MikkTSpace). **Marmoset Tips** [leído]: https://docs.marmoset.co/?p=1383
- **3D Artist's Handbook, bake** [leído]: https://sidney-eliot.github.io/3d-artists-handbook/texturing/baking-and-texturing-prep ("un split de suavizado siempre necesita un split de UV").
- **Polycount, hard edge + seam** [snippet]: https://polycount.com/discussion/comment/1688437. **Polycount, gradientes** [snippet]: https://polycount.com/discussion/comment/2400728 y https://polycount.com/discussion/comment/2459785. **Padding** [snippet]: https://polycount.com/discussion/191707/padding y https://blenderartists.org/t/what-value-for-the-pixel-margin/1623197. **Banding** [snippet]: https://blenderartists.org/t/blender-fbx-to-substance-painter-seams/1179372
- **80.lv, mid-poly** [leído]: https://80.lv/articles/creating-assets-within-the-mid-poly-workflow-in-ue5/
- **Unreal FBX, triangulación** [leído]: https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine
- **mikktspace** [snippet]: https://github.com/mmikk/mikktspace/issues/2 y https://lists.blender.org/pipermail/bf-committers/2012-November/038094.html. MikkTSpace en Blender [snippet]: https://projects.blender.org/blender/blender/issues/27908
- **Canal verde Y+ / Y−** [snippet]: https://lists.blender.org/pipermail/bf-committers/2017-April/048312.html
- **Manual de bake de Blender** [snippet]: https://docs.blender.org/manual/en/latest/render/cycles/baking.html
- **Substance, distancias frontal/trasera** [snippet]: https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/baking/mesh-map-settings
- **Gutter ≥ 2× el padding** [snippet]: https://docs.unity3d.com/450/Documentation/Manual/HOWTO-alphamaps.html
- **Caras ocultas y bake después de borrar** [snippet]: https://forums.unrealengine.com/t/deleting-undersides-good-or-bad/16931 y https://blenderartists.org/t/game-model-optimization-deleting-hidden-faces/1214617

## Colisión
- **Unity MeshCollider** [leído]: https://docs.unity3d.com/2022.2/Documentation/Manual/class-MeshCollider.html (convexo ≤ 255 tris). Conflicto de 256 vértices [snippet]: https://discussions.unity.com/t/are-convex-mesh-colliders-still-limited-to-255-verticies/659748 y https://forums.developer.nvidia.com/t/how-to-exceed-limit-of-pxconvexshape/47429
- **Unreal Auto Convex** [leído]: https://dev.epicgames.com/documentation/unreal-engine/add-a-collision-hull-to-a-static-mesh-using-the-auto-convex-collision-tool-in-unreal-engine (Max Hull Verts 16 en el ejemplo). **Simple frente a complex** [leído]: https://dev.epicgames.com/documentation/en-us/unreal-engine/simple-versus-complex-collision-in-unreal-engine
- **Unreal FBX, prefijos** [leído]: https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine (UBX_, UCP_, USP_, UCX_; nombre idéntico; `_00`; escala no uniforme).
- **Godot, sufijos de importación** [leído]: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html (`-col`, `-convcol`, `-colonly`, `-convcolonly`; sin distinguir mayúsculas; usar pocas primitivas). `Shape3D.margin` 0.04 [snippet]: https://docs.godotengine.org/en/latest/classes/class_shape3d.html
- **Valve** [snippet]: https://developer.valvesoftware.com/wiki/$maxconvexpieces y https://developer.valvesoftware.com/wiki/Collision_mesh (20 piezas convexas; nada menor de 1 pulgada cúbica).
- **Roblox CollisionFidelity** [leído]: https://create.roblox.com/docs/en-us/reference/engine/enums/CollisionFidelity y https://create.roblox.com/docs/en-us/parts/meshes; rendimiento: https://create.roblox.com/docs/en-us/performance-optimization/improve

## Sin fuente (no citar como regla)
- Nombre `_LOD#` para Unreal y `_collision` para Unity: convención nuestra `[consenso]`. La doc de Unity confirma `_LOD0…`; para Unreal solo hay LOD Groups y reducción automática en las notas.
- Un nombre `-convcolonly` para un proxy de hull en Godot sale de la doc de sufijos, pero no se ejecutó en Godot.
- `max_ray_distance` ≈ 2× la extrusión, margen = ancho/128, 1–4 muestras de Cycles: reglas de partida `[consenso]` / `[derivado]`; no hay fuente primaria.
- Colisión de props dinámicos (1–3 primitivas o ≤ 4 convexos), suelo plano y continuo, colisión ligeramente menor que el visual en paredes: `[consenso]`, sin fuente.
- `use_symmetry` y `use_collapse_triangulate`: recomendación de uso `[consenso]`; la simetría exacta no se midió.
