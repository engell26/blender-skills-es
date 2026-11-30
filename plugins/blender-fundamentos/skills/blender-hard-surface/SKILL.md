---
name: blender-hard-surface
description: Hard surface en Blender para props, mecánico, armas y vehículos. Cubre elegir flujo (subdivisión, mid-poly con Bevel + Weighted Normal, bake high→low), defaults del modificador Bevel que hay que fijar, manchas y gradientes de shading en superficies planas (Weighted Normal, harden normals, Smooth by Angle y su orden), booleans (solvers y limpieza posterior), segmentos de cilindros según píxeles y lenguaje de diseño; incluye auditoría de shading y calculadora de segmentos. Úsala al modelar piezas rígidas, biselar, arreglar sombreado sucio en planos o decidir cuántos lados lleva un cilindro. Complementa blender-hardsurface-modeling (genérica).
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Hard surface

**Principio:** una pieza rígida se lee por sus planos limpios y sus cantos biselados. El shading de los planos y el conteo de lados se **miden**, no se ajustan a ojo. Complementa a `blender-hardsurface-modeling` (flujo genérico); esta skill aporta números medidos y auditoría.

**Cuándo usar otra skill:** forma y proporción → `blender-form-blockout`. Orgánico con Subsurf → `blender-box-modeling`. Revisión final → `blender-asset-qa`. Ejecución → `blender-core`.

## 1. Flujo

1. **Elige el flujo antes de modelar.** Subdivisión (bucles de soporte o crease) para formas lisas, mecánico-orgánicas o bakes. Mid-poly (Bevel + Weighted Normal, sin subd) para props de juego. High→low bake para mucho detalle. `[consenso]`

## 2. Bevel

2. **Fija el ancho explícitamente.** Defaults del modificador: `width=0.1` m (enorme para casi todo prop), `segments=1`, `limit_method=ANGLE`, `angle_limit=30°`, `use_clamp_overlap=True`, `profile=0.5`. `[API 5.3]`
3. **`profile` 0.5 = redondo, 1.0 = chaflán.** `[fuente: blenderbasecamp]`
4. **Ancho legible:** w ≥ 2 px en pantalla, o sea w_min = 2·S/H (S = tamaño del objeto en m, H = su alto en px). Un bevel más fino que eso se pierde. `[derivado]` (2 px = 2·S/H m)
5. **Ancho máximo:** ≤ 5 % de la dimensión menor del objeto; arriba de eso sube a 2–3 segmentos (regla 7). `[consenso — umbral de auditoría nuestro]`
6. **Ningún canto real tiene 0 mm.** Bisela hasta los cantos pequeños que se verán de cerca. `[consenso]`

## 3. Shading de planos (mid-poly)

7. **Sombreado Smooth sin arreglo deja los planos grandes hasta 29° mal orientados** (1 segmento), 15° (2 segmentos) y 10.6° (3). Ese es el degradado manchado. `[medido: lab E7]`
8. **Weighted Normal (FACE_AREA, `keep_sharp=True`) después del Bevel** baja el error a < 1° si el bevel es ≤ 2 % del tamaño. Crece con el ancho: 4° al 10 % con 1 segmento. Para biseles anchos usa 2–3 segmentos. `[medido: lab E7]`
9. **Alternativa: `harden_normals=True` en el Bevel** da 0° en los planos grandes. `[medido: lab E7]`
10. **Defaults del Weighted Normal:** `weight=50`, `mode=FACE_AREA`, `thresh=0.01`, **`keep_sharp=False`**: actívalo. `[API 5.3]`
11. **Orden del stack: Smooth by Angle (nodo) por encima de Weighted Normal.** Con Smooth by Angle debajo, las normales de Weighted Normal se pierden (22.7° medidos en un cubo con bevel 0.02). `[fuente: issues 116395/121620]` `[medido: shading_audit --demo]`
12. **`shade_auto_smooth` fija "Smooth by Angle" al final del stack** (`use_pin_to_last`). Para subirlo sobre Weighted Normal pon `use_pin_to_last=False` y luego `modifiers.move(...)`. `[API 5.3]` `[medido: shading_audit --demo]`
13. **Harden Normals con Weighted Normal funciona sin auto smooth** y Sharp no es lo mismo que Crease. `[fuente: blenderartists 1488922]`

## 4. Booleans

