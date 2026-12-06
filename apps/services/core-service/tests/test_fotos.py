"""Fotos de hoteis e quartos: conferencia da imagem, album (capa e ordem),
arquivo servido, remocao junto com o hotel ou quarto, falhas do MongoDB e
fotos na busca."""

import asyncio
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from bson import ObjectId
from gridfs.errors import NoFile
from PIL import Image
from pymongo.errors import ServerSelectionTimeoutError
from sqlalchemy.exc import OperationalError

from app.core import armazenamento_fotos as modulo_armazenamento
from app.core.armazenamento_fotos import (
    ArmazenamentoGridFS,
    ArmazenamentoIndisponivelError,
    get_armazenamento_fotos,
)
from app.main import app
from app.models.foto import Foto
from app.models.hotel import Cidade, Hotel
from app.models.reserva import Hospede, Quarto, Reserva
from app.services import busca_hotel_service
from app.services.busca_hotel_service import BuscaHotelService
from app.services.foto_service import FotoService, preparar_foto


def imagem(
    formato="JPEG", tamanho=(1600, 1200), modo="RGB", cor=(30, 120, 200), **opcoes
):
    saida = io.BytesIO()
    Image.new(modo, tamanho, cor).save(saida, formato, **opcoes)
    return saida.getvalue()


PEQUENA = imagem(tamanho=(64, 48))


def abrir(dados: bytes) -> Image.Image:
    return Image.open(io.BytesIO(dados))


def enviar(
    cliente, rota, dados=PEQUENA, nome="foto.jpg", tipo="image/jpeg", headers=None
):
    return cliente.post(rota, files={"arquivo": (nome, dados, tipo)}, headers=headers)


@pytest.fixture
def cenario(db_session):
    cidade = Cidade(nome="Quixada", uf="CE")
    db_session.add(cidade)
    db_session.flush()
    hotel = Hotel(nome="Pousada Pedra da Galinha Choca", cidade_id=cidade.id)
    db_session.add(hotel)
    db_session.flush()
    quarto = Quarto(
        hotel_id=hotel.id,
        numero="101",
        tipo="standard",
        capacidade=2,
        adultos_inclusos=2,
        preco_diaria=Decimal("180.00"),
    )
    db_session.add(quarto)
    db_session.commit()
    return {
        "hotel": hotel.id,
        "quarto": quarto.id,
        "fotos_do_hotel": f"/api/v1/hoteis/{hotel.id}/fotos",
        "fotos_do_quarto": f"/api/v1/quartos/{quarto.id}/fotos",
    }


# --- conferencia da imagem ---------------------------------------------------


def test_foto_e_girada_reduzida_e_salva_em_webp_sem_exif():
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: tirada com o celular em pe
    exif[0x010F] = "Camera de Teste"  # Make
    preparada = preparar_foto(imagem(tamanho=(1600, 1200), exif=exif))

    assert (preparada.largura, preparada.altura) == (960, 1280)
    grande, miniatura = abrir(preparada.grande), abrir(preparada.miniatura)
    assert grande.format == miniatura.format == "WEBP"
    assert (grande.size, miniatura.size) == ((960, 1280), (300, 400))
    for foto in (grande, miniatura):
        assert len(foto.getexif()) == 0
        assert "exif" not in foto.info


def test_foto_pequena_nao_e_ampliada():
    preparada = preparar_foto(imagem("PNG", tamanho=(300, 200)))

    assert (preparada.largura, preparada.altura) == (300, 200)
    assert abrir(preparada.miniatura).size == (300, 200)


def test_png_transparente_ganha_fundo_branco():
    preparada = preparar_foto(
        imagem("PNG", tamanho=(50, 50), modo="RGBA", cor=(0, 0, 0, 0))
    )

    assert all(
        canal >= 250
        for canal in abrir(preparada.grande).convert("RGB").getpixel((25, 25))
    )


