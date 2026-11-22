import xml.etree.ElementTree as ET
from collections import defaultdict
import psycopg

DB_URL = "postgresql://postgres:postgres@127.0.0.1:5432/geoubs"
KML_PATH = "abrangencia.kml"

# Mapeamento exato: Nome no KML -> CNES no banco
MAPA_CNES = {
    "USF MIGUEL NUNES": "2757095",
    "USF BISPO DOM MOREIRA - ATENAS": "9390693",
    "USF VILA ALEGRE": "2757133",
    "USF JOEL NEVES - PQ SÃO CARLOS": "2757079",
    "USF SANTA RITA": "2757117",
    "USF JUPIÁ": "2757087",
    "USF JUPIÁ - PONTAL DO FAIA": "2757087",
    "USF VILA PILOTO": "2757168",
    "USF SANTO ANDRE": "2757125",
    "USF VILA HARO": "2757141",
    "USF NOVO OESTE": "9615946",
    "USF PARANAPUNGÁ": "2757109",
    "USF INTERLAGOS": "2757060",
    "USF SANTA LUZIA": "2757052",  # Eurídice Chagas Cruz (Ipacaraí / Santa Luzia)
    "USF NOVA TRES LAGOAS": "9543333",
    "USF JD MARISTELA": "6343864",
    "USF CHÁCARA ELDORADO": "3453766",
}


def extrair_poligonos(kml_path):
    ns = {"kml": "http://www.opengis.net/kml/2.2"}
    tree = ET.parse(kml_path)
    root = tree.getroot()

    poligonos_por_cnes = defaultdict(list)

    for placemark in root.findall(".//kml:Placemark", ns):
        poly = placemark.find(".//kml:Polygon", ns)
        if poly is None:
            continue

        nome_el = placemark.find("kml:name", ns)
        coords_el = poly.find(".//kml:outerBoundaryIs/kml:LinearRing/kml:coordinates", ns)
        if nome_el is None or coords_el is None or not coords_el.text:
            continue

        nome = nome_el.text.strip()
        cnes = MAPA_CNES.get(nome)
        if not cnes:
            print(f"[AVISO] Polígono não mapeado: '{nome}'")
            continue

        pontos = []
        for token in coords_el.text.strip().split():
            partes = token.split(",")
            lon, lat = partes[0], partes[1]
            pontos.append(f"{lon} {lat}")

        # Garante anel fechado
        if pontos and pontos[0] != pontos[-1]:
            pontos.append(pontos[0])

        poligonos_por_cnes[cnes].append(f"(({', '.join(pontos)}))")

    return poligonos_por_cnes


def importar():
    poligonos_por_cnes = extrair_poligonos(KML_PATH)

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            for cnes, aneis in poligonos_por_cnes.items():
                wkt = f"MULTIPOLYGON({', '.join(aneis)})"
                cur.execute(
                    """
                    UPDATE ubs
                    SET area_abrangencia = ST_Multi(ST_MakeValid(ST_GeomFromText(%s, 4326)))
                    WHERE cnes = %s
                    RETURNING nome
                    """,
                    (wkt, cnes),
                )
                row = cur.fetchone()
                if row:
                    print(f"[OK] {cnes} - {row[0]} ({len(aneis)} polígono(s))")
                else:
                    print(f"[AVISO] CNES {cnes} não encontrado na tabela ubs.")
        conn.commit()
    print("Importação concluída.")


if __name__ == "__main__":
    importar()