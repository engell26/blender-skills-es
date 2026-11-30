# Fuentes de blender-lowpoly-modeling

`[leído]` = página abierta al investigar (2026-11-29). `[snippet]` = solo resultado de búsqueda, sin abrir. Polycount (foro y wiki) y O'Reilly devolvieron 403: de ellos solo hay snippets, así que no cito cifras de practicantes de Polycount como verificadas. Donde no hay URL completa se dice. No se inventa ninguna URL.

## Medido o verificado en local (Blender 5.3.0)
- **lab L1:** definición de vértices GPU (vértice, normal de esquina 1e-4, UV 1e-5). `budget_check.py` la reutiliza.
- **lab M7:** silueta de un cilindro en píxeles (tabla 10 / 16 / 24 / 36 para H = 20 / 50 / 100 / 200). Resultados completos en `references/tablas.md`.
- **API 5.3:** `Mesh.corner_normals`, `Mesh.loop_triangles`, `bpy_extras.object_utils.world_to_camera_view` comprobados por introspección.

## Presupuestos por frame
- **Unity manual 2019.2** [leído]: https://docs.unity3d.com/2019.2/Documentation/Manual/OptimizingGraphicsPerformance.html (móvil ≤ 100 000 vértices por frame; PC 200 k–3 M; el conteo de Unity es mayor que el del DCC).
- **Android / Arm** [leído]: https://developer.android.com/games/optimize/geometry (demo Armies ~210 000 tris a ~30 fps; 11 000 tris con un personaje y 360 en multitud; −17 % sin cambio visible; "triángulos de ≥ 10 px de área"; 65 535 vértices; borrar lo que no se ve con cuidado).
- **Azur Games** [leído]: https://azurgames.com/blog/optimizing-midcore-games-balancing-high-quality-graphics-and-performance-polygon-management (100–150 k por frame en móvil débil; personaje 5 000–8 000; rascacielos LOD0 ~7 000).
- **Meta, art direction** [leído]: https://developers.meta.com/horizon/blog/art-direction-for-all-in-one-vr-performance/ (Quest 1 300–500 k, Quest 2 750 k–1 M, totales de frame).
- **Meta, PC-VR** [snippet]: https://developers.meta.com/horizon/documentation/native/pc/dg-performance-guidelines/ (1–2 M tris, 500–1 000 draw calls). En VR cada draw call se dibuja 2 veces [snippet]: https://developers.meta.com/horizon/documentation/web/webxr-perf-workflow/
- **Roblox, rendimiento** [leído]: https://create.roblox.com/docs/en-us/performance-optimization/design (techo de 1 000 draw calls y 1 000 000 tris en un dispositivo base).
- **MrChickenRocket** (opinión de comunidad) [leído]: https://devforum.roblox.com/t/real-world-building-and-scripting-optimization-for-roblox/3127146 (500 k tris y 500 draw calls; muro biselado ~80 tris).
- **Meta, arte y rendimiento** [leído]: https://developers.meta.com/horizon/design/art-and-performance/ (presupuesto compartido por todos los assets).

## Props, edificios y vehículos
- **Epic, Fortnite-ready assets** [leído]: https://dev.epicgames.com/documentation/fortnite/fortniteready-assets-best-practices-in-fortnite (tabla de polígonos LOD0, vértices por tamaño, 20 000 vértices, un material por malla, 512² en Switch y móvil).
- **Epic, LOD best practices** [snippet]: https://dev.epicgames.com/documentation/fortnite/level-of-detail-lod-best-practices-in-fortnite (reducir según silueta).
- **Simplygon / Microsoft, vehículos** [leído]: https://developer.microsoft.com/en-us/games/articles/2025/12/level-of-detail-vehicle-models-simplygon/ (más detalle atrás en coches de carreras).
- **Kits modulares indie** [snippet]: sin URL estable (foros). Solo como orden de magnitud.

