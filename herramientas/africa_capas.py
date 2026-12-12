"""Genera las capas temáticas de África (capítulo 6).

Uso:
    python3 herramientas/africa_capas.py paises_africa.geojson earth-topography-10arcmin.nc k_af.geojson \
        ne_10m_geography_regions_polys.geojson ne_50m_rivers_lake_centerlines.geojson carpeta_temporal

- paises_africa.geojson   países de la región (Natural Earth 50m, con el código de herramientas/paises.py en "id").
- earth-topography-10arcmin.nc  rejilla mundial de altitudes de 10' (ETOPO1 de la NOAA remuestreado por el proyecto
                          Fatiando a Terra: https://github.com/fatiando-data/earth-topography-10arcmin, dominio público).
- k_af.geojson            Köppen de la región (herramientas/koppen_region.py, --bbox -26 -36 64 38 --factor 8).
- ne_10m_geography_regions_polys.geojson  regiones físicas con nombre de Natural Earth.
- ne_50m_rivers_lake_centerlines.geojson  ríos de Natural Earth (para el regadío del Nilo y del Senegal).

Escribe en la carpeta temporal:
- relieve.geojson     grandes unidades de relieve del apartado 1.2 y de la figura 6.1 del manual: Tierras Altas y Tierras
                      Bajas (separadas por la línea de la figura), cuencas, macizos del zócalo, mesetas basálticas, fosas del
                      Rift, cordillera alpina del Atlas, cordillera herciniana del Cabo y llanuras costeras. Esquema propio.
- altitud.geojson     pisos de altitud.
- vegetacion.geojson  formaciones vegetales (figura 6.7) deducidas del clima de Köppen y de la altitud. Esquema propio.
- agro.geojson        regiones agrarias (figura 6.10 y apartado 4.1) deducidas del clima, la altitud y la posición.
- puntos.json         picos y volcanes, ciudades, rótulos, regiones industriales y recursos (figura 6.11, apartados 5 y 6).
- lineas.json         ramas del Rift, línea Camerún-Tibesti y límite entre Tierras Altas y Bajas (se copian en config.json).

Para rehacer solo los puntos y las líneas:
    python3 herramientas/africa_capas.py --puntos carpeta_temporal
"""
import json
import os
import sys

import numpy as np
import xarray as xr
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

O, S, E, N = -26.0, -36.0, 64.0, 38.0
PASO = 1 / 6

