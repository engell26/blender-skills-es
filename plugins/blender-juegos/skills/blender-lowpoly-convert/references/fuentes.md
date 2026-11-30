# Fuentes: blender-lowpoly-convert

Etiquetas: `[medido: lab C*]` = `lab/convert_lab.py` (tablas en `mediciones.md`); `[probado: Studio …]` = medido en Roblox Studio por MCP (ver `blender-roblox`); `[derivado]` = cálculo o conclusión nuestra a partir de lo medido; `[consenso]` = práctica común sin medición publicada; `[fuente: …]` = documento externo. La investigación completa está en `research/lowpoly-convert/investigacion.md`.

| Etiqueta | URL | Nota |
|---|---|---|
| Simplygon deviation/screen size | https://documentation.simplygon.com/SimplygonSDK_9.1.42900.0/concepts/deviationscreensize.html · https://simplygon.com/posts/8376680e-d175-4ddf-9d4c-8604af8618e6 | Solo snippet (la página devolvió 403). 1 px de desviación "se ve bastante bien"; ejemplo con referencia de 1080 px y máximo de 1 px |
| Simplygon (error, no ratio) | https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307 | Snippet. Prefiere screen size o desviación a ratio |
| Blender Decimate | https://docs.blender.org/manual/en/5.2/modeling/modifiers/generate/decimate.html | Snippet. Collapse, Planar, Un-Subdivide, Symmetry, Vertex Group |
| Blender Data Transfer | https://docs.blender.org/manual/en/3.1/modeling/modifiers/modify/data_transfer.html | Snippet. Mapeos de esquinas; los nombres del enum son los de la API 5.3 (`NEAREST_POLYNOR`, `POLYINTERP_NEAREST`, …) |
| Blender Remesh | https://docs.blender.org/manual/en/dev/sculpt_paint/sculpting/tool_settings/remesh.html | Snippet. Voxel crea una malla manifold nueva y pierde UV |
| Garland–Heckbert 1997 (QEM) | https://www.cs.cmu.edu/~garland/quadrics/ | La base de Collapse |
| Roblox especificaciones | https://create.roblox.com/docs/art/modeling/specifications | Leída. 20.000 tris por malla |
| Roblox texturas | https://create.roblox.com/docs/art/modeling/texture-specifications | Leída. 1 material por malla; normal map OpenGL |
| Hausdorff / diagonal | https://arxiv.org/html/2406.10357v1 | Fuente débil. Normalizar por la diagonal es práctica habitual |
