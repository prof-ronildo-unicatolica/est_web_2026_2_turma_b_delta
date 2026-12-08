import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

// Funcoes do hospede com a API simulada: nova senha pelo link do e-mail,
// "esqueci minha senha", favoritos, avaliacoes, calendario de precos,
// historico e cancelamento com previa da multa.

const ANO = new Date().getFullYear() + 1
const CIDADE = { id: 'cidade-a', nome: 'Quixadá', uf: 'CE' }
const QUARTO = {
  id: 'quarto-a', numero: '101', tipo: 'standard', capacidade: 2,
  max_adultos: 2, max_criancas: 2, preco_diaria: '180.00',
}
const HOTEL = {
  id: 'hotel-a', nome: 'Pousada Pedra', cidade: CIDADE, estrelas: 4, endereco: 'Rua A, 10',
  latitude: null, longitude: null, descricao: 'Pousada com vista para a serra.',
  comodidades: [], ativo: true,
}
const RESERVA = {
  id: 'reserva-a', check_in: `${ANO}-05-01`, check_out: `${ANO}-05-03`, adultos: 2, criancas: 0,
  bebes: 0, hospedes_quantidade: 2, berco: false, early_checkin: false, late_checkout: false,
  tipo_tarifa: 'reembolsavel', status: 'confirmada', motivo_recusa: null, valor_total: '360.00',
  detalhamento_preco: null, servicos: [], valor_multa: null, valor_reembolso: null,
  cancelada_em: null, criada_em: `${ANO - 1}-11-20T10:00:00Z`, atualizada_em: null,
  hospede: { id: 'hospede-a', nome: 'Maria Hóspede', cpf: '52998224725', email: 'maria@example.org', telefone: null },
  quarto: { ...QUARTO, hotel_id: HOTEL.id, adultos_inclusos: 2, valor_adulto_extra: '0.00', hotel: HOTEL },
  data_limite_cancelamento: `${ANO}-04-29T14:00:00-03:00`,
}
const TOKEN_DO_EMAIL = 'token-de-teste-com-mais-de-vinte'
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAABAAAAAJCAIAAAC0SDtlAAAAF0lEQVR42mPUq13AQApgYiARjGqgiQYASIMBXS6j2/UAAAAASUVORK5CYII=', 'base64')

function diasDoCalendario(inicio, quantidade) {
  const base = Date.parse(`${inicio}T00:00:00Z`)
  return Array.from({ length: quantidade }, (_, indice) => {
    const data = new Date(base + indice * 86_400_000).toISOString().slice(0, 10)
    const ocupado = [`${ANO}-03-20`, `${ANO}-03-21`].includes(data)
    return { data, disponivel: !ocupado, motivo: ocupado ? 'ocupado' : null, preco: '180.00', temporada: null }
  })
}

