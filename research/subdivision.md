# Investigación: subdivisión (ronda 1)
- Wikipedia, Catmull–Clark:
  - Vértice original: (F + 2R + (n−3)P)/n.
  - Punto de arista: (A + F + M + E)/4.
- Cálculo propio para un cubo de semilado 0.5:
  - Esquina tras 1 nivel: 5/18 por eje (~56 % del radio de la esquina).
  - En el límite: 0.25 por eje (50 %), según Stam.
- Polycount (polycount.com/discussion/221392): el ancho del soporte depende de la distancia de visualización. Más cerrado para render, más abierto para bakes. Mantener el espaciado regular.
- Blender 5.0: la subdivisión adaptativa ya no es experimental (release notes de Cycles 5.0).
- El crease se movió de MEdge a su propia capa (commit a8a454287a27).
- Faltan los números de soporte, segmentos de agujero y pinching. Se miden empíricamente en lab/.

# Ronda 2: reglas de practicantes (todo leído salvo que se indique)

## Agujeros en superficies curvas
- Los vértices del contorno del agujero deben caer sobre aristas que ya existen en la superficie. Fuente: [snippet] polycount comment 2765681.
- En un cilindro, cortar un agujero que subdivida limpio exige al menos ~10 lados. Borrar caras no basta. Fuente: blenderartists /t/making-clean-hole-in-side-of-cylinder/537649.
- Métodos que se discuten en ese hilo:
  - Boolean después del Subsurf: deja triángulos y artefactos de normales.
  - Aplicar el Subsurf y modelar el agujero encima: da el mejor resultado, pero se pierde el modificador.
  - Insertar un círculo, borrar las aristas que lo cruzan y rellenar.
  - Hacer snap del círculo a las aristas del cilindro.
- Agujeros cuadrados que se redondean: faltan soportes. Van 2 bucles pegados a los bordes de arriba y de abajo. Fuente: blenderartists 1234854.

## Terminar bucles de soporte
- Termínalos en zonas planas o escondidas. Si no se puede limpio, espacia más los bucles. Fuente: mayabeginner readthedocs L5.
- No los termines en dos triángulos en una esquina: deja "nasty corner pinching". Crea todos los bucles antes del inset. Fuente: blenderartists 548947.
- Un triángulo o un pentágono junto a un bucle de soporte deja una abolladura visible. Fuente: blendertutoring.com/blog/blender-subdivision-support-loops.

## Tapas de cilindro
Fuente: blenderartists 670063.
- Un fan de triángulos bajo Subsurf es un problema.
- Grid fill "subdivides nicely".
- Con un inset concéntrico antes de la tapa, el tipo de tapa ya casi no importa.

## Creases según OpenSubdiv
Fuentes: subdivision_surfaces.rst y mod_notes.rst.
- La sharpness va de 0 a 10. Con 0 no hay efecto; con 10 o más es completamente afilado.
- Conviene semi-sharp, porque un crease infinito, al desplazar, rompe la superficie.
- Valores por encima de 5 casi nunca hacen falta.
- Un crease es más barato que agregar bucles, pero su costo crece con la sharpness.
- En Blender el rango es 0–1. La equivalencia con 0–10 se mide en lab/ E3.
- Los creases no viajan bien a otros programas. Para bake o exportación, usa bucles. Fuente: tekriss, blenderartists 548947.
- Si vas a hacer crease, da al menos 2 vértices a cada esquina. Fuente: blenderartists 548947.

## Interpolación de bordes en OpenSubdiv
- NONE: no interpola; el borde queda como agujero.
- EDGE_ONLY: curva de borde suave.
- EDGE_AND_CORNER: suave y además respeta las esquinas de una sola cara.
- En Blender, `boundary_smooth` tiene dos opciones: ALL (por defecto) y PRESERVE_CORNERS.

## Sin verificar
- La tabla de Quality frente a crease (T76969).