# ---------------------------------------------------------------- relieve
CATEGORIAS = ["", "mesetas", "macizos", "altas", "cuencas", "basalto", "rift", "cabo", "atlas", "llanuras"]
NOMBRES = {
    "mesetas": "Tierras Bajas: mesetas y plataformas sobre el zócalo",
    "macizos": "Tierras Bajas: macizos del zócalo",
    "altas": "Tierras Altas: mesetas del zócalo levantado",
    "cuencas": "Cuencas o cubetas sedimentarias",
    "basalto": "Mesetas basálticas y grandes volcanes",
    "rift": "Fosas tectónicas del Rift Valley",
    "cabo": "Cordillera herciniana del Cabo",
    "atlas": "Cordillera alpina del Atlas",
    "llanuras": "Llanuras costeras, deltas y depresiones (menos de 150 m)",
}
# Regiones de Natural Earth -> (categoría, rótulo, prioridad, condición de altitud). Se pintan de menor a mayor prioridad.
UNIDADES = {
    # Tierras Bajas: mesetas sedimentarias del Sahara
    "Plat. du Tademaït": ("mesetas", "Meseta de Tademait", 1, None), "Libyan Plateau": ("mesetas", "Meseta de Libia (Marmárica)", 1, None),
    "Hamada du Drâa": ("mesetas", "Hamada del Draa", 1, None), "Hamada de Tinrhert": ("mesetas", "Hamada de Tinrhert", 1, None),
    "Jabal al Abyad Plateau": ("mesetas", "Meseta de Jabal al Abyad", 1, None), "Jilf al Kabir Plateau": ("mesetas", "Meseta de Gilf Kebir", 1, None),
    "Tagant": ("mesetas", "Meseta de Tagant", 1, None),
    # Tierras Bajas: macizos del zócalo
    "AHAGGAR MTS.": ("macizos", "Macizo del Ahaggar (Hoggar)", 3, None), "TIBESTI MTS.": ("macizos", "Macizo del Tibesti", 3, None),
    "AÏR MTS.": ("macizos", "Macizo del Aïr", 3, None), "Ennedi Plat.": ("macizos", "Macizo del Ennedi", 3, None),
    "Marrah Mts.": ("macizos", "Macizo de Darfur (Jebel Marra)", 3, None), "Tassili oua-n-Ahaggar": ("macizos", "Tassili del Ahaggar", 2, None),
    "Tassili-n-Ajjer": ("macizos", "Tassili n'Ajjer", 2, None), "Jabal bin Ghunaymah": ("macizos", "Montes Ben Ghnema", 2, None),
    "Adamawa Plateau": ("macizos", "Macizo de Adamaua", 3, None), "Jos Plateau": ("macizos", "Meseta de Jos", 3, None),
    "Mbang Mts.": ("macizos", "Montes Mbang", 3, None), "Fouta Djallon": ("macizos", "Macizo de Futa Yallon", 3, None),
    "Guinea Highlands": ("macizos", "Macizo de Guinea", 3, None), "Loma Mts.": ("macizos", "Montes Loma", 3, None),
    "CRYSTAL MOUNTAINS": ("macizos", "Montes de Cristal", 3, None), "Chaîne des Mongos": ("macizos", "Montes Bongos", 3, None),
    # Tierras Altas
    "KATANGA PLATEAU": ("altas", "Meseta de Katanga (Shaba)", 2, None), "Bié Plateau": ("altas", "Meseta de Bié", 3, None),
    "Huíla Plateau": ("altas", "Meseta de Huíla", 3, None), "Khomas Highland": ("altas", "Macizo de Khomas", 3, None),
    "MITUMBA MTS.": ("altas", "Montes Mitumba", 3, None), "Muchinga Mts.": ("altas", "Montes Muchinga", 3, None),
    "Inyanga Mts.": ("altas", "Montes Inyanga", 3, None), "Witwatersrand": ("altas", "Witwatersrand (Highveld)", 3, None),
    "Groot Karasberge": ("altas", "Montes Karas", 3, None), "Great Karroo": ("altas", "Gran Karoo", 2, None),
    "Northern Karroo": ("altas", "Alto Karoo", 2, None), "Masai Steppe": ("altas", "Estepa masái", 2, None),
    "Serengeti Plains": ("altas", "Llanuras del Serengeti", 2, None), "Iwembere Steppe": ("altas", "Meseta de Unyamwezi", 2, None),
    "Ahmar Mts.": ("altas", "Montes Ahmar", 3, None), "Ogo Mts.": ("altas", "Montes Ogo (Somalilandia)", 3, None),
    "Ruwenzori Range": ("altas", "Macizo del Ruwenzori", 5, None), "Lebombo Mts.": ("altas", "Montes Lebombo", 3, None),
    # Cuencas
    "CONGO BASIN": ("cuencas", "Cuenca del Congo (Zaire)", 4, None), "KALAHARI DESERT": ("cuencas", "Cuenca del Kalahari", 4, None),
    "Makgadikgadi Pan": ("cuencas", "Salares de Makgadikgadi", 5, None), "Etosha Pan": ("cuencas", "Salar de Etosha", 5, None),
    "SUDD": ("cuencas", "Cuenca del Sudán (Sudd)", 4, None), "El Gezira": ("cuencas", "Cuenca del Sudán (Gezira)", 4, None),
    "Bodélé Depression": ("cuencas", "Cuenca del Chad (depresión de Bodélé)", 4, None), "Aoukâr": ("cuencas", "Cuenca de Taudeni (Aukar)", 4, None),
    "El Djouf": ("cuencas", "Cuenca de Taudeni (El Djouf)", 4, None),
    # Mesetas basálticas (solo por encima de la altitud indicada)
    "ETHIOPIAN HIGHLANDS": ("basalto", "Meseta basáltica de Etiopía", 6, 1500), "DRAKENSBERG": ("basalto", "Drakensberg y meseta de Lesoto", 6, 1800),
    "Al Harüj al Aswad": ("basalto", "Campo volcánico de Haruj", 6, None),
    # Cordilleras
    "ATLAS MOUNTAINS": ("atlas", "Atlas", 7, None), "ATLAS SAHARIEN": ("atlas", "Atlas sahariano", 7, None),
    "HAUT ATLAS": ("atlas", "Alto Atlas", 8, None), "Anti Atlas": ("atlas", "Antiatlas", 8, None),
    "Atlas Tellien": ("atlas", "Atlas telliano", 8, None), "Er Rif": ("atlas", "Rif", 8, None), "Moyen Atlas": ("atlas", "Atlas Medio", 8, None),
}
# Unidades trazadas a mano (lon, lat), recortadas por altitud cuando se indica: (categoría, rótulo, prioridad, altitud máx., polígono)
A_MANO = [
    ("cuencas", "Cuenca del Chad", 4, 500, [(12.0, 9.5), (16.0, 9.0), (20.0, 10.5), (21.0, 14.0), (19.5, 18.5), (15.0, 19.0), (12.0, 16.5), (11.0, 12.5)]),
    ("cuencas", "Cuenca del Níger (delta interior)", 4, 350, [(-7.0, 12.8), (-3.0, 12.6), (0.5, 14.5), (1.5, 16.8), (-1.5, 17.6), (-5.5, 16.6), (-7.2, 14.5)]),
    ("cuencas", "Cuenca del Sudán", 4, 600, [(26.5, 6.0), (31.0, 5.5), (34.0, 8.5), (34.5, 13.5), (33.5, 16.0), (30.5, 16.0), (27.5, 12.5), (26.0, 9.0)]),
    ("cuencas", "Cuenca del lago Victoria", 4, 1300, [(30.8, -3.6), (34.8, -3.6), (35.3, -0.5), (34.3, 1.6), (31.6, 1.6), (30.6, -0.8)]),
    ("cuencas", "Cuenca del Kalahari", 4, 1250, [(17.5, -28.0), (22.0, -28.5), (26.0, -26.0), (27.0, -21.0), (25.5, -17.0), (21.0, -16.0), (18.5, -18.5), (17.0, -23.0)]),
    ("cabo", "Cordillera del Cabo", 7, None, [(18.0, -31.8), (19.3, -32.1), (20.2, -33.0), (22.5, -33.1), (24.5, -33.2), (26.3, -33.2), (26.4, -33.8),
                                               (24.0, -34.15), (21.5, -34.4), (20.0, -34.7), (18.8, -34.4), (18.2, -33.9), (17.9, -32.8)]),
    ("basalto", "Monte Camerún", 6, None, [(8.95, 3.95), (9.45, 3.95), (9.45, 4.45), (8.95, 4.45)]),
    ("basalto", "Volcanes de Kenia y Tanzania (Kenia, Kilimanjaro, Elgon)", 6, None,
     [(36.4, -0.9), (37.8, -0.9), (37.8, 0.6), (36.4, 0.6)]),
    ("basalto", "Volcanes de Kenia y Tanzania (Kenia, Kilimanjaro, Elgon)", 6, None, [(36.6, -3.5), (37.65, -3.5), (37.65, -2.85), (36.6, -2.85)]),
    ("basalto", "Volcanes de Kenia y Tanzania (Kenia, Kilimanjaro, Elgon)", 6, None, [(34.2, 0.8), (34.9, 0.8), (34.9, 1.45), (34.2, 1.45)]),
    ("basalto", "Volcanes Virunga", 6, None, [(29.15, -1.65), (29.9, -1.65), (29.9, -1.25), (29.15, -1.25)]),
]
# Límite entre las Tierras Altas y las Tierras Bajas, según la figura 6.1 (trazado esquemático)
LIMITE = [(9.5, -12.0), (13.2, -10.0), (18.5, -7.0), (24.5, -2.0), (28.5, 2.5), (32.0, 7.5), (35.5, 13.0), (38.8, 18.5)]
RIFT_POLIS = ["GREAT RIFT VALLEY"]
SIERRAS = {"ATLAS MOUNTAINS", "ATLAS SAHARIEN", "HAUT ATLAS", "Anti Atlas", "Atlas Tellien", "Er Rif", "Moyen Atlas"}

PISOS = [(200, "alt1", "Menos de 200 m"), (500, "alt2", "200-500 m"), (1000, "alt3", "500-1.000 m"),
         (1500, "alt4", "1.000-1.500 m"), (2500, "alt5", "1.500-2.500 m"), (99999, "alt6", "Más de 2.500 m")]

