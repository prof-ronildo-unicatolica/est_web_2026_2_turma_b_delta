import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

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