@pytest.mark.parametrize(
    ("dados", "mensagem"),
    [
        (b"isto nao e uma foto", "não é uma imagem válida"),
        (imagem("GIF", modo="P", cor=1), "Envie uma foto JPEG, PNG ou WebP."),
        (imagem()[:2000], "não é uma imagem válida"),
    ],
    ids=["texto", "gif", "jpeg-cortado"],
)
def test_rejeita_arquivo_que_nao_e_foto_aceita(
    admin_client, cenario, armazenamento_fotos, dados, mensagem
):
    resposta = enviar(admin_client, cenario["fotos_do_hotel"], dados)

    assert resposta.status_code == 422
    assert mensagem in resposta.json()["detail"]
    assert armazenamento_fotos.arquivos == {}


def test_rejeita_foto_acima_de_5_mb(admin_client, cenario):
    resposta = enviar(
        admin_client, cenario["fotos_do_hotel"], b"0" * (5 * 1024 * 1024 + 1)
    )

    assert resposta.status_code == 413
    assert "5 MB" in resposta.json()["detail"]


def test_rejeita_resolucao_alta_demais(admin_client, cenario):
    # Preto e branco comprime bem: o arquivo e pequeno, mas tem 48 megapixels.
    enorme = imagem("PNG", tamanho=(8000, 6000), modo="1", cor=0)

    resposta = enviar(
        admin_client, cenario["fotos_do_hotel"], enorme, "a.png", "image/png"
    )

    assert resposta.status_code == 422
    assert "resolução alta demais" in resposta.json()["detail"]


# --- album -------------------------------------------------------------------


def test_admin_envia_fotos_e_a_primeira_vira_capa(
    admin_client, client, cenario, armazenamento_fotos
):
    primeira = enviar(
        admin_client, cenario["fotos_do_hotel"], imagem(tamanho=(1600, 1200))
    )
    segunda = enviar(
        admin_client,
        cenario["fotos_do_hotel"],
        imagem("PNG", (800, 600)),
        "b.png",
        "image/png",
    )

    assert primeira.status_code == 201, primeira.text
    assert {k: primeira.json()[k] for k in ("ordem", "largura", "altura")} == {
        "ordem": 0,
        "largura": 1280,
        "altura": 960,
    }
    assert segunda.json()["ordem"] == 1
    # Ver as fotos e publico.
    album = client.get(cenario["fotos_do_hotel"]).json()
    assert [foto["id"] for foto in album] == [
        primeira.json()["id"],
        segunda.json()["id"],
    ]
    # A foto reduzida e a miniatura de cada uma.
    assert len(armazenamento_fotos.arquivos) == 4


def test_so_administrador_envia_ordena_e_apaga(client, criar_usuario, cenario):
    _, hospede = criar_usuario("maria@teste.com", "Maria")
    foto = f"/api/v1/fotos/{uuid.uuid4()}"

    assert enviar(client, cenario["fotos_do_hotel"]).status_code == 401
    assert (
        enviar(client, cenario["fotos_do_quarto"], headers=hospede).status_code == 403
    )
    assert client.patch(foto, json={"posicao": 0}, headers=hospede).status_code == 403
    assert client.delete(foto, headers=hospede).status_code == 403
    assert client.delete(foto).status_code == 401


def test_album_aceita_ate_10_fotos(admin_client, cenario):
    for _ in range(10):
        assert enviar(admin_client, cenario["fotos_do_hotel"]).status_code == 201

    resposta = enviar(admin_client, cenario["fotos_do_hotel"])

    assert resposta.status_code == 409
    assert "10 fotos" in resposta.json()["detail"]


def test_mover_foto_reordena_o_album(admin_client, cenario):
    ids = [
        enviar(admin_client, cenario["fotos_do_hotel"]).json()["id"] for _ in range(3)
    ]

    resposta = admin_client.patch(f"/api/v1/fotos/{ids[2]}", json={"posicao": 0})

    assert resposta.status_code == 200, resposta.text
    assert [(foto["id"], foto["ordem"]) for foto in resposta.json()] == [
        (ids[2], 0),
        (ids[0], 1),
        (ids[1], 2),
    ]
    # Posicao alem do fim leva a foto para o fim.
    admin_client.patch(f"/api/v1/fotos/{ids[2]}", json={"posicao": 99})
    assert [
        foto["id"] for foto in admin_client.get(cenario["fotos_do_hotel"]).json()
    ] == ids
    assert (
        admin_client.patch(f"/api/v1/fotos/{ids[0]}", json={"posicao": -1}).status_code
        == 422
    )