PICOS = [  # nombre, lon, lat, altitud, tipo (v = volcán)
    ("Kilimanjaro (Kibo)", 37.355, -3.076, 5895, "v"), ("Monte Kenia (Batian)", 37.307, -0.152, 5199, "v"),
    ("Ruwenzori (pico Margherita)", 29.872, 0.386, 5109, ""), ("Meru", 36.75, -3.25, 4565, "v"),
    ("Ras Dashen (meseta de Etiopía)", 38.37, 13.24, 4550, ""), ("Karisimbi (Virunga)", 29.45, -1.51, 4507, "v"),
    ("Elgon", 34.52, 1.13, 4321, "v"), ("Toubkal (Alto Atlas)", -7.915, 31.06, 4167, ""), ("Monte Camerún", 9.17, 4.20, 4040, "v"),
    ("Thabana Ntlenyana (Drakensberg)", 29.27, -29.47, 3482, ""), ("Nyiragongo", 29.25, -1.52, 3470, "v"),
    ("Emi Koussi (Tibesti)", 18.54, 19.79, 3415, "v"), ("Jebel Marra (Darfur)", 24.27, 12.95, 3042, "v"),
    ("Sapitwa (Mulanje)", 35.59, -15.95, 3002, ""), ("Ol Doinyo Lengai", 35.91, -2.76, 2962, "v"), ("Tahat (Ahaggar)", 5.53, 23.29, 2908, ""),
    ("Maromokotro (Tsaratanana)", 48.98, -14.01, 2876, ""), ("Fogo (Cabo Verde)", -24.35, 14.95, 2829, "v"),
    ("Tsiafajavona (Ankaratra)", 47.25, -19.35, 2643, "v"), ("Moco (Angola)", 15.17, -12.46, 2620, ""), ("Brandberg (Namibia)", 14.53, -21.15, 2573, ""),
    ("Karthala (Comoras)", 43.36, -11.75, 2361, "v"), ("Chélia (Aurès)", 6.43, 35.32, 2328, ""), ("Bintumani (Loma)", -10.99, 9.17, 1945, ""),
    ("Nimba", -8.48, 7.6, 1752, ""), ("Erta Ale (Afar)", 40.67, 13.6, 613, "v"),
]
CIUDADES = [  # nombre, lon, lat, capital
    ("Rabat", -6.84, 34.02, 1), ("Casablanca", -7.59, 33.57, 0), ("Fez", -5.00, 34.03, 0), ("Marrakech", -7.99, 31.63, 0),
    ("Tánger", -5.81, 35.76, 0), ("Argel", 3.06, 36.75, 1), ("Orán", -0.64, 35.70, 0), ("Constantina", 6.61, 36.37, 0),
    ("Túnez", 10.18, 36.81, 1), ("Sfax", 10.76, 34.74, 0), ("Trípoli", 13.19, 32.89, 1), ("Bengasi", 20.07, 32.12, 0),
    ("El Cairo", 31.24, 30.04, 1), ("Alejandría", 29.92, 31.20, 0), ("Asuán", 32.90, 24.09, 0), ("Jartum", 32.53, 15.50, 1),
    ("Port Sudán", 37.22, 19.62, 0), ("El Aaiún", -13.20, 27.15, 0), ("Nuakchot", -15.98, 18.09, 1),
    ("Dakar", -17.45, 14.69, 1), ("Banjul", -16.58, 13.45, 1), ("Bisáu", -15.60, 11.86, 1), ("Conakri", -13.68, 9.64, 1),
    ("Freetown", -13.23, 8.48, 1), ("Monrovia", -10.80, 6.30, 1), ("Abiyán", -4.01, 5.36, 0), ("Yamusukro", -5.28, 6.82, 1),
    ("Accra", -0.19, 5.60, 1), ("Kumasi", -1.62, 6.69, 0), ("Lomé", 1.23, 6.13, 1), ("Porto Novo", 2.63, 6.50, 1),
    ("Cotonú", 2.43, 6.37, 0), ("Lagos", 3.38, 6.52, 0), ("Ibadán", 3.90, 7.38, 0), ("Abuya", 7.49, 9.06, 1), ("Kano", 8.52, 12.00, 0),
    ("Port Harcourt", 7.01, 4.82, 0), ("Bamako", -8.00, 12.64, 1), ("Tombuctú", -3.00, 16.77, 0), ("Uagadugú", -1.53, 12.37, 1),
    ("Niamey", 2.11, 13.51, 1), ("Praia", -23.51, 14.93, 1),
    ("Yamena", 15.04, 12.13, 1), ("Yaundé", 11.50, 3.85, 1), ("Duala", 9.70, 4.05, 0), ("Malabo", 8.78, 3.75, 1),
    ("Libreville", 9.45, 0.39, 1), ("Santo Tomé", 6.73, 0.34, 1), ("Bangui", 18.56, 4.39, 1), ("Brazzaville", 15.27, -4.27, 1),
    ("Kinsasa", 15.31, -4.32, 1), ("Lubumbashi", 27.48, -11.66, 0), ("Kisangani", 25.19, 0.52, 0), ("Luanda", 13.23, -8.84, 1),
    ("Asmara", 38.93, 15.32, 1), ("Adís Abeba", 38.75, 9.03, 1), ("Yibuti", 43.15, 11.59, 1), ("Mogadiscio", 45.34, 2.05, 1),
    ("Hargeisa", 44.06, 9.56, 0), ("Yuba", 31.58, 4.85, 1), ("Kampala", 32.58, 0.35, 1), ("Nairobi", 36.82, -1.29, 1),
    ("Mombasa", 39.67, -4.04, 0), ("Kigali", 30.06, -1.95, 1), ("Gitega", 29.92, -3.43, 1), ("Buyumbura", 29.36, -3.38, 0),
    ("Dodoma", 35.74, -6.17, 1), ("Dar es Salaam", 39.28, -6.79, 0), ("Lusaka", 28.32, -15.39, 1), ("Kitwe", 28.21, -12.80, 0),
    ("Lilongüe", 33.79, -13.96, 1), ("Harare", 31.05, -17.83, 1), ("Bulawayo", 28.58, -20.15, 0), ("Maputo", 32.57, -25.97, 1),
    ("Beira", 34.84, -19.84, 0), ("Antananarivo", 47.52, -18.88, 1), ("Moroni", 43.26, -11.70, 1), ("Victoria", 55.45, -4.62, 1),
    ("Port Louis", 57.50, -20.16, 1), ("Windhoek", 17.08, -22.56, 1), ("Gaborone", 25.91, -24.65, 1), ("Pretoria", 28.19, -25.75, 1),
    ("Johannesburgo", 28.05, -26.20, 0), ("Ciudad del Cabo", 18.42, -33.92, 0), ("Durban", 31.03, -29.86, 0),
    ("Gqeberha (Port Elizabeth)", 25.60, -33.96, 0), ("Maseru", 27.48, -29.31, 1), ("Mbabane", 31.13, -26.31, 1),
    ("Bloemfontein", 26.21, -29.09, 0),
]
CUENCAS = [  # rótulos de cuencas, mesetas, desiertos y depresiones
    ("Cuenca del Congo (Zaire)", 21.5, -1.0), ("Cuenca del Chad", 16.6, 14.6), ("Cuenca del Níger", -3.6, 15.3),
    ("Cuenca del Sudán", 30.0, 9.5), ("Cuenca del Kalahari", 22.0, -22.5), ("Cuenca de Taudeni", -5.5, 21.3),
    ("Sahara", 6.0, 27.5), ("Desierto de Libia", 25.5, 24.5), ("Sahel", 0.5, 16.3), ("Desierto del Namib", 14.6, -24.8),
    ("Macizo del Ahaggar", 5.6, 24.4), ("Tibesti", 18.2, 21.0), ("Meseta de Etiopía", 38.6, 9.2), ("Altas mesetas y chotts", 1.5, 34.4),
    ("Highveld", 28.0, -26.9), ("Karoo", 22.0, -32.1), ("Meseta de Katanga", 26.4, -10.2), ("Futa Yallon", -12.2, 11.3),
    ("Macizo de Adamaua", 13.2, 7.0), ("Meseta de Bié", 16.8, -12.2), ("Mesetas de Madagascar", 46.9, -20.2),
    ("Meseta oriental africana", 35.0, -6.2), ("Delta del Nilo", 31.0, 31.0), ("Delta del Níger", 6.0, 4.6),
    ("Depresión de Qattara (−133 m)", 27.3, 29.6), ("Afar (lago Assal, −155 m)", 41.6, 11.9), ("Valle del Rift", 36.3, 1.6),
]
INDUSTRIA = [  # nombre, lon, lat, tipo, nota
    ("Casablanca-Rabat-Kenitra", -7.0, 33.9, "costa", "Primera región industrial del Magreb: alimentaria, textil, química de los fosfatos, cemento y automóvil (Stellantis en Kenitra desde 2019)."),
    ("Argel-Orán (Arzew)", 1.0, 36.0, "costa", "Industria pesada ligada a los hidrocarburos: refino, petroquímica y licuefacción de gas en Arzew y Skikda; mecánica y cemento."),
    ("Túnez-Sfax-Sousse", 10.4, 35.6, "costa", "Textil y confección, mecánica y química de los fosfatos de Gafsa (Sfax, Gabès)."),
    ("Alejandría", 29.92, 31.2, "costa", "Primer puerto de Egipto: refino, petroquímica, textil del algodón y alimentaria."),
    ("El Cairo-Helwan", 31.3, 29.9, "capital", "La mayor aglomeración industrial de África del Norte: siderurgia de Helwan, textil, automóvil, alimentaria y química."),
    ("Dakar", -17.4, 14.75, "costa", "Puerto y capital: aceite de cacahuete, conservas, química de los fosfatos y cemento."),
    ("Abiyán", -4.0, 5.3, "costa", "Primer centro industrial del África occidental francófona: transformación del cacao y del café, refino y alimentaria."),
    ("Accra-Tema", 0.0, 5.65, "hidro", "Puerto de Tema y fundición de aluminio (VALCO), creada en los años sesenta con la energía de la presa de Akosombo, en el Volta."),
    ("Lagos", 3.4, 6.5, "costa", "Primera concentración industrial de África occidental: alimentaria, textil, cemento, química, montaje de vehículos."),
    ("Port Harcourt-Warri", 6.4, 5.0, "mineria", "Refino y petroquímica del delta del Níger, la gran región petrolera de Nigeria."),
    ("Duala-Edéa", 10.0, 3.9, "hidro", "Puerto de Duala; en Edéa, junto a la presa del Sanaga, una fundición de aluminio (manual, 6.2.2)."),
    ("Luanda", 13.25, -8.85, "costa", "Refino, cemento, alimentaria y bebidas, financiados con la renta del petróleo."),
    ("Kinsasa", 15.3, -4.35, "capital", "Capital de la RDC: alimentaria, textil, bienes de consumo, química y madera (manual, 6.2.2)."),
    ("Katanga (Lubumbashi-Likasi-Kolwezi)", 26.6, -11.0, "mineria", "Antigua región de Shaba: fundición y refino de cobre y cobalto, química, alimentaria y confección para la población minera."),
    ("Copperbelt (Kitwe-Ndola-Chingola)", 28.2, -12.8, "mineria", "Cinturón del cobre de Zambia: refino de cobre, química y metalurgia."),
    ("Gauteng (Johannesburgo-Pretoria-Witwatersrand)", 28.1, -26.0, "mineria", "La primera región industrial de África: nació del oro del Witwatersrand y hoy reúne siderurgia, mecánica, automóvil, química y armamento."),
    ("Sasolburg-Secunda", 28.6, -26.4, "mineria", "Combustibles líquidos y química a partir del carbón (Sasol), con la técnica Fischer-Tropsch."),
    ("Durban-Pietermaritzburg", 30.9, -29.8, "costa", "Primer puerto de África austral: química, refino, automóvil (Toyota), papel y alimentaria."),
    ("Gqeberha-East London", 26.5, -33.5, "costa", "Automóvil (Volkswagen, Mercedes-Benz, Isuzu), neumáticos y componentes."),
    ("Ciudad del Cabo", 18.6, -33.95, "costa", "Alimentaria, vino, textil y confección, refino y astilleros."),
    ("Harare-Bulawayo", 30.0, -18.8, "capital", "Zimbabue: alimentaria, textil, metalurgia del ferrocromo y del níquel."),
    ("Nairobi", 36.85, -1.3, "capital", "Capital de Kenia: alimentaria, bebidas, textil, química, montaje de vehículos y servicios."),
    ("Mombasa", 39.65, -4.05, "costa", "Puerto de la línea férrea Mombasa-Kampala: refino, cemento y alimentaria."),
    ("Dar es Salaam", 39.25, -6.85, "costa", "Puerto de Tanzania y salida del cobre de Zambia por el ferrocarril TAZARA: alimentaria, cemento, textil."),
    ("Jinja", 33.2, 0.43, "hidro", "Segunda ciudad de Uganda en el manual y su centro industrial, junto a la presa de Owen Falls (hoy Nalubaale), en la salida del Nilo del lago Victoria."),
    ("Adís Abeba", 38.75, 9.0, "capital", "Capital de Etiopía: alimentaria, cuero, textil y cemento."),
    ("Jartum", 32.55, 15.6, "capital", "Alimentaria, textil del algodón de la Gezira y refino."),
    ("Kano", 8.5, 12.0, "capital", "Ciudad comercial del norte de Nigeria: cuero, textil y alimentaria (cacahuete)."),
    ("Uagadugú", -1.5, 12.35, "capital", "Capital de Burkina Faso: alimentaria, textil y bienes de consumo para un mercado pequeño."),
    ("Maputo (Mozal)", 32.45, -25.9, "costa", "Puerto de Mozambique; fundición de aluminio Mozal, abierta en 2000 con electricidad de Sudáfrica y de Cahora Bassa."),
    ("Tánger Med", -5.5, 35.85, "nuevos", "Puerto y zonas francas abiertos en 2007; fábrica de Renault desde 2012. Hoy Marruecos es el primer fabricante de automóviles de África."),
    ("Lekki (Lagos)", 3.95, 6.45, "nuevos", "Zona franca con la refinería de Dangote, la mayor de África (650.000 barriles diarios), que empezó a producir en 2024."),
    ("Hawassa", 38.48, 7.05, "nuevos", "Parque industrial textil abierto en 2016, el mayor de los que Etiopía creó para atraer la confección para la exportación."),
]
RECURSOS = [  # nombre, lon, lat, tipo, nota
    ("Delta del Níger", 6.4, 4.7, "petroleo", "Primera región petrolera de África subsahariana (Nigeria, miembro de la OPEP)."),
    ("Hassi Messaoud", 6.07, 31.68, "petroleo", "El mayor yacimiento de petróleo de Argelia, descubierto en 1956."),
    ("Cuenca de Sirte (Libia)", 19.5, 29.0, "petroleo", "Concentra la mayor parte del petróleo de Libia, el país con más reservas de África."),
    ("Cabinda y aguas profundas de Angola", 12.0, -6.5, "petroleo", "Angola fue segundo productor de África; dejó la OPEP en 2024."),
    ("Port-Gentil (Gabón)", 8.8, -0.9, "petroleo", "Petróleo marino de Gabón (manual, 5.2)."),
    ("Golfo de Suez", 33.0, 28.5, "petroleo", "Petróleo de Egipto en el golfo de Suez y el desierto occidental."),
    ("Heglig y Melut (Sudán y Sudán del Sur)", 30.5, 10.0, "petroleo", "Desde 2011 casi todo el petróleo queda en Sudán del Sur, que lo exporta por el oleoducto de Port Sudán."),
    ("Golfo de Guinea (Guinea Ecuatorial)", 8.4, 3.8, "petroleo", "Petróleo marino frente a Bioko."),
    ("Jubilee (Ghana)", -2.9, 4.6, "petroleo", "Yacimiento marino en producción desde 2010."),
    ("Doba (Chad)", 16.8, 8.6, "petroleo", "Petróleo exportado por el oleoducto Chad-Camerún desde 2003."),
    ("Lago Alberto (Uganda)", 31.0, 1.9, "petroleo", "Yacimientos descubiertos en 2006; la producción depende del oleoducto EACOP hasta Tanga."),
    ("Hassi R'Mel", 3.25, 32.9, "gas", "El mayor yacimiento de gas de Argelia, primer productor africano de gas natural (manual, 5.2)."),
    ("Zohr (Egipto)", 31.9, 32.3, "gas", "Gran yacimiento marino descubierto en 2015."),
    ("Rovuma (Cabo Delgado)", 40.6, -10.6, "gas", "Grandes reservas de gas frente a Mozambique; la planta de licuefacción en tierra se paralizó en 2021 por la insurgencia."),
    ("Greater Tortue (Mauritania-Senegal)", -17.0, 16.0, "gas", "Gas marino compartido; exportó su primer cargamento de gas licuado en 2025."),
    ("Mpumalanga (Witbank-Secunda)", 29.3, -26.0, "carbon", "Primera cuenca hullera de África; alimenta las centrales térmicas de Eskom y la química de Sasol."),
    ("Waterberg", 27.6, -23.7, "carbon", "Grandes reservas de carbón de Sudáfrica."),
    ("Hwange (Zimbabue)", 26.5, -18.4, "carbon", "Carbón de Zimbabue (manual, 5.2)."), ("Moatize (Mozambique)", 33.7, -16.1, "carbon", "Carbón de coque exportado por Nacala y Beira."),
    ("Morupule (Botsuana)", 26.9, -22.5, "carbon", "Carbón de Botsuana (manual, 5.2)."),
    ("Simandou (Guinea)", -8.9, 8.6, "hierro", "Uno de los mayores yacimientos de hierro del mundo; empezó a exportar en noviembre de 2025."),
    ("Zuérate (Mauritania)", -12.5, 22.7, "hierro", "Hierro exportado por el tren minero hasta Nuadibú."),
    ("Sishen-Kolomela (Sudáfrica)", 23.0, -27.7, "hierro", "Primeras minas de hierro de África."),
    ("Nimba (Liberia y Guinea)", -8.5, 7.6, "hierro", "Hierro ligado a los macizos antiguos (manual, 5.1)."),
    ("Copperbelt (Zambia)", 28.0, -12.6, "cobre", "Cinturón del cobre de Zambia."),
    ("Katanga (Kolwezi, Tenke, Kamoa-Kakula)", 25.6, -10.8, "cobre", "Cobre y cobalto: la RDC produce hoy unas tres cuartas partes del cobalto mundial."),
    ("Phalaborwa", 31.1, -23.95, "cobre", "Cobre, fosfatos y vermiculita de Sudáfrica."),
    ("Witwatersrand", 27.0, -26.3, "oro", "La mayor cuenca aurífera de la historia; Sudáfrica fue el primer productor mundial hasta 2006."),
    ("Obuasi-Tarkwa (Ghana)", -1.9, 5.8, "oro", "Ghana es hoy el primer productor de oro de África."),
    ("Sadiola-Loulo (Malí)", -11.3, 13.6, "oro", "Oro del oeste de Malí."), ("Geita (Tanzania)", 32.2, -2.9, "oro", "Oro del lago Victoria."),
    ("Jwaneng y Orapa (Botsuana)", 24.9, -23.0, "diamantes", "Botsuana es el primer productor de diamantes por valor."),
    ("Mbuji-Mayi (RDC)", 23.6, -6.1, "diamantes", "Diamantes industriales del Kasai."), ("Catoca (Angola)", 20.3, -9.4, "diamantes", "Una de las mayores minas de diamantes a cielo abierto."),
    ("Kimberley", 24.8, -28.7, "diamantes", "Origen de la minería del diamante en el siglo XIX."), ("Costa de Namibia (Oranjemund)", 16.4, -28.5, "diamantes", "Diamantes marinos."),
    ("Koidu (Sierra Leona)", -10.97, 8.64, "diamantes", "Diamantes de Sierra Leona."),
    ("Bushveld (Rustenburg)", 27.3, -25.2, "otros", "Platino, paladio, cromo y vanadio: Sudáfrica da la mayor parte del platino del mundo."),
    ("Gran Dique (Zimbabue)", 30.5, -18.5, "otros", "Platino y cromo."), ("Moanda (Gabón)", 13.2, -1.6, "otros", "Manganeso de Gabón (manual, 6.2.2)."),
    ("Campo de manganeso del Kalahari", 22.9, -27.2, "otros", "Manganeso: Sudáfrica es el primer productor mundial."),
    ("Arlit (Níger)", 7.37, 18.75, "otros", "Uranio de Níger (manual, 3.4.1 y 5.2), nacionalizado por la junta militar en 2025."),
    ("Rössing y Husab (Namibia)", 15.05, -22.48, "otros", "Uranio de Namibia."), ("Boké (Guinea)", -14.3, 10.9, "otros", "Bauxita: Guinea es hoy el primer exportador mundial."),
    ("Khouribga (Marruecos)", -6.9, 32.9, "otros", "Fosfatos: Marruecos tiene la mayor parte de las reservas mundiales."),
    ("Bou Craa (Sáhara Occidental)", -12.9, 26.3, "otros", "Fosfatos del Sáhara Occidental."), ("Gafsa (Túnez)", 8.8, 34.4, "otros", "Fosfatos de Túnez."),
    ("Kivu (coltán y estaño)", 28.9, -2.4, "otros", "Coltán, estaño y oro, en el centro de los conflictos del este de la RDC."),
]
LINEAS = [
    {"nombre": "Rift Valley: rama oriental", "estilo": "falla", "leyenda": "Ejes de las fosas del Rift Valley",
     "nota": "Del Afar y la fosa etíope al lago Turkana, la fosa de Kenia y el norte de Tanzania (apartado 1.2.2).",
     "coords": [[41.8, 11.6], [40.2, 9.3], [38.6, 7.5], [37.8, 6.0], [36.4, 4.3], [36.0, 2.5], [36.1, 0.5], [36.4, -1.0], [35.9, -2.4], [35.8, -4.0], [35.4, -6.0]]},
    {"nombre": "Rift Valley: rama occidental", "estilo": "falla", "leyenda": "Ejes de las fosas del Rift Valley",
     "nota": "Lagos Alberto, Eduardo, Kivu, Tanganica y Malaui (apartado 1.2.2).",
     "coords": [[31.2, 2.2], [30.0, 0.3], [29.4, -1.0], [29.1, -2.4], [29.3, -4.0], [29.7, -6.0], [30.6, -7.8], [32.2, -8.8], [33.6, -9.6], [34.3, -11.5], [34.6, -13.5], [35.2, -15.5], [35.0, -17.5]]},
    {"nombre": "Límite entre las Tierras Altas y las Tierras Bajas", "leyenda": "Límite entre las Tierras Altas y las Tierras Bajas (figura 6.1)",
     "nota": "Al sureste, Tierras Altas (unos 1.200 m de altitud media); al noroeste, Tierras Bajas (unos 300 m) (apartado 1.2).",
     "coords": [list(p) for p in LIMITE]},
    {"nombre": "Línea del Camerún (fosa Camerún-Tibesti)", "leyenda": "Línea del Camerún: fosa del golfo de Guinea al Sahara",
     "nota": "Alineación de fracturas y volcanes, del golfo de Guinea (Bioko, monte Camerún) al Tibesti (apartado 1.2.2).",
     "coords": [[5.6, -1.4], [6.6, 0.3], [8.7, 3.5], [9.2, 4.2], [10.2, 5.6], [11.0, 6.8], [12.5, 8.5], [14.0, 10.0], [15.5, 12.5], [17.0, 16.0], [18.5, 19.8]]},
]

