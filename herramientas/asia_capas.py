"""Genera las capas temáticas de Asia meridional y oriental (capítulo 5).

Uso:
    python3 herramientas/asia_capas.py ne_10m_geography_regions_polys.geojson ne_10m_admin_1_states_provinces.geojson \
        paises_region.geojson earth-topography-10arcmin.nc k_as.geojson carpeta_temporal

- paises_region.geojson  países de la región (Natural Earth 50m, con el código de herramientas/paises.py en "id").
- earth-topography-10arcmin.nc  rejilla mundial de altitudes de 10' (ETOPO1 de la NOAA remuestreado por el proyecto
                         Fatiando a Terra: https://github.com/fatiando-data/earth-topography-10arcmin, dominio público).
- k_as.geojson           Köppen de la región (herramientas/koppen_region.py, --bbox 24 -12 152 56 --factor 8).

Escribe en la carpeta temporal:
- relieve.geojson   grandes unidades morfoestructurales del apartado 1.1 del manual (montañas alpinas, fragmentos de zócalo,
                    llanuras aluviales y cuencas sedimentarias) y de la figura 5.1 para China. Parte de las regiones con
                    nombre de Natural Earth, pintadas por orden de prioridad en una rejilla de 10'; las celdas por debajo de
                    150 m que no están en una cordillera pasan a llanuras, y los huecos toman la unidad más próxima.
                    La clasificación es nuestra y simplificada.
- altitud.geojson   pisos de altitud (mapa hipsométrico).
- estados.geojson   provincias de China y estados y territorios de la India (Natural Earth admin-1).
- agro.geojson      esquema de sistemas agrarios deducido del clima (Köppen), de la altitud y de la posición (apartado 2).
- puntos.json       picos y volcanes, ciudades, rótulos de llanuras y mesetas, regiones industriales y recursos.
- lineas.json       frente del Himalaya, fosas y línea Qinling-Huai He (se copian en config.json).

Para rehacer solo los puntos (por ejemplo, tras corregir una nota):
    python3 herramientas/asia_capas.py --puntos carpeta_temporal   (y copiad puntos.json a regiones/asia-meridional-oriental/capas/)
"""
import json
import os
import sys

import numpy as np
import xarray as xr
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage
from shapely.geometry import Polygon, box, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

O, S, E, N = 24.0, -12.0, 152.0, 56.0
PASO = 1 / 6

