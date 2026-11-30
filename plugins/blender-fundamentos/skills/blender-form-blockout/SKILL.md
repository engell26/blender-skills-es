---
name: blender-form-blockout
description: Forma, proporción y blockout en Blender. Cubre el orden grande→mediano→pequeño (primario/secundario/terciario), el test de silueta en frente, perfil y 3/4, comparar un modelo contra su referencia o blueprint con ratios (IoU y filas de ancho), perspectiva de las referencias, escala real (1 BU = 1 m, medidas de puertas, asientos, mesas), canon de cabezas y construcción de la cabeza; incluye scripts headless de silueta y de dimensiones. Úsala al bloquear un modelo, validar proporciones, revisar la silueta, usar referencias o comprobar que el objeto tiene tamaño real.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Forma, proporción y blockout

**Principio:** la forma se decide en la silueta y en las proporciones, antes de cualquier detalle. Se mide con ratios y con renders, no a ojo. Cada regla lleva su etiqueta de origen (`references/fuentes.md`).

**Cuándo usar otra skill:**
- Orgánico con Mirror/Subsurf (jaula, secciones de 8, rasgos) → `blender-box-modeling`.
- Hard surface, bevel, booleans, shading de planos → `blender-hard-surface`.
- Revisión final antes de entregar → `blender-asset-qa`. Ejecución de scripts → `blender-core`.

## 1. Orden de trabajo

1. **Grande → mediano → pequeño.** Primario = silueta y proporción general. Secundario = paneles y cortes medianos. Terciario = detalles que no cambian la forma (tornillos, biseles). Porque lo primario es lo que se lee primero y lo último que se perdona. `[fuente: Riot Clarity; Packt; Proko/Creativelive big-medium-small]`
2. **No sacrifiques la lectura primaria por un detalle.** Un rasgo secundario o terciario se quita o se cambia antes que la silueta. `[fuente: Riot Clarity]`
3. **Puerta entre niveles:** pasa al siguiente nivel solo cuando el test de silueta (regla 4) del nivel actual pasa en las 3 vistas. Porque el nivel siguiente hereda el error del anterior. `[consenso]`

## 2. Silueta

4. **Test de silueta:** renderiza la forma rellena en negro sobre blanco desde frente, perfil y 3/4 (`silhouette.py`). Si no se reconoce, el detalle no lo arregla. `[fuente: Disney T&T]`
5. **La dirección a la que mira debe leerse solo con la silueta.** `[fuente: Riot Clarity]`
6. **Cada forma debe mostrar dónde empieza y dónde termina.** Demasiadas formas complejas hacen perder el foco. `[fuente: Disney T&T]`
7. **Lo que está delante del cuerpo desaparece en la silueta** (brazo sobre el torso, arma al frente): sepáralo del volumen principal o muévelo al contorno. `[fuente: Disney T&T]`
8. **Cero islas flotantes:** cada vista debe reportar el número de islas esperado (1 para un objeto sólido). Más islas = piezas sin tocarse o separadas por la proyección. `[derivado]` (componentes conexos del render)
9. **Variedad de tamaños y contornos:** evita formas de igual tamaño y contornos paralelos o tangentes. `[consenso]`

## 3. Medir contra la referencia

10. **Compara con ratios, no con ojo:** ancho/alto por fila o por segmento, mismo alto normalizado. Una fila con **más de 15 %** de diferencia es un error. `[consenso — umbral nuestro]` (viene de la regla 33 de `blender-box-modeling`)
11. **Un IoU global alto no basta:** revisa también las filas. Una cabeza 28 % más angosta pasó con IoU 0.85. `[medido: pruebas de blender-box-modeling]`
12. **Juzga en ortográfica; revisa el 3/4 en perspectiva.** La ortográfica no deforma proporciones. `[derivado]`
13. **Compara la misma etapa:** mismo sombreado, mismo nivel de Subsurf y misma pose. `[consenso]`

## 4. Referencias

14. **Las fotos son perspectiva.** Con focal corta y cerca, lo cercano se ensancha y la cara se lee más redonda. Prefiere focales largas o vistas ortográficas, y mide ratios en vez de absolutos. `[fuente: PMC4114730 snippet; keyshot]`
15. **Alinea frente y perfil en puntos compartidos:** mentón, coronilla y línea de ojos. `[consenso]`

## 5. Escala real

16. **1 BU = 1 m** (Unit Scale 1.0). Modela a tamaño real: el ancho del bevel, Solidify, física, luces y motores dependen de ello. `[fuente: blenderartists 1513177]`
17. **Imperial:** 1 ft = 0.3048 m. Si cambias Unit Scale (0.01 + Centimeters, 0.001 + Millimeters), 1 BU deja de ser 1 m; `dims_check.py` convierte a metros con ese factor. Prefiere 1.0. `[fuente: blenderartists 1513177]`
18. **Aplica la escala del objeto** (Ctrl+A) y comprueba con `dims_check.py`: dimensiones evaluadas en metros, escala aplicada, Unit Scale. Porque Bevel y Solidify trabajan con las dimensiones del objeto y la escala sin aplicar las distorsiona. `[consenso]`
19. **Medidas de referencia** (tabla completa en `references/canon-y-medidas.md`): puerta interior 2.03–2.04 × 0.81–0.82 m `[fuente: bobvila; A&D AU]`; asiento 0.40–0.45 m, mesa 0.72–0.75 m, encimera 0.85–0.92 m `[fuente: studiomatrx]`.