# ---------------------------------------------------------------- vegetación (figura 6.7)
VEG = ["", "bosque", "arbolada", "herbacea", "espinosa", "desierto", "estepa", "mediterranea", "pradera", "montana"]
# ---------------------------------------------------------------- regiones agrarias (figura 6.10)
AGRO = ["", "mediterranea", "itinerante", "tropical", "intensiva", "ganaderia", "ganaderia_montana", "regadio", "plantaciones", "bosque", "desierto"]
REGADIO = [  # polígonos esquemáticos de regadío
    [(29.6, 31.65), (32.4, 31.35), (31.6, 30.0), (31.2, 29.9), (30.1, 30.6)],              # delta del Nilo
    [(30.4, 29.55), (31.05, 29.55), (31.05, 29.05), (30.4, 29.05)],                         # El Fayum
    [(32.3, 15.6), (33.7, 15.6), (33.9, 13.4), (32.6, 13.3)],                                # Gezira
    [(-6.6, 13.4), (-5.2, 13.9), (-4.3, 15.4), (-5.2, 15.6), (-6.4, 14.6)],                  # Office du Niger y delta interior
]
RIOS_REGADIO = [  # (nombre en Natural Earth, lat. mínima, lat. máxima, lon. mínima, lon. máxima, anchura en grados)
    ("Nile", 22.5, 30.2, 29.0, 34.0, 0.14),
    ("Sénégal", 14.4, 16.7, -16.6, -11.4, 0.12),
]
PLANTACIONES = [  # esquema de las grandes áreas de plantación (cacao, café, palma, té, caña, vainilla)
    [(-8.4, 5.0), (-5.5, 5.0), (-2.5, 4.9), (0.2, 5.6), (0.3, 7.2), (-2.6, 7.6), (-5.6, 7.3), (-8.0, 6.8)],    # cacao: Costa de Marfil y Ghana
    [(3.0, 6.5), (6.2, 6.4), (6.4, 7.9), (3.0, 7.8)],                                                          # cacao y palma del suroeste de Nigeria
    [(8.9, 3.8), (10.6, 3.6), (11.0, 5.2), (9.2, 5.4)],                                                        # Camerún occidental
    [(34.9, -0.9), (35.6, -0.9), (35.6, 0.2), (34.9, 0.2)],                                                    # té de Kericho
    [(29.5, -1.3), (30.8, -1.3), (31.3, 0.6), (30.0, 0.6)],                                                    # té y café de Ruanda y Uganda occidental
    [(48.5, -17.5), (49.6, -17.5), (50.6, -14.5), (49.9, -13.0), (48.7, -14.5)],                                # vainilla y clavo de Madagascar
    [(30.2, -30.5), (31.2, -30.5), (32.8, -27.0), (32.0, -26.6), (30.6, -28.5)],                                # caña de Natal
    [(34.4, -18.4), (35.2, -18.4), (35.4, -17.0), (34.5, -16.9)],                                              # caña del Zambeze (Marromeu)
]


