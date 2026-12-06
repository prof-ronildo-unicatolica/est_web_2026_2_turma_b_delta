import { useEffect, useState } from 'react'
import { consultarApi } from '../reservasApi'
import GerenciarFotos from './GerenciarFotos'

const campos = {
  cidades: [['nome', 'Nome'], ['uf', 'UF']],
  hoteis: [['nome', 'Nome'], ['cidade_id', 'Cidade', 'cidades'], ['estrelas', 'Estrelas', 'number'], ['endereco', 'Endereço'], ['descricao', 'Descrição'], ['latitude', 'Latitude', 'decimal'], ['longitude', 'Longitude', 'decimal'], ['ativo', 'Ativo', 'boolean']],
  quartos: [['hotel_id', 'Hotel', 'hoteis'], ['numero', 'Número'], ['tipo', 'Tipo'], ['capacidade', 'Capacidade total', 'number'], ['max_adultos', 'Máximo de adultos', 'number'], ['max_criancas', 'Máximo de crianças', 'number'], ['preco_diaria', 'Diária', 'decimal'], ['adultos_inclusos', 'Adultos inclusos', 'number'], ['valor_adulto_extra', 'Adulto extra', 'decimal']],
  temporadas: [['nome', 'Nome'], ['hotel_id', 'Hotel', 'hoteis'], ['data_inicio', 'Início', 'date'], ['data_fim', 'Última noite', 'date'], ['multiplicador', 'Multiplicador', 'decimal']],
  comodidades: [['nome', 'Nome']],
  'servicos-adicionais': [['nome', 'Nome'], ['preco', 'Preço', 'decimal'], ['cobranca', 'Cobrança', 'cobranca'], ['ativo', 'Ativo', 'boolean']],
}

const titulos = {
  cidades: 'Cidades',
  hoteis: 'Hotéis',
  quartos: 'Quartos',
  temporadas: 'Tarifas de temporada',
  comodidades: 'Comodidades',
  'servicos-adicionais': 'Serviços adicionais',
}

const cobrancas = [{ id: 'por_estadia', nome: 'Por estadia' }, { id: 'por_noite', nome: 'Por noite' }]