def test_apagar_foto_renumera_o_album_e_apaga_os_arquivos(
    admin_client, cenario, armazenamento_fotos
):
    ids = [
        enviar(admin_client, cenario["fotos_do_hotel"]).json()["id"] for _ in range(3)
    ]

    assert admin_client.delete(f"/api/v1/fotos/{ids[1]}").status_code == 204

    album = admin_client.get(cenario["fotos_do_hotel"]).json()
    assert [(foto["id"], foto["ordem"]) for foto in album] == [(ids[0], 0), (ids[2], 1)]
    assert len(armazenamento_fotos.arquivos) == 4
    assert admin_client.get(f"/api/v1/fotos/{ids[1]}").status_code == 404
    assert admin_client.delete(f"/api/v1/fotos/{ids[1]}").status_code == 404


def test_arquivo_da_foto_e_webp_com_cache_longo(client, admin_client, cenario):
    foto = enviar(
        admin_client, cenario["fotos_do_hotel"], imagem(tamanho=(1600, 1200))
    ).json()

    resposta = client.get(f"/api/v1/fotos/{foto['id']}")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "image/webp"
    assert "immutable" in resposta.headers["cache-control"]
    assert abrir(resposta.content).size == (1280, 960)
    miniatura = client.get(
        f"/api/v1/fotos/{foto['id']}", params={"tamanho": "miniatura"}
    )
    assert abrir(miniatura.content).size == (400, 300)
    assert client.get(f"/api/v1/fotos/{foto['id']}?tamanho=enorme").status_code == 422
    assert client.get(f"/api/v1/fotos/{uuid.uuid4()}").status_code == 404


def test_fotos_do_quarto_ficam_fora_do_album_do_hotel(
    admin_client, client, cenario, db_session
):
    do_quarto = enviar(admin_client, cenario["fotos_do_quarto"]).json()
    do_hotel = enviar(admin_client, cenario["fotos_do_hotel"]).json()

    assert [foto["id"] for foto in client.get(cenario["fotos_do_quarto"]).json()] == [
        do_quarto["id"]
    ]
    assert [foto["id"] for foto in client.get(cenario["fotos_do_hotel"]).json()] == [
        do_hotel["id"]
    ]
    # Cada album tem a sua capa.
    assert do_quarto["ordem"] == do_hotel["ordem"] == 0
    # A foto do quarto tambem guarda o hotel: a busca pega tudo numa consulta.
    assert db_session.get(Foto, uuid.UUID(do_quarto["id"])).hotel_id == cenario["hotel"]


def test_hotel_quarto_ou_foto_inexistente_responde_404(admin_client):
    outro = uuid.uuid4()

    assert enviar(admin_client, f"/api/v1/hoteis/{outro}/fotos").status_code == 404
    assert enviar(admin_client, f"/api/v1/quartos/{outro}/fotos").status_code == 404
    assert admin_client.get(f"/api/v1/hoteis/{outro}/fotos").status_code == 404
    assert admin_client.get(f"/api/v1/quartos/{outro}/fotos").status_code == 404
    assert (
        admin_client.patch(f"/api/v1/fotos/{outro}", json={"posicao": 0}).status_code
        == 404
    )


# --- remocao do hotel ou do quarto -------------------------------------------


def test_remover_quarto_apaga_so_os_arquivos_dele(
    admin_client, cenario, armazenamento_fotos
):
    enviar(admin_client, cenario["fotos_do_hotel"])
    arquivos_do_hotel = dict(armazenamento_fotos.arquivos)
    enviar(admin_client, cenario["fotos_do_quarto"])

    assert (
        admin_client.delete(f"/api/v1/quartos/{cenario['quarto']}").status_code == 204
    )

    assert armazenamento_fotos.arquivos == arquivos_do_hotel


