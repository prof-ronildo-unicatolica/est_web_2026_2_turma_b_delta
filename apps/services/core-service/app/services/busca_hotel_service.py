import re
import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.core.database import get_mongo_db
from app.repositories.reserva_repository import AvaliacaoRepository, QuartoRepository
from app.services.foto_service import fotos_por_hotel
from app.services.reserva_service import validar_periodo


class BuscaHotelService:
    def __init__(self, db: Session):
        self.db = db
        self.quartos = QuartoRepository(db)
        self.avaliacoes = AvaliacaoRepository(db)

    async def buscar(
        self,
        cidade: str,
        check_in: date,
        check_out: date,
        adultos: int,
        criancas: int,
        estrelas: int | None = None,
        incluir_ocupados: bool = False,
    ) -> list[dict]:
        validar_periodo(check_in, check_out)

        if adultos < 0 or criancas < 0 or adultos + criancas < 1:
            raise ValueError("Informe pelo menos um hospede.")

        cidade = cidade.strip()
        if not cidade:
            raise ValueError("Informe uma cidade.")

        filtro = {
            "cidade.nome": {
                "$regex": f"^{re.escape(cidade)}$",
                "$options": "i",
            }
        }

        if estrelas is not None:
            filtro["estrelas"] = estrelas

        mongo_db = get_mongo_db()
        documentos = await mongo_db["catalogo_hoteis"].find(filtro).to_list(
            length=None
        )

        if not documentos:
            return []

        hotel_ids = [
            uuid.UUID(documento["_id"])
            for documento in documentos
        ]

        filtros_quartos = dict(
            hotel_ids=hotel_ids,
            check_in=check_in,
            check_out=check_out,
            capacidade_minima=adultos + criancas,
            adultos=adultos,
            criancas=criancas,
        )

        if incluir_ocupados:
            quartos_consultados = self.quartos.listar_com_disponibilidade_por_hoteis(**filtros_quartos)
        else:
            quartos_consultados = (
                (quarto, True)
                for quarto in self.quartos.listar_disponiveis_por_hoteis(**filtros_quartos)
            )

        quartos_por_hotel = {}

        for quarto, disponivel in quartos_consultados:
            hotel_id = str(quarto.hotel_id)

            dados_quarto = {
                "id": str(quarto.id),
                "numero": quarto.numero,
                "tipo": quarto.tipo,
                "capacidade": quarto.capacidade,
                "max_adultos": quarto.max_adultos if quarto.max_adultos is not None else quarto.capacidade,
                "max_criancas": quarto.max_criancas if quarto.max_criancas is not None else quarto.capacidade,
                "preco_diaria": float(quarto.preco_diaria),
            }
            if incluir_ocupados:
                dados_quarto["disponivel"] = disponivel
            quartos_por_hotel.setdefault(hotel_id, []).append(dados_quarto)

        medias = self.avaliacoes.medias_por_hotel(hotel_ids)
        fotos = fotos_por_hotel(self.db, hotel_ids)
        resultados = []

        for documento in documentos:
            hotel_id = documento["_id"]
            quartos = quartos_por_hotel.get(hotel_id, [])

            if not quartos:
                continue

            albuns = fotos.get(hotel_id, {"hotel": [], "quartos": {}})
            for quarto in quartos:
                quarto["fotos"] = albuns["quartos"].get(quarto["id"], [])

            resultados.append({
                "id": hotel_id,
                "nome": documento.get("nome"),
                "cidade": documento.get("cidade"),
                "estrelas": documento.get("estrelas"),
                "media_avaliacoes": medias.get(hotel_id),
                "endereco": documento.get("endereco"),
                "descricao": documento.get("descricao"),
                "latitude": documento.get("latitude"),
                "longitude": documento.get("longitude"),
                "comodidades": documento.get("comodidades", []),
                "fotos": albuns["hotel"],
                "quartos": quartos,
            })

        return resultados
