---
name: blender-lowpoly-convert
description: Convertir un modelo denso (escultura, escaneo, modelo de tienda, subdividido) en low poly para juegos en Blender 5.x — limpieza previa, presupuesto mínimo que conserva la forma (Hausdorff y silueta medidos), qué método de reducción gana (Collapse, Planar, Voxel, QuadriFlow), simetría, por qué no proteger con vertex group, qué normales poner al low, pasar el color del original a una paleta y llevarlo a Roblox. Úsala al reducir o "pasar a low poly" un modelo existente. Incluye convert_lowpoly.py y compare_source.py.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy/numpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Modelo denso → low poly

**Principio:** convertir es reducir el error que *se ve* con el menor número de triángulos. Se mide contra el original: distancia de superficie (Hausdorff, en % de la diagonal D del bounding box), silueta en 3 vistas (IoU), desviación de normales y color (ΔE). Cada regla lleva su etiqueta de origen (`references/fuentes.md`). Los números `[medido: lab C*]` salen de `lab/convert_lab.py` con 4 mallas procedurales: `organic` (Suzanne subdividida, 63k tris), `blob` (esfera con ruido, 25k), `hard` (bisel + booleans, 29k) y `figure` (humanoide de metaballs, 43k). Las tablas completas están en `references/mediciones.md`. No se probaron escaneos ni modelos de tienda reales.

**Cuándo usar otra skill:**
- Cuántos triángulos según los píxeles en pantalla, presupuesto por tipo de asset: `blender-lowpoly-modeling`.
- Cadenas de LOD, colisión, hornear normal maps: `blender-lod-collision`.
- Personaje que se va a animar (bucles de codo y rodilla, rig): `blender-lowpoly-characters`.
- Atlas de paleta, facetado, estilo: `blender-lowpoly-style`.
- Exportar a Roblox: `blender-roblox`. Limpieza de malla a fondo: `blender-mesh-hygiene`.

## 1. Antes de reducir

1. **Limpia primero, en este orden:** aplica la escala, haz merge by distance, borra lo suelto, recalcula las normales hacia fuera y cuenta piezas, no-manifold, n-gons y materiales. La reducción hereda la basura: una cara interna o una pieza flotante gasta presupuesto que no se ve. No rellenes agujeros a ciegas; mira primero si son intencionados. `[consenso]` `convert_lowpoly.py` hace los cuatro primeros pasos sobre una copia y reporta el resto.
2. **Fija el presupuesto antes de tocar nada.** Hay dos caminos:
   - Tienes un número (tabla de `blender-lowpoly-modeling` o tope de la plataforma): `--budget N`.
   - No lo tienes: `--auto` busca el mínimo que cumple la regla 3. En la rejilla del lab (300 / 1000 / 3000 / 8000) el primero que pasa es **1000 tris** para `organic`, `blob` y `figure`, y **300** para `hard` `[medido: lab C1]`. Entre 300 y 1000 no se midió en el lab; `--auto` sobre la figura de la demo encontró 376. `[medido: demo convert_lowpoly]` Un modelo de tienda típico de 50k–500k suele caber en 1–3k sin que se note a distancia de juego. Sube solo si la regla 3 falla.

## 2. Aceptar o no el resultado

3. **Criterio de aceptación: Hausdorff máximo ≤ 1 px en pantalla e IoU de silueta ≥ 0,97 en frente, lado y planta.**
   - 1 px de error es lo que Simplygon considera "se ve bastante bien" `[fuente: Simplygon deviation/screen size (snippet)]`. Si el objeto ocupa P píxeles en pantalla, el máximo permitido es 100/P % de D: 1 % con 100 px (`--screen-px`, por defecto 100).
   - El 0,97 de IoU es umbral nuestro `[derivado: lab C1]`. Con 1000 tris el mejor método da IoU mínima de 0,984 en `organic` y 0,990 en `figure`. Con 300 tris baja a 0,961 y 0,945: ahí se nota.
   - `compare_source.py` mide todo esto entre dos objetos cualesquiera, aunque tengan transforms distintos.

## 3. Cómo reducir

