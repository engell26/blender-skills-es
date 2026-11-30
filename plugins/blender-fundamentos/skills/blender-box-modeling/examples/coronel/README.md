# Referencias del personaje base (G. Coronel, "¿Cómo hacer un personaje 3D?", 20:01-20:20)
Máscaras blanco/negro ya limpias (sin overlays, rejilla ni cámara del presentador), ortográficas salvo ref_34.
- `ref_front.png` (680x490): frames 20:10.5 (arriba) + 20:01.5 (piernas) unidos a igual zoom y espejados (simétrico); umbral original gris>90.
- `ref_side.png` (340x592): derecha ortográfica 20:03.5; se tapó el soporte tras la cadera, el cursor 3D y el cabezal, y se rellenó el brazo visto de punta.
- `ref_34.png` (1280x720): perspectiva 20:20 (mismo estado del modelo); cámara equivalente: distancia 0.9*tamaño, azimut 40°, elevación 25°.
- Comparar (sin recorte): `compare_ref.py --ref ref_front.png --view front --ref-threshold 128 --align bbox`; `--ref ref_side.png --view right --ref-threshold 128 --align centroid --ignore-rows 0.75,0.80` (cuello: la ref tiene el recuadro de selección). Usa `--levels viewport --shading flat` (etapa del video).
- Reproducir: `blender -b --factory-startup -P ../../scripts/build_base_character.py -- --stage blockout --save out.blend`.
- `ref_final_front.png` (1280x720): frente ortográfico del modelo final (25:35), limpiado con `clean_ref.py frame.png --out ref_final_front.png --threshold 75 --bbox 200,95,920,620 --mask-rect "200,95,330,110" --mirror left --close 5 --open 3 --fill-holes`. Cámara igualada del frame: `--camera ortho --azimuth 0 --elevation 0 --center 0.321,0,0.963 --ortho-scale 5.203 --res 1280x720`. Se reproduce con `scripts/build_final_character.py` (IoU frontal 0.916).

**Las máscaras PNG no van en el repositorio público** porque derivan de fotogramas del video. Para regenerarlas, captura los fotogramas indicados de https://www.youtube.com/watch?v=eFowqayoSKc y límpialos con `scripts/clean_ref.py`, usando los parámetros de arriba.
