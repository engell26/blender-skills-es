# Investigación: modelo denso → low poly para juegos (2026-11-30)

Leyenda: [F] página completa leída; [S] solo snippet del buscador (docs.blender.org latest, meshoptimizer, Simplygon y Unreal devolvieron 403/503); [W] fuente débil.

## 1. Roblox
- 20.000 tris por malla [F] https://create.roblox.com/docs/art/modeling/specifications
- Por encima, Studio decima solo [F] https://create.roblox.com/docs/en-us/onboarding/artists. Medido por nosotros el 2026-11-30: deja 20.000 justos.
- Texturas ≤ 4096; guía: 256 px para objetos de 5 studs, 512 para 10, 1024 para 20; 1 material por malla [F] https://create.roblox.com/docs/art/modeling/texture-specifications
- SurfaceAppearance no usa vertex color [W] https://devforum.roblox.com/t/vertex-coloring-support-for-surfaceappearance/3981469
- Normal map de SurfaceAppearance: OpenGL, RGB de 24 bits [F] (texture-specifications)

## 2. Métodos en Blender [S] https://docs.blender.org/manual/en/5.2/modeling/modifiers/generate/decimate.html
- Collapse: ratio de caras, Triangulate, Symmetry, Vertex Group (influencia).
- Planar: disuelve con ángulo < Angle Limit; Delimit Normal/Material/Seam.
- Un-Subdivide: revierte la subdivisión en rejillas.
- Voxel remesh: malla manifold nueva que conserva el volumen; pierde UV y grupos [S] https://docs.blender.org/manual/en/dev/sculpt_paint/sculpting/tool_settings/remesh.html
- QuadriFlow e Instant Meshes: topología nueva, hay que rehacer UV. Sin comparativa reproducible [W].

## 3. Flujos de artistas
- Sin números publicados. Consenso: retopo + bake para lo que deforma; automático para props y entornos [W] https://www.meshy.ai/tutorials/ai-retopology-guide

## 4. Color y normales
- Bake Selected to Active: Cage Extrusion, Cage Object, Margin (sin margen hay saltos en las costuras) [S] https://docs.blender.org/manual/en/5.1/render/cycles/baking.html
- Bug: ray distance no funciona en caras traseras ni dentro de la malla [S] https://projects.blender.org/blender/blender/issues/62422
- Data Transfer: vertex color, normales custom, UV y grupos; requiere Generate Data Layers; mapeo Nearest Face o Best Normal-Matching [S] https://docs.blender.org/manual/en/3.1/modeling/modifiers/modify/data_transfer.html
- Paleta: sin número recomendado en las fuentes; k-means es válido (Celebi 2011) [S]

## 5. Métricas
- Simplygon: deviation en píxeles de pantalla; 1 px de error "se ve bastante bien"; ejemplo con referencia de 1080 px, máx. 1 px y tamaño mínimo de 20 px [S] https://simplygon.com/posts/8376680e-d175-4ddf-9d4c-8604af8618e6 y https://documentation.simplygon.com/SimplygonSDK_9.1.42900.0/concepts/deviationscreensize.html
- Hausdorff / diagonal del bounding box: práctica habitual, sin umbral estándar [S,W] https://arxiv.org/html/2406.10357v1
- Unreal: 0,5 por defecto en porcentaje de tris y screen size [S] https://docs.unrealengine.com/5.0/en-US/PythonAPI/class/StaticMeshReductionSettings.html
- Simplygon prefiere error o screen size a ratio [S] https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307

## 6. Herramientas de referencia
- Garland–Heckbert 1997 (QEM, la base de Collapse) [S] https://www.cs.cmu.edu/~garland/quadrics/
- meshoptimizer: SIMPLIFY_LOCK_BORDER [S] https://docs.rs/meshopt/0.6.2/src/meshopt/simplify.rs.html; error relativo al radio, por defecto 0,0001 (glTF-Transform) [S] https://gltf-transform.dev/modules/functions/interfaces/SimplifyOptions

## 7. Limpieza previa
- Sin fuente con orden verificado. Consenso: no-manifold, piezas sueltas, caras internas, escala y UV antes de reducir.

## Preguntas para el laboratorio (convert_lab.py, C1–C4)
1. ¿Qué método da menos Hausdorff con un presupuesto fijo?
2. ¿Error de silueta frente al ratio?
3. ¿Ray distance de bake sin cage? (sin medir)
4. ¿k de paleta para un ΔE bajo?
5. ¿Error de normal: Smooth by Angle, WN, Data Transfer?
6. ¿Agujas con Collapse + Triangulate?