4. **Usa Decimate Collapse (con Triangulate).** Ganó en 14 de 16 combinaciones de malla y presupuesto por error medio. `[medido: lab C1]`

   | Método | Cuándo | Medido |
   |---|---|---|
   | **Collapse** | Por defecto | `organic` 1000: 0,096 % de D; `figure` 1000: 0,008 % |
   | Planar | Solo piezas de caras planas, para limpiar planos | En orgánico es 15–40× peor (`organic` 300: 4,4 % frente a 0,30 %). En `hard` se queda en 1.088 tris como mínimo |
   | Voxel + Collapse | Solo para arreglar basura (no-manifold, piezas que se cruzan, escaneos) antes de reducir | Nunca mejor que Collapse salvo `blob` 300 (0,334 frente a 0,349 %). Pierde UV y grupos |
   | QuadriFlow | Solo si necesitas quads para retopologizar a mano después | 2–4× más error, no llega al presupuesto (`blob` 8000 → 6580) y falla en `figure` |

5. **Simetría solo si el original es simétrico de verdad.** Mídelo antes: el error medio entre el modelo y su espejo debe quedar por debajo de 0,05 % de D.
   - En `figure` (simétrico solo hasta el ruido del voxel), `use_symmetry` multiplicó el error por 5,6 a 300 tris (0,356 frente a 0,064 %) y por 6,6 a 1000.
   - En `organic`, simétrico exacto, empata o gana un poco (1000: 0,089 frente a 0,096 %). `[medido: lab C1]`
   - El script mide la asimetría y desactiva `--symmetry` si no se cumple.
6. **No protejas zonas con el vertex group de Decimate.**
   - Con `invert` apagado, el peso marca *dónde* se colapsa y los vértices con peso 0 quedan congelados. Con `invert` encendido protege la zona pesada.
   - Con cualquiera de los dos, 18 de 24 pruebas no llegaron al presupuesto (de 5.084 a 22.398 tris pidiendo 1000 o 3000).
   - Con presupuesto igual no ganó al Collapse plano: `organic` 1000 da 0,093 frente a 0,096 % de media, pero empeora en las zonas curvas (0,128 frente a 0,095 %). `[medido: lab C2]`
   - Si una zona (cara, manos) necesita más detalle, sepárala y redúcela aparte con su propio presupuesto. `[derivado]`

## 4. Normales, color y triángulos finos

7. **Normales del low: Weighted Normal (Face Area, weight 50) en orgánico; flat o Smooth by Angle 30° en piezas duras. Nunca transfieras normales del original.** `[medido: lab C3]` Desviación media (p95) frente al original:

   | Malla | Flat | Smooth by Angle 30 | WN 50 | Data Transfer (mapeo por defecto) | Data Transfer `NEAREST_POLYNOR` |
   |---|---|---|---|---|---|
   | `organic` 1000 | 7,9° (20,7) | 7,1° (21,3) | **6,4° (20,1)** | 9,9° (28,9) | 7,1° (20,9) |
   | `organic` 3000 | 4,5° (11,7) | 3,3° (10,0) | **2,7° (8,1)** | 7,4° (25,2) | 3,5° (10,0) |
   | `hard` 1000 | **1,0° (6,0)** | 2,9° (7,2) | 2,0° (7,7) | 12,2° (**78,1**) | 3,2° (9,4) |
   | `hard` 3000 | 1,0° (6,0) | **1,0° (4,1)** | 1,4° (5,5) | 4,6° (26,3) | 1,05° (4,1) |

   - El Data Transfer interpola la normal del original sobre caras grandes y, en las aristas vivas, toma la cara equivocada (78° en p95).
   - Con `NEAREST_POLYNOR` se arregla, pero nunca gana.
   - `--normals auto` prueba flat, SbA30 y WN50 y se queda con la de menor error.
   - Roblox conserva Weighted Normal (verificado en Studio, `blender-roblox` regla 8).
8. **Color: toma el color del original en el punto más cercano al centro de cada cara y cuantízalo a una paleta con k-means en Lab. Elige k por error de color, no por costumbre.**
   - Promediar 7 muestras por cara no mejora: +1 % y −2 % de ΔE. `[medido: lab C4]`
   - No hay "rodilla": cada vez que se dobla k, el ΔE medio baja más del 15 %. `[medido: lab C4]`

   | Fuente | k=4 | k=8 | k=16 | k=32 | Sin cuantizar |
   |---|---|---|---|---|---|
   | `figure` (zonas de color) | 11,9 | 7,4 | **4,9** | 3,4 | 1,8 |
   | `blob` (degradados) | 18,2 | 13,2 | 10,0 | **7,6** | 4,7 |

   - Fija un objetivo (`--de-target`, por defecto ΔE 5) y deja que el script busque el menor k de {2, 4, 8, 16, 32, 64} que lo cumple. **k se elige por el error de la paleta** (color de cada cara antes y después de cuantizar), no por el error frente al original. Ese error también incluye las caras que cruzan un borde de color, y eso no lo arregla ninguna paleta, solo más triángulos. Medido: una esfera de 2 colores daba 21 colores (k=64) con el criterio total y da 2 exactos con el de paleta. `[derivado]` El JSON reporta los dos y el "suelo" sin cuantizar. Un modelo con zonas de color planas llega con unos 16. Con degradados ni 32 basta: o aceptas el facetado de color (es el estilo low poly) o horneas una textura (`blender-lod-collision`).