def poligonal(g):
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    return unary_union([x for x in getattr(g, "geoms", []) if x.geom_type in ("Polygon", "MultiPolygon")])


def rejilla_dem(ruta):
    d = xr.open_dataset(ruta)["topography"]
    d = d.sel(longitude=slice(O, E), latitude=slice(S, N))
    a = d.values[::-1, :]
    return a, from_origin(float(d.longitude.min()) - PASO / 2, float(d.latitude.max()) + PASO / 2, PASO, PASO)


def malla(tr, shape_):
    H, W = shape_
    lon = tr.c + (np.arange(W) + 0.5) * tr.a
    lat = tr.f + (np.arange(H) + 0.5) * tr.e
    return np.meshgrid(lon, lat)


def raster(geoms, tr, shape_, todo=False):
    return features.rasterize([(g, 1) for g in geoms], out_shape=shape_, transform=tr, fill=0, dtype="uint8", all_touched=todo).astype(bool)


def poligonizar(rejilla, tr, tierra, min_area=0.03, suavizado=0.04):
    piezas = {}
    for geom, v in features.shapes(rejilla.astype("int32"), mask=rejilla > 0, transform=tr):
        piezas.setdefault(int(v), []).append(shape(geom))
    out = {}
    for v, gs in piezas.items():
        g = unary_union([x for x in gs if x.area >= min_area])
        if g.is_empty:
            continue
        g = poligonal(g.buffer(suavizado).buffer(-suavizado).intersection(tierra))
        if not g.is_empty:
            out[v] = g
    return out