export default function PainelCatalogo() {
  const [categoria, setCategoria] = useState('cidades')
  const [dados, setDados] = useState(null)
  const [registro, setRegistro] = useState(null)
  const [revisao, setRevisao] = useState(0)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const listas = [...new Set([categoria, 'cidades', 'hoteis', 'comodidades'])]
    Promise.all(listas.map(async (lista) => {
      const rota = lista === 'servicos-adicionais' ? '/servicos-adicionais/admin' : `/${lista}`
      return [lista, await consultarApi(rota, { signal: controller.signal })]
    }))
      .then((pares) => setDados(Object.fromEntries(pares)))
      .catch((falha) => {
        if (!controller.signal.aborted) setErro(falha.message)
      })
    return () => controller.abort()
  }, [categoria, revisao])

  function recarregar() {
    setDados(null)
    setRevisao((atual) => atual + 1)
  }

  async function executar(operacao, sucesso) {
    setOcupado(true)
    setErro('')
    setMensagem('')
    try {
      await operacao()
      setRegistro(null)
      setMensagem(sucesso)
      recarregar()
    } catch (falha) {
      setErro(falha.message)
    } finally {
      setOcupado(false)
    }
  }

  function salvar(evento) {
    evento.preventDefault()
    const formulario = new FormData(evento.currentTarget)
    const body = {}
    for (const [nome, , tipo] of campos[categoria]) {
      if (!formulario.has(nome)) continue
      const valor = formulario.get(nome)
      if (tipo === 'boolean') body[nome] = valor === 'true'
      else if (valor !== '') body[nome] = tipo === 'number' ? Number(valor) : valor
      else if (categoria === 'quartos' && ['max_adultos', 'max_criancas'].includes(nome)) body[nome] = null
      else if (categoria === 'temporadas' && nome === 'hotel_id') body[nome] = null
      else if (categoria === 'hoteis' && ['estrelas', 'endereco', 'descricao', 'latitude', 'longitude'].includes(nome)) body[nome] = null
    }
    const id = registro?.id
    executar(async () => {
      await consultarApi(id ? `/${categoria}/${id}` : `/${categoria}`, { method: id ? 'PATCH' : 'POST', body })
    }, 'Registro salvo.')
  }

  function remover(item) {
    const acao = categoria === 'servicos-adicionais' ? 'Desativar' : 'Remover'
    if (!window.confirm(`${acao} ${item.nome ?? item.numero}?`)) return
    executar(() => consultarApi(`/${categoria}/${item.id}`, { method: 'DELETE' }), 'Registro atualizado.')
  }

  function salvarComodidades(evento) {
    evento.preventDefault()
    const formulario = new FormData(evento.currentTarget)
    executar(() => consultarApi(`/hoteis/${registro.id}/comodidades`, {
      method: 'PUT',
      body: { comodidade_ids: formulario.getAll('comodidades') },
    }), 'Comodidades do hotel atualizadas.')
  }

  return (
    <section id="painel-catalogo" className="bg-white rounded shadow-sm p-4 mt-4">
      <h2 className="h4">Administração do catálogo</h2>
      <label className="form-label mb-3">
        Categoria
        <select className="form-select" disabled={ocupado} value={categoria} onChange={(evento) => {
          setDados(null)
          setErro('')
          setMensagem('')
          setRegistro(null)
          setCategoria(evento.target.value)
        }}>
          {Object.entries(titulos).map(([chave, titulo]) => <option key={chave} value={chave}>{titulo}</option>)}
        </select>
      </label>
      {erro && <p className="alert alert-danger" role="alert">{erro}</p>}
      {mensagem && <p role="status">{mensagem}</p>}
      {!dados && !erro && <p role="status">Carregando catálogo…</p>}
      {!dados && erro && <button type="button" className="btn btn-outline-primary" onClick={() => { setErro(''); recarregar() }}>Tentar novamente</button>}
      {dados && (
        <>
          <button type="button" disabled={ocupado} className="btn btn-primary d-block mb-3" onClick={() => setRegistro({})}>Novo registro</button>
          {dados[categoria].length === 0 && <p>Nenhum registro cadastrado.</p>}
          <ul className="list-group mb-3">
            {dados[categoria].map((item) => (
              <li key={item.id} className="list-group-item d-flex justify-content-between align-items-center gap-2 flex-wrap">
                <span>{item.nome ?? `${item.hotel.nome} · Quarto ${item.numero}`}{item.ativo === false && ' (inativo)'}</span>
                <div className="d-flex gap-2">
                  {categoria !== 'comodidades' && <button className="btn btn-sm btn-outline-primary" disabled={ocupado} onClick={() => setRegistro(item)}>Editar</button>}
                  {(categoria !== 'servicos-adicionais' || item.ativo) && <button className="btn btn-sm btn-outline-danger" disabled={ocupado} onClick={() => remover(item)}>{categoria === 'servicos-adicionais' ? 'Desativar' : 'Remover'}</button>}
                </div>
              </li>
            ))}
          </ul>
          {registro && (
            <div key={registro.id ?? 'novo'} className="border rounded p-3">
              <form onSubmit={salvar}>
                <h3 className="h5">{registro.id ? 'Editar registro' : 'Novo registro'}</h3>
                <fieldset disabled={ocupado} className="row g-3 mb-3">
                  {campos[categoria].map(([nome, rotulo, tipo = 'text']) => {
                    if (registro.id && ['quartos', 'temporadas'].includes(categoria) && nome === 'hotel_id') return null
                    if (!registro.id && nome === 'ativo') return null
                    const valor = registro[nome] ?? (nome === 'cidade_id' ? registro.cidade?.id : nome === 'hotel_id' ? registro.hotel?.id : undefined)
                    const opcoes = tipo === 'cobranca' ? cobrancas : dados[tipo]
                    const obrigatorio = ['nome', 'numero', 'tipo', 'capacidade', 'preco_diaria', 'cidade_id', 'data_inicio', 'data_fim', 'multiplicador', 'preco'].includes(nome) || (nome === 'hotel_id' && categoria === 'quartos')
                    return (
                      <label key={nome} className="col-12 col-md-6">
                        {rotulo}
                        {tipo === 'boolean' ? (
                          <select className="form-select" name={nome} defaultValue={String(valor ?? true)}>
                            <option value="true">Sim</option><option value="false">Não</option>
                          </select>
                        ) : opcoes ? (
                          <select className="form-select" name={nome} defaultValue={valor ?? (tipo === 'cobranca' ? 'por_estadia' : '')} required={obrigatorio}>
                            {tipo !== 'cobranca' && <option value="">{categoria === 'temporadas' ? 'Toda a rede' : 'Selecione'}</option>}
                            {opcoes.map((opcao) => <option key={opcao.id} value={opcao.id}>{opcao.nome}</option>)}
                          </select>
                        ) : (
                          <input className="form-control" name={nome} defaultValue={valor ?? ''} required={obrigatorio}
                            type={tipo === 'decimal' ? 'number' : tipo} step={tipo === 'decimal' ? 'any' : undefined} />
                        )}
                      </label>
                    )
                  })}
                </fieldset>
                <button className="btn btn-primary me-2" disabled={ocupado}>Salvar</button>
                <button type="button" className="btn btn-outline-secondary" disabled={ocupado} onClick={() => setRegistro(null)}>Cancelar edição</button>
              </form>
              {categoria === 'hoteis' && registro.id && (
                <form className="border-top mt-3 pt-3" onSubmit={salvarComodidades}>
                  <fieldset disabled={ocupado}>
                    <legend className="h6">Comodidades do hotel</legend>
                    {dados.comodidades.map((item) => (
                      <label key={item.id} className="d-block">
                        <input className="form-check-input me-2" type="checkbox" name="comodidades" value={item.id}
                          defaultChecked={registro.comodidades?.some((atual) => atual.id === item.id)} />
                        {item.nome}
                      </label>
                    ))}
                    <button className="btn btn-outline-primary mt-2">Salvar comodidades</button>
                  </fieldset>
                </form>
              )}
              {['hoteis', 'quartos'].includes(categoria) && registro.id && (
                <GerenciarFotos rota={`/${categoria}/${registro.id}/fotos`}
                  titulo={categoria === 'hoteis' ? 'Fotos do hotel' : 'Fotos do quarto'} />
              )}
            </div>
          )}
        </>
      )}
    </section>
  )
}
