import re
import xml.etree.ElementTree as ET
import psycopg

DB_URL = "postgresql://postgres:postgres@127.0.0.1:5432/geoubs"
KML_PATH = "vila_haro.kml"
CNES_UBS = "2757141"  # USF Vila Haro


def extrair_cor_style(style_url):
    # No Google My Maps, o styleUrl costuma vir como #poly-0F9D58-3001-128...
    if not style_url:
        return "#3388ff"
    m = re.search(r"poly-([0-9A-Fa-f]{6})", style_url)
    return f"#{m.group(1)}" if m else "#3388ff"


def importar():
    ns = {"kml": "http://www.opengis.net/kml/2.2"}
    tree = ET.parse(KML_PATH)
    root = tree.getroot()

    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nome FROM ubs WHERE cnes = %s", (CNES_UBS,))
            ubs = cur.fetchone()
            if not ubs:
                raise RuntimeError(f"UBS com CNES {CNES_UBS} não encontrada.")
            ubs_id, ubs_nome = ubs

            # Limpa microáreas anteriores dessa UBS para evitar duplicidade
            cur.execute("DELETE FROM ubs_microareas WHERE ubs_id = %s", (ubs_id,))

            inseridas = 0
            for pm in root.findall(".//kml:Placemark", ns):
                polygons = pm.findall(".//kml:Polygon", ns)
                if not polygons:
                    continue

                nome_el = pm.find("kml:name", ns)
                desc_el = pm.find("kml:description", ns)
                style_el = pm.find("kml:styleUrl", ns)

                nome = nome_el.text.strip() if nome_el is not None and nome_el.text else f"Microárea {inseridas + 1}"
                descricao = desc_el.text.strip() if desc_el is not None and desc_el.text else None
                cor = extrair_cor_style(style_el.text.strip() if style_el is not None and style_el.text else "")

                aneis = []
                for poly in polygons:
                    coords_el = poly.find(".//kml:outerBoundaryIs/kml:LinearRing/kml:coordinates", ns)
                    if coords_el is None or not coords_el.text:
                        continue
                    pontos = []
                    for token in coords_el.text.strip().split():
                        partes = token.split(",")
                        pontos.append(f"{partes[0]} {partes[1]}")
                    if pontos and pontos[0] != pontos[-1]:
                        pontos.append(pontos[0])
                    if len(pontos) >= 4:
                        aneis.append(f"(({', '.join(pontos)}))")

                if not aneis:
                    continue

                wkt = f"MULTIPOLYGON({', '.join(aneis)})"
                cur.execute(
                    """
                    INSERT INTO ubs_microareas (ubs_id, nome, descricao, cor, area)
                    VALUES (%s, %s, %s, %s, ST_Multi(ST_MakeValid(ST_GeomFromText(%s, 4326))))
                    """,
                    (ubs_id, nome, descricao, cor, wkt),
                )
                inseridas += 1
                print(f"[OK] {nome} ({cor})")

        conn.commit()
    print(f"Concluído: {inseridas} microárea(s) importada(s) para {ubs_nome}.")


if __name__ == "__main__":
    importar()