def rellenar(z, tierra_m):
    hueco = tierra_m & (z == 0)
    if hueco.any():
        _, (iy, ix) = ndimage.distance_transform_edt(z == 0, return_indices=True)
        z[hueco] = z[iy[hueco], ix[hueco]]
    return z


def relieve(regiones, dem, tr, tierra, tierra_m):
    H, W = dem.shape
    LON, LAT = malla(tr, dem.shape)
    cat = np.zeros((H, W), dtype="int16")
    unidad = np.full((H, W), -1, dtype="int32")
    sierra = np.zeros((H, W), dtype=bool)
    nombres = []
    sel = []
    rift_geoms = []
    for f in regiones["features"]:
        nom = f["properties"]["NAME"]
        g = make_valid(shape(f["geometry"])).buffer(0)
        if nom in UNIDADES:
            c, rot, prio, alt = UNIDADES[nom]
            sel.append((prio, nom, c, rot, alt, g))
        if nom in RIFT_POLIS:
            rift_geoms.append(g)
    for c, rot, prio, alt, pts in A_MANO:
        sel.append((prio, None, c, rot, alt, Polygon(pts)))
    for prio, nom, c, rot, alt, g in sorted(sel, key=lambda x: x[0]):
        m = raster([g], tr, (H, W))
        if alt is not None:
            m &= (dem >= alt) if c == "basalto" else (dem <= alt)
        if nom in ("ATLAS MOUNTAINS", "ATLAS SAHARIEN"):
            m &= dem >= 300
        cat[m] = CATEGORIAS.index(c)
        unidad[m] = len(nombres)
        nombres.append((c, rot))
        if nom in SIERRAS:
            sierra |= m
    # Fosas del Rift: fondo de las fosas (más bajo que su entorno) dentro de las regiones del Rift de Natural Earth, y el Afar
    media = ndimage.uniform_filter(dem.astype(float), size=9)
    fosa = raster(rift_geoms, tr, (H, W)) & (dem < media - 120)
    afar = (LON > 39.6) & (LON < 43.4) & (LAT > 10.0) & (LAT < 15.0) & (dem < 600)
    for m, rot in ((fosa, "Fosas del Rift Valley"), (afar & tierra_m, "Depresión de Afar")):
        cat[m] = CATEGORIAS.index("rift")
        unidad[m] = len(nombres)
        nombres.append(("rift", rot))
    # Llanuras costeras y depresiones por debajo de 150 m (fuera de cordilleras y fosas)
    bajas = tierra_m & (dem < 150) & ~sierra & ~np.isin(cat, [CATEGORIAS.index(x) for x in ("rift", "cabo", "basalto", "cuencas")])
    cat[bajas] = CATEGORIAS.index("llanuras")
    # Huecos: Tierras Altas al sureste de la línea de la figura 6.1; en las Tierras Bajas, macizos por encima de 900 m y mesetas
    altas_pol = Polygon(LIMITE + [(70.0, 18.5), (70.0, -40.0), (9.5, -40.0)])
    lado_altas = raster([altas_pol], tr, (H, W))
    hueco = tierra_m & (cat == 0)
    cat[hueco & lado_altas] = CATEGORIAS.index("altas")
    cat[hueco & ~lado_altas & (dem >= 900)] = CATEGORIAS.index("macizos")
    cat[hueco & ~lado_altas & (dem < 900)] = CATEGORIAS.index("mesetas")
    cat[~tierra_m] = 0
    cat_unidad = np.array([CATEGORIAS.index(u) for u, _ in nombres] + [0])
    valida = (unidad >= 0) & (cat == cat_unidad[np.where(unidad >= 0, unidad, len(nombres))])
    clave = np.where(valida, unidad + 100, cat)
    clave[~tierra_m] = 0
    pol = poligonizar(clave, tr, tierra, min_area=0.02)
    # varias piezas con el mismo rótulo se unen
    juntas = {}
    for k, g in pol.items():
        if k >= 100:
            u, rot = nombres[k - 100]
        else:
            u = CATEGORIAS[k]
            rot = NOMBRES[u]
        juntas.setdefault((u, rot), []).append(g)
    feats = []
    for (u, rot), gs in juntas.items():
        g = poligonal(unary_union(gs))
        feats.append((g.area, {"type": "Feature", "properties": {"u": u, "n": rot}, "geometry": mapping(g)}))
    return [f for _, f in sorted(feats, key=lambda x: -x[0])]