async function simularApi(page) {
  const estado = { favoritos: [], reserva: RESERVA, buscas: [], inscricoes: [], inesperadas: [] }
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const caminho = url.pathname.replace('/api/v1', '')
    const metodo = route.request().method()
    const chave = `${metodo} ${caminho}`
    if (metodo === 'GET' && caminho.startsWith('/fotos/')) return route.fulfill({ body: PNG, contentType: 'image/png' })
    switch (chave) {
      case 'GET /auth/me':
        return route.fulfill({ json: { nome: 'Maria Hóspede', email: 'maria@example.org', is_admin: false } })
      case 'POST /auth/esqueci-senha':
        assert.deepEqual(route.request().postDataJSON(), { email: 'maria@example.org' })
        return route.fulfill({ status: 202, json: { message: 'Se o e-mail estiver cadastrado, enviaremos um link para criar uma nova senha.' } })
      case 'POST /auth/redefinir-senha':
        assert.deepEqual(route.request().postDataJSON(), { token: TOKEN_DO_EMAIL, nova_senha: 'nova-senha-123' })
        return route.fulfill({ json: { message: 'Senha alterada. Entre com a nova senha.' } })
      case 'GET /cidades':
        return route.fulfill({ json: [CIDADE] })
      case 'GET /fila-espera':
        return route.fulfill({ json: estado.inscricoes })
      case 'POST /fila-espera': {
        const pedido = route.request().postDataJSON()
        assert.deepEqual(pedido, {
          quarto_id: QUARTO.id, check_in: `${ANO}-03-20`, check_out: `${ANO}-03-22`,
        })
        const inscricao = {
          ...pedido, id: 'inscricao-a', hotel: HOTEL.nome, cidade: CIDADE.nome, quarto: QUARTO.numero,
          notificado_em: null,
        }
        estado.inscricoes = [inscricao]
        return route.fulfill({ json: inscricao })
      }
      case 'DELETE /fila-espera/inscricao-a':
        estado.inscricoes = []
        return route.fulfill({ status: 204 })
      case 'GET /servicos-adicionais':
        return route.fulfill({ json: [] })
      case 'GET /favoritos':
        return route.fulfill({ json: estado.favoritos })
      case `PUT /favoritos/${HOTEL.id}`:
        estado.favoritos = [HOTEL]
        return route.fulfill({ status: 204 })
      case `DELETE /favoritos/${HOTEL.id}`:
        estado.favoritos = []
        return route.fulfill({ status: 204 })
      case 'GET /hoteis/busca':
        estado.buscas.push(Object.fromEntries(url.searchParams))
        return route.fulfill({ json: [{
          ...HOTEL,
          media_avaliacoes: 4.5,
          fotos: [{ id: 'foto-hotel-1', largura: 1280, altura: 853 }, { id: 'foto-hotel-2', largura: 1280, altura: 960 }],
          quartos: [{
            ...QUARTO,
            fotos: [{ id: 'foto-quarto-1', largura: 400, altura: 300 }],
            disponivel: url.searchParams.get('check_in') !== `${ANO}-03-20`,
          }],
        }] })
      case `GET /hoteis/${HOTEL.id}/avaliacoes`:
        return route.fulfill({
          json: {
            hotel_id: HOTEL.id, media: 4.5, total: 2,
            avaliacoes: [
              { autor: 'Maria S.', nota: 5, comentario: 'Vista linda e café ótimo.', criada_em: `${ANO - 1}-11-20T10:00:00Z` },
              { autor: 'Pedro', nota: 4, comentario: null, criada_em: `${ANO - 1}-10-02T10:00:00Z` },
            ],
          },
        })
      case `GET /quartos/${QUARTO.id}/calendario`:
        return route.fulfill({
          json: {
            quarto_id: QUARTO.id, adultos_inclusos: 2,
            dias: diasDoCalendario(url.searchParams.get('inicio'), Number(url.searchParams.get('dias'))),
          },
        })
      case 'GET /reservas':
        return route.fulfill({ json: [estado.reserva] })
      case `GET /reservas/${RESERVA.id}/comprovante`:
        assert.equal(route.request().headers().authorization, 'Bearer teste')
        return route.fulfill({ contentType: 'application/pdf', body: '%PDF-teste' })
      case `GET /reservas/${RESERVA.id}/status`:
        return route.fulfill({
          json: {
            id: RESERVA.id, status: estado.reserva.status, motivo_recusa: null, valor_total: '360.00', atualizada_em: null,
            historico: [
              { status_anterior: null, status_novo: 'pendente', evento: 'RESERVA_SOLICITADA', detalhe: null, criado_em: `${ANO - 1}-11-20T10:00:00Z` },
              { status_anterior: 'pendente', status_novo: 'confirmada', evento: 'RESERVA_CONFIRMADA', detalhe: 'Pagamento aprovado.', criado_em: `${ANO - 1}-11-20T10:00:05Z` },
            ],
          },
        })
      case `GET /reservas/${RESERVA.id}/cancelamento`:
        return route.fulfill({
          json: {
            reserva_id: RESERVA.id, pode_cancelar: true, motivo: null, tipo_tarifa: 'reembolsavel',
            valor_multa: '180.00', valor_reembolso: '180.00', cancelamento_gratuito_ate: RESERVA.data_limite_cancelamento,
          },
        })
      case `PATCH /reservas/${RESERVA.id}/cancelar`:
        estado.reserva = { ...RESERVA, status: 'cancelada', valor_multa: '180.00', valor_reembolso: '180.00' }
        return route.fulfill({ json: estado.reserva })
      default:
        estado.inesperadas.push(chave)
        return route.fulfill({ status: 404, json: { detail: `Rota nao simulada: ${chave}` } })
    }
  })
  return estado
}

async function semRolagemHorizontal(page) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
}

