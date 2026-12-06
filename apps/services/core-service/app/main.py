from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError

from app.api.v1.auth import router as auth_router
from app.api.v1.catalogo import router as catalogo_router
from app.api.v1.cidades import router as cidades_router
from app.api.v1.favoritos import router as favoritos_router
from app.api.v1.fila_espera import router as fila_espera_router
from app.api.v1.fotos import router as fotos_router
from app.api.v1.health import router as health_router
from app.api.v1.hospedes import router as hospedes_router
from app.api.v1.hoteis import router as hoteis_router
from app.api.v1.quartos import router as quartos_router
from app.api.v1.reservas import router as reservas_router
from app.api.v1.servicos_adicionais import router as servicos_adicionais_router
from app.api.v1.sobre import router as sobre_router
from app.api.v1.temporadas import router as temporadas_router
from app.core.armazenamento_fotos import ArmazenamentoIndisponivelError
from app.core.config import settings
from app.services.foto_service import FotoGrandeDemaisError
from app.services.redefinicao_senha_service import LinkDeRedefinicaoInvalidoError
from app.services.reserva_service import (
    AvaliacaoNaoPermitidaError,
    ConflitoDeDadosError,
    DadosInvalidosError,
    PeriodoInvalidoError,
    QuartoIndisponivelError,
    RecursoNaoEncontradoError,
    TransicaoDeStatusInvalidaError,
)

STATUS_POR_ERRO = {
    RecursoNaoEncontradoError: 404,
    ConflitoDeDadosError: 409,
    QuartoIndisponivelError: 409,
    TransicaoDeStatusInvalidaError: 409,
    AvaliacaoNaoPermitidaError: 409,
    PeriodoInvalidoError: 422,
    DadosInvalidosError: 422,
    LinkDeRedefinicaoInvalidoError: 400,
    FotoGrandeDemaisError: 413,
    ArmazenamentoIndisponivelError: 503,
}


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
)

# Configuração de CORS para permitir acesso do Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix=settings.API_V1_STR)
app.include_router(sobre_router, prefix=settings.API_V1_STR)
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(cidades_router, prefix=settings.API_V1_STR)
app.include_router(hoteis_router, prefix=settings.API_V1_STR)
app.include_router(catalogo_router, prefix=settings.API_V1_STR)
app.include_router(hospedes_router, prefix=settings.API_V1_STR)
app.include_router(quartos_router, prefix=settings.API_V1_STR)
app.include_router(reservas_router, prefix=settings.API_V1_STR)
app.include_router(temporadas_router, prefix=settings.API_V1_STR)
app.include_router(servicos_adicionais_router, prefix=settings.API_V1_STR)
app.include_router(favoritos_router, prefix=settings.API_V1_STR)
app.include_router(fila_espera_router, prefix=settings.API_V1_STR)
app.include_router(fotos_router, prefix=settings.API_V1_STR)


def registrar_tratadores_de_erro(aplicacao: FastAPI) -> None:
    for excecao, codigo in STATUS_POR_ERRO.items():

        def criar_tratador(codigo_http: int):
            async def tratador(request: Request, erro: Exception):
                return JSONResponse(
                    status_code=codigo_http, content={"detail": str(erro)}
                )

            return tratador

        aplicacao.add_exception_handler(excecao, criar_tratador(codigo))


@app.exception_handler(InterfaceError)
@app.exception_handler(OperationalError)
async def banco_indisponivel(request: Request, erro: Exception):
    return JSONResponse(
        status_code=503,
        content={"detail": "Banco de dados temporariamente indisponível."},
    )


registrar_tratadores_de_erro(app)


@app.get("/")
def read_root():
    return {"message": "Bem-vindo ao Core Service do Sistema de Reservas!"}
