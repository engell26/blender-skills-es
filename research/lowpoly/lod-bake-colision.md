# Investigación: LODs, decimación, bake high→low y colisión (low poly para juegos)

Fecha: 2026-11-29. Unas 30 búsquedas y 20 páginas leídas.

**Etiquetas**
- **[leído]:** abrí la página.
- **[snippet]:** el dato sale solo del resumen del buscador.
- **[medido local]:** lo leí en el Blender 5.3 instalado (`blender -b --factory-startup`, propiedades RNA y valores reales al crear la escena o el modificador).

**Bloqueos (403, sin intentar evadirlos):** docs.blender.org (manual y API), polycount.com, developer.valvesoftware.com y shaderbits.com (página vacía). El paper de Garland–Heckbert se leyó del PDF de Princeton. Los defaults de Blender se midieron localmente en lugar del manual.

---

## 1. Cadenas de LOD

### 1.1 Reducción de triángulos por nivel
- **Unreal, LOD Groups** de BaseEngine.ini [leído] (https://dev.epicgames.com/documentation/en-us/unreal-engine/static-mesh-automatic-lod-generation-in-unreal-engine):
  - `LODPercentTriangles=50` en LevelArchitecture, SmallProp, LargeProp, Deco y HighDetail. Es un 50 % por paso.
  - NumLODs: 4 en LevelArchitecture, SmallProp, LargeProp y Deco; 6 en HighDetail; 1 en Vista y Foliage.
  - PixelError: 12 en LevelArchitecture, 10 en SmallProp, LargeProp y Deco, y 6 en HighDetail.
  - LevelArchitecture también trae `SilhouetteImportance=4` y `LightMapResolution=32`.
- **Unreal, ejemplo manual de la misma página** [leído]: con 4 LODs, LOD1 = 75 %, LOD2 = 25 % y LOD3 = 12 % de los triángulos originales.
- **Unity Mesh LOD** (6.2+, generado al importar) [leído] (https://docs.unity3d.com/6000.2/Documentation/Manual/lod/mesh-lod-generator.html):
  - Cada LOD tiene "aproximadamente la mitad de índices" que el anterior.
  - Solo genera si la malla tiene **≥ 256 triángulos**, y para cuando quedan unos **64 triángulos**, se llega a Limit LODs o ya no se puede quitar vértices.
  - Comparte el vertex buffer: el index buffer crece como máximo +100 %.
  - Funciona mejor en formas orgánicas o planas densas. Funciona peor con mucha curvatura o con muchas piezas desconectadas.
- **Simplygon, "LOD transitions"** [leído] (https://simplygon.com/posts/51aba9d5-bafd-459d-94b8-718273fdf092):
  - El setup típico empieza cada zona al **doble de distancia** que la anterior, con **50 % de triángulos** del nivel previo.
  - El LOD1 suele quedar en el **50–80 %** del original.
  - Por debajo de unos **1k triángulos**, otro LOD aporta poco.
  - Si el LOD reduce poco (el ejemplo del carrito), quizá no merece LODs y así se ahorra memoria.
- **Simplygon, "right reduction target"** [leído] (https://simplygon.com/posts/b83478b7-a2a1-46a9-a0e1-cba3da7da307):
  - Recomienda "fuertemente" **no** usar ratio ni conteo de triángulos como objetivo automático. Propone usar max deviation (switch por distancia) o screen size (switch por tamaño en pantalla).
  - Ejemplo: un crate de 12 tris al 30 % queda en 4 tris y pierde la forma. Un barril de 2k tris al 30 % se ve bien.
  - Agrupar los assets en pocas clases de settings (NPC, prop mediano, prop grande, edificio) en vez de ajustar asset por asset.
- **Garland–Heckbert** [leído] (https://www.cs.princeton.edu/courses/archive/fall06/cos526/papers/garland97.pdf):
  - Cadena de la vaca: 5 804 → 994 → 532 → 248 → 64 caras. Cuernos y pezuñas sobreviven hasta niveles muy bajos y solo desaparecen al final.

> **Contradicción.** Unreal (50 %/paso) y Unity Mesh LOD (½ de índices por paso) usan un ratio fijo. Simplygon desaconseja el ratio fijo y prefiere un error geométrico o de píxel, aunque su propio blog describe "50 % por zona, distancia ×2" como setup típico. Lectura posible: 50 %/×2 sirve de punto de partida y el criterio fino es el error en píxeles.

### 1.2 Umbrales de cambio (screen size o distancia)
- **Unity LODGroup** [leído] (https://docs.unity.com/en-us/engine/current/manual/analysis/graphics-performance-profiling/lod/lod-group/class-lodgroup):
  - El umbral es "Transition (% Screen Size)": la **altura del objeto como % de la altura de pantalla**. Por ejemplo, 50 % = el objeto llena media altura de la vista.
  - Object Size (default 1) escala ese cálculo.
  - Fade Mode: None, Cross Fade o SpeedTree. Fade Transition Width: con 0.4 en LOD0, la transición ocupa el 40 % del rango de LOD0.
  - **La página no da los % por defecto.** Los valores 60/30/10 % que suelen citarse **no se confirmaron** [snippet negativo].
- **Unity `QualitySettings.lodBias`** [snippet] (https://docs.unity3d.com/ScriptReference/QualitySettings-lodBias.html): es un multiplicador global de la distancia de switch (mayor = mantiene más detalle). Según la doc 6.6 solo afecta a LOD Groups, no a Mesh LOD.
- **Unity Mesh LOD** [leído] (https://docs.unity3d.com/6000.2/Documentation/Manual/lod/mesh-lod-quality.html): elige el nivel por tamaño en pantalla, con "Mesh LOD Threshold" en Quality; subirlo favorece LODs más pobres. La página no da el valor por defecto.
- **Unity, nombres al importar** [leído] (https://docs.unity3d.com/6/Documentation/Manual/importing-lod-meshes.html): `Nombre_LOD0`, `_LOD1`, `_LOD2` agrupados en el FBX crean el LOD Group automáticamente.
- **Unreal** [snippet] (https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/ComputeBoundsScreenSize):
  - El screen size es el **diámetro proyectado de la esfera envolvente** respecto a la dimensión máxima de pantalla. 0.5 = media pantalla.
  - "Auto Compute LOD Distances" reparte el rango de screen size entre los LODs.
  - En el ejemplo de Epic, LOD1 se activa con screen size 0.01, es decir, al ocupar menos del 1 % [snippet] (https://dev.epicgames.com/documentation/unreal-engine/creating-and-using-lods-in-unreal-engine).
- **Unreal `MeshReductionSettings`, defaults de la API Python** [snippet] (https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/MeshReductionSettings):
  - `percent_triangles=1.0`, `pixel_error=8.0`, `hard_angle_threshold=80.0`, `welding_threshold=0.0` y `silhouette_importance=NORMAL`.
- **Godot 4, Mesh LOD automático** [leído] (https://docs.godotengine.org/en/4.5/tutorials/3d/mesh_lod.html):
  - Se genera al importar glTF, .blend, Collada o FBX con meshoptimizer. OBJ no, salvo que se importe como Scene.
  - Umbral por defecto: **1 px** ("perceptualmente sin pérdida"), en `Rendering > Mesh LOD > LOD Change > Threshold Pixels` o `Viewport.mesh_lod_threshold`.
  - `lod_bias` por instancia, neutro en 1.0: más de 1 retrasa el cambio y menos de 1 lo adelanta.
  - Tiene en cuenta FOV y resolución.
  - En MultiMesh y partículas, todas las instancias comparten un LOD (el del punto del AABB más cercano a la cámara).
- **Godot, Visibility Ranges** (HLOD manual) [leído] (https://docs.godotengine.org/en/stable/tutorials/3d/visibility_ranges.html):
  - Parámetros: Begin, End, Begin/End Margin y Fade Mode (Disabled = histéresis, lo más rápido; Self y Dependencies = alfa, que fuerza transparencia).
  - El ejemplo usa End y Begin = 10 con margen 1.0. El dithering exige márgenes en 0 y se recomienda solo con 2 LODs.
  - Sirve para cambiar a un Sprite3D (impostor).
  - Para LODs lejanos sugiere materiales más simples: sin normal map, clearcoat ni SSS.
- **Godot, ángulos de import de LOD** [snippet] (https://git.objectionable.solutions/Sara/behaviour-tree-test/commit/494fe2fe21ea88585e56fde9633a90789d86f241):
  - `lods/normal_split_angle=25°` y `lods/normal_merge_angle=60°` en el código. La "Normal Merge Angle" es el ángulo mínimo entre normales para preservar una arista al generar LODs.
  - **Contradicción:** el texto de la doc de esa misma commit dice "25 and 60 respectively" en el orden inverso. Además, el split angle se retiró de la UI.

### 1.3 Selección por error en píxeles (fórmulas)
- **Simplygon, deviation ↔ screen size** [leído] (https://documentation.simplygon.com/SimplygonSDK_9.1.42900.0/concepts/deviationscreensize.html):
  - `deviation = diámetro_esfera_envolvente / on_screen_size_px`. On-screen size N significa "se ve igual que el original cuando ocupa ≤ N px", con error menor de 1 px. El tamaño se mide en el lado del bounding box cuadrado en pantalla.
  - Distancia de switch: `screen_ratio = px / screen_h`; `screen_dist = 1/tan(fov_y/2)`; `ang = atan(screen_ratio/screen_dist)`; `distance = radius / sin(ang)`.
- **Simplygon, tamaño de píxel a distancia d** [leído] (post 51aba9d5):
  - `PixelSize = d·2π·(FOV/360) / ancho_px`.
  - Ejemplo: 10 m, FOV 90° y 1920 px dan ≈ **0.82 cm/px**; a 20 m, 1.64 cm. Usar ese valor como max deviation del LOD que cambia a esa distancia.
  - Con eso, el carrito quedó en 39 % (LOD1) y 23 % (LOD2) con mejor calidad que por porcentaje.
  - Screen size de remesh = diámetro / pixel size. Ejemplo: 201 cm a 10 m ≈ 245 px.
  - Resultados del remesh: 245 px → 1152 tris con textura de 512²; 122 px → 696 tris con 256²; 61 px → 260 tris con 128².
- **Simplygon, tolerancia** [leído] (post b83478b7):
  - Un error de "pop" de **2–4 px** es aceptable, lo que equivale a un multiplicador de calidad de 0.5–0.25.
  - Para personajes y props importantes, empezar con ~1000 px (1080p, limita la altura). Si queda denso, 500 px; si no convence, el punto medio, 750 px.
  - Por defecto el switch se calcula para **1 px** de error, y 3–5 px suelen tolerarse sin pop [snippet] (https://simplygon.com/posts/dd10914d-b7a4-4a78-9b3c-35eec441495d).
- **meshoptimizer** (lo usa Godot) [leído] (https://cdn.jsdelivr.net/npm/meshoptimizer@1.3.0/README.md):
  - `target_error` se normaliza a la extensión de la malla: `1e-2` = intentar error < 1 % del tamaño. `ErrorAbsolute` permite usar unidades absolutas.
  - Puede detenerse antes del objetivo por topología o seams. Antes hay que soldar duplicados.

### 1.4 Qué preservar en cada LOD
- **Silueta.**
  - Unreal tiene `SilhouetteImportance` (LevelArchitecture = 4); "mayor = minimiza el cambio en aristas de borde" [snippet] (MeshReductionSettings).
  - Garland–Heckbert añade al borde abierto planos de restricción perpendiculares "ponderados por un factor de penalización grande". Sin ellos, el borde "se erosiona significativamente" [leído].
- **UV seams y discontinuidades.** meshoptimizer "reconoce y preserva discontinuidades de atributos" por defecto. `Permissive` permite cruzarlas y `LockBorder` congela el borde topológico, útil para trozos de terreno [leído].
- **Normales y aristas duras.**
  - Unreal: `hard_angle_threshold=80°` [snippet].
  - Godot: `normal_merge_angle` [snippet].
  - meshoptimizer `simplifyWithAttributes`: peso ≈ **1.0** para atributos normalizados (normales, color) [leído].
- **Bake y LODs.** Marmoset dice que las aristas duras en los UV seams reducen el smoothing extremo de la low y que eso ayuda a que el bake aguante "en mips bajos y en LODs" [leído] (https://marmoset.co/posts/toolbag-baking-tutorial/).
- **Materiales lejanos.** En los LODs lejanos se pueden quitar normal map, clearcoat y SSS (Godot, visibility ranges) [leído].

### 1.5 Impostores y billboards (último LOD)
- **Simplygon, vegetación** [leído] (https://simplygon.com/posts/04a89922-2cd3-4ea6-84af-19cf453c05c2):
  - Cadena: LOD0 ≈ 15k tris; LOD1 a screen size 200 ≈ 11k; LOD2 en cascada a screen size 50 ≈ 5k.
  - LOD3 es un **billboard cloud ≈ 117 tris**, generado desde LOD0 (no en cascada), con "Maximum Layers" = 10. Como alternativa, un LOD3 reducido a 400 tris pierde densidad.
  - En el albedo activar "Preserve coverage" para que el alfa no se desvanezca en los mips. Usar cross fade.
- **Billboard cloud** [snippet] (https://simplygon.com/posts/dd10914d-b7a4-4a78-9b3c-35eec441495d):
  - Tolera un pixel error alto: 20 px dio un error visual pequeño.
  - Flipbook e impostor no reportan deviation, así que el screen size del switch se pone a mano (ejemplo: 0.2).
- **Simplygon, Unity HDRP** [snippet] (https://www.simplygon.com/posts/760b9ef6-7068-4001-bac0-f1abb366f835): a **~10 % de screen size** el impostor (LOD2) ya no se distinguía del original. Es un dato de un solo ejemplo.
- **Impostores octaédricos** [snippet] (https://docs.unity3d.com/Packages/com.unity.pixyz.plugin4unity@2.0/manual/create-impostors.html; https://docs.unity3d.com/Packages/com.unity.industry.toolkit@3.1/manual/Actions/Autogenerated/BakeImpostor.html):
  - Un hemi-octaedro da "~2× la calidad" que un octaedro completo con el mismo número de vistas. Conviene cuando la cámara nunca ve el objeto desde abajo.
  - La grilla N×N da N² vistas. Por ejemplo, 16×16 en 2048² deja tiles de 128 px.
  - No pude leer el artículo original de Ryan Brucks (shaderbits): no hay cifras de frames por defecto.

---

## 2. Decimación

### 2.1 Decimate de Blender (defaults medidos en 5.3) [medido local]
- **Al crear el modificador:**
  - `decimate_type=COLLAPSE` (otras opciones: UNSUBDIV y DISSOLVE = "Planar"), `ratio=1.0`, `iterations=0`.
  - `angle_limit=5°`, `delimit=∅`, `use_symmetry=False`, `symmetry_axis=X` y `use_collapse_triangulate=False`.
  - `vertex_group_factor=1.0` (rango 0–1000), `use_dissolve_boundaries=False`.
- **Delimit disponible en Planar:** NORMAL, MATERIAL, SEAM, SHARP y UV.
- **Según el manual** [snippet] (https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/decimate.html):
  - **Collapse:** fusiona vértices progresivamente teniendo en cuenta la forma. Usa ratio, Symmetry en un eje, Triangulate (conserva el resultado triangulado), vertex group y factor.
  - **Un-Subdivide:** es el inverso de subdividir. 2 iteraciones = deshacer 1 nivel de subdivisión [snippet, fuente secundaria].
  - **Planar:** disuelve las aristas cuyo ángulo entre caras es menor que Angle Limit. Sirve para formas sobre todo planas. Delimit impide disolver a través de seams, sharp, material, UV o normales invertidas.
- **Collapse usa cuádricas por vértice** [snippet] (https://lists.blender.org/pipermail/bf-blender-cvs/2015-May/077606.html; https://projects.blender.org/blender/blender/issues/129601):
  - Desde 2015 en doble precisión, con "mejor manejo de bordes (pondera más las aristas de borde)" y soporte de loop data (UV/VCol).
  - Cómo preserva los UV seams no está documentado (hay un issue abierto que lo pregunta). → laboratorio.
- **Triangulate, al crearlo** [medido local]: `quad_method=SHORTEST_DIAGONAL`, `ngon_method=BEAUTY`, `min_vertices=4`, `keep_custom_normals=False`.

### 2.2 Quadric Error Metrics (Garland–Heckbert 1997) [leído] (PDF Princeton)
- **Error por vértice.** A cada vértice se le asocia una matriz simétrica 4×4 Q. El error es Δ(v) = vᵀQv, la suma de las distancias² a los planos de sus caras. `K_p = p pᵀ` para cada plano `p=[a b c d]` con a²+b²+c²=1.
- **Contracción.** Al contraer (v1,v2)→v̄ se usa `Q̄ = Q1+Q2`. v̄ es el mínimo de la cuádrica (sistema lineal). Si la matriz no es invertible, se busca en el segmento v1v2 y, si eso falla, se elige entre los extremos y el punto medio.
- **Pares válidos.** Son las aristas, más los pares no conectados con ‖v1−v2‖ < t. Con t = 0 es contracción de aristas pura. Con t > 0 une piezas separadas (agregación), lo que mejora el error en conjuntos de piezas: 100 cubos o los huesos de un pie.
- **Optimizar la posición de v̄** en vez de elegir un extremo reduce el error hasta un **50 %** en niveles de detalle razonables (Fig. 6: 47.6 % a 500 caras).
- **Bordes y discontinuidades.** Planos perpendiculares a la arista, ponderados por una penalización grande.
- **Inversión.** Si la normal de una cara vecina se voltea, la contracción se penaliza o se prohíbe.
- **Velocidad.** La vaca de 5 804 caras se simplifica en ~1 s. Las isosuperficies de Q son elipsoides alargados a lo largo de los pliegues, por eso preserva rasgos.
- **Limitaciones.** El error es solo geométrico (no tiene en cuenta UV ni color). La extensión con atributos de 1998 no está en QSlim.

### 2.3 Artefactos típicos y cómo evitarlos
- **Seams y UVs.** El simplificador respeta las discontinuidades, pero en mallas con muchos seams (flat shaded) "se atasca" y no llega al objetivo (meshoptimizer [snippet], https://docs.rs/meshopt/0.6.2/src/meshopt/simplify.rs.html). Implicación: una low flat-shaded no baja bien con decimación automática.
- **Piezas desconectadas o mucha curvatura** dan peores resultados (Unity Mesh LOD [leído]).
- **Skinned meshes:** el LOD automático "puede introducir problemas" (Godot [leído]).
- **Mallas pequeñas:** con un ratio fijo pierden la forma (el crate de 12 tris → 4) [leído]. Unity no genera LODs por debajo de 256 tris [leído].
- **Agregación descontrolada:** sin borde/penalización, los bordes abiertos se erosionan, y un umbral t demasiado alto une partes lejanas, con O(n²) pares [leído G–H].
- **Decimate Planar:** generaba aristas cóncavas; se corrigió en 2015 [snippet] (https://projects.blender.org/blender/blender/issues/44780).

### 2.4 Decimate frente a LOD manual
- Unity recomienda que, si una malla muestra artefactos, primero se ajuste el LOD por objeto y, si eso no basta, se apague Mesh LOD y se haga un LOD Group manual [snippet] (https://docs.unity3d.com/Manual/lod/mesh-lod-troubleshooting.html).
- Simplygon reutiliza el LOD previo cuando cambia poco, para ahorrar memoria [leído].

---

## 3. Bake high → low

### 3.1 Cage frente a distancia de rayo
- **Blender** [medido local + snippet manual] (https://docs.blender.org/manual/en/latest/render/cycles/baking.html):
  - Defaults: `use_selected_to_active=False`, `use_cage=False`, `cage_extrusion=0.0`, `max_ray_distance=0.0` (0 = sin límite según la API 3.3 [snippet]) y `margin=16`.
  - `margin_type=ADJACENT_FACES`, `normal_space=TANGENT`, swizzle `+X +Y +Z` y bake de 512×512.
  - Max Ray Distance solo existe sin cage; con cage manda Extrusion.
  - El cage object debe tener la **misma topología** que la low.
  - Los rayos van de la low hacia dentro, hacia la high.
- **Marmoset** [leído] (https://marmoset.co/posts/toolbag-baking-tutorial/):
  - El cage debe extenderse "lo justo para cubrir los puntos más altos de la high"; si se pasa, da errores en esquinas cerradas y solapes.
  - Usar el **cage suavizado** (promedia normales, "esencial para un resultado sin costuras"). El cage sin suavizar (normales explícitas) abre huecos en las aristas duras.
  - Las offset maps y skew maps son de 512² fijo.
- **Marmoset Tips** [leído] (https://docs.marmoset.co/?p=1383):
  - Acortar la profundidad de detalles como tornillos hace manejable el offset del cage.
  - La low debe estar "lo más cerca posible en tamaño" de la high. No hay que intentar encerrar la high con la low: eso es trabajo del cage.
- **Substance:** Frontal/Rear distance. Con "Relative to bounding box", 1 = el tamaño del bbox [snippet] (https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/baking/mesh-map-settings). El default no se confirmó.

### 3.2 Aristas duras = UV seams
- **Marmoset** [leído]:
  - "Si usas hard edges pero no partes los UVs, tendrás artefactos de costura": hay que partir las islas en **todas** las aristas duras.
  - Aristas duras en los seams: **opcional** pero recomendable (menos smoothing extremo; aguanta mips y LODs).
- **Handbook (Sidney Eliot)** [leído] (https://sidney-eliot.github.io/3d-artists-handbook/texturing/baking-and-texturing-prep):
  - "Un split de suavizado siempre necesita un split de UV; un split de UV no siempre necesita un split de suavizado."
  - Tras desplegar, marcar los seams como sharp y quitar los sharp en zonas planas donde no hacen falta.
  - Poner sharp en el centro del mirror si el sombreado falla allí.
  - El handbook sugiere smooth angle de 100° para problemas de sombreado.
- **Polycount (tutorial de Marmoset citado)** [snippet] (https://polycount.com/discussion/comment/1688437):
  - Hard edge y UV seam en el mismo sitio **no** multiplican los vértices: ya están partidos.
  - En motor importa el conteo de vértices tras los splits, no el del DCC.
  - Con flujo sincronizado, a menudo no hacen falta hard edges.
- **80.lv, mid-poly** [leído] (https://80.lv/articles/creating-assets-within-the-mid-poly-workflow-in-ue5/): con bevels y weighted normals, sin bake de normales, las aristas a 90° **ya no requieren** partir los UVs. Las islas quedan más conectadas, con menos padding y más densidad de texel.

> **Contradicción, aparente.** "Hard edge ⇒ UV seam" es obligatorio en un flujo con bake de normal map. En mid-poly sin normal map se resuelve con bevel + weighted normals y sin seam. No chocan: depende de si hay bake o no.

### 3.3 Triangular la low antes del bake
- **Marmoset** [leído]: "Triangula la malla antes de importarla". Quads o n-gons triangulados de forma distinta en cada app producen errores de smoothing en "X". En Maya, bloquear las normales antes de triangular.
- **Unreal FBX** [leído] (https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine):
  - Orden de preferencia: modelar en tris > triangular en el DCC > dejarlo al exportador FBX > dejarlo al importador. "La triangulación automática puede dar resultados indeseados."
- **mikktspace / Blender** [snippet] (https://github.com/mmikk/mikktspace/issues/2; https://lists.blender.org/pipermail/bf-committers/2012-November/038094.html):
  - Las tangentes por vértice coinciden, pero la interpolación depende de la diagonal elegida. Por eso hay que triangular en Blender (puede ser con el modificador), hornear y exportar esa misma malla.
  - Substance: la base tangente "solo se garantiza sincronizada con mallas de triángulos" [snippet].
- **Contradicción.** El handbook dice "triangula solo la high, para que el wireframe de la low siga legible", aunque también pide triangular a mano los quads malos de la low [leído]. Marmoset y Epic piden triangular la low. → Para el bake, gana la low triangulada.

### 3.4 Espacio tangente y MikkTSpace
- Marmoset: hornear con el mismo espacio tangente que el renderer. "Mikk/xNormal es buena elección", porque Unity, Unreal y otros la usan [leído].
- Blender usa MikkTSpace (`intern/mikktspace`) [snippet] (https://projects.blender.org/blender/blender/issues/27908).
- **Canal verde** [snippet] (https://lists.blender.org/pipermail/bf-committers/2017-April/048312.html):
  - Y+ (OpenGL): Blender, Unity, Maya, Marmoset.
  - Y− (DirectX): UE4, CryEngine, 3ds Max. Unreal tiene "Flip Green Channel" en la textura.
  - Godot no se confirmó en la búsqueda (consenso: OpenGL Y+).
  - El swizzle por defecto de Blender es `+X +Y +Z` [medido local], es decir, OpenGL.

### 3.5 Padding / margin en px
- **Blender:** margen por defecto de **16 px**, tipo Adjacent Faces (rellena con píxeles de las caras vecinas a través del seam); Extend estira el borde [medido local + snippet manual].
- **Marmoset:** el padding se escala solo con la resolución (Moderate o Extreme) y no da cifra [leído].
- **Escalado con la resolución** [snippet] (https://polycount.com/discussion/191707/padding; https://blenderartists.org/t/what-value-for-the-pixel-margin/1623197):
  - 16–32 px "bastante seguro" en 4K. La wiki de Polycount (citada de segunda mano) da 32 px en 4096.
  - La serie 4 px @512, 8 @1024, 16 @2048 y 32 @4096 equivale a **ancho/128**. Es una regla derivada, no la confirma ninguna fuente primaria.
- **Gutter entre islas ≥ 2× el padding**, o las islas vecinas se contaminan en los mips [snippet] (https://docs.unity3d.com/450/Documentation/Manual/HOWTO-alphamaps.html).
- **Contradicción.** El default de Blender (16 px fijo) es generoso a 512 (3 % del ancho) y escaso a 4096 (0.4 %, por debajo de los 32 px citados).

### 3.6 Low suave frente a dura y gradientes
- **Gradientes.** Un cubo con aristas duras hornea un mapa casi todo azul plano. El mismo cubo suavizado produce **gradientes grandes** para compensar [snippet] (https://polycount.com/discussion/comment/2400728 y el hilo de la misma búsqueda).
- **Banding.** Si el normal map compensa mucho el sombreado suave, aparece banding en los planos [snippet] (https://blenderartists.org/t/blender-fbx-to-substance-painter-seams/1179372).
- **Flujo sincronizado.** Puede compensar un sombreado extremo, pero a baja resolución aparecen errores en los bordes de los triángulos [snippet] (Marmoset docs).
- **Face weighted normals** reducen los grupos de suavizado necesarios y los gradientes en la low y en el mapa [snippet] (https://polycount.com/discussion/comment/2459785).
- **8 bits.** Un normal map de 8 bits puede dar banding. Marmoset aplica dither por defecto; 16 bits es más suave, pero muchos motores piden 8 bits [leído].
- **Qué capta un normal map:** solo cambios de dirección, no profundidad. Las caras paralelas no registran nada, así que hay que añadir pendientes o biseles a los detalles [leído Marmoset tips].
- **Detalles < 1 px** no se registran: hay que mantener un tamaño mínimo de bisel y exagerarlo en los objetos que se ven de lejos [leído].
- **Curvas:** añadir lados a la low reduce más el "waviness" de la silueta que los biseles [leído Marmoset tips].

### 3.7 Cuándo la low no necesita normal map
- **Mid-poly** (80.lv) [leído]: una sola malla con bevels y FWN, detalles modelados (booleans, tornillos) y sin high ni low separadas.
- **LODs lejanos:** quitar el normal map para reducir el coste por píxel (Godot) [leído].
- **Estilizado o flat:** ver "Consenso sin fuente".

### 3.8 Ajustes de bake en Cycles (Blender 5.3) [medido local]
- **Bake Type:** el default de la escena es `COMBINED`; para normales hay que poner NORMAL. El objetivo por defecto es una imagen de 512².
- **Muestras:** las de render por defecto son **4096**. Para un bake de normales es excesivo (consenso: pocas muestras bastan para el antialiasing). → laboratorio.
- **Ajustes de normales:** `normal_space=TANGENT`, swizzle +X+Y+Z, margin 16 px, Adjacent Faces.
- **High → low:** Selected to Active con extrusion o max ray > 0, o un cage object.
- **AO en Marmoset:** 256 rayos = calidad media, 512+ = alta [leído]. El handbook recomienda 32 bits, 64 muestras y 512 rayos para el bake final [leído].

---

## 4. Mallas de colisión

### 4.1 Límites de convexos
- **Unity MeshCollider** [leído] (https://docs.unity3d.com/2022.2/Documentation/Manual/class-MeshCollider.html):
  - "Convex Mesh Colliders están limitados a **255 triángulos**."
  - Un Rigidbody no kinematic solo admite MeshCollider convexo.
  - Las caras del collider son de una sola cara.
  - Usar los MeshCollider "con moderación": cuestan más que las primitivas.
  - Si la malla es solo de física, desactivar Normals en el import.
- **Contradicción.** Foros de Unity y NVIDIA hablan de **256 vértices** o "256 polígonos" (PhysX `PxConvexShape`) [snippet] (https://discussions.unity.com/t/are-convex-mesh-colliders-still-limited-to-255-verticies/659748; https://forums.developer.nvidia.com/t/how-to-exceed-limit-of-pxconvexshape/47429). En el extracto de la doc de Unity 6.1 no aparece la línea del límite [snippet].
- **Unreal Auto Convex** [leído] (https://dev.epicgames.com/documentation/unreal-engine/add-a-collision-hull-to-a-static-mesh-using-the-auto-convex-collision-tool-in-unreal-engine):
  - Ejemplo: Hull Count 32, **Max Hull Verts 16** y Hull Precision 50 000 voxels, con V-HACD. No da los defaults.
  - Max Hull Verts = máximo de vértices por hull [snippet].
- **Source/Valve** [snippet] (https://developer.valvesoftware.com/wiki/$maxconvexpieces; https://developer.valvesoftware.com/wiki/Collision_mesh):
  - Por defecto, **20 piezas convexas** (40 en Source 2013). Más de ~100 puede dar lag de servidor.
  - "No modeles como detalle nada menor de **1 pulgada cúbica**" (tornillos, botones).
  - Las piezas convexas pueden solaparse, y conviene usar pocas y grandes.
- **Jolt:** el `ConvexHullBuilder` acepta un máximo de vértices (INT_MAX = sin límite), y una tolerancia mayor da hulls con menos vértices [snippet] (https://jrouwe.github.io/JoltPhysics/class_convex_hull_shape_settings.html).

### 4.2 Primitiva, convexo o malla
- **Godot** [leído] (https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html):
  - "Cuando sea posible, usa **unas pocas primitivas** en lugar de trimesh o convexos": dan el mejor rendimiento y la mayor fiabilidad.
  - La geometría visual puede ser demasiado compleja o poco suave y causar glitches.
- **Unreal** [leído] (https://dev.epicgames.com/documentation/en-us/unreal-engine/simple-versus-complex-collision-in-unreal-engine):
  - Simple = primitivas y convexos; complex = trimesh. Por defecto se crean las dos.
  - "Use Complex As Simple": el objeto **no puede simularse**, pero sí chocar con objetos simulados.
  - "Use Simple As Complex" ahorra memoria (no se cocina el trimesh).
  - Ejemplo de la silla: con simple, el pawn resbala del asiento inclinado; con complex se queda.
- **Unity** [leído]: los MeshCollider cuestan más que las primitivas. Cambiar la geometría en tiempo de ejecución fuerza la reconstrucción de la estructura de aceleración, que es cara.

### 4.3 Nombres
- **Unreal FBX** [leído] (https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine):
  - Prefijos: `UBX_[RenderMeshName]_##` (caja rectangular, sin deformar), `UCP_…` (cápsula: cilindro con hemisferios, ~8 segmentos), `USP_…` (esfera, ~8 segmentos) y `UCX_…` (cualquier convexo cerrado).
  - El nombre debe ser idéntico al de la malla render. Las piezas extra van con `_00`, `_01`…
  - Los hulls múltiples funcionan mejor **sin intersectarse**, con un hueco entre ellos.
  - USP y UBX fallan con escala no uniforme; en ese caso conviene UCX.
  - Con varias mallas con colisión propia en un FBX, solo se importa la colisión de la primera.
- **Godot 4** [leído] (misma URL de node_type_customization):
  - Sufijos (con `-`, `$` o `_`, sin distinguir mayúsculas):
    - `-col`: trimesh hijo, "lento pero preciso", para nivel.
    - `-convcol`: ConvexPolygonShape3D, para objetos simples o dinámicos; no sirve para nivel.
    - `-colonly`: quita la malla y deja un StaticBody3D.
    - `-convcolonly`: igual, convexo con descomposición.
    - Otros: `-rigid`, `-navmesh`, `-occ`/`-occonly` y `-noimp`.
  - Los empties con `-colonly` (solo Collada) crean Box, Sphere, SeparationRay o WorldBoundary según su tipo de dibujo.
- **Unity:** `_LOD0…` para LODs [leído]. Para colisión no hay convención de sufijo oficial (ver consenso).

### 4.4 Ajuste (cuán ceñida)
- **Godot:** `Shape3D.margin` por defecto **0.04**. Godot Physics no la usa; otros backends sí [snippet] (https://docs.godotengine.org/en/latest/classes/class_shape3d.html).
- **Unity:** Default Contact Offset **0.01**. Se generan contactos si la distancia es menor que la suma de los offsets; cerca de 0 aparece jitter [snippet] (https://docs.unity.com/en-us/engine/current/manual/unity-editor/editor-settings-reference/comp-manager-group/class-physics-manager).
- **Valve:** no modelar detalles de menos de 1" [snippet]. Fuera de eso, no hay fuente primaria con un % de holgura: ver consenso.

---

## Consenso sin fuente
- **Número de LODs:** 3–4 más el culled para props, con el último LOD en ≤ 10 % de los triángulos del LOD0 o como impostor en vegetación y edificios lejanos.
- **Por qué importan los triángulos pequeños:** la GPU sombrea en quads de 2×2 px, así que los triángulos de menos de ~2×2 px, o muy finos, cuestan varias veces más (overshading). Es la base de "mantener los triángulos ≥ unos px en pantalla" [snippets de apoyo: https://forums.unrealengine.com/t/how-many-tris-is-too-many-tris/97118/8; https://blog.selfshadow.com/publications/overdraw-in-overdrive/]. No hay una cifra oficial de "px por triángulo".
- **Padding de mips (derivado):** un padding de P px a resolución base sobrevive ~log2(P) niveles de mip. Por ejemplo, 16 px aguanta 4 mips con 1 px de borde, así que ancho/128 alcanza hasta la mip de 128 px. → laboratorio.
- **Low estilizada sin normal map** (low poly plana, colores por vértice o paleta): aristas duras por ángulo (flat) o smooth by angle, sin bake. Es la estética de juegos "low poly" con textura-paleta.
- **Normal map en estilizado:** solo cuando el detalle no cabe en la silueta, o sea, en props de cerca y en hard-surface realista.
- **Colisión de suelo:** debe ser plana y continua, y las escaleras se resuelven con una rampa (UBX/UCX inclinado) para que el personaje no tropiece.
- **Colisión de paredes y props que se rodean:** caja o cápsula algo más pequeña que el visual (unos pocos cm) para que no "choque con aire". Los objetos que se pisan van al ras del visual.
- **Colisión de props dinámicos:** 1–3 primitivas o ≤ 4 convexos; trimesh solo para geometría estática de nivel.
- **Exportación desde Blender:** cada objeto de colisión es un objeto aparte, sin materiales ni UVs, con escala aplicada, y se excluye del bake.

---

## Candidatos a regla
1. **Paso de LOD por defecto:** cada nivel lleva ~50 % de los triángulos del anterior y entra al **doble de distancia**. Fuentes: Unreal LOD Groups `LODPercentTriangles=50`, Unity Mesh LOD ½ de índices, Simplygon "50 % / ×2".
2. **Criterio fino de LOD = error en píxeles, no ratio.** El LOD que entra a la distancia d tiene una desviación máxima ≤ 1 tamaño de píxel: `px = d·FOV_rad/ancho_px` (≈0.82 cm a 10 m, FOV 90°, 1920 px). Se toleran 2–4 px de pop. Fuentes: Simplygon (posts 51aba9d5 y b83478b7); Godot, umbral por defecto 1 px.
3. **No generar LODs en mallas pequeñas:** menos de ~256 tris (Unity), o cuando el LOD ahorra poco (Simplygon). No bajar de ~64 tris por LOD (Unity). Fuentes: Unity mesh-lod-generator, Simplygon.
4. **Parar la cadena por debajo de ~1k tris** y pasar a impostor o billboard en vegetación y edificios lejanos. Ejemplo de árbol: billboard cloud ≈ 117 tris frente a 15k del LOD0. Fuente: Simplygon (posts 51aba9d5 y 04a89922).
5. **Un LOD automático debe preservar seams UV y bordes abiertos** (meshoptimizer por defecto; bordes en G–H con planos de penalización). En Blender, verificar que el Decimate Collapse no cruce seams (ver laboratorio). Si la low es flat-shaded, el decimador se atasca: mejor un LOD manual.
6. **Decimate en Blender:** Collapse para orgánico (ratio ≈ 0.5 por LOD); Planar con Angle Limit de 5° (default) y Delimit = {SEAM, SHARP, UV, MATERIAL} para hard-surface; Un-Subdivide solo si la malla viene de una subdivisión (2 iteraciones = 1 nivel). Activar `use_symmetry` en mallas simétricas y `use_collapse_triangulate` si el destino es un motor. Fuentes: medido local y manual [snippet].
7. **Toda arista dura de la low va sobre un UV seam** (lo contrario no hace falta). No hay coste extra de vértices porque ya están partidos. Fuentes: Marmoset, handbook y Polycount [snippet].
8. **Triangular la low antes de hornear** (Triangulate con Shortest Diagonal y Beauty, los defaults) y exportar **esa misma** triangulación al motor. Fuentes: Marmoset, Unreal FBX y mikktspace.
9. **Hornear en MikkTSpace con canal verde Y+** (default de Blender: +X +Y +Z). Para Unreal, invertir el verde o marcar Flip Green Channel. Fuentes: Marmoset y bf-committers.
10. **Cage o extrusion apenas mayor que el punto más alto de la high,** con el cage suavizado y el mismo conteo de vértices que la low. En Blender, `cage_extrusion` > 0 y `max_ray_distance` ≈ 2× extrusion como punto de partida (ver laboratorio). Fuentes: Marmoset y manual de Blender.
11. **Padding ≥ ancho_textura/128** (4 px @512 … 32 px @4096) y separación entre islas ≥ 2× el padding. El default de Blender (16 px) no alcanza a 4K. Fuentes: Polycount y Blender Artists [snippet], Unity (manual 4.5) [snippet].
12. **Detalle horneable ≥ 1 px de la textura final** (biseles con ancho mínimo constante), y exagerarlo en los objetos lejanos. Fuente: Marmoset tips.
13. **Low con aristas duras ≥ ~90° (o un smooth by angle) frente a todo suave:** todo suave produce gradientes fuertes y banding en 8 bits. Fuentes: Marmoset, Polycount y Blender Artists [snippet].
14. **Colisión: primitivas primero** (UBX, USP, UCP, o empties `-colonly` en Godot), después convexos (UCX o `-convcol`), y trimesh (`-col`) solo para nivel estático. Fuentes: Godot docs, Unreal simple/complex, Unity MeshCollider.
15. **Límites de convexos:** ≤ 255 tris por convexo en Unity; ~16 vértices por hull como referencia de Unreal; ≤ 20 piezas convexas por objeto (default de Source). Fuentes: Unity 2022.2, Unreal Auto Convex y Valve [snippet].
16. **Nombres de colisión:** `UCX_<Mesh>_00` en Unreal (el nombre idéntico a la malla render; esferas y cápsulas de ~8 segmentos; hulls sin intersectarse) y sufijos `-col`, `-convcol`, `-colonly` en Godot. Fuentes: Unreal FBX pipeline, Godot node_type_customization.
17. **No modelar en la colisión detalles menores de ~2.5 cm** (1"). Fuente: Valve [snippet].
18. **En LODs lejanos, simplificar también el material** (sin normal map, sin clearcoat ni SSS). Fuente: Godot visibility ranges.

---

## Para medir en laboratorio
1. **Decimate Collapse y seams:** ¿preserva los UV seams y los sharp edges? Medir con un cilindro o una cabeza con seams: contar los vértices UV-split antes y después, y medir el estiramiento UV a ratio 0.5, 0.25 y 0.1.
2. **Collapse frente a Planar frente a Un-Subdivide** en un prop hard-surface y en uno orgánico: medir la desviación de Hausdorff (en cm o en % del bbox) a igual número de tris y la IoU de silueta en 3 vistas.
3. **Symmetry del Decimate:** ¿el resultado es exactamente simétrico (las posiciones espejadas coinciden con tolerancia 1e-5)?
4. **Regla de píxel de Simplygon:** para un objeto de 2 m a 10, 20 y 40 m con FOV 90° y 1920 px, renderizar el LOD0 frente al LOD decimado a desviación = 1 px y contar los píxeles distintos en la máscara de silueta. ¿Es ≤ 1–2 px de borde?
5. **¿50 %/×2 da error constante en px?** Comparar el error en pantalla de una cadena 100/50/25/12 % con switches a d, 2d y 4d.
6. **Padding y mips:** hornear a 512, 1024, 2048 y 4096 con margin de 4, 8, 16 y 32 px, generar los mips y detectar en qué nivel aparece el sangrado en los seams.
7. **Triangulación:** hornear la low en quads, exportarla triangulada con la diagonal contraria (LONGEST_DIAGONAL) y medir el error de sombreado (diferencia de normal map aplicado frente a la high) para confirmar los artefactos en "X".
8. **Low suave frente a dura frente a smooth-by-angle 30/60/90°:** medir el rango de valores R/G del normal map (fuerza del gradiente) y el banding en 8 bits.
9. **Cage extrusion frente a max ray distance:** barrer extrusion de 0.5 a 5 % del bbox y contar los píxeles con rayos fallidos o intersecciones erróneas. Buscar el mínimo que cubre la high.
10. **Muestras de Cycles para el bake de normales:** comparar 1, 4, 16 y 4096 muestras (diferencia media de píxel y tiempo), para fijar un número mínimo útil.
11. **Defaults de Unity LODGroup:** ¿60/30/10 %? Verificar en el editor; no se confirmó en la documentación.
12. **Convex hull en Blender:** ¿cuántos tris da el Convex Hull de bmesh en props típicos? Comprobar si cabe en los 255 de Unity o si hace falta decimar el hull, y medir el volumen extra frente al visual (% de sobre-volumen).
