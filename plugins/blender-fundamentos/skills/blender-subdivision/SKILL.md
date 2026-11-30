---
name: blender-subdivision
description: Control de Subdivision Surface (Catmull-Clark) en Blender 5.x. Úsala cuando la jaula encoge o redondea de más (cuánto sobredimensionarla), cuando necesites un radio de canto concreto con bucles de soporte (holding edges) o con crease, cuando un crease no cambia de 0.6 a 1 (saturación por quality), para abrir agujeros o bosses en superficies curvas, terminar bucles de soporte sin pellizcos, elegir tapas de cilindro, esferas sin fans de triángulos, o diagnosticar abolladuras junto a un tri o n-gon. Incluye scripts bmesh headless que miden el resultado.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Subdivisión: encogimiento, soporte y crease

**Principio:** Subsurf promedia la jaula; no la respeta. Antes de modelar decide el radio de cada canto y consigue ese radio con un bucle de soporte o con un crease. Los números salen de mediciones propias en Blender 5.3 (tablas en `references/mediciones.md`, fuentes en `references/fuentes.md`).

**Cuándo usar otra skill:**
- Flujo box/organic con Mirror, secciones de 8 vértices y sobredimensión por segmento: `blender-box-modeling` (reglas 5d, 6, 7).
- Polos, tris, n-gons y flujo de aristas: `blender-topology`.
- Revisión final: `blender-asset-qa`. Ejecución headless: `blender-core`.

## 1. Encogimiento

1. **Sobredimensiona la jaula según la forma.** Sin bucles de soporte, en el límite de la superficie:
   - Cubo: las caras llegan a 0.84 del semilado y las esquinas a 0.50, así que escala ×1.19 en caras. `[medido: lab E1]`
   - Radio de cilindro por lados N: 8 → 0.84, 12 → 0.90, 16 → 0.91, 24 → 0.93, 32 → 0.93. `[medido: lab E1]`
   - Esfera de cubo: 2 cortes → 0.92 de radio medio, 4 cortes → 0.97. `[medido: lab E1; lab E5]`
2. **Juzga la forma en nivel 1 y suaviza en 2–3.** Con `use_limit_surface=True` (por defecto) la forma es idéntica en todos los niveles; el nivel solo añade densidad. Defaults: `levels=1`, `render_levels=2`, `quality=3`. `[medido: lab E1]` `[API 5.3]`

## 2. Bucles de soporte

3. **Radio del canto r ≈ 0.57·d**, donde d es la distancia del bucle de soporte al canto. No depende de la escala. Para un radio r objetivo, pon el bucle a **d ≈ 1.75·r**. Porque la medición dio r/d = 0.569 en todo d de 0.01 a 0.5. `[medido: lab E2]`
4. **Cada cara plana lleva >= 3 bucles** para quedar plana (la cara central se mantuvo en 1.00 con soporte). `[medido: lab E2]`
5. **Sin soporte, el radio no sigue 0.57·d:** un cubo de semilado 1 sin bucles da r = 1.33 (0.67·d con d = 2), ~17 % más que 0.57·d. Usa la regla 3 solo con el bucle ya puesto. `[medido: lab E3]` `[derivado: 1.33 / (0.57·2) = 1.17]`
6. **Mide después de poner el soporte** (`subd_probe.py`). La fórmula está calibrada en cantos de 90°; en otros ángulos es orientativa. `[medido: lab E2]`
7. **Mantén el espaciado regular y ajusta el ancho del soporte a la vista:** más cerrado para render, más abierto para bakes. `[fuente: polycount 221392]`

## 3. Crease

8. **Rango y atributos:** el crease va de 0 a 1 en `crease_edge` (FLOAT, EDGE) y `crease_vert` (FLOAT, POINT). Un modificador Subsurf con `use_creases=True` (por defecto) los lee. `[API 5.3]`
9. **La respuesta no es lineal.** Cubo de semilado 1, quality 3: c = 0 → r 1.33 (todo redondeado), 0.25 → 0.86, 0.5 → 0.21, 1 → afilado. `[medido: lab E3]`
10. **`quality=3` (default) satura todo crease >= 0.6 al mismo radio (0.142).** Para semi-sharp pon `quality=10`: 0.6 → 0.0996, 0.7 → 0.0391, 0.8 → 0.0142, 0.9 → 0.0042 (tabla completa en `references/mediciones.md`). `[medido: lab E3b]`
11. **Prefiere semi-sharp a 1.0 y casi nunca pases de 5 en la escala 0–10 de OpenSubdiv.** Un crease cuesta menos que un bucle, pero su costo crece con la sharpness; uno infinito rompe la superficie al desplazar. `[fuente: OpenSubdiv]`
12. **Para exportar o hornear usa bucles, no crease**, porque los creases no viajan a otros programas. `[fuente: tekriss; BA 548947]`
13. **Cada esquina con crease lleva >= 2 vértices.** `[fuente: BA 548947]`

## 4. Agujeros y bosses en superficies curvas

