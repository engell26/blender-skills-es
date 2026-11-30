# Fuentes de blender-subdivision

"Leído" = el investigador abrió la página; "snippet" = solo se vio el fragmento del buscador. Las URLs y rutas se copian como están en las notas de investigación; si la nota no trae dirección completa, se dice y no se inventa.

## Fuentes citadas con `[fuente: ...]`

- **Wikipedia Catmull–Clark** — artículo "Catmull–Clark subdivision surface" (URL no registrada en las notas). Vértice original: (F + 2R + (n−3)P)/n; punto de arista: (A + F + M + E)/4. Cálculo propio para un cubo de semilado 0.5: la esquina tras 1 nivel queda a 5/18 por eje; en el límite a 0.25 por eje (50 %), según Stam.
- **polycount 221392** — polycount.com/discussion/221392: el ancho del soporte depende de la distancia de visualización; más cerrado para render, más abierto para bakes; espaciado regular.
- **polycount 2765681** — [snippet] polycount.com/discussion/comment/2765681: los vértices del contorno de un agujero deben caer sobre aristas que ya existen en la superficie.
- **polycount snippet (cilindro)** — [snippet] fragmento de polycount sobre agujeros en cilindros (hilo no identificado en las notas).
- **BA 537649** — blenderartists /t/making-clean-hole-in-side-of-cylinder/537649 (leído)
  - En un cilindro, un agujero que subdivida limpio exige al menos ~10 lados; borrar caras no basta.
  - Métodos discutidos: Boolean después del Subsurf (deja triángulos y artefactos de normales); aplicar el Subsurf y modelar encima (mejor resultado, pierdes el modificador); insertar un círculo, borrar las aristas que lo cruzan y rellenar; snap del círculo a las aristas del cilindro.
- **BA 1234854** — blenderartists 1234854: los agujeros cuadrados que se redondean necesitan 2 bucles pegados a los bordes de arriba y de abajo.
- **BA 548947** — blenderartists 548947
  - No termines bucles de soporte en dos triángulos en una esquina ("nasty corner pinching"); crea todos los bucles antes del inset.
  - Los creases no viajan bien a otros programas; para bake o exportación usa bucles.
  - Si vas a hacer crease, da al menos 2 vértices a cada esquina.
- **BA 670063** — blenderartists 670063: un fan de triángulos bajo Subsurf es un problema; grid fill "subdivides nicely"; con un inset concéntrico antes de la tapa, el tipo de tapa ya casi no importa.
- **mayabeginner** — mayabeginner readthedocs, lección L5: termina los bucles de soporte en zonas planas o escondidas; si no se puede limpio, espacia más los bucles.
- **blendertutoring** — blendertutoring.com/blog/blender-subdivision-support-loops: un triángulo o un pentágono junto a un bucle de soporte deja una abolladura visible.
- **tekriss** — fuente citada en las notas junto a BA 548947 para "los creases no viajan bien a otros programas" (URL no registrada).
- **OpenSubdiv** — documentación `subdivision_surfaces.rst` y `mod_notes.rst` de OpenSubdiv (la URL de `mod_notes.rst` es sources.debian.org/src/opensubdiv/3.6.0-3/documentation/mod_notes.rst; la de `subdivision_surfaces.rst` no está registrada)
  - Sharpness de 0 a 10: con 0 no hay efecto; con 10 o más queda completamente afilado.
  - Conviene semi-sharp, porque un crease infinito rompe la superficie al desplazar.
  - Valores por encima de 5 casi nunca hacen falta.
  - Un crease es más barato que añadir bucles, pero su costo crece con la sharpness.
- **OpenSubdiv boundary interpolation** — misma documentación: NONE (el borde queda como agujero), EDGE_ONLY (curva de borde suave), EDGE_AND_CORNER (suave y respeta las esquinas de una sola cara). En Blender `boundary_smooth` ofrece solo ALL (por defecto) y PRESERVE_CORNERS.
- Otras notas de contexto (no se usan en reglas): Blender 5.0 declaró la subdivisión adaptativa no experimental (release notes de Cycles 5.0); el crease se movió de MEdge a su propia capa (commit a8a454287a27).

## Sin verificar

- La tabla de Quality frente a crease (T76969): las notas la marcan "sin verificar". La sustituye el experimento E3b, que es propio.

## Experimentos propios del lab (Blender 5.3.0, headless; datos en `references/mediciones.md`)

Todos usan Subsurf con `use_limit_surface=True`, niveles de viewport y render iguales, y miden la malla evaluada con numpy y `BVHTree`. Unidades: metros salvo que se diga otra cosa.

- **E1 — encogimiento.** Razón evaluado/jaula del bbox por eje y un radio específico por forma (esquina del cubo; radio del anillo central del cilindro; radio medio de la esfera). Formas: cubo de semilado 1, cilindros de N = 8, 12, 16, 24, 32 lados con tapas de n-gon, esfera de cubo subdividido 2 veces. Niveles 1, 2, 3 y 6. `oversize = 1 / razón`.
- **E2 — soporte → radio.** Cubo con 2 cortes por arista (3×3×3) y los dos bucles centrales movidos a distancia d de la cara (d de 0.01 a 0.5; base 1/3 = espaciado parejo). Se lanza un rayo desde (1,1,0) hacia dentro a lo largo de la diagonal; `delta` es la distancia del punto de la arista afilada a la superficie evaluada y `r_eff = delta / (√2 − 1)` (círculo tangente a dos planos perpendiculares). `face_center_x` comprueba que la cara central siga plana (ideal 1).
- **E3 — crease → radio.** Crease uniforme `c` en las 12 aristas de un cubo de semilado 1, misma medición que E2. Se comprobó qué atributo funciona: `crease_edge` (FLOAT, EDGE) hace `delta ≈ 0` con c = 1; el crease de vértice es `crease_vert` (FLOAT, POINT): la razón de esquina pasa de 0.5 a 1.0 con c = 1. Calidad del Subsurf por defecto (3).
- **E3b — crease frente a `quality`** (añadido por el líder, `lab/e3b_crease_quality.py`). `r_eff` de la arista del cubo (semilado 1, nivel 3, limit surface) para crease 0.5…1.0 con `quality` 3, 6 y 10.
- **E5 — esferas.** UV sphere 16×8, esfera de cubo con 2 cortes y con 4 cortes, Subsurf nivel 3. Error radial `|r − r_medio| / r_medio` (máximo y desviación) de los vértices evaluados, separado entre los que están a menos de 15° de un vértice de la jaula con valencia ≠ 4 y el resto.
- **E6 — tapas de cilindro.** Cilindro N = 16 (radio 1, alto 2) con un anillo de soporte a 0.1 bajo el borde superior; cuatro tapas superiores: n-gon único, fan de triángulos (`poke`), inset ×0.5 con parche de quads 4×4 hecho a mano y inset ×0.5 con anillo de quads + 16-gon central. Región: vértices evaluados con z > 0.9 y r < 0.8. Mide planitud, desviación de normal respecto a +Z y hoyuelo del centro. `bmesh.ops.grid_fill` no devolvió caras con un lazo cerrado en 5.3, así que el parche se construyó a mano.
- E4 (segmentos de cilindro) y E7 (normales ponderadas) existen en el lab, pero pertenecen a `blender-hard-surface` y no se usan aquí.
