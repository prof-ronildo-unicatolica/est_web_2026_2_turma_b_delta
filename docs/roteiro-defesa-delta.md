# Roteiro para a defesa da Equipe Delta

**Demonstração de 3 a 4 minutos** — reserva, comprovante em PDF e fila de espera.

## Antes de apresentar

Suba o projeto com Docker Compose, carregue o catálogo de demonstração e abra o site em dois perfis de navegador. Entre como hóspede A em um e como hóspede B no outro. Prepare duas reservas confirmadas do hóspede A no mesmo quarto, em noites consecutivas com check-out e check-in no mesmo dia. Escolha datas com antecedência suficiente para cancelar. Deixe a conta B inscrita na fila para o período que abrange as duas noites.

## Durante a demonstração

1. **Hóspede A — comprovante.** Em **Minhas reservas**, abra o comprovante em PDF de uma das reservas. Mostre código, quarto, datas e valor. A API exige autenticação, verifica quem tem acesso à reserva e só emite o PDF enquanto ela estiver confirmada.
2. **Hóspede B — espera.** Mostre a inscrição na seção **Fila de espera**. Cancele a primeira reserva na conta A. Na busca ou no calendário, mostre que uma noite ficou livre e a outra continua ocupada. O painel da conta B deve continuar em **Aguardando disponibilidade**.
3. **Hóspede B — aviso.** Cancele a segunda reserva na conta A. Aguarde a atualização da página ou atualize-a. Mostre **O período ficou disponível**. Se estiver usando o Mailpit do projeto, mostre também o e-mail entregue à conta B.
4. **Arquitetura.** O PostgreSQL guarda as reservas e o registro do evento de liberação. O RabbitMQ entrega esse evento ao worker, que verifica a disponibilidade de todas as noites antes de avisar. O MongoDB mantém a projeção do catálogo e a auditoria dos cancelamentos.

## Contribuições para citar

- [PR #53 — fila de espera](https://github.com/prof-ronildo-unicatolica/est_web_2026_2_turma_b_delta/pull/53)
- [PR #57 — comprovante de reserva em PDF](https://github.com/prof-ronildo-unicatolica/est_web_2026_2_turma_b_delta/pull/57)

## Validação executada em 11/12/2026

Revisei a `develop` no commit `a8b7838`, com PostgreSQL, MongoDB, RabbitMQ e Mailpit reais em um ambiente isolado. Confirmei dois pedidos pelo worker, o download do PDF no Chromium, o bloqueio de acesso ao PDF para a outra conta e a auditoria dos cancelamentos no MongoDB.

| Cenário | Resultado |
|---|---|
| Cancelamento que liberou apenas uma das duas noites | A inscrição continuou aguardando, sem e-mail no Mailpit. |
| Cancelamento que liberou a segunda noite | O painel da conta B mostrou o aviso e o Mailpit recebeu um e-mail. |

O build integral do Docker Compose foi bloqueado no ambiente Cloud. A aplicação e os bancos rodaram localmente, enquanto o RabbitMQ e o Mailpit rodaram em contêineres. O teste usou o pagamento simulado do próprio projeto.