async function novaSenhaPeloLinkEEsqueciSenha(page, base) {
  await page.goto(`${base}/?redefinir=${TOKEN_DO_EMAIL}`)
  const dialogo = page.getByRole('dialog')
  await dialogo.getByRole('heading', { name: 'Criar nova senha' }).waitFor()
  assert.equal(new URL(page.url()).searchParams.has('redefinir'), false)

  await dialogo.getByLabel('Nova senha', { exact: true }).fill('nova-senha-123')
  await dialogo.getByLabel('Confirme a nova senha').fill('outra-senha-123')
  await dialogo.getByRole('button', { name: 'Salvar nova senha' }).click()
  await dialogo.getByText('As senhas não conferem.').waitFor()
  await dialogo.getByLabel('Confirme a nova senha').fill('nova-senha-123')
  await dialogo.getByRole('button', { name: 'Salvar nova senha' }).click()
  await dialogo.getByRole('heading', { name: 'Entrar' }).waitFor()
  await dialogo.getByText('Senha alterada. Entre com a nova senha.').waitFor()

  await dialogo.getByRole('button', { name: 'Esqueci minha senha' }).click()
  await dialogo.getByRole('heading', { name: 'Recuperar senha' }).waitFor()
  await dialogo.getByLabel('E-mail').fill('maria@example.org')
  await dialogo.getByRole('button', { name: 'Enviar link' }).click()
  await dialogo.getByText('Se o e-mail estiver cadastrado').waitFor()
  await semRolagemHorizontal(page)
  await dialogo.getByRole('button', { name: 'Fechar' }).click()
}

async function jornadaDoHospede(page, base, estado) {
  await page.addInitScript(() => sessionStorage.setItem('reservas_access_token', 'teste'))
  await page.goto(base)
  const painelFavoritos = page.locator('#painel-favoritos')
  await painelFavoritos.getByText('Você ainda não tem hotéis favoritos').waitFor()

  await page.getByLabel('Cidade', { exact: true }).selectOption('Quixadá')
  await page.getByLabel('Check-in').fill(`${ANO}-03-10`)
  await page.getByLabel('Check-out').fill(`${ANO}-03-12`)
  await page.getByRole('button', { name: 'Buscar hotéis' }).click()
  const resultado = page.locator('#busca-hoteis article').filter({ hasText: 'Pousada Pedra' })
  await resultado.waitFor()

  // Fotos: carrossel do hotel (a capa primeiro) e a foto do quarto
  const capa = resultado.getByRole('img', { name: 'Foto 1 de 2 – Pousada Pedra' })
  await capa.scrollIntoViewIfNeeded()
  await page.waitForFunction((img) => img.complete && img.naturalWidth > 0, await capa.elementHandle())
  await resultado.getByRole('button', { name: 'Próxima foto' }).click()
  await resultado.getByRole('img', { name: 'Foto 2 de 2 – Pousada Pedra' }).waitFor()
  await resultado.getByText('2 / 2').waitFor()
  await resultado.getByRole('img', { name: 'Foto 1 de 1 – Quarto 101 (standard)' }).waitFor()
  await semRolagemHorizontal(page)

  // Favoritos
  await resultado.getByRole('button', { name: '♡ Favoritar' }).click()
  await resultado.getByRole('button', { name: '♥ Favorito' }).waitFor()
  await painelFavoritos.getByRole('heading', { name: 'Pousada Pedra' }).waitFor()

  // Avaliacoes publicas
  await resultado.getByRole('button', { name: 'Ver avaliações dos hóspedes' }).click()
  await resultado.getByText('Maria S.').waitFor()
  await resultado.getByText(/4,5\/5 · 2 avaliações/).waitFor()

  // Calendario: intervalo com noite ocupada e depois um intervalo livre
  await resultado.getByRole('button', { name: 'Ver calendário' }).click()
  await resultado.getByText(`Março de ${ANO}`).waitFor()
  await semRolagemHorizontal(page)
  await resultado.getByRole('button', { name: /^19 de março/ }).click()
  await resultado.getByRole('button', { name: /^22 de março/ }).click()
  await resultado.getByText('Há noites ocupadas nesse intervalo').waitFor()
  await resultado.getByRole('button', { name: /^15 de março/ }).click()
  await resultado.getByRole('button', { name: /^17 de março/ }).click()
  await resultado.getByText(/2 diárias · soma das diárias R\$\s*360,00/).waitFor()
  const novaBusca = page.waitForResponse((resposta) =>
    resposta.url().includes('/hoteis/busca') && resposta.url().includes(`check_in=${ANO}-03-15`))
  await resultado.getByRole('button', { name: 'Usar estas datas' }).click()
  await novaBusca
  assert.deepEqual(
    [estado.buscas.at(-1).check_in, estado.buscas.at(-1).check_out],
    [`${ANO}-03-15`, `${ANO}-03-17`],
  )
  assert.equal(await page.getByLabel('Check-out').inputValue(), `${ANO}-03-17`)

  // Historico e cancelamento com previa
  const painelReservas = page.locator('#painel-reservas')
  const reserva = painelReservas.locator('article').filter({ hasText: 'Pousada Pedra · Quarto 101' })
  const downloadPendente = page.waitForEvent('download')
  const botaoComprovante = reserva.getByRole('button', { name: 'Baixar comprovante (PDF)' })
  await botaoComprovante.click()
  const download = await downloadPendente
  assert.equal(download.suggestedFilename(), `comprovante-${RESERVA.id}.pdf`)
  assert.equal(await readFile(await download.path(), 'utf8'), '%PDF-teste')
  await reserva.getByRole('button', { name: 'Ver histórico' }).click()
  await reserva.getByText(/confirmada · Pagamento aprovado\./).waitFor()
  await reserva.getByRole('button', { name: 'Cancelar reserva' }).click()
  await reserva.getByText(/Se cancelar agora: multa R\$\s*180,00/).waitFor()
  await reserva.getByRole('button', { name: 'Confirmar cancelamento' }).click()
  await reserva.getByText(/Multa R\$\s*180,00 · Reembolso R\$\s*180,00/).waitFor()
  await reserva.getByText(/ · cancelada · /).waitFor()
  assert.equal(await botaoComprovante.count(), 0)

  // Remover o favorito pelo painel
  await painelFavoritos.getByRole('button', { name: 'Remover dos favoritos' }).click()
  await painelFavoritos.getByText('Você ainda não tem hotéis favoritos').waitFor()
  await resultado.getByRole('button', { name: '♡ Favoritar' }).waitFor()

  // Inscrição pelo resultado ocupado e retorno à busca pelo aviso.
  const painelFila = page.locator('#painel-fila-espera')
  await page.getByLabel('Check-in').fill(`${ANO}-03-20`)
  await page.getByLabel('Check-out').fill(`${ANO}-03-22`)
  await page.getByRole('button', { name: 'Buscar hotéis' }).click()
  await resultado.getByRole('button', { name: 'Avise-me se liberar' }).click()
  assert.equal(estado.buscas.at(-1).incluir_ocupados, 'true')
  await painelFila.getByText(/Aguardando disponibilidade/).waitFor()
  estado.inscricoes[0].notificado_em = new Date().toISOString()
  await page.reload()
  await painelFila.getByText(/O período ficou disponível/).waitFor()
  await painelFila.getByRole('link', { name: 'Usar estas datas' }).click()
  assert.equal(await page.getByLabel('Check-in').inputValue(), `${ANO}-03-20`)
  assert.equal(await page.getByLabel('Check-out').inputValue(), `${ANO}-03-22`)
  await painelFila.getByRole('button', { name: 'Remover inscrição' }).click()
  await painelFila.getByText(/Você ainda não tem inscrições ativas/).waitFor()
  await semRolagemHorizontal(page)
}

