# blender-skills-es

Skills de Blender 5.x para agentes de IA (Claude Code y compatibles) con **reglas universales, concretas y medidas**. Cada número sale de un laboratorio headless reproducible, de una fuente citada o de una prueba en el motor, y lleva una etiqueta que dice de dónde viene. Cada skill incluye scripts que miden el modelo en lugar de juzgarlo a ojo.

## Paquetes

| Paquete | Skills | Para qué |
|---|---|---|
| **blender-fundamentos** | `blender-box-modeling`, `blender-topology`, `blender-subdivision`, `blender-form-blockout`, `blender-hard-surface`, `blender-mesh-hygiene`, `blender-modeling-tools` | Modelado universal: jaula y bucles, polos, Subdivision Surface, silueta y proporción, bevel y Weighted Normal, normales y limpieza, bmesh y modificadores |
| **blender-juegos** | `blender-game-mesh`, `blender-lowpoly-modeling`, `blender-lowpoly-style`, `blender-lowpoly-characters`, `blender-lowpoly-convert`, `blender-lod-collision`, `blender-game-rigging` | Low poly para cualquier motor: vértices GPU, presupuesto por píxeles, atlas de paleta, personajes que deforman, pasar un modelo denso a low poly, LOD/colisión/bake y rig con LBS |
| **blender-roblox** | `blender-roblox` | Exportar a Roblox Studio: escala en studs (el error ×100), ejes, límites de MeshPart, texturas, R15 y UGC, verificado en Studio. Usa `blender-juegos` |
| **sculta-roblox** | `sculta-props` | Props rígidos de Roblox con [Sculta](https://github.com/wrong-nebula/sculta) (motor headless en Rust, ~10× más rápido por ejecución): studs, presupuesto, vertex color que llega a Studio y auditoría del GLB sin Blender |

## Instalar

En Claude Code:

```
/plugin marketplace add engell26/blender-skills-es
/plugin install blender-fundamentos@blender-skills-es
/plugin install blender-juegos@blender-skills-es
/plugin install blender-roblox@blender-skills-es
```

Instala solo los paquetes que necesites. Las skills se citan entre sí ("para esto, usa tal skill"), así que `blender-roblox` rinde más con `blender-juegos` instalado.

Requisitos: Blender 5.2 o superior (probado en 5.3) en el `PATH` como `blender`. Los scripts usan solo `bpy`, `bmesh` y `numpy`. `sculta-roblox` no necesita Blender: Sculta 0.4.7 (`npx -y sculta-3d`) y Python 3.10+.

## Cómo están hechas

1. **Investigación** (`research/`): documentación oficial, papers y foros, con la URL de cada dato y su fiabilidad marcada.
2. **Laboratorio** (`lab/`): experimentos headless que responden lo que las fuentes no miden. Por ejemplo, qué método de Decimate pierde menos forma con 1.000 triángulos, cuánto se aplasta un codo según los pesos, o qué pose de reposo deforma mejor el hombro.
3. **Skill**: reglas cortas con su número y su etiqueta de origen, y scripts que lo verifican.
4. **Prueba a ciegas**: un agente modela con las skills y otro sin ellas, y se compara el resultado medido.

Etiquetas que vas a ver en las reglas:

| Etiqueta | Significa |
|---|---|
| `[medido: lab X]` | Sale de `lab/`; tablas en `references/mediciones.md` de cada skill |
| `[probado: Studio …]` | Medido en Roblox Studio (por MCP) |
| `[probado: export 5.3]` | Comprobado releyendo el archivo exportado |
| `[fuente: …]` | Documento externo, listado en `references/fuentes.md` |
| `[derivado]` | Conclusión nuestra a partir de lo medido |
| `[consenso]` | Práctica común sin medición publicada |

## Scripts

Todos siguen el mismo contrato:

```bash
blender -b archivo.blend -P scripts/x.py -- --obj Nombre [opciones]      # imprime una línea @@JSON@@{...}
blender -b --factory-startup -P scripts/x.py -- --demo                     # demo autocontenida
```

El JSON trae `verdict`: líneas `ERROR|WARN|INFO [regla N] …` con el número de regla de su SKILL.md. Desde Python, cada script se importa y expone `run(**kw) -> dict`.

## Reproducir los laboratorios

```bash
blender -b --factory-startup -P lab/convert_lab.py -- --out lab/results   # alto → low poly (C0–C4)
blender -b --factory-startup -P lab/rig_lab.py -- --out lab/results       # rigging y skinning (R0–R6)
blender -b --factory-startup -P lab/lowpoly_lab2.py -- --out lab/results  # low poly para juego (M1–M7)
```

Cada uno escribe JSON por experimento y un `RESULTS_*.md` con tablas y hallazgos.

## Licencia

MIT.
