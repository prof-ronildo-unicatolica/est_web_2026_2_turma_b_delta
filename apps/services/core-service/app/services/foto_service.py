"""Fotos dos hoteis e quartos. Cada hotel e cada quarto tem um album; a
primeira foto do album e a capa.

A foto enviada e conferida pelo conteudo (JPEG, PNG ou WebP de verdade, nao so
pela extensao), girada como o celular mostrou e salva em WebP em dois tamanhos.
Salvar de novo descarta os dados escondidos da foto (EXIF), como a localizacao
GPS de quem tirou.
"""

from __future__ import annotations

import io
import logging
import uuid
from dataclasses import dataclass

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.armazenamento_fotos import ArmazenamentoIndisponivelError
from app.models.foto import Foto
from app.models.hotel import Hotel
from app.models.reserva import Quarto
from app.repositories.reserva_repository import QuartoRepository
from app.services.reserva_service import (
    ConflitoDeDadosError,
    DadosInvalidosError,
    RecursoNaoEncontradoError,
)

logger = logging.getLogger("app.fotos")

LIMITE_DE_BYTES = 5 * 1024 * 1024
LIMITE_DE_PIXELS = 40_000_000
FOTOS_POR_ALBUM = 10
FORMATOS_ACEITOS = ("JPEG", "PNG", "WEBP")
LADO_DA_FOTO = 1280
LADO_DA_MINIATURA = 400
QUALIDADE_WEBP = 82


class FotoInvalidaError(DadosInvalidosError):
    """O arquivo nao e uma foto que o catalogo aceita (422)."""


class FotoGrandeDemaisError(Exception):
    """O arquivo passa de LIMITE_DE_BYTES (413)."""


@dataclass(frozen=True)
class FotoPreparada:
    grande: bytes
    miniatura: bytes
    largura: int
    altura: int


def preparar_foto(dados: bytes) -> FotoPreparada:
    if len(dados) > LIMITE_DE_BYTES:
        raise FotoGrandeDemaisError("A foto passa de 5 MB. Envie uma versão menor.")
    try:
        with Image.open(io.BytesIO(dados)) as original:
            if original.format not in FORMATOS_ACEITOS:
                raise FotoInvalidaError("Envie uma foto JPEG, PNG ou WebP.")
            if original.width * original.height > LIMITE_DE_PIXELS:
                raise FotoInvalidaError(
                    "A foto tem resolução alta demais (máximo de 40 megapixels)."
                )
            # JPEG grande ja e decodificado reduzido: gasta menos memoria.
            original.draft("RGB", (LADO_DA_FOTO, LADO_DA_FOTO))
            imagem = _sem_transparencia(ImageOps.exif_transpose(original))
    except Image.DecompressionBombError as erro:
        raise FotoInvalidaError(
            "A foto tem resolução alta demais (máximo de 40 megapixels)."
        ) from erro
    except (OSError, ValueError, SyntaxError) as erro:
        # E assim que o Pillow avisa arquivo corrompido ou que nao e imagem.
        raise FotoInvalidaError("O arquivo não é uma imagem válida.") from erro
    grande, (largura, altura) = _em_webp(imagem, LADO_DA_FOTO)
    miniatura, _ = _em_webp(imagem, LADO_DA_MINIATURA)
    return FotoPreparada(grande, miniatura, largura, altura)


def _sem_transparencia(imagem: Image.Image) -> Image.Image:
    """Tudo vira RGB; a parte transparente ganha fundo branco."""
    if imagem.mode in ("RGBA", "LA", "PA") or "transparency" in imagem.info:
        com_alfa = imagem.convert("RGBA")
        fundo = Image.new("RGB", com_alfa.size, "white")
        fundo.paste(com_alfa, mask=com_alfa.getchannel("A"))
        return fundo
    return imagem.convert("RGB")


