import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAABAAAAAJCAIAAAC0SDtlAAAAF0lEQVR42mPUq13AQApgYiARjGqgiQYASIMBXS6j2/UAAAAASUVORK5CYII=', 'base64')
const HOTEL = { id: 'hotel-a', nome: 'Pousada Pedra', cidade: { id: 'cidade-a', nome: 'Quixadá', uf: 'CE' }, comodidades: [], ativo: true }

async function main() {
  const root = fileURLToPath(new URL('../dist', import.meta.url))
  const server = createServer(async (req, res) => {
    const path = req.url === '/' ? '/index.html' : req.url
    res.setHeader('content-type', path.endsWith('.js') ? 'text/javascript' : path.endsWith('.css') ? 'text/css' : 'text/html')
    try { res.end(await readFile(join(root, path))) } catch { res.writeHead(404).end() }
  })
  await new Promise((ready) => server.listen(0, '127.0.0.1', ready))
  let browser
  try {
    browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH })
    for (const viewport of [{ width: 1280, height: 800 }, { width: 375, height: 812 }]) {
      const page = await browser.newPage({ viewport })
      const errors = []
      page.on('pageerror', (error) => errors.push(error.message))
      let cidades = [{ id: 'cidade-a', nome: 'Quixadá', uf: 'CE' }]
      let fotos = [{ id: 'foto-1', ordem: 0, largura: 1280, altura: 853 }]
      let enviadas = 0
      await page.addInitScript(() => sessionStorage.setItem('reservas_access_token', 'teste'))
      await page.route('**/api/v1/**', async (route) => {
        const path = new URL(route.request().url()).pathname.replace('/api/v1', '')
        const method = route.request().method()
        if (path === '/cidades' && method === 'POST') {
          const novo = route.request().postDataJSON()
          assert.deepEqual(novo, { nome: 'Fortaleza', uf: 'CE' })
          cidades.push({ id: 'cidade-b', ...novo })
          return route.fulfill({ status: 201, json: novo })
        }
        if (path === '/auth/me') return route.fulfill({ json: { nome: 'Admin de teste', email: 'admin@example.org', is_admin: true } })
        if (path === '/cidades') return route.fulfill({ json: cidades })
        if (path === '/hoteis') return route.fulfill({ json: [HOTEL] })
        if (path === `/hoteis/${HOTEL.id}/fotos` && method === 'POST') {
          assert.match(route.request().headers()['content-type'], /^multipart\/form-data; boundary=/)
          enviadas += 1
          const foto = { id: `foto-nova-${enviadas}`, ordem: fotos.length, largura: 1280, altura: 960 }
          fotos.push(foto)
          return route.fulfill({ status: 201, json: foto })
        }
        if (path === `/hoteis/${HOTEL.id}/fotos`) return route.fulfill({ json: fotos })
        if (path.startsWith('/fotos/')) {
          const id = path.split('/')[2]
          if (method === 'GET') return route.fulfill({ body: PNG, contentType: 'image/png' })
          const movida = fotos.find((foto) => foto.id === id)
          fotos = fotos.filter((foto) => foto.id !== id)
          if (method === 'PATCH') fotos.splice(route.request().postDataJSON().posicao, 0, movida)
          fotos = fotos.map((foto, ordem) => ({ ...foto, ordem }))
          return method === 'PATCH' ? route.fulfill({ json: fotos }) : route.fulfill({ status: 204 })
        }
        return route.fulfill({ json: [] })
      })
      await page.goto('http://127.0.0.1:' + server.address().port)
      await page.getByRole('heading', { name: 'Administração do catálogo' }).waitFor()
      await page.getByLabel('Cidade', { exact: true }).selectOption('Quixadá')
      const painel = page.locator('#painel-catalogo')
      await painel.getByRole('button', { name: 'Novo registro' }).click()
      await painel.getByLabel('Nome', { exact: true }).fill('Fortaleza')
      await painel.getByLabel('UF', { exact: true }).fill('CE')
      await painel.getByRole('button', { name: 'Salvar', exact: true }).click()
      await painel.getByText('Fortaleza', { exact: true }).waitFor()
      // Fotos do hotel: envia duas de uma vez, troca a capa e apaga uma
      await painel.getByLabel('Categoria').selectOption('hoteis')
      await painel.getByRole('button', { name: 'Editar' }).click()
      const album = painel.locator('section', { has: page.getByRole('heading', { name: 'Fotos do hotel' }) })
      await album.getByText('Capa', { exact: true }).waitFor()
      await album.getByLabel('Adicionar fotos').setInputFiles([
        { name: 'piscina.png', mimeType: 'image/png', buffer: PNG },
        { name: 'fachada.png', mimeType: 'image/png', buffer: PNG },
      ])
      await album.getByText('2 fotos enviadas.').waitFor()
      assert.equal(await album.getByRole('img').count(), 3)
      await album.getByRole('button', { name: 'Usar como capa' }).last().click()
      await album.getByText('Capa atualizada.').waitFor()
      assert.deepEqual(fotos.map((foto) => foto.id), ['foto-nova-2', 'foto-1', 'foto-nova-1'])
      assert.equal(await album.getByRole('img', { name: 'Foto 1' }).evaluate((img) => img.src.endsWith('/fotos/foto-nova-2?tamanho=miniatura')), true)
      page.once('dialog', (dialogo) => dialogo.accept())
      await album.getByRole('button', { name: 'Apagar' }).first().click()
      await album.getByText('Foto apagada.').waitFor()
      assert.deepEqual(fotos.map((foto) => foto.id), ['foto-1', 'foto-nova-1'])
      assert.equal(await album.getByRole('img').count(), 2)
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
      await painel.getByLabel('Categoria').selectOption('servicos-adicionais')
      await painel.getByText('Nenhum registro cadastrado.').waitFor()
      const menu = page.getByRole('button', { name: 'Toggle navigation' })
      if (await menu.isVisible()) await menu.click()
      await page.getByRole('button', { name: 'Sair', exact: true }).click()
      await painel.waitFor({ state: 'detached' })
      assert.deepEqual(errors, [])
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
      console.log('Interface validada em', viewport.width, 'px')
      await page.close()
    }
  } finally {
    await browser?.close()
    server.close()
  }
}
main().catch((error) => { console.error(error); process.exit(1) })
