# Patrones de flujo de aristas (construidos y verificados)

Lee esto cuando necesites cambiar la densidad, girar o terminar un bucle. Cada patrón se construye con `scripts/patterns.py` (`blender -b --factory-startup -P scripts/patterns.py -- --demo`). El script comprueba: todo quads, sin aristas no-manifold, sin caras volteadas. Valencias reales = aristas por vértice dentro del parche. **Polo = vértice interior con valencia ≠ 4.** Los vértices de borde se asumen conectados a una rejilla regular fuera del parche, así que no cuentan como polos.

Identidad de control `[derivado]`: `Σ(4 − valencia interior) = 4 − esquinas` en un parche de bordes rectos. Un parche de 4 esquinas tiene tantos 3-polos como 5-polos. Uno de 5 esquinas pide un 5-polo, uno de 3 esquinas pide un 3-polo y uno de 2 esquinas pide dos 3-polos.

## Construidos (todo quads)

| Patrón (función) | Caras | Polos reales | Qué hace |
|---|---|---|---|
| `three_to_one` | 4 | dos 3-polos (m1, m2); ningún 5-polo | 3 aristas arriba → 1 abajo. 2 esquinas de parche (a0, a3) |
| `pole_pair_3_5` | 6 | un 3-polo + un 5-polo contiguos | Rectángulo con lados de 3, 2, 3 y 2 aristas |
| `reduce_4_to_2` | 15 | dos 3-polos + dos 5-polos (4 vértices interiores de valencia 4 más) | 4 aristas arriba → 2 abajo |
| `five_pole_fan` | 5 | un 5-polo | 5 quads alrededor de un vértice; parche de 5 esquinas |
| `terminate_loop_octagon` | 3 (el n-gon partido) | los 4 vértices de las cuerdas suben +1 de valencia | 8-gon → 3 quads con 2 cuerdas |

### `three_to_one` `[fuente: learning-wiki]` (con corrección)
- Fila superior a0..a3, fila inferior b0, b1; añade m1, m2.
- Caras: `(a0,a1,m1,b0)`, `(a1,a2,m2,m1)`, `(a2,a3,b1,m2)`, `(m1,m2,b1,b0)`.
- Resultado medido: m1 y m2 tienen valencia 3. No sale ningún 5-polo, pese a que la fuente habla de un par 3-5. `[derivado]` (2 esquinas → Σ = 2 = dos 3-polos).
- De abajo hacia arriba es una **densificación** (1 → 3).
- Los dos 3-polos terminan el bucle vertical que pasa por a1-m1 y a2-m2.

### `pole_pair_3_5` `[fuente: learning-wiki]`
- Un 5-polo `p5` con vecinos `p3, u1..u4`, y un 3-polo `p3` vecino suyo. 6 quads. Lados 2, 2, 3 y 3 (esquinas s1, s2, s3, t).
- Medido: **una sola pareja cambia 3 ↔ 2 aristas** entre lados opuestos, no 4 → 2. `[derivado]`
- La fuente dice "4 bucles → 2". No reproduje 4 → 2 con una sola pareja. Para 4 → 2 usa `reduce_4_to_2`. `[derivado]`

### `reduce_4_to_2` `[derivado]`
- Pareja A + tira de 3 quads pegada a un lado de 3 aristas (4 → 3) + pareja B (3 → 2), unidas por el lado de 3 aristas.
- Medido: lados 4 (arriba), 2 (abajo), 6 y 4 (laterales). 4 polos: A.p3, B.p3 (valencia 3) y A.p5, B.p5 (valencia 5).
- Cada pareja 3-5 resta 1 al lado: 4 → 2 cuesta dos parejas.

### `five_pole_fan` `[fuente: Pixar mod_notes]`
- 5 quads alrededor de `c` (valencia 5). Los 5 vecinos tienen valencia 3 dentro del parche y 4 con la rejilla exterior.
- Es el bloque mínimo de un 5-polo. La fuente dice que un vértice de valencia 5 lleva 3 bucles a 5. Ese conteo de bucles **no** lo verifica el script, solo la topología.

### `terminate_loop_octagon` `[fuente: Autodesk Maya help]`
- Octágono i0..i7 rodeado por un anillo de 8 quads. Cuerdas `i0-i3` e `i4-i7`: quads `(i0,i1,i2,i3)`, `(i0,i3,i4,i7)`, `(i4,i5,i6,i7)`.
- Medido: solo i0, i3, i4, i7 ganan +1 de valencia (de 3 a 4 en el anillo de prueba). i1, i2, i5, i6 siguen en 3.
- Regla práctica `[derivado]`: elige como extremos de cuerda vértices que ya tengan valencia 3. Si ya tienen 4, quedan en 5.

## Solo en palabras (no construidos ni verificados en el script)

- **Giro de 90°** `[fuente: learning-wiki]`: 3-polo en la esquina interior y 5-polo en la exterior. No lo construí. En una rejilla en L la esquina cóncava queda con 3 caras (valencia 5 con vecinos regulares) y la convexa con 1 (valencia 3). Por eso no pude fijar qué esquina llama "interior" la fuente.
- **Quitar un E-pole** `[fuente: Mindrones/Blender wiki mirror]`: corta alrededor, deja 3 pares de triángulos y une cada par en un quad. Receta sin construir.
- **Expansión 3 → 5 bucles** `[fuente: Pixar mod_notes]`: un vértice de valencia 5. `five_pole_fan` da el bloque, no el recorrido completo de los bucles.
- **Reducciones 5-3, 4-2, 3-1** `[fuente: cgcookie community snippet]`: terminan necesitando una 2-1. Sin construir.
