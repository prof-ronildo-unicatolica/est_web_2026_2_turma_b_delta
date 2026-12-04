import pytest


@pytest.fixture
def hoteis(admin_client):
    cidade = admin_client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    return [
        admin_client.post(
            "/api/v1/hoteis", json={"nome": nome, "cidade_id": cidade["id"]}
        ).json()
        for nome in ("Hotel Serra", "Pousada Pedra")
    ]


def test_favoritos_exigem_login(client, hoteis):
    assert client.get("/api/v1/favoritos").status_code == 401
    assert client.put(f"/api/v1/favoritos/{hoteis[0]['id']}").status_code == 401


def test_adicionar_listar_e_remover(client, criar_usuario, hoteis):
    _, cabecalho = criar_usuario("maria@teste.com")
    serra, pedra = hoteis

    for hotel in (serra, pedra, serra):  # repetir nao duplica
        resposta = client.put(f"/api/v1/favoritos/{hotel['id']}", headers=cabecalho)
        assert resposta.status_code == 204

    listados = client.get("/api/v1/favoritos", headers=cabecalho).json()
    assert [hotel["nome"] for hotel in listados] == ["Pousada Pedra", "Hotel Serra"]
    assert listados[0]["cidade"]["nome"] == "Quixada"

    for _ in range(2):  # remover de novo tambem nao da erro
        resposta = client.delete(f"/api/v1/favoritos/{pedra['id']}", headers=cabecalho)
        assert resposta.status_code == 204
    restantes = client.get("/api/v1/favoritos", headers=cabecalho).json()
    assert [hotel["id"] for hotel in restantes] == [serra["id"]]


def test_cada_usuario_ve_so_os_seus(client, criar_usuario, hoteis):
    _, maria = criar_usuario("maria@teste.com")
    _, pedro = criar_usuario("pedro@teste.com")
    client.put(f"/api/v1/favoritos/{hoteis[0]['id']}", headers=maria)

    assert client.get("/api/v1/favoritos", headers=pedro).json() == []
    assert len(client.get("/api/v1/favoritos", headers=maria).json()) == 1


def test_hotel_inexistente_returns_404(client, criar_usuario):
    _, cabecalho = criar_usuario("maria@teste.com")
    resposta = client.put(
        "/api/v1/favoritos/00000000-0000-0000-0000-000000000000", headers=cabecalho
    )
    assert resposta.status_code == 404