CATEGORIAS = ["", "zocalo", "altiplano", "paleozoico", "cuencas", "loess", "alpino", "llanuras"]
NOMBRES = {
    "zocalo": "Fragmentos de zócalo precámbrico y plataformas",
    "altiplano": "Altiplanos y mesetas encerrados por cordilleras alpinas",
    "paleozoico": "Macizos y cordilleras paleozoicos rejuvenecidos",
    "cuencas": "Cuencas sedimentarias interiores",
    "loess": "Mesetas de loess",
    "alpino": "Cordilleras alpinas y arcos insulares",
    "llanuras": "Llanuras aluviales, deltas y llanuras costeras",
}
# Regiones de Natural Earth -> (categoría, rótulo, prioridad). Se pintan de menor a mayor prioridad.
UNIDADES = {
    # Fondos peninsulares: zócalo
    "ARABIAN PENINSULA": ("zocalo", "Plataforma arábiga", 0), "INDIA": ("zocalo", "Zócalo del Decán", 0),
    "INDOCHINA PENINSULA": ("zocalo", "Zócalo de Indochina", 0), "KOREA": ("zocalo", "Macizo de Corea", 1),
    "ANATOLIA": ("zocalo", "Meseta de Anatolia", 1), "MALAY PENINSULA": ("zocalo", "Península de Malaca", 1),
    "BORNEO": ("zocalo", "Borneo", 1), "SRI LANKA": ("zocalo", "Ceilán", 1),
    "DECCAN PLATEAU": ("zocalo", "Meseta del Decán", 2), "Chota Nägpur Plateau": ("zocalo", "Meseta de Chota Nagpur", 2),
    "THAR DESERT": ("zocalo", "Desierto del Thar", 2), "SHAN PLATEAU": ("zocalo", "Meseta Shan", 2),
    "Khorat Plat.": ("zocalo", "Meseta de Khorat", 2), "YUNGUI PLATEAU": ("zocalo", "Mesetas de Yunnan y Guizhou", 2),
    "Shandong Pen.": ("zocalo", "Península de Shandong", 2), "Liaodong Pen.": ("zocalo", "Península de Liaodong", 2),
    "An Nafud Desert": ("zocalo", "Gran Nefud", 2), "RUB’ AL KHALI": ("zocalo", "Rub al Jali", 2),
    "SYRIAN DESERT": ("zocalo", "Desierto de Siria", 2), "Hadhramaut": ("zocalo", "Hadramaut", 3),
    "HEJAZ MTS.": ("zocalo", "Montes del Hiyaz", 3), "ASIR MTS.": ("zocalo", "Montes de Asir", 3),
    "Tuwayq Mts.": ("zocalo", "Montes Tuwayq", 3), "WESTERN GHATS": ("zocalo", "Ghats occidentales", 3),
    "EASTERN GHATS": ("zocalo", "Ghats orientales", 3), "Southern Ghats": ("zocalo", "Nilgiri y Ghats del sur", 3),
    "Vindhya Range": ("zocalo", "Montes Vindhya", 3), "Satpura Range": ("zocalo", "Montes Satpura", 3),
    "Arvalli Ra.": ("zocalo", "Montes Aravalli", 3), "Khasi Hills": ("zocalo", "Meseta de Shillong", 3),
    "CHAÎNE ANNAMITIQUE": ("zocalo", "Cordillera Annamítica", 3), "Central Highlands": ("zocalo", "Mesetas centrales de Vietnam", 3),
    "Dângrêk Ra.": ("zocalo", "Montes Dangrek", 3), "Dalou Mts.": ("zocalo", "Montes Dalou", 3),
    "Taihang Mts.": ("zocalo", "Montes Taihang", 3), "Hamgyong Mts.": ("zocalo", "Montes Hamgyong", 3),
    # Altiplanos alpinos
    "PLATEAU OF TIBET": ("altiplano", "Meseta del Tíbet", 2), "BALUCHISTAN": ("altiplano", "Baluchistán", 2),
    "Kavir Desert": ("altiplano", "Dasht-e Kavir (meseta de Irán)", 3), "LUT DESERT": ("altiplano", "Dasht-e Lut (meseta de Irán)", 3),
    "Margo Desert": ("altiplano", "Desierto de Margo", 3), "Rigestan": ("altiplano", "Registán", 3),
    # Macizos paleozoicos de China y Mongolia (figura 5.1)
    "MONGOLIAN PLATEAU": ("paleozoico", "Meseta de Mongolia", 2), "GOBI DESERT": ("paleozoico", "Gobi", 3),
    "TIAN SHAN": ("paleozoico", "Tian Shan", 4), "ALTAY MOUNTAINS": ("paleozoico", "Altái", 4),
    "Alataw Mts.": ("paleozoico", "Montes Alataw", 4), "Borohoro Mts.": ("paleozoico", "Montes Borohoro", 4),
    "Tarbagatay Ra.": ("paleozoico", "Montes Tarbagatai", 4), "KUNLUN MOUNTAINS": ("paleozoico", "Kunlun", 4),
    "ALTUN MTS.": ("paleozoico", "Altun Shan", 4), "QUILIAN MOUNTAINS": ("paleozoico", "Qilian Shan", 4),
    "Qinling Mountains": ("paleozoico", "Qinling", 4), "Dabie Mts.": ("paleozoico", "Montes Dabie", 4),
    "Hangayn Mts.": ("paleozoico", "Montes Hangai", 4), "Hentiyn Mts.": ("paleozoico", "Montes Hentii", 4),
    "Yin Mts.": ("paleozoico", "Montes Yin", 4), "GREATER KHINGAN RANGE": ("paleozoico", "Gran Khingan", 4),
    "Lesser Khingan Range": ("paleozoico", "Pequeño Khingan", 4), "Nan Ling Mts.": ("paleozoico", "Nanling", 4),
    "Wuyi Mts.": ("paleozoico", "Montes Wuyi", 4), "HAINAN": ("paleozoico", "Hainan", 2),
    # Cuencas interiores y loess
    "TARIM BASIN": ("cuencas", "Depresión de Tarim", 5), "TAKLIMAKAN DESERT": ("cuencas", "Taklamakán", 5),
    "Junggar Basin": ("cuencas", "Dzungaria", 5), "Qaidam Basin": ("cuencas", "Cuenca de Qaidam", 5),
    "SICHUAN BASIN": ("cuencas", "Cuenca Roja de Sichuán", 5), "Hexi Corridor": ("cuencas", "Corredor de Hexi", 5),
    "Loess Plateau": ("loess", "Meseta de loess", 5), "Mu Us Desert": ("loess", "Ordos (desierto de Mu Us)", 5),
    # Cordilleras alpinas e islas de los arcos
    "Taurus Mts.": ("alpino", "Montes Tauro", 6), "PONTIC MOUNTAINS": ("alpino", "Montes Pónticos", 6),
    "Lesser Caucasus": ("alpino", "Cáucaso Menor", 6), "ZAGROS MOUNTAINS": ("alpino", "Montes Zagros", 6),
    "ELBURZ MTS.": ("alpino", "Montes Elburz", 6), "KUH RUD MOUNTAINS": ("alpino", "Montes Kuh Rud", 6),
    "Kopet Dag Mts .": ("alpino", "Kopet Dag", 6), "Paropamisus Ra.": ("alpino", "Paropamiso", 6),
    "HINDU KUSH": ("alpino", "Hindu Kush", 6), "PAMIRS": ("alpino", "Pamir", 6), "KARAKORAM RA.": ("alpino", "Karakórum", 6),
    "HIMALAYAS": ("alpino", "Himalaya", 6), "Siwalik Hills": ("alpino", "Siwalik (Prehimalaya)", 6),
    "Salt Ra.": ("alpino", "Cordillera de la Sal", 6), "Sulaiman Ra.": ("alpino", "Montes Sulaimán", 6),
    "Kirthar Ra.": ("alpino", "Montes Kirthar", 6), "Central Bruhui Range": ("alpino", "Montes Brahui", 6),
    "Central Makran": ("alpino", "Makrán", 6), "Arakan Yoma": ("alpino", "Arakan Yoma", 6), "Chin Hills": ("alpino", "Montes Chin", 6),
    "Naga Hills": ("alpino", "Montes Naga", 6), "Barisan Mountains": ("alpino", "Montes Barisán", 6),
    "Al Hajar Mts.": ("alpino", "Montes Hajar", 6), "Lebanon Mts.": ("alpino", "Monte Líbano", 6),
    "SUMATRA": ("alpino", "Sumatra", 1), "JAVA": ("alpino", "Java", 1), "LESSER SUNDA ISLANDS": ("alpino", "Islas menores de la Sonda", 1),
    "SULAWESI": ("alpino", "Célebes", 1), "PHILIPPINES": ("alpino", "Archipiélago de las Filipinas", 1), "TAIWAN": ("alpino", "Taiwán", 1),
    "MOLUCCAS": ("alpino", "Molucas", 1), "NEW GUINEA": ("alpino", "Nueva Guinea", 1), "TIMOR": ("alpino", "Timor", 1),
    # Llanuras y deltas
    "Mesopotamia": ("llanuras", "Llanura de Mesopotamia", 7), "GANGES PLAIN": ("llanuras", "Llanura indogangética", 7),
    "PUNJAB": ("llanuras", "Llanura del Punyab", 7), "NORTH CHINA PLAIN": ("llanuras", "Gran Llanura del Norte", 7),
    "MANCHURIAN PLAIN": ("llanuras", "Llanura de Manchuria", 7), "Hasa Plain": ("llanuras", "Llanura de Al Hasa", 7),
    "Tihāmah": ("llanuras", "Tihama", 7), "Coromandel Coast": ("llanuras", "Costa de Coromandel", 7),
    "Malabar Coast": ("llanuras", "Costa de Malabar", 7), "Ganges Delta": ("llanuras", "Delta del Ganges y del Brahmaputra", 8),
    "Sundarbans": ("llanuras", "Sundarbans", 8), "Indus Delta": ("llanuras", "Delta del Indo", 8),
    "Irrawaddy Delta": ("llanuras", "Delta del Irawadi", 8), "Mekong Delta": ("llanuras", "Delta del Mekong", 8),
}
SIERRAS = {k for k, v in UNIDADES.items() if v[0] == "alpino" and v[2] == 6} | {
    "TIAN SHAN", "ALTAY MOUNTAINS", "KUNLUN MOUNTAINS", "QUILIAN MOUNTAINS", "Qinling Mountains", "GREATER KHINGAN RANGE",
    "WESTERN GHATS", "EASTERN GHATS", "Southern Ghats", "CHAÎNE ANNAMITIQUE", "HEJAZ MTS.", "ASIR MTS."}

