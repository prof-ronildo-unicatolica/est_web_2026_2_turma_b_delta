"""Regras da administracao do catalogo (Frente 2).

Os erros reaproveitam as excecoes de reserva_service, que o main.py ja
converte em 404 (nao encontrado) e 409 (conflito).

Toda mudanca que aparece na busca (Frente 3) grava um evento no outbox na
mesma transacao; o outbox-publisher publica e o catalogo-worker atualiza a
colecao catalogo_hoteis do MongoDB.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.hotel import Cidade, Comodidade, Hotel
from app.models.outbox import OutboxEvento
from app.models.reserva import (
    Quarto,
    Reserva,
    ServicoAdicional,
    StatusReserva,
    Temporada,
)
from app.services.reserva_service import (
    ConflitoDeDadosError,
    DadosInvalidosError,
    PeriodoInvalidoError,
    RecursoNaoEncontradoError,
)

EVENTO_HOTEL_ATUALIZADO = "catalogo.hotel.atualizar"


def avisar_busca(db: Session, *hotel_ids: uuid.UUID) -> None:
    """Pede ao catalogo-worker para recarregar (ou tirar da busca) cada hotel.

    Nao faz commit: o evento entra na transacao de quem chamou.
    """
    for hotel_id in dict.fromkeys(hotel_ids):
        db.add(
            OutboxEvento(
                tipo_evento=EVENTO_HOTEL_ATUALIZADO,
                agregado_id=hotel_id,
                dados={"hotel_id": str(hotel_id)},
            )
        )


class CatalogoService:
    def __init__(self, db: Session):
        self.db = db

    # --- auxiliares -----------------------------------------------------

    def _salvar(self, objeto):
        self.db.add(objeto)
        self.db.commit()
        self.db.refresh(objeto)
        return objeto

    def _remover(self, objeto) -> None:
        self.db.delete(objeto)
        self.db.commit()

    def buscar_hotel(self, hotel_id: uuid.UUID) -> Hotel:
        hotel = (
            self.db.query(Hotel)
            .options(joinedload(Hotel.cidade), joinedload(Hotel.comodidades))
            .filter(Hotel.id == hotel_id)
            .first()
        )
        if hotel is None:
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        return hotel

    # --- comodidades ----------------------------------------------------

    def criar_comodidade(self, nome: str) -> Comodidade:
        existente = (
            self.db.query(Comodidade)
            .filter(func.lower(Comodidade.nome) == nome.lower())
            .first()
        )
        if existente:
            raise ConflitoDeDadosError(f"A comodidade '{nome}' ja existe.")
        return self._salvar(Comodidade(nome=nome))

    def listar_comodidades(self) -> list[Comodidade]:
        return self.db.query(Comodidade).order_by(Comodidade.nome).all()

    def remover_comodidade(self, comodidade_id: uuid.UUID) -> None:
        comodidade = self.db.get(Comodidade, comodidade_id)
        if comodidade is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe comodidade com id '{comodidade_id}'."
            )
        avisar_busca(self.db, *(hotel.id for hotel in comodidade.hoteis))
        self._remover(comodidade)

    def definir_comodidades_do_hotel(
        self, hotel_id: uuid.UUID, comodidade_ids: list[uuid.UUID]
    ) -> Hotel:
        hotel = self.buscar_hotel(hotel_id)
        ids = set(comodidade_ids)
        comodidades = (
            self.db.query(Comodidade).filter(Comodidade.id.in_(ids)).all()
            if ids
            else []
        )
        faltando = ids - {c.id for c in comodidades}
        if faltando:
            raise RecursoNaoEncontradoError(
                f"Comodidades inexistentes: {', '.join(map(str, faltando))}."
            )
        hotel.comodidades = comodidades
        avisar_busca(self.db, hotel.id)
        return self._salvar(hotel)

    # --- hotel ----------------------------------------------------------

    def atualizar_hotel(self, hotel_id: uuid.UUID, dados: dict) -> Hotel:
        hotel = self.buscar_hotel(hotel_id)
        cidade_id = dados.get("cidade_id")
        if cidade_id is not None and self.db.get(Cidade, cidade_id) is None:
            raise RecursoNaoEncontradoError(f"Nao existe cidade com id '{cidade_id}'.")
        for campo, valor in dados.items():
            setattr(hotel, campo, valor)
        # Inclusive "ativo": false, que tira o hotel da busca.
        avisar_busca(self.db, hotel.id)
        return self._salvar(hotel)

    def remover_hotel(self, hotel_id: uuid.UUID) -> None:
        hotel = self.buscar_hotel(hotel_id)
        # Apagar o hotel apagaria em cascata quartos e reservas; para nao
        # perder historico, so remove hotel cujos quartos nunca foram reservados.
        tem_reserva = (
            self.db.query(Reserva.id)
            .join(Quarto, Reserva.quarto_id == Quarto.id)
            .filter(Quarto.hotel_id == hotel_id)
            .first()
        )
        if tem_reserva:
            raise ConflitoDeDadosError(
                "O hotel tem reservas registradas e nao pode ser removido."
            )
        avisar_busca(self.db, hotel.id)
        self._remover(hotel)

    # --- cidades --------------------------------------------------------

    def _buscar_cidade(self, cidade_id: uuid.UUID) -> Cidade:
        cidade = self.db.get(Cidade, cidade_id)
        if cidade is None:
            raise RecursoNaoEncontradoError(f"Nao existe cidade com id '{cidade_id}'.")
        return cidade

    def atualizar_cidade(self, cidade_id: uuid.UUID, dados: dict) -> Cidade:
        cidade = self._buscar_cidade(cidade_id)
        nome = dados.get("nome")
        if nome is not None:
            outra = (
                self.db.query(Cidade.id)
                .filter(func.lower(Cidade.nome) == nome.lower(), Cidade.id != cidade.id)
                .first()
            )
            if outra:
                raise ConflitoDeDadosError(f"Ja existe uma cidade chamada '{nome}'.")
        for campo, valor in dados.items():
            setattr(cidade, campo, valor)
        # A busca filtra pelo nome da cidade gravado em cada hotel.
        avisar_busca(self.db, *(hotel.id for hotel in cidade.hoteis))
        return self._salvar(cidade)

    def remover_cidade(self, cidade_id: uuid.UUID) -> None:
        cidade = self._buscar_cidade(cidade_id)
        if self.db.query(Hotel.id).filter(Hotel.cidade_id == cidade_id).first():
            raise ConflitoDeDadosError(
                "A cidade tem hoteis cadastrados; remova ou mova os hoteis antes."
            )
        self._remover(cidade)

    # --- quartos --------------------------------------------------------

    def _buscar_quarto(self, quarto_id: uuid.UUID) -> Quarto:
        quarto = self.db.get(Quarto, quarto_id)
        if quarto is None:
            raise RecursoNaoEncontradoError(f"Nao existe quarto com id '{quarto_id}'.")
        return quarto

    def atualizar_quarto(self, quarto_id: uuid.UUID, dados: dict) -> Quarto:
        quarto = self._buscar_quarto(quarto_id)
        capacidade = dados.get("capacidade", quarto.capacidade)
        inclusos = dados.get("adultos_inclusos", quarto.adultos_inclusos)
        if inclusos > capacidade:
            raise DadosInvalidosError(
                "adultos_inclusos nao pode passar da capacidade do quarto."
            )
        max_adultos = dados.get("max_adultos", quarto.max_adultos)
        max_criancas = dados.get("max_criancas", quarto.max_criancas)
        if any(limite is not None and limite > capacidade for limite in (max_adultos, max_criancas)):
            raise DadosInvalidosError("Os limites por faixa não podem exceder a capacidade total.")
        if {"capacidade", "max_adultos", "max_criancas"} & dados.keys():
            # Diminuir a capacidade nao pode invalidar reserva que ainda vai ocorrer.
            maior_total, maior_adultos, maior_criancas = (
                self.db.query(
                    func.max(Reserva.hospedes_quantidade),
                    func.max(Reserva.adultos),
                    func.max(Reserva.criancas),
                )
                .filter(
                    Reserva.quarto_id == quarto.id,
                    Reserva.status.in_(StatusReserva.ATIVAS),
                )
                .one()
            )
            if (
                (maior_total or 0) > capacidade
                or (max_adultos is not None and (maior_adultos or 0) > max_adultos)
                or (max_criancas is not None and (maior_criancas or 0) > max_criancas)
            ):
                raise ConflitoDeDadosError(
                    "Ha reservas em andamento com mais hospedes que a nova capacidade."
                )
        numero = dados.get("numero")
        if numero is not None and numero != quarto.numero:
            repetido = (
                self.db.query(Quarto.id)
                .filter(Quarto.hotel_id == quarto.hotel_id, Quarto.numero == numero)
                .first()
            )
            if repetido:
                raise ConflitoDeDadosError(
                    f"O hotel ja tem um quarto com o numero '{numero}'."
                )
        for campo, valor in dados.items():
            setattr(quarto, campo, valor)
        avisar_busca(self.db, quarto.hotel_id)
        return self._salvar(quarto)

    def remover_quarto(self, quarto_id: uuid.UUID) -> None:
        quarto = self._buscar_quarto(quarto_id)
        # Reservas antigas fazem parte do historico; quarto ja reservado fica.
        if self.db.query(Reserva.id).filter(Reserva.quarto_id == quarto.id).first():
            raise ConflitoDeDadosError(
                "O quarto tem reservas registradas e nao pode ser removido."
            )
        avisar_busca(self.db, quarto.hotel_id)
        self._remover(quarto)

    # --- temporadas -----------------------------------------------------

    def atualizar_temporada(self, temporada_id: uuid.UUID, dados: dict) -> Temporada:
        temporada = self.db.get(Temporada, temporada_id)
        if temporada is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe temporada com id '{temporada_id}'."
            )
        inicio = dados.get("data_inicio", temporada.data_inicio)
        fim = dados.get("data_fim", temporada.data_fim)
        if fim < inicio:
            raise PeriodoInvalidoError(
                "A data final da temporada nao pode ser anterior a inicial."
            )
        mesmo_escopo = (
            Temporada.hotel_id.is_(None)
            if temporada.hotel_id is None
            else Temporada.hotel_id == temporada.hotel_id
        )
        sobreposta = (
            self.db.query(Temporada.id)
            .filter(
                mesmo_escopo,
                Temporada.id != temporada.id,
                Temporada.data_inicio <= fim,
                Temporada.data_fim >= inicio,
            )
            .first()
        )
        if sobreposta:
            escopo = "esse hotel" if temporada.hotel_id else "a rede toda"
            raise ConflitoDeDadosError(
                f"Ja existe uma temporada para {escopo} nesse periodo."
            )
        for campo, valor in dados.items():
            setattr(temporada, campo, valor)
        return self._salvar(temporada)

    # --- servicos adicionais --------------------------------------------

    def atualizar_servico(self, servico_id: uuid.UUID, dados: dict) -> ServicoAdicional:
        servico = self.db.get(ServicoAdicional, servico_id)
        if servico is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe servico adicional com id '{servico_id}'."
            )
        nome = dados.get("nome")
        if nome is not None:
            repetido = (
                self.db.query(ServicoAdicional.id)
                .filter(
                    func.lower(ServicoAdicional.nome) == nome.lower(),
                    ServicoAdicional.id != servico.id,
                )
                .first()
            )
            if repetido:
                raise ConflitoDeDadosError(f"O servico '{nome}' ja esta cadastrado.")
        # Reservas ja feitas guardam nome e preco do servico na epoca;
        # editar aqui so afeta reservas novas.
        for campo, valor in dados.items():
            setattr(servico, campo, valor)
        return self._salvar(servico)
