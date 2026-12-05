# Validação integrada de reservas

Teste executado em 4 de dezembro de 2026 sobre o commit `5bb433c` da PR #51. A API e os workers rodaram no mesmo ambiente Cloud que o PostgreSQL 16, o MongoDB 7 e o RabbitMQ 3. O gateway de pagamento simulado usou o atraso padrão de 300 ms.

## Fluxo funcional

- O catálogo retornou cinco hotéis no MongoDB após a sincronização pelo RabbitMQ.
- As 60 solicitações medidas receberam HTTP 202, com status inicial pendente.
- O worker confirmou as 60 reservas. A auditoria no MongoDB registrou a aprovação de todas elas. Na reserva de verificação inicial, foram conferidos também os eventos `RESERVA_SOLICITADA` e `RESERVA_EM_FILA`.

## Tempo de resposta

Após cinco solicitações de preparação, quatro clientes HTTP concorrentes enviaram 15 solicitações cada, com combinações distintas de quarto e período. A medição foi feita em loopback até o recebimento da resposta do `POST /api/v1/reservas`. A confirmação assíncrona foi verificada separadamente.

| Métrica | Resultado |
| --- | ---: |
| Mediana | 172,24 ms |
| Percentil 95 | 206,02 ms |
| Maior latência | 233,69 ms |
| Solicitações acima de 200 ms | 6 de 60 (10%) |

O fluxo integrado passou. A meta de até 200 ms foi ultrapassada em seis solicitações nesse cenário. Os números descrevem uma execução no ambiente de teste.

[Resultados em JSON](validacao-reservas.json)