def test_remover_hotel_apaga_os_arquivos_dele_e_dos_quartos(
    admin_client, cenario, armazenamento_fotos
):
    enviar(admin_client, cenario["fotos_do_hotel"])
    enviar(admin_client, cenario["fotos_do_quarto"])

    assert admin_client.delete(f"/api/v1/hoteis/{cenario['hotel']}").status_code == 204

    assert armazenamento_fotos.arquivos == {}


def test_hotel_com_reserva_continua_com_as_fotos(
    admin_client, cenario, armazenamento_fotos, db_session
):
    enviar(admin_client, cenario["fotos_do_hotel"])
    enviar(admin_client, cenario["fotos_do_quarto"])
    hospede = Hospede(nome="Maria", cpf="12345678901", email="maria@teste.com")
    db_session.add(hospede)
    db_session.flush()
    entrada = date.today() + timedelta(days=10)
    db_session.add(
        Reserva(
            hospede_id=hospede.id,
            quarto_id=cenario["quarto"],
            check_in=entrada,
            check_out=entrada + timedelta(days=2),
            hospedes_quantidade=2,
            status="confirmada",
            valor_total=Decimal("360.00"),
        )
    )
    db_session.commit()
    antes = dict(armazenamento_fotos.arquivos)

    assert admin_client.delete(f"/api/v1/hoteis/{cenario['hotel']}").status_code == 409
    assert (
        admin_client.delete(f"/api/v1/quartos/{cenario['quarto']}").status_code == 409
    )

    assert armazenamento_fotos.arquivos == antes


# --- falhas do MongoDB e do PostgreSQL ---------------------------------------


class ArmazenamentoForaDoAr:
    def salvar(self, dados, nome, metadados):
        raise ArmazenamentoIndisponivelError()

    def ler(self, arquivo_id):
        raise ArmazenamentoIndisponivelError()

    def apagar(self, arquivo_id):
        raise ArmazenamentoIndisponivelError()


def test_mongodb_fora_do_ar_responde_503_sem_gravar_a_foto(
    admin_client, cenario, db_session
):
    app.dependency_overrides[get_armazenamento_fotos] = ArmazenamentoForaDoAr

    resposta = enviar(admin_client, cenario["fotos_do_hotel"])

    assert resposta.status_code == 503
    assert (
        resposta.json()["detail"]
        == "Armazenamento de fotos temporariamente indisponível."
    )
    assert db_session.query(Foto).count() == 0


def test_apagar_foto_com_mongodb_fora_do_ar_tira_a_foto_do_album(
    admin_client, cenario, db_session
):
    foto = enviar(admin_client, cenario["fotos_do_hotel"]).json()
    app.dependency_overrides[get_armazenamento_fotos] = ArmazenamentoForaDoAr

    # O arquivo que sobrar no MongoDB so ocupa espaco; a foto sai do album.
    assert admin_client.delete(f"/api/v1/fotos/{foto['id']}").status_code == 204
    assert db_session.query(Foto).count() == 0


def test_falha_ao_gravar_no_banco_apaga_os_arquivos_ja_salvos(
    db_session, cenario, armazenamento_fotos, monkeypatch
):
    def banco_caiu():
        raise OperationalError("COMMIT", {}, Exception("conexao perdida"))

    monkeypatch.setattr(db_session, "commit", banco_caiu)

    with pytest.raises(OperationalError):
        FotoService(db_session, armazenamento_fotos).adicionar_ao_hotel(
            cenario["hotel"], PEQUENA
        )

    assert armazenamento_fotos.arquivos == {}


class BucketFalso:
    """Faz o papel do GridFSBucket do pymongo."""

    def __init__(self, banco, bucket_name):
        assert bucket_name == "fotos"
        self.arquivos = {}

    def upload_from_stream(self, nome, dados, metadata):
        arquivo_id = ObjectId()
        self.arquivos[arquivo_id] = (dados, metadata)
        return arquivo_id

    def open_download_stream(self, arquivo_id):
        if arquivo_id not in self.arquivos:
            raise NoFile("nao encontrado")
        return io.BytesIO(self.arquivos[arquivo_id][0])

    def delete(self, arquivo_id):
        if self.arquivos.pop(arquivo_id, None) is None:
            raise NoFile("nao encontrado")


