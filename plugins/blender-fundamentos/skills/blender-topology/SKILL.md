---
name: blender-topology
description: Topología de mallas en Blender 5.x — quads, tris y n-gons, polos (valencia 3, 5, 6+), flujo de aristas y edge loops. Úsala para auditar una malla (porcentaje de quads, polos, quads alargados, no-manifold), para reducir, ampliar o redirigir densidad con patrones de quads verificados, para terminar o girar un bucle, para planear bucles de deformación (codo, rodilla, dedos, cara) o para diagnosticar pellizcos causados por polos mal puestos. Incluye scripts bmesh headless. Complementa blender-box-modeling y blender-subdivision.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Topología: quads, polos y flujo de aristas

**Principio:** la topología decide cómo se subdivide y cómo se deforma una malla. Tú controlas tres cosas: el tipo de cara, dónde caen los polos y hacia dónde corren los bucles. Cada regla lleva su etiqueta de origen (detalle en `references/fuentes.md`).

**Cuándo usar otra skill:**
- Flujo de trabajo de box/organic modeling (reglas 7–12): `blender-box-modeling`.
- Bucles de soporte, crease, encogimiento, agujeros y tapas bajo Subsurf: `blender-subdivision`.
- Revisión final antes de entregar: `blender-asset-qa`. Modelo de ejecución: `blender-core`.

## 1. Tipo de cara

1. **Quads >= 98 % en toda malla que se subdivide o deforma; 0 n-gons tras el blockout.** Tris y n-gons van solo en zonas planas, sin deformar y sin subdividir. Porque Subsurf de Blender es Catmull-Clark (el tipo por defecto), que pide quads; los tris encajan con Loop subdivision. `[fuente: learning-wiki; Sidney; Pixar mod_notes]` `[API 5.3]`
2. **Un pentágono sirve donde 3 o más bucles divergen** (silla del codo, hombro-torso). Úsalo con moderación y decide cuál es, no lo dejes al azar. `[fuente: Pixar mod_notes]`

## 2. Bucles y polos

3. **Un bucle continúa por vértices de valencia 4 y termina en valencia 3 o 5.** Antes de cortar, traza dónde termina cada bucle. `[fuente: Wikipedia Edge loop]`
4. **Polo = vértice con valencia ≠ 4.** N-pole = 3, E-pole = 5. Úsalos con moderación. `[fuente: Sidney; learning-wiki]`
5. **Valencia 6 o más es un error.** Parte el vértice en dos 5-polos. Porque en un cilindro un 6-polo encogió tras subdividir y dos 5-polos lo arreglaron. `[fuente: polycount 179197]`
6. **Pon los polos en zonas planas o de poca deformación; nunca sobre una línea de deformación** ni en el punto de brillo de una curva. `[fuente: learning-wiki; Sidney]`
7. **Los polos se compensan.** En un parche de quads con bordes rectos, `Σ(4 − valencia interior) = 4 − esquinas`. Con 4 esquinas hay tantos 3-polos como 5-polos; con 5 esquinas sobra un 5-polo; con 3 esquinas, un 3-polo. Úsalo para saber qué polos pide un parche antes de dibujarlo. `[derivado: V − E + F = 1 con caras de 4 lados]`
8. **Un vértice de valencia 5 lleva 3 bucles a 5.** `[fuente: Pixar mod_notes]`

## 3. Patrones de densidad (receta completa en `references/patrones.md`)

Lee `references/patrones.md` cuando cambies la densidad, gires o termines un bucle. Todos se construyeron con `scripts/patterns.py` y salieron en quads.

9. **3 → 1:** fila superior a0..a3, inferior b0 y b1, vértices m1 y m2; 4 quads. Mide dos 3-polos y ningún 5-polo. Leído de abajo hacia arriba, **densifica** (1 → 3). `[fuente: learning-wiki]` `[derivado]`
10. **Redirección 3-5:** un 3-polo y un 5-polo contiguos, 6 quads. Una sola pareja cambia 3 ↔ 2 aristas, no 4 → 2. `[fuente: learning-wiki]` `[derivado]`
11. **Reducir 4 → 2 cuesta dos parejas 3-5** (15 quads: dos 3-polos y dos 5-polos). `[derivado]`
12. **Terminar un bucle:** parte un 8-gon en 3 quads con 2 cuerdas. Solo los 4 vértices de las cuerdas ganan +1 de valencia; elige vértices que ya valgan 3, o pasan de 4 a 5. `[fuente: Autodesk Maya help]` `[derivado]`
13. **Sin receta verificada** (solo en palabras en `references/patrones.md`): giro de 90°, quitar un E-pole, reducciones que acaban en 2-1. Si las usas, comprueba el resultado con `topo_audit.py`. `[fuente: learning-wiki; Mindrones/Blender wiki mirror; cgcookie community snippet]`