9. **Roblox: lleva el color en un atlas y quédate bajo 20.000 tris.** El Base Color plano de un material no llega a Studio (sale gris) y una malla de más de 20.000 tris se decima a 20.000 sin avisar (verificado, `blender-roblox` reglas 11 y 14). `convert_lowpoly.py --atlas paleta.png` deja la paleta en una textura con `palette_atlas.py` de `blender-lowpoly-style`. Exporta después con `roblox_export.py`. `[probado: Studio 2026-11-30]`
10. **Triángulos finos: míralos solo en la silueta.** Collapse deja 12–21 % de triángulos finos (ángulo < 10° o aspecto > 10) en `figure` y 44–66 % en `hard`. En `hard` caen en planos grandes y no se ven; sí se ven en un borde de silueta o con normales suaves. Si molestan, sube el presupuesto un 20–30 % antes que retocarlos a mano. `[medido: lab C1]` `[derivado]`
11. **Un personaje que se anima no se decima: se retopologiza.** Collapse no deja bucles en codos ni rodillas, y la deformación necesita 2 bucles a ±0,4 r del pivote (`blender-lowpoly-characters` regla 3, lab M2). Usa el low decimado como guía de volumen y construye encima con Shrinkwrap. `[consenso]` `[derivado: lab M2]` El script avisa si el original tiene Armature o grupos de huesos.

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Silueta mordida, picos que faltan | Presupuesto bajo (IoU < 0,97) | `--auto` o sube el presupuesto (2, 3) |
| Error mucho mayor en un lado | `use_symmetry` en malla casi simétrica | Quita la simetría (5) |
| Decimate no baja de X tris | Vertex group con vértices a peso 0, o Planar sin ángulo suficiente | Quita el grupo (6) o usa Collapse (4) |
| Aristas vivas con sombras raras tras transferir normales | Data Transfer de normales con el mapeo por defecto | Flat o Smooth by Angle 30 (7) |
| Orgánico con facetas marcadas | Flat en malla curva | Weighted Normal 50 (7) |
| Colores lavados o manchas | k demasiado bajo | Sube k o baja `--de-target` (8) |
| Sale gris en Roblox | Color en Base Color de material | Atlas de paleta (9) |
| Codo o rodilla que se aplasta al animar | Personaje decimado | Retopo con bucles de articulación (11) |

## Cómo verifico (scripts)

Cada script imprime una línea `@@JSON@@{...}`; `verdict` trae líneas ERROR/WARN/INFO con el nº de regla. `S` = carpeta `scripts/`.

```bash
# Convertir: limpieza, presupuesto (fijo o --auto), método, normales, color a paleta y atlas (reglas 1-11)
blender -b f.blend -P S/convert_lowpoly.py -- --obj Modelo [--budget 1500 | --auto] [--screen-px 100] \
    [--method collapse|planar|voxel] [--symmetry X] [--normals auto|flat|sba30|wn50] \
    [--k 16 | --de-target 5] [--atlas paleta.png] [--apply]
blender -b --factory-startup -P S/convert_lowpoly.py -- --demo [clean|adversarial]
# Medir cualquier low contra su original: Hausdorff, IoU en 3 vistas, normales, triángulos finos, ΔE (reglas 3, 7, 8, 10)
blender -b f.blend -P S/compare_source.py -- --src Modelo --low Modelo_LP [--screen-px 100]
blender -b --factory-startup -P S/compare_source.py -- --demo [clean|bad]
```

- `convert_lowpoly.py` nunca toca el original: crea `<nombre>_LP` con la misma transformación. Sin `--apply` no guarda el .blend.
- El color se lee, por orden de prioridad, del atributo de color activo, de una imagen conectada al Base Color o del Base Color del material. El JSON dice cuál usó.
- Las métricas son en espacio mundo y en % de D. Durante `--auto` usa un muestreo rápido; el resultado final se mide completo.
