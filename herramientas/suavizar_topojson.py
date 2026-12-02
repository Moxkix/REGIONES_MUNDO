"""Suaviza los arcos de un TopoJSON (algoritmo de Chaikin) sin romper la topología.

Las capas que salen de una rejilla (relieve, altitud, Köppen, sistemas agrarios) tienen bordes en escalera.
Como en TopoJSON cada frontera entre dos polígonos es un único arco compartido, suavizar los arcos
(conservando sus extremos) redondea los bordes sin abrir huecos ni solapes entre polígonos vecinos.

Uso:
    python3 herramientas/suavizar_topojson.py entrada.json salida.json [iteraciones]

Después conviene volver a simplificar y cuantizar con mapshaper, por ejemplo:
    mapshaper salida.json -simplify 40% keep-shapes -o format=topojson quantization=1e5 capa.json
"""
import json
import sys


def decodificar(topo):
    t = topo.get("transform")
    arcos = []
    for arco in topo["arcs"]:
        if t:
            x = y = 0
            pts = []
            for dx, dy in arco:
                x += dx
                y += dy
                pts.append([x * t["scale"][0] + t["translate"][0], y * t["scale"][1] + t["translate"][1]])
        else:
            pts = [list(p[:2]) for p in arco]
        arcos.append(pts)
    return arcos


def chaikin(pts, n):
    for _ in range(n):
        if len(pts) < 3:
            return pts
        nuevo = [pts[0]]
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            nuevo.append([0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1])
            nuevo.append([0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1])
        nuevo.append(pts[-1])
        pts = nuevo
    return pts


def main(entrada, salida, n=2):
    topo = json.load(open(entrada, encoding="utf-8"))
    arcos = [[[round(x, 5), round(y, 5)] for x, y in chaikin(a, n)] for a in decodificar(topo)]
    topo["arcs"] = arcos
    topo.pop("transform", None)
    topo.pop("bbox", None)
    json.dump(topo, open(salida, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(entrada, "->", salida, sum(len(a) for a in arcos), "vértices")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2)