## 4. Flujo para deformar y para la cara

14. **>= 3 bucles cruzando codos y rodillas; más para poses extremas; ~3 por articulación de dedo.** Porque con menos la articulación colapsa al doblar. `[fuente: learning-wiki; snippet (dedos)]`
15. **Cara:** anillos concéntricos alrededor de ojos y boca, siguiendo el orbicularis oculi y oris; una arista nasolabial del ala de la nariz a la comisura; el flujo de las cejas sale de los bucles del ojo y el del mentón baja de los de la boca. `[fuente: learning-wiki]`
16. **Número de anillos de la cara:** no hay fuente. Mide los anillos en la referencia o pon 3 como mínimo. `[consenso]`

## 5. Densidad y espaciado

17. **Quads casi cuadrados y bucles con espaciado parejo.** Porque el espaciado irregular produce artefactos de sombreado y ondas. `[fuente: Sidney; polycount 2807682]`
18. **Densidad solo donde la forma o la deformación la piden.** Zonas planas y anchas, quads grandes. Medida: en las zonas curvas de una jaula Subsurf cada arista debe girar **~5–15°** entre caras vecinas (esfera de cubo de 4 cortes: 16°). Si la mediana baja de 2°, la jaula es densa de más: quita bucles que no sean de soporte ni de silueta. Porque en la prueba #2 una jaula de 26k caras (0.6–1.5°) dio el mismo acabado que una de 2.2k (3.4°). `[consenso]` `[medido: prueba a ciegas #2; lab E5]`
19. **Umbrales de auditoría (aviso, no error):** aspecto de quad > 4:1; ángulo interior < 45° o > 135°. Con `--deform`: 3:1 y 50°/130°. `[consenso — umbral de auditoría nuestro]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Pellizco o abolladura tras Subsurf | Tri, n-gon o polo en zona curva o que deforma | Muévelo a zona plana o resuélvelo con un patrón (reglas 1, 6, 9–12) |
| Zona que encoge o se arruga junto a un vértice | Polo de valencia 6+ | Parte en dos 5-polos (5) |
| Ondas en la superficie | Espaciado desigual, quads alargados | Iguala el espaciado (17, 19) |
| Un bucle muere en medio de la forma | Termina en valencia 3 o 5 sin plan | Traza el bucle y termínalo en zona plana (3, 12) |
| La articulación colapsa al doblar | < 3 bucles cruzando la flexión | Añade bucles (14) |
| Parche con polos de más o de menos | No se cumple la identidad de esquinas | Cuenta esquinas y compensa polos (7) |
| Jaula pesada, difícil de editar, `WARN [regla 18] jaula densa` | Bucles de más en zonas curvas suaves | Quita bucles hasta ~5–15° por arista; deja los de soporte (18) |
| `topo_audit` marca muchos quads "alargados" tras añadir soporte | Los bucles de soporte son tiras finas por diseño | Revisa que sean solo esas caras; es esperado (19, `blender-subdivision`) |

## Cómo verifico (scripts)

Cada script imprime una línea `@@JSON@@{...}`. `S` = carpeta `scripts/` de esta skill.

```bash
# Auditar la jaula de un objeto (conteos, polos con coordenadas, aspecto, densidad de jaula, no-manifold, veredicto con nº de regla)
blender -b f.blend -P S/topo_audit.py -- --obj Nombre [--deform] [--max-poles 50]
# Pruebas sin .blend: malla limpia (esfera de quads) y malla adversaria (polo 6, n-gons, quad largo, no-manifold)
blender -b --factory-startup -P S/topo_audit.py -- --demo
blender -b --factory-startup -P S/topo_audit.py -- --demo bad --deform
# Construir y verificar los patrones (todo quads, valencias reales)
blender -b --factory-startup -P S/patterns.py -- --demo [--pattern pole_pair_3_5] [--save p.blend]
```

- `topo_audit.py` mide la jaula, no la superficie subdividida. Cuenta polos solo en vértices interiores. Las líneas `ERROR` hacen `ok: false`; las `WARN` piden revisar.
- `patterns.py` también sirve como biblioteca: `from patterns import three_to_one, pole_pair_3_5, reduce_4_to_2, five_pole_fan, terminate_loop_octagon` (cada una devuelve un bmesh nuevo).