PISOS = [(200, "alt1", "Menos de 200 m"), (500, "alt2", "200-500 m"), (1500, "alt3", "500-1.500 m"),
         (3000, "alt4", "1.500-3.000 m"), (4500, "alt5", "3.000-4.500 m"), (99999, "alt6", "Más de 4.500 m")]

PICOS = [  # nombre, lon, lat, altitud, tipo (v = volcán)
    ("Everest (Chomolungma)", 86.925, 27.988, 8849, ""), ("K2", 76.513, 35.881, 8611, ""), ("Kangchenjunga", 88.147, 27.703, 8586, ""),
    ("Nanga Parbat", 74.589, 35.237, 8126, ""), ("Tirich Mir (Hindu Kush)", 71.84, 36.25, 7708, ""), ("Kongur Tagh", 75.31, 38.59, 7649, ""),
    ("Gongga Shan", 101.88, 29.59, 7556, ""), ("Jengish Chokusu (Tian Shan)", 80.13, 42.03, 7439, ""), ("Ulugh Muztagh (Kunlun)", 87.3, 36.4, 6973, ""),
    ("Hkakabo Razi", 97.53, 28.32, 5881, ""), ("Damavand", 52.11, 35.95, 5610, "v"), ("Ararat", 44.30, 39.70, 5137, "v"),
    ("Puncak Jaya", 137.16, -4.08, 4884, ""), ("Khüiten (Altái)", 87.81, 49.15, 4374, ""), ("Kinabalu", 116.56, 6.08, 4095, ""),
    ("Yushan", 120.96, 23.47, 3952, ""), ("Kerinci", 101.26, -1.70, 3805, "v"), ("Jabal an-Nabi Shuayb", 43.98, 15.28, 3666, ""),
    ("Fansipan", 103.78, 22.30, 3143, ""), ("Jabal Shams", 57.26, 23.24, 3009, ""), ("Merapi", 110.44, -7.54, 2930, "v"),
    ("Tambora", 117.99, -8.25, 2850, "v"), ("Anamudi (Ghats)", 77.06, 10.17, 2695, ""), ("Pidurutalagala (Ceilán)", 80.77, 7.00, 2524, ""),
    ("Mayon", 123.69, 13.26, 2463, "v"), ("Halla", 126.53, 33.36, 1947, "v"), ("Pinatubo", 120.35, 15.13, 1486, "v"),
    ("Tai Shan", 117.10, 36.25, 1545, ""), ("Krakatoa", 105.42, -6.10, 813, "v"),
]
CIUDADES = [  # nombre, lon, lat, capital
    ("Estambul", 28.98, 41.01, 0), ("Ankara", 32.86, 39.93, 1), ("Beirut", 35.50, 33.89, 1), ("Damasco", 36.29, 33.51, 1),
    ("Amán", 35.93, 31.95, 1), ("Jerusalén", 35.21, 31.77, 0), ("Tel Aviv", 34.78, 32.08, 0), ("Bagdad", 44.37, 33.31, 1),
    ("Teherán", 51.39, 35.69, 1), ("Isfahán", 51.67, 32.65, 0), ("Riad", 46.72, 24.69, 1), ("Yeda", 39.17, 21.54, 0),
    ("La Meca", 39.83, 21.42, 0), ("Kuwait", 47.98, 29.37, 1), ("Manama", 50.58, 26.22, 1), ("Doha", 51.53, 25.29, 1),
    ("Abu Dabi", 54.37, 24.45, 1), ("Dubái", 55.27, 25.20, 0), ("Mascate", 58.41, 23.59, 1), ("Saná", 44.21, 15.35, 1),
    ("Adén", 45.03, 12.79, 0), ("Kabul", 69.17, 34.53, 1), ("Islamabad", 73.05, 33.69, 1), ("Lahore", 74.34, 31.55, 0),
    ("Karachi", 67.01, 24.86, 0), ("Nueva Delhi", 77.21, 28.61, 1), ("Bombay", 72.88, 19.08, 0), ("Calcuta", 88.36, 22.57, 0),
    ("Madrás (Chennai)", 80.27, 13.08, 0), ("Bangalore", 77.59, 12.97, 0), ("Hyderabad", 78.47, 17.39, 0),
    ("Ahmedabad", 72.57, 23.02, 0), ("Katmandú", 85.32, 27.71, 1), ("Thimphu", 89.64, 27.47, 1), ("Dacca", 90.41, 23.81, 1),
    ("Colombo", 79.86, 6.93, 1), ("Malé", 73.51, 4.18, 1), ("Rangún", 96.16, 16.84, 0), ("Naipyidó", 96.13, 19.76, 1),
    ("Mandalay", 96.08, 21.97, 0), ("Bangkok", 100.50, 13.76, 1), ("Vientián", 102.63, 17.97, 1), ("Phnom Penh", 104.92, 11.56, 1),
    ("Hanói", 105.85, 21.03, 1), ("Ciudad Ho Chi Minh", 106.63, 10.82, 0), ("Kuala Lumpur", 101.69, 3.14, 1),
    ("Singapur", 103.82, 1.35, 1), ("Yakarta", 106.85, -6.21, 1), ("Surabaya", 112.75, -7.25, 0), ("Bandung", 107.61, -6.91, 0),
    ("Manila", 120.98, 14.60, 1), ("Cebú", 123.89, 10.32, 0), ("Bandar Seri Begawan", 114.94, 4.94, 1), ("Dili", 125.57, -8.56, 1),
    ("Pekín", 116.40, 39.90, 1), ("Tianjin", 117.20, 39.13, 0), ("Shanghái", 121.47, 31.23, 0), ("Cantón", 113.26, 23.13, 0),
    ("Shenzhen", 114.06, 22.54, 0), ("Hong Kong", 114.17, 22.32, 0), ("Chongqing", 106.55, 29.56, 0), ("Chengdu", 104.07, 30.57, 0),
    ("Wuhan", 114.31, 30.59, 0), ("Xi'an", 108.94, 34.34, 0), ("Shenyang", 123.43, 41.80, 0), ("Harbin", 126.53, 45.80, 0),
    ("Urumqi", 87.62, 43.83, 0), ("Lhasa", 91.11, 29.65, 0), ("Kunming", 102.83, 24.88, 0), ("Lanzhou", 103.83, 36.06, 0),
    ("Ulán Bator", 106.91, 47.92, 1), ("Seúl", 126.98, 37.57, 1), ("Pionyang", 125.75, 39.03, 1), ("Busan", 129.08, 35.18, 0),
    ("Taipéi", 121.57, 25.03, 1),
]
CUENCAS = [  # rótulos de llanuras, mesetas y depresiones
    ("Mesopotamia", 44.5, 32.6), ("Meseta de Anatolia", 33.5, 38.9), ("Meseta de Irán", 55.5, 32.8), ("Rub al Jali", 50.5, 20.0),
    ("Gran Nefud", 41.8, 28.4), ("Llanura indogangética", 81.5, 26.4), ("Meseta del Decán", 77.0, 17.5), ("Desierto del Thar", 71.3, 27.2),
    ("Meseta del Tíbet", 87.0, 33.0), ("Depresión de Tarim", 83.0, 39.3), ("Dzungaria", 86.5, 45.3), ("Depresión de Turfán (−154 m)", 89.2, 42.6),
    ("Gobi", 105.0, 43.0), ("Meseta de loess", 108.5, 36.5), ("Gran Llanura del Norte", 116.0, 36.0), ("Llanura de Manchuria", 125.0, 45.5),
    ("Cuenca Roja de Sichuán", 105.3, 30.2), ("Mesetas de Yunnan y Guizhou", 104.0, 25.6), ("Delta del Yangtsé", 120.8, 31.4),
    ("Delta del río de las Perlas", 113.4, 22.6), ("Delta del Ganges-Brahmaputra", 89.8, 22.6), ("Delta del Irawadi", 95.3, 16.4),
    ("Delta del Mekong", 105.8, 10.0), ("Delta del río Rojo (Tonkín)", 106.3, 20.6), ("Mar Muerto (−430 m)", 35.5, 31.5),
    ("Plataforma de la Sonda", 108.0, 3.0),
]
INDUSTRIA = [  # nombre, lon, lat, tipo, nota
    ("Jubail y Ras Tanura", 49.8, 26.9, "golfo", "Refinerías y complejos petroquímicos de la costa saudí del Golfo; Ras Tanura es la gran terminal exportadora de Aramco."),
    ("Yanbu", 38.1, 24.0, "golfo", "Ciudad industrial del mar Rojo: refino y petroquímica al final del oleoducto Este-Oeste (Petroline)."),
    ("Ras Laffan", 51.55, 25.9, "golfo", "Licuefacción y exportación del gas del North Field de Catar."),
    ("Jebel Ali (Dubái)", 55.03, 24.99, "golfo", "Zona franca y primer puerto de contenedores de Oriente Medio; aluminio (EGA)."),
    ("Mina al Ahmadi", 48.13, 29.07, "golfo", "Refinerías y terminales del petróleo de Kuwait."),
    ("Abadán y Bandar Imán Jomeiní", 48.6, 30.4, "golfo", "Refino y petroquímica del Juzestán iraní."),
    ("Estambul y Kocaeli (Mármara)", 29.4, 40.8, "oriente", "Primera región industrial de Turquía: automóvil, textil, química y siderurgia."),
    ("Bursa", 29.06, 40.19, "oriente", "Automóvil y textil."), ("Haifa y Tel Aviv", 34.9, 32.4, "oriente", "Refino, química y alta tecnología en Israel."),
    ("Bombay-Pune (Maharashtra)", 73.3, 18.9, "india", "Textil del algodón, química, farmacia, automóvil y astilleros; primer centro financiero de la India (figura 5.9)."),
    ("Ahmedabad-Vadodara-Surat (Guyarat)", 72.8, 22.4, "india", "Textil, petroquímica (Jamnagar, la mayor refinería del mundo) y diamantes."),
    ("Calcuta y el Hugli", 88.3, 22.7, "india", "Yute, algodón, mecánica, química y alimentaria; antiguo primer puerto de la India."),
    ("Cuadrilátero del Damodar (Jamshedpur, Durgapur, Asansol)", 86.4, 23.3, "india", "Siderurgia sobre el carbón del Damodar y el hierro de Jharkhand y Odisha: la primera acería del grupo Tata se fundó en Jamshedpur a comienzos del siglo XX (manual, 5.3)."),
    ("Bangalore (Bengaluru)", 77.59, 12.97, "india", "Informática, aeroespacial y electrónica: el «Silicon Valley» indio."),
    ("Madrás (Chennai)", 80.2, 13.0, "india", "Automóvil, mecánica, textil y servicios informáticos."),
    ("Coimbatore", 76.96, 11.0, "india", "Textil del algodón y maquinaria."),
    ("Delhi-Gurgaon-Noida", 77.2, 28.5, "india", "Automóvil (Maruti Suzuki), electrónica y servicios."),
    ("Kanpur-Lucknow", 80.6, 26.6, "india", "Industrias tradicionales del valle del Ganges: cuero, textil, alimentaria."),
    ("Ludhiana-Amritsar (Punyab)", 75.4, 31.2, "india", "Bicicletas, maquinaria agrícola y textil de lana."),
    ("Hyderabad", 78.47, 17.39, "india", "Farmacia, informática y aeronáutica."),
    ("Bhilai", 81.38, 21.21, "india", "Siderurgia construida con ayuda soviética (1959)."),
    ("Karachi", 67.0, 24.9, "india", "Primer puerto e industria de Pakistán: textil, refino, acero."),
    ("Lahore-Faisalabad", 73.6, 31.5, "india", "Textil del algodón del Punyab pakistaní."),
    ("Dacca-Chittagong", 90.4, 23.7, "india", "Confección textil para la exportación: Bangladés es uno de los primeros exportadores mundiales de ropa."),
    ("Singapur-Jurong", 103.7, 1.3, "sureste", "Refino, petroquímica, electrónica, farmacia e ingeniería naval; primer puerto de transbordo del mundo."),
    ("Johor Bahru-Batam (triángulo de crecimiento)", 104.0, 1.2, "sureste", "Zonas francas que aprovechan la mano de obra de Malasia e Indonesia junto a Singapur."),
    ("Valle del Klang (Kuala Lumpur-Port Klang)", 101.5, 3.0, "sureste", "Electrónica, automóvil (Proton) y servicios."),
    ("Penang", 100.3, 5.4, "sureste", "Zona franca de la electrónica y los semiconductores."),
    ("Bangkok y Eastern Seaboard", 100.9, 13.2, "sureste", "Automóvil (la «Detroit de Asia»), petroquímica de Map Ta Phut y puerto de Laem Chabang."),
    ("Yakarta-Bekasi-Karawang", 107.0, -6.3, "sureste", "Automóvil, electrónica, textil y calzado."),
    ("Surabaya", 112.75, -7.25, "sureste", "Siderurgia, astilleros y alimentaria."),
    ("Hanói-Haiphong", 106.3, 20.9, "sureste", "Electrónica (Samsung) y siderurgia; puerto de Haiphong."),
    ("Ciudad Ho Chi Minh-Binh Duong-Dong Nai", 106.8, 10.95, "sureste", "Confección, calzado, muebles y electrónica."),
    ("Manila-Calabarzon", 121.1, 14.3, "sureste", "Electrónica, semiconductores y servicios externalizados."),
    ("Manchuria (Shenyang, Anshan, Fushun, Benxi)", 123.3, 41.4, "china_noreste", "La región industrial más antigua: siderurgia, mecánica pesada y química, hoy en declive (Rust Belt chino)."),
    ("Harbin-Changchun-Daqing", 125.6, 45.3, "china_noreste", "Material ferroviario, automóvil (FAW en Changchun), petróleo de Daqing."),
    ("Dalian", 121.6, 38.9, "china_noreste", "Astilleros, refino y puerto."),
    ("Pekín-Tianjin-Tangshan", 117.4, 39.4, "china_noreste", "Siderurgia de Tangshan, química y mecánica de Tianjin, alta tecnología en Pekín."),
    ("Shandong (Qingdao, Jinan, Zibo)", 118.5, 36.4, "china_noreste", "Electrodomésticos (Haier), química, textil y petróleo de Shengli."),
    ("Delta del Yangtsé (Shanghái, Suzhou, Wuxi, Nanjing, Hangzhou, Ningbo)", 120.6, 31.2, "china_noreste", "Primera región industrial de China: acero, petroquímica, automóvil, electrónica, textil."),
    ("Delta del río de las Perlas (Cantón, Shenzhen, Dongguan, Foshan)", 113.6, 22.8, "china_sur", "La «fábrica del mundo»: electrónica, juguetes, confección, electrodomésticos, coche eléctrico (BYD)."),
    ("Fujian (Xiamen, Fuzhou)", 118.6, 25.2, "china_sur", "Industria ligera, electrónica y calzado, ligada a Taiwán."),
    ("Chongqing-Chengdu", 105.3, 30.0, "china_sur", "Automóvil, mecánica, electrónica (ordenadores portátiles) y armamento."),
    ("Wuhan", 114.3, 30.6, "china_sur", "Siderurgia, automóvil y optoelectrónica en el curso medio del Yangtsé."),
    ("Baotou", 109.84, 40.66, "china_oeste", "Enclave siderúrgico del primer plan quinquenal, sobre el hierro de Bayan Obo."),
    ("Lanzhou", 103.83, 36.06, "china_oeste", "Antiguo núcleo caravanero: refino y química."),
    ("Urumqi", 87.62, 43.83, "china_oeste", "Antiguo centro de caravanas: industria diversificada y petroquímica de Xinjiang."),
    ("Shenzhen (ZEE 1980)", 114.06, 22.54, "zee", "Zona Económica Especial de 1980 junto a Hong Kong: de pueblo de pescadores a metrópoli de casi 14 millones de habitantes (ONU, WUP 2025)."),
    ("Zhuhai (ZEE 1980)", 113.55, 22.27, "zee", "Zona Económica Especial junto a Macao."), ("Shantou (ZEE 1980)", 116.68, 23.35, "zee", "Zona Económica Especial."),
    ("Xiamen (ZEE 1980)", 118.09, 24.48, "zee", "Zona Económica Especial frente a Taiwán."), ("Hainan (ZEE 1988)", 110.33, 20.02, "zee", "La isla entera fue declarada ZEE en 1988."),
    ("Pudong (Shanghái, 1990)", 121.54, 31.22, "zee", "Nueva área de desarrollo abierta en 1990."),
    ("Seúl-Incheon", 126.9, 37.5, "dragones", "Electrónica (Samsung, LG), semiconductores y servicios: Corea del Sur, uno de los cuatro «dragones»."),
    ("Ulsan-Pohang-Busan", 129.2, 35.6, "dragones", "Automóvil (Hyundai en Ulsan), astilleros y siderurgia (POSCO en Pohang)."),
    ("Taipéi-Hsinchu", 121.2, 24.9, "dragones", "Semiconductores (TSMC en Hsinchu) y electrónica: Taiwán, otro de los «dragones»."),
    ("Kaohsiung", 120.31, 22.62, "dragones", "Puerto, petroquímica, siderurgia y astilleros del sur de Taiwán."),
]
RECURSOS = [  # nombre, lon, lat, tipo, nota
    ("Ghawar", 49.2, 25.4, "petroleo", "El mayor campo petrolífero continental del planeta, de unos 200 km de norte a sur según el manual (4.2)."),
    ("Safaniya", 48.8, 28.0, "petroleo", "El mayor yacimiento submarino de petróleo del mundo, descubierto en 1951."),
    ("Burgan (Kuwait)", 47.95, 28.95, "petroleo", "Principal campo de Kuwait, sobre areniscas cretácicas."),
    ("Rumaila y Qurna (Basora)", 47.35, 30.6, "petroleo", "Los grandes campos del sur de Irak: hoy dan la mayor parte de su producción."),
    ("Kirkuk", 44.4, 35.45, "petroleo", "Primer yacimiento de Irak (1927), en un anticlinal de unos 90 km."),
    ("Juzestán (Ahvaz, Marun, Gachsaran)", 49.6, 30.9, "petroleo", "Anticlinales al pie de los Zagros: el corazón petrolero de Irán."),
    ("Masjed Soleyman", 49.3, 31.95, "petroleo", "Primer yacimiento de Oriente Medio (1908)."),
    ("Abu Dabi (Zakum, Murban)", 53.5, 24.4, "petroleo", "Yacimientos terrestres y marinos de los Emiratos."),
    ("Omán (Fahud)", 56.5, 22.3, "petroleo", "Yacimientos del interior de Omán."),
    ("Daqing", 125.0, 46.6, "petroleo", "Explotado desde 1960; llegó a dar la mitad del petróleo chino."),
    ("Shengli", 118.5, 37.4, "petroleo", "Segundo yacimiento de China, en el delta del Huang He."),
    ("Liaohe", 122.1, 41.0, "petroleo", "Yacimiento de Liaoning."), ("Golfo de Bohai", 119.5, 38.8, "petroleo", "Petróleo marino del norte de China."),
    ("Changqing (Ordos)", 108.0, 37.8, "petroleo", "Hoy el mayor campo de petróleo y gas de China."),
    ("Tarim", 84.0, 41.2, "petroleo", "Petróleo y gas del Xinjiang."),
    ("Bombay High", 71.3, 19.4, "petroleo", "Principal yacimiento marino de la India."),
    ("Assam (Digboi)", 95.6, 27.4, "petroleo", "Uno de los yacimientos más antiguos de Asia (1889)."),
    ("Sumatra (Duri, Minas)", 101.2, 1.3, "petroleo", "El petróleo de Indonesia, en la cuenca de Sumatra central."),
    ("Brunéi y Sarawak", 114.5, 4.7, "petroleo", "Petróleo y gas que sostienen la economía de Brunéi."),
    ("Bach Ho (Vietnam)", 108.0, 9.8, "petroleo", "Petróleo marino del sur de Vietnam."),
    ("North Field / South Pars", 51.9, 26.6, "gas", "El mayor yacimiento de gas del mundo, compartido por Catar e Irán."),
    ("Gas de Sichuán", 106.0, 30.6, "gas", "Primera región gasista histórica de China."),
    ("Gas de Ordos (Sulige)", 108.8, 38.8, "gas", "Gran yacimiento de gas de Mongolia Interior y Shaanxi."),
    ("Natuna", 108.5, 4.0, "gas", "Gran reserva de gas del mar de la China Meridional."),
    ("Bintulu (Sarawak)", 113.1, 3.2, "gas", "Licuefacción y exportación de gas de Malasia."),
    ("Gas de Bangladés (Titas)", 91.1, 24.0, "gas", "Gas del golfo de Bengala y de Sylhet."),
    ("Shanxi (Datong)", 113.3, 39.6, "carbon", "Primera cuenca hullera de China; las cinco provincias del norte dan casi la mitad del carbón chino."),
    ("Ordos (Shendong)", 110.2, 39.4, "carbon", "Hoy la mayor cuenca carbonífera de China, en Mongolia Interior y Shaanxi."),
    ("Damodar (Jharia, Raniganj)", 86.4, 23.75, "carbon", "Carbón de coque de la siderurgia india (Jharkhand y Bengala Occidental)."),
    ("Korba y Talcher", 82.7, 22.3, "carbon", "Grandes minas a cielo abierto del carbón térmico indio."),
    ("Kalimantan", 116.5, -0.8, "carbon", "Indonesia es el primer exportador mundial de carbón térmico."),
    ("Quang Ninh (Tonkín)", 107.1, 21.0, "carbon", "Carbón del norte de Vietnam."),
    ("Tavan Tolgoi (Gobi)", 105.5, 43.6, "carbon", "Carbón de coque de Mongolia para la siderurgia china."),
    ("Anshan-Benxi", 123.2, 41.2, "hierro", "Hierro de Liaoning que alimentó la siderurgia de Manchuria."),
    ("Bayan Obo", 109.97, 41.8, "hierro", "Hierro y el mayor yacimiento de tierras raras del mundo."),
    ("Odisha y Jharkhand (Noamundi, Keonjhar)", 85.5, 22.0, "hierro", "La gran región del hierro de la India."),
    ("Bailadila", 81.2, 18.7, "hierro", "Hierro de Chhattisgarh."), ("Goa", 74.1, 15.4, "hierro", "Hierro exportado por Mormugao."),
    ("Bangka-Belitung", 106.1, -2.3, "estano", "Islas del estaño: Indonesia es uno de los primeros productores mundiales."),
    ("Kinta (Perak)", 101.1, 4.6, "estano", "El antiguo distrito del estaño de Malasia, hoy casi agotado."),
    ("Gejiu (Yunnan)", 103.15, 23.35, "estano", "La «capital del estaño» de China."),
    ("Man Maw (estado Wa, Myanmar)", 99.3, 22.6, "estano", "Mina de estaño del estado Wa. Myanmar produjo unas 20.000 t de estaño en 2024 y 12.000 en 2025 según el USGS."),
    ("Grasberg (Papúa)", 137.1, -4.05, "otros", "Una de las mayores minas de cobre y oro del mundo."),
    ("Morowali (Célebes)", 122.2, -2.8, "otros", "Níquel: Indonesia produce hoy más de la mitad del níquel mundial."),
    ("Bauxita de Odisha (Panchpatmali)", 82.9, 18.8, "otros", "Bauxita y alúmina de la India."),
    ("Oyu Tolgoi", 106.85, 43.0, "otros", "Cobre y oro del Gobi mongol."),
    ("Mica de Koderma", 85.6, 24.5, "otros", "La India fue el primer productor de mica (el manual le atribuye el 75 %)."),
]
# Llanura regada del Indo y del Punyab (trigo, arroz y algodón de regadío), trazada a mano de forma esquemática
REGADIO_INDO = [(66.8, 24.2), (68.3, 23.8), (69.0, 25.5), (70.0, 27.0), (71.0, 28.5), (72.5, 29.6), (74.0, 29.6), (76.0, 28.8),
                (78.0, 28.2), (79.6, 28.6), (78.6, 30.2), (76.6, 31.5), (75.0, 32.7), (73.5, 33.2), (72.0, 32.8), (71.0, 31.0),
                (69.5, 29.0), (68.0, 27.5), (67.3, 26.0)]
