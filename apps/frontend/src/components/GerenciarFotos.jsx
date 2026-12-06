import { useEffect, useState } from 'react'
import { consultarApi, enderecoDaFoto } from '../reservasApi'

const TIPOS_ACEITOS = ['image/jpeg', 'image/png', 'image/webp']
const LIMITE_DE_BYTES = 5 * 1024 * 1024
const FOTOS_POR_ALBUM = 10

export default function GerenciarFotos({ rota, titulo }) {
  const [fotos, setFotos] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    consultarApi(rota, { signal: controller.signal })
      .then(setFotos)
      .catch((falha) => {
        if (!controller.signal.aborted) setErro(falha.message)
      })
    return () => controller.abort()
  }, [rota])

  async function enviar(evento) {
    const escolhidos = [...evento.target.files]
    // Limpa a escolha: assim a mesma foto pode ser enviada de novo depois.
    evento.target.value = ''
    const vagas = FOTOS_POR_ALBUM - fotos.length
    const problemas = []
    if (escolhidos.length > vagas) {
      problemas.push(`O álbum aceita até ${FOTOS_POR_ALBUM} fotos; ${escolhidos.length - vagas} ficaram de fora.`)
    }
    const arquivos = []
    for (const arquivo of escolhidos.slice(0, vagas)) {
      if (arquivo.type && !TIPOS_ACEITOS.includes(arquivo.type)) problemas.push(`${arquivo.name}: envie JPEG, PNG ou WebP.`)
      else if (arquivo.size > LIMITE_DE_BYTES) problemas.push(`${arquivo.name}: passa de 5 MB.`)
      else arquivos.push(arquivo)
    }
    setOcupado(true)
    setErro('')
    let enviadas = 0
    for (const [indice, arquivo] of arquivos.entries()) {
      setMensagem(`Enviando ${indice + 1} de ${arquivos.length}…`)
      const corpo = new FormData()
      corpo.append('arquivo', arquivo)
      try {
        const foto = await consultarApi(rota, { method: 'POST', body: corpo })
        setFotos((atuais) => [...atuais, foto])
        enviadas += 1
      } catch (falha) {
        problemas.push(`${arquivo.name}: ${falha.message}`)
      }
    }
    setMensagem(enviadas === 0 ? '' : enviadas === 1 ? 'Foto enviada.' : `${enviadas} fotos enviadas.`)
    setErro(problemas.join(' '))
    setOcupado(false)
  }

  async function executar(operacao, sucesso) {
    setOcupado(true)
    setErro('')
    setMensagem('')
    try {
      setFotos(await operacao())
      setMensagem(sucesso)
    } catch (falha) {
      setErro(falha.message)
    } finally {
      setOcupado(false)
    }
  }

  function mover(foto, posicao) {
    executar(
      () => consultarApi(`/fotos/${foto.id}`, { method: 'PATCH', body: { posicao } }),
      posicao === 0 ? 'Capa atualizada.' : 'Ordem atualizada.',
    )
  }

  function apagar(foto, indice) {
    if (!window.confirm(`Apagar a foto ${indice + 1}?`)) return
    executar(async () => {
      await consultarApi(`/fotos/${foto.id}`, { method: 'DELETE' })
      return consultarApi(rota)
    }, 'Foto apagada.')
  }

  const cheio = fotos?.length >= FOTOS_POR_ALBUM

  return (
    <section className="border-top mt-3 pt-3">
      <h4 className="h6">{titulo}</h4>
      <p className="small text-secondary mb-2">
        A primeira foto é a capa. JPEG, PNG ou WebP de até 5 MB; até {FOTOS_POR_ALBUM} fotos.
      </p>
      {erro && <p className="alert alert-danger" role="alert">{erro}</p>}
      {mensagem && <p role="status">{mensagem}</p>}
      {fotos === null ? (
        !erro && <p role="status">Carregando fotos…</p>
      ) : (
        <>
          {fotos.length === 0 && <p className="mb-2">Nenhuma foto ainda.</p>}
          <ol className="fotos-admin list-unstyled">
            {fotos.map((foto, indice) => (
              <li key={foto.id} className="fotos-admin-item">
                <img src={enderecoDaFoto(foto.id, 'miniatura')} alt={`Foto ${indice + 1}`} loading="lazy" />
                {indice === 0 ? (
                  <span className="badge text-bg-primary align-self-start">Capa</span>
                ) : (
                  <button type="button" className="btn btn-sm btn-outline-primary" disabled={ocupado} onClick={() => mover(foto, 0)}>
                    Usar como capa
                  </button>
                )}
                <div className="d-flex gap-1">
                  <button type="button" className="btn btn-sm btn-outline-secondary" disabled={ocupado || indice === 0}
                    aria-label={`Mover a foto ${indice + 1} para a esquerda`} onClick={() => mover(foto, indice - 1)}>←</button>
                  <button type="button" className="btn btn-sm btn-outline-secondary" disabled={ocupado || indice === fotos.length - 1}
                    aria-label={`Mover a foto ${indice + 1} para a direita`} onClick={() => mover(foto, indice + 1)}>→</button>
                  <button type="button" className="btn btn-sm btn-outline-danger ms-auto" disabled={ocupado} onClick={() => apagar(foto, indice)}>
                    Apagar
                  </button>
                </div>
              </li>
            ))}
          </ol>
          <label className="form-label d-block">
            {cheio ? 'O álbum está cheio: apague uma foto para enviar outra.' : 'Adicionar fotos'}
            <input className="form-control mt-1" type="file" accept={TIPOS_ACEITOS.join(',')} multiple
              disabled={ocupado || cheio} onChange={enviar} />
          </label>
        </>
      )}
    </section>
  )
}
