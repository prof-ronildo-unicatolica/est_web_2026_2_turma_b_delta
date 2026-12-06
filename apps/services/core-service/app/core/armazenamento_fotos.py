"""Onde ficam os arquivos das fotos do catalogo: no MongoDB, com GridFS.

O GridFS guarda arquivos maiores que um documento comum dividindo cada um em
pedacos (colecoes fotos.files e fotos.chunks). O PostgreSQL guarda so os ids,
a ordem e de quem e cada foto (tabela fotos).
"""

from functools import lru_cache

from bson import ObjectId
from bson.errors import InvalidId
from gridfs import GridFSBucket
from gridfs.errors import NoFile
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.core.config import settings

TIPO_DAS_FOTOS = "image/webp"


class ArmazenamentoIndisponivelError(Exception):
    """MongoDB fora do ar: a API responde 503 em vez de 500."""

    def __init__(self):
        super().__init__("Armazenamento de fotos temporariamente indisponível.")


class ArmazenamentoGridFS:
    def __init__(self, banco):
        self._bucket = GridFSBucket(banco, bucket_name="fotos")

    def salvar(self, dados: bytes, nome: str, metadados: dict) -> str:
        try:
            arquivo_id = self._bucket.upload_from_stream(
                nome, dados, metadata={"tipo": TIPO_DAS_FOTOS, **metadados}
            )
        except PyMongoError as erro:
            raise ArmazenamentoIndisponivelError() from erro
        return str(arquivo_id)

    def ler(self, arquivo_id: str) -> bytes | None:
        try:
            return self._bucket.open_download_stream(ObjectId(arquivo_id)).read()
        except (InvalidId, NoFile):
            return None
        except PyMongoError as erro:
            raise ArmazenamentoIndisponivelError() from erro

    def apagar(self, arquivo_id: str) -> None:
        try:
            self._bucket.delete(ObjectId(arquivo_id))
        except (InvalidId, NoFile):
            pass
        except PyMongoError as erro:
            raise ArmazenamentoIndisponivelError() from erro


@lru_cache(maxsize=1)
def _banco_mongo():
    # Cliente sincrono: as rotas de foto rodam no pool de threads do FastAPI,
    # como as que usam o PostgreSQL. So conecta no primeiro uso.
    cliente = MongoClient(settings.MONGODB_URL, serverSelectionTimeoutMS=5000)
    return cliente[settings.MONGODB_DB]


def get_armazenamento_fotos() -> ArmazenamentoGridFS:
    return ArmazenamentoGridFS(_banco_mongo())