## Personajes y armas
- **PlayStation Blog** [leído]: https://blog.playstation.com/2019/12/16/the-polygonal-evolution-of-5-iconic-playstation-characters/ (Kratos PS2 5 700 con cara de 1 200; Sir Daniel, Kazuya). Cloud ~900 [snippet]: https://blog.playstation.com/?p=390251
- **Unity 4.6, Modeling optimized characters** [leído]: https://docs.unity3d.com/460/Documentation/Manual/ModelingOptimizedCharacters.html (HL2 2 500–5 000; PS3/360 5 000–7 000; móvil 300–1 500 por malla).
- **CryEngine 3** [leído]: https://cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/1310905 (principal 9 500–11 500 en PC).
- **CryEngine 5 / Hunt** [snippet]: https://www.cryengine.com/docs/static/engines/cryengine-5/categories/23756816/pages/23307976
- **GosuGamers, Overwatch** [snippet]: https://www.gosugamers.net/overwatch/news/35188-interesting-insight-into-overwatch-tech-art (30 k + 15 k de arma).
- **3D Artist's Handbook, optimización** [leído]: https://sidney-eliot.github.io/3d-artists-handbook/theory/optimization (45 k para Overwatch: contradice a GosuGamers; recopilación sin fuentes primarias).
- **80.lv, armas** [leído]: https://80.lv/articles/001agt-weapon-production-building-texturing-lighting/ (arma FP objetivo 20 k, tope 30 k); https://80.lv/articles/production-of-3d-weapons-for-video-games/ (el modelo de mundo se reduce).
- **80.lv, Overwatch technical overview** [leído]: https://80.lv/articles/overwatch-technical-overview (geometría concentrada en manos, cara y armas).
- **Roblox R15** `[fuente: Roblox doc]`: 10 742 tris, cabeza 4 000. Origen: https://create.roblox.com/docs/en-us/art/modeling/specifications [leído]; límite de mallas 20 000 tris, ~65 535 vértices: https://create.roblox.com/docs/en-us/onboarding/artists [leído].
- **Guías de IA o SaaS (Tripo, neural4d, Sloyd)** [snippet]: descartadas como fuente; se contradicen.

## Dónde gastar y silueta
- **Simplygon, deviation y screen size** [leído]: https://documentation.simplygon.com/SimplygonSDK_9.1.42900.0/concepts/deviationscreensize.html (deviation = diámetro / tamaño en pantalla en px).
- **Simplygon, reducción correcta** [leído]: https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307 (1 px por defecto; 2–4 px de pop aceptables).
- **Godot, Mesh LOD** [leído]: https://docs.godotengine.org/en/latest/tutorials/3d/mesh_lod.html (umbral de 1 px por defecto).
- **Polycount, regla de silueta o sombra** [snippet]: https://polycount.com/discussion/comment/2259707 (modelar si cambia la silueta o proyecta una sombra visible).
- **Polycount, 6 → 10 lados** [snippet]: https://polycount.com/discussion/comment/1559950 (~10 tris extra).
- **Caras ocultas** [snippet]: https://forums.unrealengine.com/t/deleting-undersides-good-or-bad/16931 y https://blenderartists.org/t/game-model-optimization-deleting-hidden-faces/1214617 (pueden hacer falta para la luz; ahorro marginal).
- **Marmoset, bake** [leído]: https://docs.marmoset.co/?p=1383 (un normal map solo capta cambios de dirección; detalles < 1 px no se registran).
- **Unreal Art Optimization, pixel pipeline** [leído]: https://unrealartoptimization.github.io/book/pipelines/pixel (quads de 2×2; polígonos grandes y parejos).
- **Arm 2014** [snippet]: https://community.arm.com/groups/arm-mali-graphics/blog/2014/03/03/better-living-through-appropriate-geometry (10 fragmentos por triángulo).
- **Nanite, Karis SIGGRAPH 2021** [snippet]: https://advances.realtimerendering.com/s2021/Karis_Nanite_SIGGRAPH_Advances_2021_final.pdf (~1 tri por píxel con rasterizador por software).
- **VR y normal maps** [snippet]: https://forums.unrealengine.com/t/normal-maps-dont-look-good-in-vr-yet-every-single-demo-is-using-them/66185 y https://cg.web.th-koeln.de/the-impact-of-stereo-rendering-on-the-perception-of-normal-mapped-geometry-in-virtual-reality/
- **Flujo** [snippet]: https://80.lv/articles/low-poly-scenes-with-blender/ y https://gamesartist.co.uk/stylized-wagon/ (blockout grande → mediano → pequeño); https://cgcookie.com/posts/beginner-s-overview-of-3d-game-asset-creation. Flujo de silueta (Lin Chou Cheng) [leído]: https://sketchfab.com/blogs/community/a-silhouette-workflow-for-game-asset-modeling/

## Sin fuente (no citar como regla)
- Umbrales de `budget_check.py` para Switch y VR en personajes (se usa el tope móvil): decisión nuestra, `[consenso]`.
- Aviso de GPU/tris > 2.0: umbral de `blender-game-mesh` (meshoptimizer), no una cifra de esta skill.
- 8–12 lados para cilindros pequeños y 16+ para grandes: sugerencia sin fuente; sustituida por la tabla medida M7.
