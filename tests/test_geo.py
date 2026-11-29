"""Correção da orientação dos polígonos do IBGE para o D3/Vega (sem ela os mapas "pintam o mundo")."""
import nucleo as nc

ANTI = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]        # anti-horário (padrão GeoJSON / IBGE)
HORARIO = ANTI[::-1]


def test_area_assinada():
    assert nc.area_assinada(ANTI) > 0
    assert nc.area_assinada(HORARIO) < 0


def test_rebobinar_anel_externo_vira_horario():
    assert nc.area_assinada(nc.rebobinar([ANTI])[0]) < 0
    assert nc.rebobinar([HORARIO])[0] == HORARIO           # já correto: não mexe


def test_rebobinar_furo_vira_anti_horario():
    furo_horario = [[0.2, 0.2], [0.2, 0.8], [0.8, 0.8], [0.8, 0.2], [0.2, 0.2]]
    externo, furo = nc.rebobinar([ANTI, furo_horario])
    assert nc.area_assinada(externo) < 0 and nc.area_assinada(furo) > 0


def test_rebobinar_malha_multipoligono():
    malha = {"features": [
        {"geometry": {"type": "Polygon", "coordinates": [ANTI]}},
        {"geometry": {"type": "MultiPolygon", "coordinates": [[ANTI], [[[5, 5], [6, 5], [6, 6], [5, 5]]]]}},
    ]}
    nc.rebobinar_malha(malha)
    assert nc.area_assinada(malha["features"][0]["geometry"]["coordinates"][0]) < 0
    for poligono in malha["features"][1]["geometry"]["coordinates"]:
        assert nc.area_assinada(poligono[0]) < 0
