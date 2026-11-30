# Fuentes de blender-game-mesh

Investigado el 2026-11-29 con Blender 5.3.0. `[leído]` = página abierta y leída; `[snippet]` = solo resultado de búsqueda (no verificado en la página). Polycount, docs.blender.org y la doc UE3 devolvieron 403: todo lo de esos sitios es snippet.

## Documentación y artículos

| Etiqueta | URL | Estado |
|---|---|---|
| unity-fbximporter | https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/importing/fbximporter-model | leído (Weld Vertices, índice de 16 bits, Normals/Tangents, 1 m = 1 unidad) |
| unity-batching | https://unity.com/how-to/mobile-game-optimization-tips-part-2 | leído (dynamic batching ≤ 300 vértices) |
| unity-lod | https://docs.unity3d.com/es/Manual/importing-lod-meshes.html | leído |
| unity-lightmap-uvs | https://docs.unity3d.com/ru/2018.4/Manual/LightingGiUvs-GeneratingLightmappingUVs.html | leído (Hard Angle 88°, Pack Margin 4 px @1024, ≥ 2 texels entre islas) |
| unity-character-opt | https://docs.unity3d.com/2019.3/Documentation/Manual/ModelingOptimizedCharacters.html | snippet |
| torgo | https://learn.microsoft.com/en-us/archive/blogs/torgo3000/performance-art-3-polygons-dont-matter | leído (los vértices importan más que los polígonos) |
| meshoptimizer | https://cdn.jsdelivr.net/gh/zeux/meshoptimizer@master/README.md | leído (ACMR entre 0,5 y 3; en mallas reales 0,5–1,5) |
| android-geometry | https://developer.android.com/games/optimize/geometry | leído (65.535 vértices, triángulos ≥ 10 px², LOD −50 %) |
| marmoset | https://docs.marmoset.co/?p=1383 | leído (triangular antes; bordes duros en las costuras) |
| artists-handbook | https://sidney-eliot.github.io/3d-artists-handbook/texturing/uv-mapping | leído (un corte de suavizado siempre necesita corte UV; padding por isla; rotación en 90°) |
| adobe-triangulating | https://experienceleague.adobe.com/en/docs/substance-3d/bakers/guides/triangulating-before-baking | leído |
| adobe-tangent-space | https://experienceleague.adobe.com/en/docs/substance-3d/bakers/features/tangent-space | leído |
| humus | http://www.humus.name/index.php?page=News&ID=228 | leído (triangulación de área máxima) |
| unrealartoptimization | https://unrealartoptimization.github.io/book/pipelines/pixel | leído (quads de 2×2) |
| maxon | https://help.maxon.net/c4d/en-us/Content/html/Texel_Density.html | leído (1024 / 512 / 256 px/m) |
| cryengine | https://www.cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/21267831 | leído (512 texels/m) |
| maya-uv | https://help.autodesk.com/cloudhelp/2017/ENU/Maya/files/GUID-1CEF8A5B-1051-40F1-ACFE-F29AD066F56F.htm | leído (2 px al borde, 4 entre islas, doble por mip) |
| polycount-padding | https://polycount.com/discussion/191707/padding | snippet (16 px a 1024 para llegar a 128²) |
| polycount-hardedges | https://polycount.com/discussion/comment/1688437 | snippet |
| beamng | https://documentation.beamng.com/modding/vehicle/vehicle-art/uv-unwrapping/making-edges-straight/ | leído |
| fortnite-drawcalls | https://dev.epicgames.com/documentation/fortnite/reducing-draw-calls-in-fortnite | leído |
| gltf-spec | https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html | leído (+Y arriba, +Z adelante, metros, MikkTSpace) |
| ue-fbx-static | https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine | leído (UBX/UCP/USP/UCX, pivote en el origen) |
| ue-fbx-options | https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-import-options-reference-in-unreal-engine | leído (Convert Scene Unit, Import Normals and Tangents) |
| ue-lod-import | https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-static-mesh-lods-using-fbx-in-unreal-engine | leído |
| godot-suffixes | https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html | leído |
| godot-suffixes-42 | https://docs.godotengine.org/en/4.2/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html | snippet (dice "case-sensitive") |
| godot-formats | https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html | leído |
| godot-qa | https://godotengine.org/qa/35770/why-the-vertex-count-this-mesh-much-higher-godot-than-blender | snippet |
| modo-vertex-normals | https://learn.foundry.com/modo/12.0/content/help/pages/uving/vertex_normals.html | snippet (80° para cantos de ~90°) |
| bf-committers-normals | https://lists.blender.org/pipermail/bf-committers/2017-April/048312.html | snippet |
| unity-blender-fbx | https://discussions.unity.com/t/blender-fbx-export-settings/661419 (y weisl.github.io/exporter_guide_unity, katsbits.com/codex/unity-blender-fbx-scale) | snippets |
| ue-blender-scale | https://forums.unrealengine.com/t/blender-fbx-export-transform-issues/149525 | snippet |
| ue-lod-forum | https://forums.unrealengine.com/t/automatic-lods-import-and-setup-from-a-single-fbx-file-exported-from-blender/67139 | snippet |
| ue-normals-forum | https://forums.unrealengine.com/t/exporting-custom-vertex-normals-from-blender-into-fbx/101143 | snippet |
| blender-fbx-manual | https://docs.blender.org/manual/en/4.5/addons/import_export/scene_fbx.html | snippet |
| blender-tracker-tspace | tracker de Blender (mensaje "Tangent space can only be computed for tris/quads"), sin URL verificada | snippet |

## Contradicciones y elección segura

1. **Umbral de arista dura:** 30° (Blender), 80° (Modo), 88° (Unity lightmap). Regla: 30° para estilizado, 80–88° para props horneados.
2. **Bordes duros y bake:** con cage promediado serían irrelevantes (hilo de Polycount); Marmoset los defiende. Regla: hazlos coincidir con costuras.
3. **Padding:** 1 px al borde (handbook) frente a 2 px (Maya); 8–16 px por isla a 2048 (handbook) frente a 16 px de hueco total (Maya). Regla: hueco ≥ 2^mips px, padding por isla = la mitad.
4. **Texel density "FPS":** 1024 (Maxon, Polycount) frente a 1024–2048 (un blog) y > 2048 en armas hero; 512 es "TPP" en Maxon y "la mayoría de assets" en Crysis 3. Regla: 512 base, ×2 por escalón.
5. **Draw calls por slot:** Fortnite cuenta 1 por slot; un foro de UE cuenta malla + 1 por material. Regla: la fuente oficial.
6. **Godot, mayúsculas:** la doc estable dice insensible; la 4.2 dice sensible. Regla: minúsculas.
7. **Ejes y escala de FBX a Unity y Unreal:** ver `references/motores.md`.

## Mediciones propias

Ver `references/mediciones.md`: **`[medido: lab L1]`** vértices GPU, **`[medido: lab L4]`** shading, **`[medido: lab M3]`** padding y mips, **`[medido: lab M5]`** exportación, **`[API 5.3]`** defaults por introspección. **`[probado: export 5.3]`**: `export_check.py --demo` y `roblox_export.py --demo` (Lcl Scaling 100 con el default; 1 con `FBX_SCALE_UNITS`; frente en +Z con `axis_forward='-Z'`).