def test_gridfs_guarda_le_e_apaga(monkeypatch):
    monkeypatch.setattr(modulo_armazenamento, "GridFSBucket", BucketFalso)
    gridfs = ArmazenamentoGridFS(banco=None)

    arquivo_id = gridfs.salvar(b"webp", "a.webp", {"foto_id": "f1"})

    assert gridfs.ler(arquivo_id) == b"webp"
    assert gridfs._bucket.arquivos[ObjectId(arquivo_id)][1] == {
        "tipo": "image/webp",
        "foto_id": "f1",
    }
    gridfs.apagar(arquivo_id)
    gridfs.apagar(arquivo_id)  # de novo nao falha
    assert gridfs.ler(arquivo_id) is None
    assert gridfs.ler("id-invalido") is None


def test_gridfs_fora_do_ar_vira_erro_de_armazenamento(monkeypatch):
    class BucketForaDoAr:
        def __init__(self, banco, bucket_name):
            pass

        def falhar(self, *args, **kwargs):
            raise ServerSelectionTimeoutError("sem servidor")

        upload_from_stream = open_download_stream = delete = falhar

    monkeypatch.setattr(modulo_armazenamento, "GridFSBucket", BucketForaDoAr)
    gridfs = ArmazenamentoGridFS(banco=None)

    with pytest.raises(ArmazenamentoIndisponivelError):
        gridfs.salvar(b"x", "a.webp", {})
    with pytest.raises(ArmazenamentoIndisponivelError):
        gridfs.ler(str(ObjectId()))
    with pytest.raises(ArmazenamentoIndisponivelError):
        gridfs.apagar(str(ObjectId()))


# --- busca -------------------------------------------------------------------


class MongoFalso:
    """Copia do catalogo (catalogo_hoteis) com um hotel so."""

    def __init__(self, documentos):
        self.documentos = documentos

    def __getitem__(self, colecao):
        return self

    def find(self, filtro):
        return self

    async def to_list(self, length=None):
        return self.documentos


def test_busca_traz_as_fotos_do_hotel_e_dos_quartos_na_ordem(
    admin_client, cenario, db_session, monkeypatch
):
    capa = enviar(
        admin_client, cenario["fotos_do_hotel"], imagem(tamanho=(1600, 1200))
    ).json()
    segunda = enviar(admin_client, cenario["fotos_do_hotel"]).json()
    do_quarto = enviar(admin_client, cenario["fotos_do_quarto"]).json()
    db_session.add(
        Quarto(
            hotel_id=cenario["hotel"],
            numero="102",
            tipo="standard",
            capacidade=2,
            adultos_inclusos=2,
            preco_diaria=Decimal("180.00"),
        )
    )
    db_session.commit()
    documentos = [
        {
            "_id": str(cenario["hotel"]),
            "nome": "Pousada Pedra da Galinha Choca",
            "cidade": {"nome": "Quixada", "uf": "CE"},
            "comodidades": [],
        }
    ]
    monkeypatch.setattr(
        busca_hotel_service, "get_mongo_db", lambda: MongoFalso(documentos)
    )
    entrada = date.today() + timedelta(days=10)

    [hotel] = asyncio.run(
        BuscaHotelService(db_session).buscar(
            "Quixada", entrada, entrada + timedelta(days=2), adultos=2, criancas=0
        )
    )

    assert hotel["fotos"] == [
        {"id": capa["id"], "largura": 1280, "altura": 960},
        {"id": segunda["id"], "largura": 64, "altura": 48},
    ]
    fotos_por_quarto = {
        quarto["numero"]: quarto["fotos"] for quarto in hotel["quartos"]
    }
    assert fotos_por_quarto == {
        "101": [{"id": do_quarto["id"], "largura": 64, "altura": 48}],
        "102": [],
    }