LINEAS_RELIEVE = [
    {"nombre": "Frente del Himalaya", "estilo": "falla", "leyenda": "Frente del Himalaya: contacto entre las placas índica y euroasiática",
     "nota": "La placa índica se hunde bajo la euroasiática (apartado 1.1.1).",
     "coords": [[72.6, 33.6], [74.0, 33.0], [75.6, 32.3], [77.8, 30.5], [80.0, 28.9], [83.0, 27.6], [85.5, 27.0], [88.0, 26.8], [90.5, 26.8], [92.5, 26.9], [94.5, 27.6], [95.8, 28.2]]},
    {"nombre": "Fosa de la Sonda", "estilo": "fosa", "leyenda": "Fosas oceánicas (subducción)",
     "nota": "Las placas índica y australiana se hunden bajo el arco de Sumatra y Java.",
     "coords": [[92.8, 14.0], [93.3, 10.0], [94.6, 5.5], [96.5, 2.0], [99.0, -2.0], [102.0, -5.5], [106.0, -8.3], [110.0, -9.9], [115.0, -10.9], [119.0, -11.2]]},
    {"nombre": "Fosa de Filipinas", "estilo": "fosa", "leyenda": "Fosas oceánicas (subducción)",
     "coords": [[126.4, 15.0], [127.0, 12.0], [126.9, 9.0], [127.0, 6.5], [127.6, 3.5]]},
    {"nombre": "Fosa de Manila", "estilo": "fosa", "leyenda": "Fosas oceánicas (subducción)",
     "coords": [[120.2, 21.5], [119.4, 19.0], [119.4, 16.5], [119.6, 14.3]]},
]
LINEA_QINLING = {"nombre": "Línea Qinling-Huai He (isoyeta de unos 900 mm)", "estilo": "falla",
                 "leyenda": "Línea Qinling-Huai He: China del trigo al norte, China del arroz al sur",
                 "nota": "Durante siglos la isoyeta de 900 mm separó la China del arroz de las regiones trigueras del norte (apartado 2.3.1).",
                 "coords": [[104.0, 34.0], [106.0, 33.8], [108.0, 33.8], [110.0, 33.7], [112.0, 33.5], [114.0, 33.0], [116.0, 32.8], [118.0, 33.0], [119.5, 33.4], [120.4, 33.6]]}