## 6. Canon humano y cabeza

20. **Humano:** 8 cabezas idealizado, ~7.5 promedio; hombros ≈ 2⅓ cabezas de ancho, cadera ≈ 1.5. `[fuente: Loomis/Richer via Proko]`
21. **Cartoon, chibi, criaturas:** mide la cuenta de cabezas en la referencia, no uses el canon. `[consenso]`
22. **Construye la cabeza por etapas:** huevo/casco → planos. Coronilla→línea del pelo = sexto superior; el resto en tercios (pelo→ceja, ceja→base de la nariz, nariz→mentón); los ojos en la mitad de la altura. `[fuente: anatomy4sculptors]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| El modelo "no se reconoce" en negro | Se detalló antes de cerrar la silueta | Vuelve al nivel primario (1–3) |
| `islands` > 1 en una vista | Pieza flotante o separada | Une o acerca las piezas (8) |
| IoU alto pero `bad_rows` | Error local escondido en el promedio | Corrige las filas marcadas (10–11) |
| Se ve bien de frente y mal de 3/4 | Se juzgó solo una vista o con perspectiva | Ortográfica en 2 vistas y 3/4 aparte (12) |
| Cara ancha o redonda vs la foto | Foto con focal corta | Medir ratios o usar otra referencia (14) |
| Bevel o Solidify "raros" | Escala sin aplicar o Unit Scale ≠ 1 | `dims_check.py` y Ctrl+A (16–18) |
| Prop 100× grande o chico | Modelado en cm/mm como m | Reescala y aplica; `dims_check.py --expect` (16–19) |
| Personaje mal proporcionado | Canon aplicado a un estilo que no lo sigue | Contar cabezas en la referencia (20–21) |

## Cómo verifico (scripts)

Todos imprimen una línea `@@JSON@@{...}` (contrato `_bpyx`: `run(**kw) -> dict`). `S` = `scripts/`.

```bash
blender -b f.blend -P S/silhouette.py -- --obj Body Head --views front,side,34 --out //sil
blender -b f.blend -P S/silhouette.py -- --collection Prop --ref ref_front.png --ref-view front [--metric fill|contour|both] [--mirror-ref]
blender -b f.blend -P S/dims_check.py -- --obj Door --expect door          # door|seat|table|counter|custom:W,D,H
blender -b f.blend -P S/dims_check.py -- --obj Body --expect person --head-obj Head
blender -b --factory-startup -P S/silhouette.py -- --demo [figure|islands]  # sin .blend
blender -b --factory-startup -P S/dims_check.py -- --demo
```

- **`silhouette.py`:**
  - Render Workbench plano a 512 px (EEVEE solo si Workbench falla; el JSON dice `engine`).
  - Por vista: `png`, `aspect_w_over_h`, `fill_bbox`, `fill_image`, `islands`.
  - Con `--ref` (sujeto oscuro sobre fondo claro, o `--ref-invert`): `iou`, `rows`, `bad_rows` (>15 %) y `overlay` PNG (negro ambos, rojo solo ref, cian solo modelo). Ábrelo con Read.
  - `--metric fill|contour|both` (por defecto `both`): `contour` = distancia de contorno simétrica (bordes exteriores y huecos), `mean_pct` y `p95_pct` en % de la altura de la silueta; WARN si p95 > 5 % `[derivado: umbral nuestro]`. No le afectan los huecos entre brazo y cuerpo como a `fill`. `--mirror-ref` compara también con la referencia espejada y con la media de sus dos mitades simétricas y da la mejor (`variant`) para poses asimétricas.
  - `--align bbox|centroid|feet` (por defecto `bbox`, centra por la caja: un talón más largo desplaza toda la figura; `feet` y `centroid` alinean por el centroide horizontal de la base o del área) y `--pose-json pose.json --armature A` (rotaciones locales de pose bones en grados, `{"hueso":[x,y,z]}`, aplicadas al renderizar y restauradas: compara en la pose de la referencia sin tocar el reposo).
  - Frente y perfil son ortográficos; 3/4 es perspectiva de 50 mm.
- **`dims_check.py`:** `dims_m`, `scale_applied`, `units`, `expect` con `dev_pct`, y `verdict` con avisos (escala, Unit Scale, cm/mm). `ok` es falso si hay avisos.
- Lee las imágenes antes de dar la forma por buena: el JSON no sustituye mirar el render.

## Referencias

- `references/canon-y-medidas.md`: tabla de medidas, canon y etapas de la cabeza. Léela al fijar tamaños o proporciones.
- `references/fuentes.md`: URLs y origen de cada etiqueta `[fuente: …]`.