14. **Solvers:** FLOAT (el antiguo "Fast"), EXACT (default), MANIFOLD (4.5+; rápido, exige mallas cerradas). Usa EXACT por fiabilidad y MANIFOLD por velocidad con mallas cerradas. `[API 5.3]` `[fuente: cgchannel 4.5]`
15. **Después de aplicar:** `remove_doubles` con 0.0001, revisa non-manifold, triangula o disuelve n-gons no planares en caras planas. `[consenso]`
16. **Superficies curvas:** el cortador debe tener al menos la densidad de la superficie. `[consenso]`

## 5. Cilindros

17. **Error de faceta (sagita) = 1 − cos(π/N)** del radio: N=8 → 7.6 %, 12 → 3.4 %, 16 → 1.9 %, 24 → 0.86 %, 32 → 0.48 %, 64 → 0.12 %. `[medido: lab E4]`
18. **N mínimo para < 1 px de error de silueta** con diámetro de H px: N_min = ⌊π / acos(1 − 2/H)⌋ + 1 → H=100: 16, H=500: 36, H=1000: 50, H=2000: 71. `[medido: lab E4]`
19. **Usa N múltiplo de 4 (o 8):** hay vértices sobre ±X/±Y y los cortes de Mirror y las intersecciones perpendiculares coinciden. `[derivado]` (con N%4==0, 2π·k/N = 90° cae en un vértice)
20. **Cilindros que se cruzan: mismo N.** Evita triángulos y desfases en la unión. `[consenso]`
21. **`primitive_cylinder_add` trae `vertices=32`.** Bájalo o súbelo según la regla 18. `[API 5.3]`

## 6. Diseño

22. **Reparte grande / mediano / pequeño** (ver regla 1 de `blender-form-blockout`), deja **zonas de descanso** vacías para que el detalle se lea, y haz las líneas de panel como inset + poca profundidad. `[consenso]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Degradado o mancha en un plano grande | Smooth sin normales corregidas (E7) | Weighted Normal con keep_sharp, o harden_normals (7–10) |
| Mancha que reaparece con Weighted Normal | Smooth by Angle quedó debajo | Súbelo y quita el pin (11–12) |
| Bevel gigante o invisible | Quedó `width=0.1` o es menor a 2 px | Fija el ancho (2, 4–5) |
| Bevel ancho con sombreado raro aun con WN | WN crece con el ancho (4° al 10 %) | 2–3 segmentos (8) |
| Columna facetada en la silueta | N bajo para el tamaño en pantalla | `cyl_segments.py` (17–18) |
| Cilindro mal alineado con Mirror o cortes | N no múltiplo de 4 | N múltiplo de 4/8 (19) |
| Plano con manchas tras un boolean | N-gon no planar o dobles | Triangula, `remove_doubles` 0.0001 (15) |
| Boolean falla o sale vacío | MANIFOLD con malla abierta | EXACT, o cierra la malla (14) |

## Cómo verifico (scripts)

Todos imprimen `@@JSON@@{...}` (`run(**kw) -> dict`). `S` = `scripts/`.

```bash
blender -b f.blend -P S/shading_audit.py -- --obj Prop --screen-px 1000      # opcional: --min-area-frac 0.5
blender -b --factory-startup -P S/shading_audit.py -- --demo
python3 S/cyl_segments.py --H 100,500,1000,2000 --mult 4                       # sin Blender; --demo comprueba E4
```

- **`shading_audit.py`:**
  - `corner_dev_max_deg` y `corner_dev_p95_deg`: desviación de las normales de esquina respecto a la cara en caras grandes de la malla evaluada (métrica E7). Más de 5° es aviso. Salta las facetas de superficies curvas (vecina de área parecida a 0.5–45°, como los lados de un cilindro): ahí la inclinación es correcta. `curved_faces_skipped` dice cuántas saltó.
  - `nonplanar_ngons`: n-gons con distancia al plano > 1 % de √área.
  - Stack: Weighted Normal y `keep_sharp`, orden de Smooth by Angle, ancho del Bevel (> 5 % de la dimensión menor, o menor al mínimo legible con `--screen-px`).
  - `verdict` lista cada aviso con el número de regla.
- **`cyl_segments.py`:** `n_min(H_px, tol_px)`, `n_round(n, 4|8)`, tabla por H. Reproduce 16, 36, 50, 71.
- Mira el render con Smooth y con Flat antes de dar el shading por bueno: la métrica no sustituye a los ojos.

## Referencias

- `references/mediciones.md`: tablas completas E4 (cilindros) y E7 (shading). Léela al elegir segmentos o el ancho de un bevel.
- `references/fuentes.md`: URLs y origen de cada etiqueta.