def _em_webp(imagem: Image.Image, lado: int) -> tuple[bytes, tuple[int, int]]:
    copia = imagem.copy()
    # Reduz para caber num quadrado de `lado` sem distorcer; nunca amplia.
    copia.thumbnail((lado, lado), Image.Resampling.LANCZOS)
    saida = io.BytesIO()
    copia.save(saida, "WEBP", quality=QUALIDADE_WEBP, method=4)
    return saida.getvalue(), copia.size


def _dados_para_a_busca(foto: Foto) -> dict:
    return {"id": str(foto.id), "largura": foto.largura, "altura": foto.altura}


def fotos_por_hotel(db: Session, hotel_ids) -> dict[str, dict]:
    """Fotos de varios hoteis numa consulta so, para a busca.

    Devolve {hotel_id: {"hotel": [...], "quartos": {quarto_id: [...]}}}, com
    cada album ja na ordem (a capa primeiro).
    """
    resultado: dict[str, dict] = {}
    fotos = db.scalars(
        select(Foto)
        .where(Foto.hotel_id.in_(list(hotel_ids)))
        .order_by(Foto.ordem, Foto.criada_em)
    )
    for foto in fotos:
        albuns = resultado.setdefault(str(foto.hotel_id), {"hotel": [], "quartos": {}})
        if foto.quarto_id is None:
            albuns["hotel"].append(_dados_para_a_busca(foto))
        else:
            albuns["quartos"].setdefault(str(foto.quarto_id), []).append(
                _dados_para_a_busca(foto)
            )
    return resultado


def _renumerar(album: list[Foto]) -> None:
    for posicao, foto in enumerate(album):
        foto.ordem = posicao


