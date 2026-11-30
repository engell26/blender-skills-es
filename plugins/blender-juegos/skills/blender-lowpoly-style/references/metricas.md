# Métricas de jugabilidad y de kits

Lee este archivo cuando dimensiones un kit, una puerta, un pasillo o una escalera. Las filas de Unreal, Unity, Source y EE.UU. salen del Level Design Book (LDB); la columna Roblox es una conversión nuestra `[derivado]`.

## Tabla base

| Medida | Unreal (cm) | Unity (m) | Source (in) | Real EE.UU. | Roblox (studs, a 0.28 m) `[derivado]` |
|---|---|---|---|---|---|
| Jugador (ancho × alto) | 60 × 176 (cápsula half-height 88) | 1.0 × 1.8–2.0 | 32 × 72 | 20 × 69 in | 2.1 × 6.3 |
| Altura de ojos | 152 | 1.5–1.7 | 64 | 66 in | 5.4 |
| Pasillo mínimo | 150 | 2.0 | 64 | 48 in | 5.4 (Unreal) a 7.1 (Unity) |
| Puerta (ancho × alto) | 110 × 220 | 1.25 × 2.5 | 56 × 112 | 36 × 80 in | 3.9 × 7.9 (Unreal) |
| Peldaño (alto × fondo) | 15 × 25 | 0.1 × 0.15 | 8 × 12 | 7 × 11 in | 0.54 × 0.89 (Unreal) |

Fuente de las cinco filas de Unreal/Unity/Source/EE.UU.: Level Design Book, "Blockout metrics" (leído). El peldaño de Unity (0.1 × 0.15 m) es inusualmente corto frente a los 7 × 11 in reales (17.8 × 27.9 cm); desconfía de esa fila.

## Otras cifras citadas

- World of Level Design (UE5): personaje 180 uu; puerta 110–140 × 210–230 uu (+10–20 de marco); peldaño 15 alto × 30 fondo; muro de 300 uu = 20 peldaños de 15; muro de 300–400 uu de alto, 20 de grosor.
- Packt (UE Physics Essentials, snippet): puerta 210–230 × 110–140; peldaño 15 alto, 30 largo, 200 ancho.
- Pasillo mínimo ≥ 2 anchos de jugador (LDB; Skyrim: "el espacio transitable más estrecho = mínimo 2 anchos de personaje").
- Escaleras: rellano cada 12–16 peldaños, pendiente 30–35° (LDB). Skyrim: la IA navega hasta 60°; para kits, rampas de 30–45°; un único tamaño de marco de puerta en todos los kits.
- TF2 (unidades Source): caída máxima sin daño 256; muros de 128 o 256 de alto; plataformas sin barandilla de 64 o 128.
- Grosor de muro: Unity 0.1 × 3.0 m, Unreal 20 × 300 cm, Source 16 × 128 in, real 6 × 96 in (LDB); Ian London 0.125 m. Las fuentes difieren: elige uno por kit.

## Contradicciones registradas

- Puerta UE 110 × 220 (LDB) frente a 110–140 × 210–230 (WoLD, Packt).
- Fondo del peldaño UE: 25 (LDB) frente a 30 (WoLD).
- Pasillo mínimo: 1.5 m (UE) / 2.0 m (Unity) / 2.7 m (clase de level design en snippet).
- Grosor de muro: 0.1 / 0.125 / 0.2 m.

## Roblox

- 1 stud = 28 cm (oficial); "1 m = 20 studs" y "en VR 1 m ≈ 3 studs" circulan en la comunidad y no valen. 1 BU = 1 stud: Studio no convierte unidades (ver `blender-roblox`).
- Alturas de avatar: clásico ~4.75 (alrededor de 5 en Avatar Settings), Rthro Normal 5.75–6.5, Rthro Slender 5.25–6.25. Comunidad: R6/R15 clásico 5.125 de alto × 4 de ancho (snippet).
- **Los personajes de Roblox son más achaparrados que un humano real:** una persona de 1.8 m daría 6.4 studs, pero el ancho de 4 studs del clásico (60 cm = 2.1 studs) es ~×1.9 lo que daría el humano `[derivado]`. Dimensiona con el avatar, no con el metro.
- Puertas de la comunidad (no oficial): 7.5–8 de alto × 5–6 de ancho, o 10 × 5 "para estar seguro" con avatares Rthro. Con la caja máxima de cuerpo de 10 studs de alto, una puerta de 8 mínimo y 10 si el juego no fija la escala `[derivado]`.
- Pasillo ≥ 2 anchos de avatar: con 4 studs de ancho, ≥ 8 studs `[derivado de la cifra de la comunidad]`.
- Pisos de 12–15 studs en una rejilla de 7.5 o de 4 `[derivado]`. Avatar Settings > Custom Scale fija la altura en studs.
- Rejillas oficiales: 7.5 studs (Modern City: cada pieza mide al menos 7.5 y su largo es múltiplo; snap de movimiento 7.5, rotación 45°; pivote en la esquina inferior frontal); 16 studs (Beyond the Dark: más de 1 000 paneles de muro como un solo package); voxel de terreno 4 × 4 × 4.
