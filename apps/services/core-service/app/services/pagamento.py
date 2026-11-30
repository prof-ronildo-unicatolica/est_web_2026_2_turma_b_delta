"""Gateway de pagamento simulado usado pelo worker de reservas."""

import time
import uuid
from decimal import Decimal

_NAMESPACE_PAGAMENTOS = uuid.UUID("6f1c2b6e-3d5a-4c1e-9a7b-2f8e4d6c1a90")


class PagamentoRecusadoError(Exception):
    """O pagamento foi negado: tentar de novo nao muda o resultado."""


class PagamentoIndisponivelError(Exception):
    """Falha temporaria do gateway (timeout, conexao): vale tentar de novo."""


class GatewayPagamentoSimulado:
    """Aprova cobrancas ate um limite de valor e recusa as que passam dele."""

    def __init__(
        self,
        limite_aprovacao: Decimal,
        atraso_segundos: float = 0.0,
        esperar=time.sleep,
    ):
        self.limite_aprovacao = Decimal(limite_aprovacao)
        self.atraso_segundos = atraso_segundos
        self.esperar = esperar

    def cobrar(self, referencia: str, valor: Decimal) -> str:
        if self.atraso_segundos:
            self.esperar(self.atraso_segundos)
        if Decimal(valor) > self.limite_aprovacao:
            raise PagamentoRecusadoError(
                "Pagamento recusado: valor acima do limite de "
                f"R$ {self.limite_aprovacao} do cartao."
            )
        # Mesma referencia, mesmo codigo: cobrar de novo a mesma reserva (reentrega
        # da mensagem) devolve a cobranca existente em vez de cobrar duas vezes.
        return "PAG-" + uuid.uuid5(_NAMESPACE_PAGAMENTOS, referencia).hex[:16].upper()
