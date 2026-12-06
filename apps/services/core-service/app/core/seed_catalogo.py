"""Seed de demonstracao do catalogo (Frente 2).

Cria cidades, comodidades, hoteis, quartos, temporadas e servicos adicionais
suficientes para testar busca, preco e reserva sem cadastro manual, e poe
fotos de demonstracao nos hoteis e quartos (creditos em fotos_demo/CREDITOS.md).

Pode rodar quantas vezes quiser: cada registro e procurado pela sua chave
natural (nome da cidade, nome do hotel na cidade, numero do quarto no hotel...)
e so e criado se ainda nao existir. Registros que ja existem nao sao alterados.

Uso:
    python -m app.core.seed_catalogo
    docker compose exec core-service poetry run python -m app.core.seed_catalogo
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.armazenamento_fotos import ArmazenamentoIndisponivelError
from app.models.hotel import Cidade, Comodidade, Hotel
from app.models.reserva import CobrancaServico, Quarto, ServicoAdicional, Temporada
from app.services.catalogo_service import avisar_busca
from app.services.foto_service import FotoService

COMODIDADES = [
    "Wi-Fi",
    "Piscina",
    "Estacionamento",
    "Cafe da manha incluso",
    "Ar-condicionado",
    "Academia",
    "Aceita pets",
    "Vista para o mar",
]

# Cada hotel: dados do catalogo, comodidades e quartos
# (numero, tipo, capacidade, adultos_inclusos, preco_diaria, valor_adulto_extra).
HOTEIS = [
    {
        "cidade": ("Quixada", "CE"),
        "nome": "Pousada Pedra da Galinha Choca",
        "estrelas": 3,
        "endereco": "Rua Basilio Pinto, 120 - Centro",
        "latitude": Decimal("-4.971200"),
        "longitude": Decimal("-39.015600"),
        "descricao": "Pousada simples com vista para os monolitos.",
        "comodidades": ["Wi-Fi", "Estacionamento", "Cafe da manha incluso"],
        "quartos": [
            ("101", "standard", 2, 2, "180.00", "0.00"),
            ("102", "standard", 2, 2, "180.00", "0.00"),
            ("201", "familia", 4, 2, "260.00", "60.00"),
        ],
    },
    {
        "cidade": ("Quixada", "CE"),
        "nome": "Hotel Serra do Estevao",
        "estrelas": 4,
        "endereco": "Estrada da Serra do Estevao, km 8",
        "latitude": Decimal("-4.997300"),
        "longitude": Decimal("-38.986100"),
        "descricao": "Hotel de serra com piscina e trilhas.",
        "comodidades": ["Wi-Fi", "Piscina", "Estacionamento", "Ar-condicionado"],
        "quartos": [
            ("11", "standard", 2, 2, "290.00", "0.00"),
            ("12", "luxo", 3, 2, "390.00", "90.00"),
            ("21", "familia", 5, 2, "480.00", "90.00"),
        ],
    },
    {
        "cidade": ("Fortaleza", "CE"),
        "nome": "Hotel Beira-Mar Iracema",
        "estrelas": 5,
        "endereco": "Av. Beira-Mar, 3000 - Meireles",
        "latitude": Decimal("-3.725100"),
        "longitude": Decimal("-38.497200"),
        "descricao": "Frente para o mar, perto da feirinha da Beira-Mar.",
        "comodidades": [
            "Wi-Fi",
            "Piscina",
            "Academia",
            "Ar-condicionado",
            "Vista para o mar",
            "Cafe da manha incluso",
        ],
        "quartos": [
            ("1001", "luxo", 2, 2, "620.00", "0.00"),
            ("1002", "luxo", 3, 2, "620.00", "150.00"),
            ("1201", "suite", 4, 2, "980.00", "180.00"),
        ],
    },
    {
        "cidade": ("Fortaleza", "CE"),
        "nome": "Hostel Centro Dragao do Mar",
        "estrelas": 2,
        "endereco": "Rua Dragao do Mar, 85 - Praia de Iracema",
        "latitude": Decimal("-3.721900"),
        "longitude": Decimal("-38.520400"),
        "descricao": "Hostel economico perto do centro cultural.",
        "comodidades": ["Wi-Fi", "Aceita pets"],
        "quartos": [
            ("A1", "standard", 1, 1, "95.00", "0.00"),
            ("A2", "standard", 2, 2, "140.00", "0.00"),
        ],
    },
    {
        "cidade": ("Jijoca de Jericoacoara", "CE"),
        "nome": "Pousada Duna do Por do Sol",
        "estrelas": 4,
        "endereco": "Rua Principal, 400 - Vila de Jericoacoara",
        "latitude": Decimal("-2.795600"),
        "longitude": Decimal("-40.513500"),
        "descricao": "A poucos passos da duna do por do sol.",
        "comodidades": ["Wi-Fi", "Piscina", "Vista para o mar", "Aceita pets"],
        "quartos": [
            ("1", "standard", 2, 2, "420.00", "0.00"),
            ("2", "luxo", 3, 2, "560.00", "120.00"),
            ("3", "familia", 4, 2, "690.00", "120.00"),
        ],
    },
]

# Temporadas: (nome, hotel ou None para a rede toda, inicio, fim, multiplicador).
TEMPORADAS = [
    ("Ferias de verao", None, date(2026, 12, 15), date(2027, 1, 31), "1.30"),
    ("Carnaval", None, date(2027, 2, 5), date(2027, 2, 10), "1.80"),
    ("Ferias de julho", None, date(2027, 7, 1), date(2027, 7, 31), "1.20"),
    (
        "Reveillon em Jeri",
        "Pousada Duna do Por do Sol",
        date(2026, 12, 28),
        date(2027, 1, 2),
        "2.20",
    ),
]

# Servicos: (nome, preco, cobranca).
SERVICOS = [
    ("Cafe da manha", "35.00", CobrancaServico.POR_NOITE),
    ("Estacionamento", "25.00", CobrancaServico.POR_NOITE),
    ("Translado aeroporto", "120.00", CobrancaServico.POR_ESTADIA),
    ("Passeio de buggy", "250.00", CobrancaServico.POR_ESTADIA),
]

# Fotos de demonstracao: duas por hotel (a primeira e a capa) e uma por tipo de
# quarto. Os creditos e as licencas estao em fotos_demo/CREDITOS.md.
PASTA_DAS_FOTOS = Path(__file__).parent / "fotos_demo"
FOTOS_DOS_HOTEIS = {
    "Pousada Pedra da Galinha Choca": [
        "pousada-pedra-da-galinha-choca-1.webp",
        "pousada-pedra-da-galinha-choca-2.webp",
    ],
    "Hotel Serra do Estevao": [
        "hotel-serra-do-estevao-1.webp",
        "hotel-serra-do-estevao-2.webp",
    ],
    "Hotel Beira-Mar Iracema": [
        "hotel-beira-mar-iracema-1.webp",
        "hotel-beira-mar-iracema-2.webp",
    ],
    "Hostel Centro Dragao do Mar": [
        "hostel-centro-dragao-do-mar-1.webp",
        "hostel-centro-dragao-do-mar-2.webp",
    ],
    "Pousada Duna do Por do Sol": [
        "pousada-duna-do-por-do-sol-1.webp",
        "pousada-duna-do-por-do-sol-2.webp",
    ],
}
FOTOS_DOS_QUARTOS = {
    "standard": "quarto-standard.webp",
    "familia": "quarto-familia.webp",
    "luxo": "quarto-luxo.webp",
    "suite": "quarto-suite.webp",
}


def _cidade(db: Session, nome: str, uf: str, novos: dict) -> Cidade:
    cidade = db.query(Cidade).filter(Cidade.nome == nome).first()
    if cidade is None:
        cidade = Cidade(nome=nome, uf=uf)
        db.add(cidade)
        db.flush()
        novos["cidades"] += 1
    return cidade


def _comodidade(db: Session, nome: str, novos: dict) -> Comodidade:
    comodidade = db.query(Comodidade).filter(Comodidade.nome == nome).first()
    if comodidade is None:
        comodidade = Comodidade(nome=nome)
        db.add(comodidade)
        db.flush()
        novos["comodidades"] += 1
    return comodidade


def _hotel(db: Session, dados: dict, novos: dict) -> Hotel:
    cidade = _cidade(db, *dados["cidade"], novos)
    hotel = (
        db.query(Hotel)
        .filter(Hotel.nome == dados["nome"], Hotel.cidade_id == cidade.id)
        .first()
    )
    mudou = hotel is None
    if hotel is None:
        hotel = Hotel(
            nome=dados["nome"],
            cidade_id=cidade.id,
            estrelas=dados["estrelas"],
            endereco=dados["endereco"],
            latitude=dados["latitude"],
            longitude=dados["longitude"],
            descricao=dados["descricao"],
            comodidades=[_comodidade(db, c, novos) for c in dados["comodidades"]],
        )
        db.add(hotel)
        db.flush()
        novos["hoteis"] += 1

    for numero, tipo, capacidade, inclusos, preco, extra in dados["quartos"]:
        existe = (
            db.query(Quarto.id)
            .filter(Quarto.hotel_id == hotel.id, Quarto.numero == numero)
            .first()
        )
        if existe is None:
            db.add(
                Quarto(
                    hotel_id=hotel.id,
                    numero=numero,
                    tipo=tipo,
                    capacidade=capacidade,
                    adultos_inclusos=inclusos,
                    preco_diaria=Decimal(preco),
                    valor_adulto_extra=Decimal(extra),
                )
            )
            novos["quartos"] += 1
            mudou = True
    if mudou:
        # Sem esse aviso o hotel novo so apareceria na busca quando o
        # catalogo-worker reiniciasse.
        avisar_busca(db, hotel.id)
    return hotel


def semear(db: Session) -> dict[str, int]:
    """Insere o que faltar e devolve quantos registros novos foram criados."""
    novos = dict.fromkeys(
        ("cidades", "comodidades", "hoteis", "quartos", "temporadas", "servicos"), 0
    )

    for nome in COMODIDADES:
        _comodidade(db, nome, novos)

    hoteis = {dados["nome"]: _hotel(db, dados, novos) for dados in HOTEIS}

    for nome, nome_hotel, inicio, fim, multiplicador in TEMPORADAS:
        hotel_id = hoteis[nome_hotel].id if nome_hotel else None
        do_mesmo_hotel = (
            Temporada.hotel_id.is_(None)
            if hotel_id is None
            else Temporada.hotel_id == hotel_id
        )
        existe = (
            db.query(Temporada.id)
            .filter(Temporada.nome == nome, do_mesmo_hotel)
            .first()
        )
        if existe is None:
            db.add(
                Temporada(
                    nome=nome,
                    hotel_id=hotel_id,
                    data_inicio=inicio,
                    data_fim=fim,
                    multiplicador=Decimal(multiplicador),
                )
            )
            novos["temporadas"] += 1

    for nome, preco, cobranca in SERVICOS:
        if db.query(ServicoAdicional.id).filter(ServicoAdicional.nome == nome).first():
            continue
        db.add(ServicoAdicional(nome=nome, preco=Decimal(preco), cobranca=cobranca))
        novos["servicos"] += 1

    db.commit()
    return novos


def semear_fotos(db: Session, armazenamento) -> int:
    """Poe as fotos de demonstracao nos hoteis e quartos do seed que ainda nao
    tem foto: album que o administrador ja montou fica como esta."""
    fotos = FotoService(db, armazenamento)
    novas = 0
    for dados in HOTEIS:
        hotel = (
            db.query(Hotel)
            .join(Cidade, Hotel.cidade_id == Cidade.id)
            .filter(Hotel.nome == dados["nome"], Cidade.nome == dados["cidade"][0])
            .first()
        )
        if hotel is None:
            continue
        if not fotos.listar_do_hotel(hotel.id):
            for arquivo in FOTOS_DOS_HOTEIS.get(dados["nome"], []):
                fotos.adicionar_ao_hotel(hotel.id, (PASTA_DAS_FOTOS / arquivo).read_bytes())
                novas += 1
        quartos = db.query(Quarto).filter(Quarto.hotel_id == hotel.id).all()
        for quarto in quartos:
            arquivo = FOTOS_DOS_QUARTOS.get(quarto.tipo)
            if arquivo and not fotos.listar_do_quarto(quarto.id):
                fotos.adicionar_ao_quarto(quarto.id, (PASTA_DAS_FOTOS / arquivo).read_bytes())
                novas += 1
    return novas


def main() -> None:
    from app.core.armazenamento_fotos import get_armazenamento_fotos
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        novos = semear(db)
        try:
            novos["fotos"] = semear_fotos(db, get_armazenamento_fotos())
        except ArmazenamentoIndisponivelError:
            print("MongoDB indisponivel: as fotos de demonstracao nao foram enviadas.")
    resumo = ", ".join(f"{qtd} {tipo}" for tipo, qtd in novos.items())
    print(f"Seed do catalogo concluido. Novos registros: {resumo}.")


if __name__ == "__main__":
    main()