async function main() {
  const root = fileURLToPath(new URL('../dist', import.meta.url))
  const server = createServer(async (req, res) => {
    const path = new URL(req.url, 'http://local').pathname
    const arquivo = path === '/' ? '/index.html' : path
    res.setHeader('content-type', arquivo.endsWith('.js') ? 'text/javascript' : arquivo.endsWith('.css') ? 'text/css' : 'text/html')
    try { res.end(await readFile(join(root, arquivo))) } catch { res.writeHead(404).end() }
  })
  await new Promise((ready) => server.listen(0, '127.0.0.1', ready))
  const base = 'http://127.0.0.1:' + server.address().port
  let browser
  try {
    browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH })
    for (const viewport of [{ width: 1280, height: 800 }, { width: 375, height: 812 }]) {
      for (const etapa of [novaSenhaPeloLinkEEsqueciSenha, jornadaDoHospede]) {
        const page = await browser.newPage({ viewport })
        const erros = []
        page.on('pageerror', (error) => erros.push(error.message))
        const estado = await simularApi(page)
        await etapa(page, base, estado)
        assert.deepEqual(erros, [])
        assert.deepEqual(estado.inesperadas, [])
        await page.close()
      }
      console.log('Funções do hóspede validadas em', viewport.width, 'px')
    }
  } finally {
    await browser?.close()
    server.close()
  }
}
main().catch((error) => { console.error(error); process.exit(1) })