14. **Los vértices del agujero caen sobre aristas que ya existen** en la superficie. `[fuente: polycount 2765681]`
15. **Cilindros con >= ~10 lados para un agujero; prefiere 12 o 16** (múltiplo de 4: los vértices caen sobre ±X y ±Y y los cortes perpendiculares alinean). `[fuente: BA 537649; polycount snippet (cilindro)]` `[derivado]`
16. **Orden de métodos:** modelar el agujero en la topología > hacer snap de un círculo a las aristas > Boolean (deja tris y artefactos de normales). `[fuente: BA 537649]`
17. **Un agujero cuadrado lleva 2 bucles pegados a sus bordes** o se redondea. `[fuente: BA 1234854]`

## 5. Terminar bucles de soporte

18. **Termina los bucles en zonas planas o escondidas.** Si no se puede, espácialos más. `[fuente: mayabeginner]`
19. **Crea todos los bucles antes del inset** y no los termines en dos tris en una esquina, porque pellizca. `[fuente: BA 548947]`
20. **Un tri o un pentágono junto a un bucle de soporte deja una abolladura.** `subd_probe.py` avisa de las caras que no son quads junto a cantos de más de 60°. `[fuente: blendertutoring; BA 548947]`

## 6. Tapas y esferas

21. **Tapa de cilindro: haz un inset ×0.5 antes de cerrar.** Con un anillo de soporte, el n-gon único da 7.6° de desviación de normal y un hoyuelo de 13 mm por cada 1 m de radio; con el inset ×0.5 baja a 2.9–3.3° y <= 1 mm (~2.5× menos). Con el anillo puesto, el centro (n-gon o rejilla) casi no importa. `[medido: lab E6]` `[fuente: BA 670063]`
22. **`bmesh.ops.grid_fill` no devolvió caras con un lazo cerrado en 5.3.** Usa anillo + n-gon central o construye los quads a mano, y comprueba siempre el resultado. `[medido: lab E6]`
23. **Esferas: usa esfera de cubo, no UV sphere.** Los fans de la UV sphere (2 vértices de valencia 16) dan 1.4× el error radial cerca de los polos. La esfera de cubo tiene 8 vértices de valencia 3 y ningún fan, y con 4 cortes iguala a una UV 16×8 (error 0.0200 contra 0.0216). `[medido: lab E5]`

## 7. Bordes abiertos

24. **`boundary_smooth`:** `ALL` (default) suaviza todo el borde abierto; `PRESERVE_CORNERS` conserva las esquinas. Elígelo según el borde que quieras. `[API 5.3]` `[fuente: OpenSubdiv boundary interpolation]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| El objeto sale más chico tras Subsurf | Encogimiento sin soporte | Sobredimensiona (1) o añade soporte (3) |
| Canto muy redondo | Soporte lejos o ausente | d = 1.75·r (3) |
| Crease 0.7, 0.8 y 0.95 se ven igual | `quality=3` satura | `quality=10` (10) |
| Pellizco en una esquina | Soporte terminado en dos tris | Rehaz el final del bucle (18, 19) |
| Abolladura junto a un canto | Tri o pentágono pegado al soporte | Muévelo a zona plana (20) |
| Agujero en cilindro sale deforme | Pocos lados o vértices fuera de aristas | >= 12 lados, snap a aristas (14–16) |
| Tapa de cilindro hundida | n-gon sin anillo | Inset ×0.5 (21) |
| Polos raros en esfera | UV sphere | Esfera de cubo, >= 4 cortes (23) |
| El crease desaparece al exportar | Crease no se exporta | Cambia a bucles (12) |

## Cómo verifico (scripts)

Cada script imprime `@@JSON@@{...}`. `S` = carpeta `scripts/` de esta skill.

```bash
# Encogimiento, oversize, radios predichos y medidos, avisos de crease y tris
blender -b f.blend -P S/subd_probe.py -- --obj Nombre [--quality 10] [--top 20]
blender -b --factory-startup -P S/subd_probe.py -- --demo [cube|crease|tri]
# Poner bucles de soporte para un radio (d = 1.75·r); el demo mide el resultado (<15 % de error)
blender -b f.blend -P S/subd_support.py -- --obj Nombre --radius 0.02 [--angle 60] --save out.blend
blender -b --factory-startup -P S/subd_support.py -- --demo
```

- `subd_probe.py` pone un Subsurf temporal (nivel 3, limit surface) si el objeto no tiene uno. Para cada arista de más de 60° predice r = 0.57·d y mide el radio real en las más extremas (`r_meas`).
- En el demo de `subd_support.py`, tras poner el soporte el bbox del cubo queda en 1.00 (sin encogimiento).
- `subd_support.py` usa `bmesh.ops.bevel(offset=d, segments=2, profile=1.0, affect=EDGES)`: la arista original queda afilada al centro y los bucles caen a d. `segments=1` deja tris en las esquinas y un radio 5.7× mayor.
- Las esquinas donde se juntan 3 cantos con soporte pueden salir con `r_meas` ~20–25 % mayor al objetivo (visto en cubos de prueba); juzga el radio en el centro de cada canto.