def poligonal(g):
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    return unary_union([x for x in getattr(g, "geoms", []) if x.geom_type in ("Polygon", "MultiPolygon")])


def rejilla_dem(ruta):
    d = xr.open_dataset(ruta)["topography"]
    d = d.sel(longitude=slice(O, E), latitude=slice(S, N))
    a = d.values[::-1, :]  # norte arriba
    return a, from_origin(float(d.longitude.min()) - PASO / 2, float(d.latitude.max()) + PASO / 2, PASO, PASO)


def poligonizar(rejilla, tr, tierra, min_area=0.03, suavizado=0.04):
    piezas = {}
    for geom, v in features.shapes(rejilla.astype("int32"), mask=rejilla > 0, transform=tr):
        piezas.setdefault(int(v), []).append(shape(geom))
    out = {}
    for v, gs in piezas.items():
        g = unary_union([x for x in gs if x.area >= min_area])
        if g.is_empty:
            continue
        g = g.buffer(suavizado).buffer(-suavizado).intersection(tierra)
        g = poligonal(g)
        if not g.is_empty:
            out[v] = g
    return out


def relieve(regiones, dem, tr, tierra):
    H, W = dem.shape
    cat = np.zeros((H, W), dtype="int16")
    unidad = np.full((H, W), -1, dtype="int32")
    sierra = np.zeros((H, W), dtype=bool)
    nombres = []
    sel = []
    for f in regiones["features"]:
        nom = f["properties"]["NAME"]
        if nom in UNIDADES:
            sel.append((UNIDADES[nom][2], nom, make_valid(shape(f["geometry"])).buffer(0)))
    for prio, nom, g in sorted(sel, key=lambda x: x[0]):
        u, rot, _ = UNIDADES[nom]
        m = features.rasterize([(g, 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8", all_touched=False).astype(bool)
        cat[m] = CATEGORIAS.index(u)
        unidad[m] = len(nombres)
        nombres.append((u, rot))
        if nom in SIERRAS:
            sierra |= m
    tierra_m = features.rasterize([(tierra, 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8", all_touched=True).astype(bool)
    lon = tr.c + (np.arange(W) + 0.5) * tr.a
    lat = tr.f + (np.arange(H) + 0.5) * tr.e
    LON, LAT = np.meshgrid(lon, lat)
    # 1) tierras bajas fuera de las cordilleras -> llanuras
    bajas = tierra_m & (dem < 150) & ~sierra
    cat[bajas] = CATEGORIAS.index("llanuras")
    # 2) huecos: meseta de Irán y altiplano tibetano por altitud; el resto, la unidad más próxima
    hueco = tierra_m & (cat == 0)
    iran = hueco & (LON > 44) & (LON < 71) & (LAT > 25) & (LAT < 39) & (dem >= 500)
    cat[iran] = CATEGORIAS.index("altiplano")
    unidad[iran] = len(nombres)
    nombres.append(("altiplano", "Meseta de Irán"))
    tibet = hueco & (LON > 75) & (LON < 103) & (LAT > 27) & (LAT < 40) & (dem >= 3500)
    cat[tibet] = CATEGORIAS.index("altiplano")
    unidad[tibet] = len(nombres)
    nombres.append(("altiplano", "Meseta del Tíbet"))
    hueco = tierra_m & (cat == 0)
    if hueco.any():
        _, (iy, ix) = ndimage.distance_transform_edt(cat == 0, return_indices=True)
        cat[hueco] = cat[iy[hueco], ix[hueco]]
    # unidades: las celdas que conservan la categoría de su región con nombre llevan su rótulo; el resto, uno por categoría
    cat_unidad = np.array([CATEGORIAS.index(u) for u, _ in nombres] + [0])
    valida = (unidad >= 0) & (cat == cat_unidad[np.where(unidad >= 0, unidad, len(nombres))])
    clave = np.where(valida, unidad + 100, cat)
    clave[~tierra_m] = 0
    pol = poligonizar(clave, tr, tierra, min_area=0.02)
    feats = []
    for k, g in pol.items():
        if k >= 100:
            u, rot = nombres[k - 100]
        else:
            u = CATEGORIAS[k]
            rot = NOMBRES[u] if u != "llanuras" else "Llanuras y tierras bajas (menos de 150 m)"
        feats.append((g.area, {"type": "Feature", "properties": {"u": u, "n": rot}, "geometry": mapping(g)}))
    return [f for _, f in sorted(feats, key=lambda x: -x[0])]


def altitudes(dem, tr, tierra):
    lims = [p[0] for p in PISOS]
    cl = np.digitize(dem, lims[:-1]) + 1
    tierra_m = features.rasterize([(tierra, 1)], out_shape=dem.shape, transform=tr, fill=0, dtype="uint8", all_touched=True).astype(bool)
    cl[~tierra_m] = 0
    pol = poligonizar(cl, tr, tierra, min_area=0.02, suavizado=0.03)
    return [{"type": "Feature", "properties": {"u": PISOS[k - 1][1], "n": PISOS[k - 1][2]}, "geometry": mapping(g)}
            for k, g in sorted(pol.items())]


def agro(koppen, dem, tr, tierra):
    """Esquema de sistemas agrarios (apartado 2 del manual) a partir del clima, la altitud y la posición."""
    d = json.load(open(koppen, encoding="utf-8"))
    H, W = dem.shape
    k = np.zeros((H, W), dtype="int16")
    cod = {}
    for f in d["features"]:
        c = f["properties"]["k"]
        cod.setdefault(c, len(cod) + 1)
    for f in d["features"]:
        g = make_valid(shape(f["geometry"])).buffer(0)
        m = features.rasterize([(g, 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
        k[m] = cod[f["properties"]["k"]]
    inv = {v: c for c, v in cod.items()}
    lon = tr.c + (np.arange(W) + 0.5) * tr.a
    lat = tr.f + (np.arange(H) + 0.5) * tr.e
    LON, LAT = np.meshgrid(lon, lat)
    K = np.vectorize(lambda x: inv.get(int(x), ""))(k)
    tipos = ["", "desierto", "estepa", "mediterranea", "pontica", "secano", "arroz", "plantacion", "trigo", "montana", "regadio"]
    z = np.zeros((H, W), dtype="int16")
    def poner(m, t):
        z[m & (z == 0)] = tipos.index(t)
    sur_asia = (LON > 62) & (LON < 98) & (LAT < 32)
    corea = (LON > 124) & (LON < 131) & (LAT > 33) & (LAT < 43)
    qx, qy = zip(*LINEA_QINLING["coords"])
    china_norte = (LON > 100) & (LAT >= np.interp(LON, qx, qy)) & ~corea
    poner((dem > 3500) | np.isin(K, ["ET", "EF"]), "montana")
    # (el regadío del Indo y del Punyab va antes que el desierto: es un oasis fluvial)
    indo0 = features.rasterize([(Polygon(REGADIO_INDO), 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
    poner(indo0 & (dem < 500), "regadio")
    poner(np.isin(K, ["BWh", "BWk"]), "desierto")
    poner(np.isin(K, ["Csa", "Csb"]), "mediterranea")
    poner(np.isin(K, ["Cfa", "Cfb"]) & (LON < 62), "pontica")
    poner(np.isin(K, ["BSh"]) & sur_asia, "secano")
    poner(np.isin(K, ["Aw", "As"]) & sur_asia & (dem > 300), "secano")
    poner(np.isin(K, ["Dwa", "Dwb", "Dfa", "Dfb", "Cwa", "Cfa", "Cwb"]) & china_norte & (dem < 2000), "trigo")
    poner(np.isin(K, ["BSk"]) & china_norte & (LON > 106) & (LAT < 41) & (dem < 1800), "trigo")
    poner(np.isin(K, ["Dwa", "Dwb", "Dfa", "Dfb"]) & corea & (LAT >= 40.5), "trigo")
    poner(np.isin(K, ["BSh", "BSk", "Dsa", "Dsb", "Dsc", "Dfb", "Dfc", "Dwb", "Dwc", "Dwa"]), "estepa")
    poner(np.isin(K, ["Af"]) & (LAT < 8), "plantacion")
    poner(np.isin(K, ["Af", "Am", "Aw", "As", "Cwa", "Cwb", "Cfa", "Cfb", "Cwc", "Dwa", "Dfa"]), "arroz")
    tierra_m = features.rasterize([(tierra, 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8", all_touched=True).astype(bool)
    z[~tierra_m] = 0
    hueco = tierra_m & (z == 0)
    if hueco.any():
        _, (iy, ix) = ndimage.distance_transform_edt(z == 0, return_indices=True)
        z[hueco] = z[iy[hueco], ix[hueco]]
    z = ndimage.median_filter(z, size=3) * tierra_m
    pol = poligonizar(z, tr, tierra, min_area=0.05, suavizado=0.05)
    return [{"type": "Feature", "properties": {"u": tipos[v]}, "geometry": mapping(g)} for v, g in pol.items()]


def escribir_puntos(carpeta):
    """puntos.json (picos, ciudades, rótulos, industria y recursos) y lineas.json; no necesita los datos de partida."""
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
    json.dump({"relieve": LINEAS_RELIEVE, "qinling": LINEA_QINLING}, open(os.path.join(carpeta, "lineas.json"), "w", encoding="utf-8"), ensure_ascii=False)


def main(regiones, adm1, paises, dem_nc, koppen, carpeta):
    pr = json.load(open(paises, encoding="utf-8"))
    tierra = unary_union([make_valid(shape(f["geometry"])).buffer(0) for f in pr["features"]]).buffer(0)
    dem, tr = rejilla_dem(dem_nc)
    reg = json.load(open(regiones, encoding="utf-8"))

    feats = relieve(reg, dem, tr, tierra)
    json.dump({"type": "FeatureCollection", "features": feats}, open(os.path.join(carpeta, "relieve.geojson"), "w", encoding="utf-8"), ensure_ascii=False)
    alt = altitudes(dem, tr, tierra)
    json.dump({"type": "FeatureCollection", "features": alt}, open(os.path.join(carpeta, "altitud.geojson"), "w", encoding="utf-8"), ensure_ascii=False)
    ag = agro(koppen, dem, tr, tierra)
    json.dump({"type": "FeatureCollection", "features": ag}, open(os.path.join(carpeta, "agro.geojson"), "w", encoding="utf-8"))

    a = json.load(open(adm1, encoding="utf-8"))
    est = [f for f in a["features"] if f["properties"]["adm0_a3"] in ("CHN", "IND") and "~" not in f["properties"]["iso_3166_2"]]
    json.dump({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"id": f["properties"]["iso_3166_2"]}, "geometry": f["geometry"]} for f in est]},
        open(os.path.join(carpeta, "estados.geojson"), "w", encoding="utf-8"), ensure_ascii=False)

    escribir_puntos(carpeta)
    print(len(feats), "unidades de relieve;", len(alt), "pisos;", len(ag), "zonas agrarias;", len(est), "provincias y estados")


if __name__ == "__main__":
    if sys.argv[1] == "--puntos":  # solo los puntos: python3 herramientas/asia_capas.py --puntos carpeta
        escribir_puntos(sys.argv[2])
    else:
        main(*sys.argv[1:7])