def altitudes(dem, tr, tierra, tierra_m):
    lims = [p[0] for p in PISOS]
    cl = np.digitize(dem, lims[:-1]) + 1
    cl[~tierra_m] = 0
    pol = poligonizar(cl, tr, tierra, min_area=0.02, suavizado=0.03)
    return [{"type": "Feature", "properties": {"u": PISOS[k - 1][1], "n": PISOS[k - 1][2]}, "geometry": mapping(g)}
            for k, g in sorted(pol.items())]


def koppen_rejilla(ruta, tr, shape_):
    d = json.load(open(ruta, encoding="utf-8"))
    k = np.full(shape_, "", dtype=object)
    for f in d["features"]:
        m = raster([make_valid(shape(f["geometry"])).buffer(0)], tr, shape_)
        k[m] = f["properties"]["k"]
    return k.astype(str)


def vegetacion(K, dem, tr, tierra, tierra_m):
    H, W = dem.shape
    LON, LAT = malla(tr, dem.shape)
    z = np.zeros((H, W), dtype="int16")

    def poner(m, t):
        z[m & (z == 0) & tierra_m] = VEG.index(t)
    poner((dem >= 2500) | (np.isin(K, ["Cwb", "Cfb", "Cwc"]) & (dem >= 1800) & (LAT > -21)), "montana")
    poner(np.isin(K, ["Csa", "Csb"]), "mediterranea")
    poner(np.isin(K, ["BWh", "BWk"]), "desierto")
    poner(np.isin(K, ["BSk"]) | (np.isin(K, ["BSh"]) & (np.abs(LAT) >= 22)), "estepa")
    poner(np.isin(K, ["BSh"]), "espinosa")
    poner(np.isin(K, ["Cwa", "Cwb", "Cfa", "Cfb"]) & (LAT < -21), "pradera")
    poner(np.isin(K, ["Af", "Am"]), "bosque")
    # Sabana: arbolada más cerca del bosque, herbácea más cerca de la sabana espinosa y el desierto
    humedo = np.isin(K, ["Af", "Am"])
    seco = np.isin(K, ["BSh", "BWh"])
    d_h = ndimage.distance_transform_edt(~humedo)
    d_s = ndimage.distance_transform_edt(~seco)
    resto = tierra_m & (z == 0)
    z[resto & (d_h <= d_s)] = VEG.index("arbolada")
    z[resto & (d_h > d_s)] = VEG.index("herbacea")
    z = rellenar(z, tierra_m)
    z = ndimage.median_filter(z, size=3) * tierra_m
    pol = poligonizar(z, tr, tierra, min_area=0.05, suavizado=0.05)
    return [{"type": "Feature", "properties": {"u": VEG[v]}, "geometry": mapping(g)} for v, g in pol.items()]