class FotoService:
    def __init__(self, db: Session, armazenamento=None):
        self.db = db
        self.armazenamento = armazenamento

    # --- leitura --------------------------------------------------------

    def listar_do_hotel(self, hotel_id: uuid.UUID) -> list[Foto]:
        self._hotel(hotel_id)
        return self._album(hotel_id, None)

    def listar_do_quarto(self, quarto_id: uuid.UUID) -> list[Foto]:
        quarto = self._quarto(quarto_id)
        return self._album(quarto.hotel_id, quarto.id)

    def conteudo(self, foto_id: uuid.UUID, miniatura: bool = False) -> bytes:
        foto = self._foto(foto_id)
        dados = self.armazenamento.ler(
            foto.miniatura_id if miniatura else foto.arquivo_id
        )
        if dados is None:
            raise RecursoNaoEncontradoError(
                f"O arquivo da foto '{foto_id}' nao foi encontrado."
            )
        return dados

    # --- album ----------------------------------------------------------

    def adicionar_ao_hotel(self, hotel_id: uuid.UUID, dados: bytes) -> Foto:
        self._hotel(hotel_id)
        preparada = preparar_foto(dados)
        self._travar_hotel(hotel_id)
        return self._guardar(hotel_id, None, preparada)

    def adicionar_ao_quarto(self, quarto_id: uuid.UUID, dados: bytes) -> Foto:
        quarto = self._quarto(quarto_id)
        preparada = preparar_foto(dados)
        QuartoRepository(self.db).bloquear(quarto.id)
        return self._guardar(quarto.hotel_id, quarto.id, preparada)

    def mover(self, foto_id: uuid.UUID, posicao: int) -> list[Foto]:
        """Leva a foto para `posicao` no album; a posicao 0 e a capa."""
        foto = self._foto(foto_id)
        self._travar_album(foto)
        album = self._album(foto.hotel_id, foto.quarto_id)
        album.remove(foto)
        album.insert(min(posicao, len(album)), foto)
        _renumerar(album)
        self.db.commit()
        return album

    def apagar(self, foto_id: uuid.UUID) -> None:
        foto = self._foto(foto_id)
        self._travar_album(foto)
        restantes = [
            outra
            for outra in self._album(foto.hotel_id, foto.quarto_id)
            if outra.id != foto.id
        ]
        arquivos = [foto.arquivo_id, foto.miniatura_id]
        self.db.delete(foto)
        _renumerar(restantes)
        self.db.commit()
        self.apagar_arquivos(arquivos)

    # --- arquivos de hotel e quarto removidos ----------------------------

    def arquivos_do_hotel(self, hotel_id: uuid.UUID) -> list[str]:
        """Inclui as fotos dos quartos do hotel."""
        return self._arquivos(Foto.hotel_id == hotel_id)

    def arquivos_do_quarto(self, quarto_id: uuid.UUID) -> list[str]:
        return self._arquivos(Foto.quarto_id == quarto_id)

    def apagar_arquivos(self, arquivos: list[str]) -> None:
        """Roda depois do commit e nao desfaz a operacao: se o MongoDB falhar,
        o arquivo que sobrar so ocupa espaco."""
        for arquivo_id in arquivos:
            try:
                self.armazenamento.apagar(arquivo_id)
            except ArmazenamentoIndisponivelError:
                logger.warning("Arquivo de foto %s ficou no MongoDB.", arquivo_id)

    # --- auxiliares -------------------------------------------------------

    def _guardar(self, hotel_id, quarto_id, preparada: FotoPreparada) -> Foto:
        album = self._album(hotel_id, quarto_id)
        if len(album) >= FOTOS_POR_ALBUM:
            raise ConflitoDeDadosError(
                f"O álbum já tem {FOTOS_POR_ALBUM} fotos. Apague uma antes de enviar outra."
            )
        foto = Foto(
            id=uuid.uuid4(),
            hotel_id=hotel_id,
            quarto_id=quarto_id,
            ordem=len(album),
            largura=preparada.largura,
            altura=preparada.altura,
        )
        salvos = []
        try:
            for dados, nome in (
                (preparada.grande, f"{foto.id}.webp"),
                (preparada.miniatura, f"{foto.id}-miniatura.webp"),
            ):
                salvos.append(
                    self.armazenamento.salvar(dados, nome, {"foto_id": str(foto.id)})
                )
            foto.arquivo_id, foto.miniatura_id = salvos
            self.db.add(foto)
            self.db.commit()
        except Exception:
            # Sem a linha no PostgreSQL o arquivo nao seria usado: apaga.
            self.db.rollback()
            self.apagar_arquivos(salvos)
            raise
        return foto

    def _album(self, hotel_id, quarto_id) -> list[Foto]:
        dono = (
            Foto.quarto_id.is_(None)
            if quarto_id is None
            else Foto.quarto_id == quarto_id
        )
        return list(
            self.db.scalars(
                select(Foto)
                .where(Foto.hotel_id == hotel_id, dono)
                .order_by(Foto.ordem, Foto.criada_em)
            )
        )

    def _arquivos(self, condicao) -> list[str]:
        linhas = self.db.execute(
            select(Foto.arquivo_id, Foto.miniatura_id).where(condicao)
        ).all()
        return [arquivo for linha in linhas for arquivo in linha]

    def _travar_hotel(self, hotel_id: uuid.UUID) -> None:
        # Dois envios ao mesmo tempo nao ficam com a mesma posicao no album.
        self.db.execute(select(Hotel.id).where(Hotel.id == hotel_id).with_for_update())

    def _travar_album(self, foto: Foto) -> None:
        if foto.quarto_id is None:
            self._travar_hotel(foto.hotel_id)
        else:
            QuartoRepository(self.db).bloquear(foto.quarto_id)

    def _hotel(self, hotel_id: uuid.UUID) -> Hotel:
        hotel = self.db.get(Hotel, hotel_id)
        if hotel is None:
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        return hotel

    def _quarto(self, quarto_id: uuid.UUID) -> Quarto:
        quarto = self.db.get(Quarto, quarto_id)
        if quarto is None:
            raise RecursoNaoEncontradoError(f"Nao existe quarto com id '{quarto_id}'.")
        return quarto

    def _foto(self, foto_id: uuid.UUID) -> Foto:
        foto = self.db.get(Foto, foto_id)
        if foto is None:
            raise RecursoNaoEncontradoError(f"Nao existe foto com id '{foto_id}'.")
        return foto
