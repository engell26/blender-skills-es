# Aplicar las reglas a distintos modelos

Cada receta es un **plan** (regla 29): proporciones, volúmenes por nivel, dónde van los bucles e islas. Los números entre paréntesis remiten a las reglas de `SKILL.md`.

## Humanoide (el caso del video)

- **Proporción:** se elige primero (cartoon 4–5 cabezas en el video: cabeza grande, piernas largas y delgadas).
- **Primarios:** medio cubo para el torso.
- **Caras de salida (15–16):** 2 cortes en el costado dejan la cara del hombro. Un corte en la cara inferior la separa entre entrepierna y pierna.
- **Secundarios (17):**
  - Brazo en pose T con 3 segmentos (hombro, codo, muñeca).
  - Pierna con 3 segmentos (cadera, rodilla, tobillo).
  - Cuello largo desde la cara superior central.
  - Cabeza: corte al final del cuello y extrusión de las caras frontal, trasera y laterales.
- **Subsurf + suavizado (19):** 2 cortes en la cabeza antes de suavizar.
- **Correcciones:**
  - Corte pegado a la axila y hombro más cerca de la cabeza (membrana).
  - Bucles de soporte en manos y pies (7).
  - Pie: extrusión frontal y corte bajo para la suela.
  - 3 bucles en codo y rodilla (7).
- **Terciarios:** rasgos como islas (25), puños, camisa y botas (ver face-features §7).

## Cabeza o cara sola

- **Proporción:** escribe la vista frontal (ancho del cráneo contra el alto) y el perfil (cuánto adelanta la mandíbula o el hocico) antes de empezar.
- **Primarios:** medio cubo con 2 cortes verticales y 1 horizontal, suavizado hasta cápsula. Empuja hacia adelante el tercio inferior (4).
- **Secundarios:**
  - **Estilizado:** islas para nariz, cejas, orejas y boca o bigote (25).
  - **Va a animarse:** integrados. Inset para las cuencas de los ojos y la boca (20), con bucles concéntricos alrededor (12).
- **Polos (11):** en la sien y el costado del cráneo, nunca en la comisura ni en el párpado.
- **Validar:** cada rasgo en frente, perfil y 3/4 (28).

## Cuadrúpedo o criatura

- **Medida base:** el largo del torso. Las patas se expresan en esa unidad (perro ~0.6, caballo ~1.0, cartoon libre).
- **Primarios:** medio cubo alargado en Y (el eje del cuerpo). Cortes en Y para separar pecho, vientre y cadera.
- **Caras de salida (15):** bajo el pecho y bajo la cadera, separadas del centro con un corte (16).
- **Secundarios:**
  - **Patas:** 4 segmentos (hombro o cadera, codo o rodilla, muñeca o corvejón, pezuña), con la articulación trasera invertida.
  - **Cuello:** sale de la cara frontal superior, en diagonal hacia arriba.
  - **Cabeza:** extrusión del cuello más un hocico, que es la cara frontal de la cabeza con inset y extruida hacia adelante (20).
- **Cola:** sale de la cara trasera superior en 4–6 segmentos que se afinan (17, escala de tapa).
- **Bucles:** 3 por articulación de la pata. Bucles de soporte en las pezuñas (planas) y en la punta del hocico.

## Prop orgánico (hongo, tronco, bolsa, almohada, roca estilizada)

- **Medida base:** el diámetro principal.
- **Sección (18):** usa 8 lados si debe verse redondo (tronco, tallo). Parte de un cubo con 2 cortes por eje y suaviza, o de un cilindro de 8.
- **Formas:**
  - **Hongo:** el tallo es una extrusión hacia arriba en 3 segmentos (base ancha, cuello, unión). El sombrero sale de la tapa con inset hacia afuera y extrusión, más un bucle de soporte en el borde (7) para el canto.
  - **Tronco con ramas:** cada rama sale de una cara preparada del tamaño de su base (15), en 3–4 segmentos que se afinan. Polos en la unión, en la parte plana del tronco (11).
  - **Almohada o bolsa:** cubo con bucles de soporte cerca de las 4 aristas laterales (blando en el centro y canto en la costura). La costura es un bucle en el medio, escalado ×0.95 hacia adentro.
  - **Roca estilizada:** cubo con 1 corte por eje. Mueve vértices de forma irregular, sin suavizar todo. Soporte en algunas aristas para que haya planos marcados.
- **Base plana:** bucle de soporte cerca de la base (7) para que apoye en el suelo.

## Plantilla de plan (cópiala antes de modelar)

```
Modelo:            Estilo:            Uso: render | juego | impresión
Medida base:       Proporciones (en medidas base):
Primarios:
Secundarios:            (de qué cara sale cada uno, cuántos segmentos)
Terciarios:
Articulaciones (3 bucles c/u):
Soportes (dónde plano o con canto):
Islas vs integrados:
Presupuesto: caras base ≤      | evaluadas (Subsurf N) ≤
Vistas a revisar tras cada bloque: frente, perfil, 3/4
```
