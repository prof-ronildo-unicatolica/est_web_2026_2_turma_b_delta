const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export async function consultarApi(path, { body, headers, formato = 'json', ...options } = {}) {
  const token = sessionStorage.getItem('reservas_access_token')
  // Envio de arquivo (FormData) vai como está: o navegador monta o multipart.
  const formulario = body instanceof FormData
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      ...(body !== undefined && !formulario && { 'Content-Type': 'application/json' }),
      ...headers,
    },
    body: body === undefined || formulario ? body : JSON.stringify(body),
  })
  if (response.ok && formato === 'blob') return response.blob()
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && token && sessionStorage.getItem('reservas_access_token') === token) {
      sessionStorage.removeItem('reservas_access_token')
      window.dispatchEvent(new Event('reservas-sessao-expirada'))
    }
    const error = new Error(typeof data?.detail === 'string'
      ? data.detail
      : Array.isArray(data?.detail)
        ? data.detail.map(({ loc, msg }) => `${loc.slice(1).join('.')}: ${msg}`).join(' · ')
        : `Não foi possível concluir a operação (HTTP ${response.status}).`)
    error.status = response.status
    throw error
  }
  return data
}

export function enderecoDaFoto(id, tamanho = 'grande') {
  return `${API_BASE}/fotos/${id}${tamanho === 'miniatura' ? '?tamanho=miniatura' : ''}`
}

export function formatarPreco(valor) {
  return Number(valor).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

export const emAndamento = ['pendente', 'em_fila', 'processando']
