# Tablas de presupuesto y silueta

Lee esto al fijar el presupuesto de un proyecto. Las tablas de `scripts/budget_check.py` salen de aquí. Etiquetas de origen en `fuentes.md`. Las fuentes mezclan "polígonos", "caras" y "tris": un quad son 2 tris.

## Por frame

| Plataforma | Tris por frame | Draw calls | Fuente |
|---|---|---|---|
| Móvil | 100 k–210 k (Unity ≤ 100 k vértices; Azur 100–150 k; Arm 210 k a ~30 fps) | sin cifra | Unity, Azur, Android/Arm |
| Switch | sin cifra oficial: usa móvil (Epic lo trata como móvil) | sin cifra | Epic Fortnite |
| PC | 200 k a 3 M según la GPU | sin cifra | Unity |
| Quest 1 / 2 | 300–500 k / 750 k–1 M | sin cifra | Meta |
| PC-VR | 1–2 M | 500–1 000 | Meta |
| Roblox | 1 M (techo oficial), 500 k prudente | 1 000 oficial, 500 prudente | Roblox doc; MrChickenRocket (opinión) |

En VR cada malla y cada draw call se dibujan 2 veces. `[fuente: Meta]` (solo snippet)

## Props (Epic, LOD0, polígonos máximos)

| Complejidad | Pequeño | Mediano | Grande |
|---|---|---|---|
| Simple | 400 | 900 | 2 500 |
| Media | 700 | 2 000 | 6 000 |
| Compleja | 1 200 | 4 000 | 9 000 |

Vértices: pequeño (≤ medio personaje) ≤ 1 000; mediano (≤ un personaje) ≤ 3 000; grande (> un personaje) ≤ 5 000. Jugador = 192 cm. Ejemplos LOD0 / LOD3 en vértices: árboles 1 700/150, 5 000/1 200, 15 000/2 000; rocas 600/50, 1 200/100, 2 500/150; props 900/60, 1 500/150, 3 200/250; vehículos 1 200/200, 6 000/400, 9 000/1 000. Texturas ≤ 2 048 y 512² en Switch y móvil. `[fuente: Epic Fortnite]`

Kits modulares indie (no AAA, solo foros): pared lisa de 3×3 m = 24 tris; con puerta, 56; muro de 2×3 m con ventana = 250 tris. Un muro biselado en Roblox ~80 tris. `[fuente: foros, sin URL estable]` `[fuente: MrChickenRocket]`

## Personajes por era (héroe / jugador)

| Era | Tris | Ejemplos | Fuente |
|---|---|---|---|
| PS1 / N64 | ~500–1 000 | Cloud ~900, Snake MGS1 ~690 (foro), packs PSX 952–1 248 | PlayStation Blog; itch.io |
| PS2 / Xbox | 4–7 k | Kratos 5 700 (cara 1 200 = 21 %), HL2 2 500–5 000 | PlayStation Blog; Unity 4.6 |
| PS3 / 360 | 5–12 k | AAA 5–7 k; CryEngine 3 principal 9.5–11.5 k | Unity 4.6; CryEngine 3 |
| Moderno | 25–80 k | Overwatch 30 k (o 45 k), Hunt 35–70 k, Kratos PS4 80 k (cara 40 %) | GosuGamers; Handbook; CryEngine 5 |
| Móvil | 300–8 000 | Unity 4.6: 300–1 500 por malla; Azur: 5 000–8 000 (AAA) o 1 000 (Railroad Empire); Arm: 11 000 con uno solo, 360 en multitud | Unity 4.6; Azur; Android/Arm |

Conflicto de héroe en móvil: 300–1 500 (Unity 4.6) / ~1 500 (Polycount) / 5–8 k (Azur) / 11 k (Arm, un solo personaje) / 15–30 k (guías de IA o SaaS: descartadas). El rango real depende de cuántos haya en pantalla. Conflicto Overwatch: 30 k (GosuGamers) frente a 45 k (3D Artist's Handbook). Mario 64: 800 o 1 213 (ambas fuentes flojas). Roblox R15: 10 742 en total, cabeza 4 000 `[fuente: Roblox doc]`.

## Armas

| Caso | Tris | Fuente |
|---|---|---|
| Primera persona AAA | objetivo 20 k, tope 30 k | 80.lv |
| Foros | 40 k "no es raro", o 15 k | Polycount (snippet) |
| Overwatch (tercera persona con cámara FP) | 15 k por arma | GosuGamers (snippet) |
| Arma de mundo | ~la mitad de la FP | 80.lv |
| Buster Sword (PS1) | 50–100 | PlayStation Blog (snippet) |
| Móvil | sin cifra fiable (Tripo: 10–20 k y < 5 k) | descartada |

## Vehículos y edificios

Vehículos: Epic da 1 200–9 000 **vértices** en LOD0 según tamaño; GT1 ~300 y GT3/4 ~3 000 polígonos por coche. Forza: más detalle atrás, porque es lo que ve el jugador. Edificios: Azur, rascacielos móvil LOD0 ~7 000, LOD1 2 000/1 500, LOD2 700/300. `[fuente: Epic Fortnite, Simplygon/Forza, Azur]`

## Cilindros: lados por píxeles

Medido (M7): polígono regular de N lados inscrito en un círculo de H px de diámetro frente al círculo real, 8×8 supermuestras por píxel. "Menor N sin píxel con cobertura distinta > 50 %": H=20 → 10, 50 → 16, 100 → 24, 200 → 36. `[medido: lab M7]`

Error máximo de contorno (px, medido; fórmula `(H/2)(1 − cos(π/N))` entre paréntesis):

| H \ N | 6 | 8 | 12 | 16 | 24 | 32 |
|---|---|---|---|---|---|---|
| 20 | 1.35 (1.34) | 0.80 (0.76) | 0.35 (0.34) | 0.21 (0.19) | 0.12 (0.09) | 0.10 (0.05) |
| 50 | 3.37 (3.35) | 1.90 (1.90) | 0.88 (0.85) | 0.49 (0.48) | 0.24 (0.21) | 0.16 (0.12) |
| 100 | 6.73 (6.70) | 3.83 (3.81) | 1.72 (1.70) | 0.98 (0.96) | 0.45 (0.43) | 0.28 (0.24) |
| 200 | 13.39 (13.40) | 7.63 (7.61) | 3.39 (3.41) | 1.94 (1.92) | 0.90 (0.86) | 0.51 (0.48) |

La fórmula de sagita describe bien el hueco máximo; el criterio "ningún píxel > 50 %" exige algo más de lados que `tol = 0.5 px` por encima de 50 px (H=100: fórmula 23, medido 24; H=200: 32 frente a 36). Tabla de la fórmula `N = ⌊π/acos(1 − 2·tol/H)⌋ + 1` `[derivado]`:

| H px | tol 0.5 | tol 1 | tol 2 | tol 4 |
|---|---|---|---|---|
| 10 | 7 | 5 | 4 | 3 |
| 20 | 10 | 7 | 5 | 4 |
| 50 | 16 | 12 | 8 | 6 |
| 100 | 23 | 16 | 12 | 8 |
| 200 | 32 | 23 | 16 | 12 |
| 500 | 50 | 36 | 25 | 18 |

Tolerancia: 1 px por defecto en Simplygon, Unreal y Godot; 2–4 px "a menudo aceptables"; 3–5 px sin pop visible. `[fuente: Simplygon, Godot]`