def agro(K, dem, tr, tierra, tierra_m, rios):
    H, W = dem.shape
    LON, LAT = malla(tr, dem.shape)
    z = np.zeros((H, W), dtype="int16")

    def poner(m, t):
        z[m & (z == 0) & tierra_m] = AGRO.index(t)
    # regadío: polígonos y riberas del Nilo y del Senegal
    geoms = [Polygon(p) for p in REGADIO]
    for nombre, la0, la1, lo0, lo1, anch in RIOS_REGADIO:
        for f in rios["features"]:
            if (f["properties"].get("name") or "") != nombre:
                continue
            g = shape(f["geometry"]).intersection(Polygon([(lo0, la0), (lo1, la0), (lo1, la1), (lo0, la1)]))
            if not g.is_empty:
                geoms.append(g.buffer(anch))
    poner(raster(geoms, tr, (H, W), todo=True), "regadio")
    poner((dem >= 2500) | ((LAT < -28.5) & (LAT > -30.8) & (LON > 27.0) & (LON < 29.6) & (dem >= 2000)), "ganaderia_montana")
    poner(np.isin(K, ["BWh", "BWk"]), "desierto")
    poner(np.isin(K, ["Csa", "Csb"]) | (np.isin(K, ["BSk", "BSh"]) & (LAT > 28)), "mediterranea")
    poner(np.isin(K, ["Cwb", "Cfb", "Cwa", "Cfa", "Cwc"]) & (dem >= 1200), "intensiva")
    poner(raster([Polygon(p) for p in PLANTACIONES], tr, (H, W)), "plantaciones")
    poner(np.isin(K, ["BSh", "BSk"]) & (LAT < -10), "ganaderia")
    poner(np.isin(K, ["BSh"]) & (LON > 38) & (LAT > -3) & (LAT < 13), "ganaderia")
    poner((K == "Af") | ((K == "Am") & (LON > 8) & (LON < 31) & (LAT > -6) & (LAT < 6)), "bosque")
    poner(np.isin(K, ["BSh", "Aw", "As"]) & (LAT >= 8), "itinerante")
    poner(np.isin(K, ["Aw", "As", "Am", "Cwa", "Cwb", "Cfa", "Cfb"]), "tropical")
    z = rellenar(z, tierra_m)
    z = ndimage.median_filter(z, size=3) * tierra_m
    pol = poligonizar(z, tr, tierra, min_area=0.05, suavizado=0.05)
    return [{"type": "Feature", "properties": {"u": AGRO[v]}, "geometry": mapping(g)} for v, g in pol.items()]


def escribir_puntos(carpeta):
    def pt(lon, lat, props):
        return {"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [lon, lat]}}
    puntos = {
        "picos": [pt(x, y, {"n": n + (" (volcán)" if t == "v" else ""), "h": h}) for n, x, y, h, t in PICOS],
        "ciudades": [pt(x, y, {"n": n, "cap": c}) for n, x, y, c in CIUDADES],
        "cuencas": [pt(x, y, {"n": n}) for n, x, y in CUENCAS],
        "industria": [pt(x, y, {"n": n, "tipo": t, "nota": nota}) for n, x, y, t, nota in INDUSTRIA],
        "recursos": [pt(x, y, {"n": n, "tipo": t, "nota": nota}) for n, x, y, t, nota in RECURSOS],
    }
    json.dump(puntos, open(os.path.join(carpeta, "puntos.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    json.dump({"relieve": LINEAS}, open(os.path.join(carpeta, "lineas.json"), "w", encoding="utf-8"), ensure_ascii=False)


def main(paises, dem_nc, koppen, regiones, rios, carpeta):
    pr = json.load(open(paises, encoding="utf-8"))
    tierra = unary_union([make_valid(shape(f["geometry"])).buffer(0) for f in pr["features"]]).buffer(0)
    dem, tr = rejilla_dem(dem_nc)
    tierra_m = raster([tierra], tr, dem.shape, todo=True)
    reg = json.load(open(regiones, encoding="utf-8"))
    K = koppen_rejilla(koppen, tr, dem.shape)
    rr = json.load(open(rios, encoding="utf-8"))

    salidas = {
        "relieve": relieve(reg, dem, tr, tierra, tierra_m),
        "altitud": altitudes(dem, tr, tierra, tierra_m),
        "vegetacion": vegetacion(K, dem, tr, tierra, tierra_m),
        "agro": agro(K, dem, tr, tierra, tierra_m, rr),
    }
    for nombre, feats in salidas.items():
        json.dump({"type": "FeatureCollection", "features": feats},
                  open(os.path.join(carpeta, nombre + ".geojson"), "w", encoding="utf-8"), ensure_ascii=False)
    escribir_puntos(carpeta)
    print(", ".join(f"{k}: {len(v)}" for k, v in salidas.items()))


if __name__ == "__main__":
    if sys.argv[1] == "--puntos":
        escribir_puntos(sys.argv[2])
    else:
        main(*sys.argv[1:7])
