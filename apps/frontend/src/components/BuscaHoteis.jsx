import { useEffect, useState } from 'react'
import { consultarApi, emAndamento, formatarPreco } from '../reservasApi'
import AvaliacoesHotel from './AvaliacoesHotel'
import CalendarioPrecos from './CalendarioPrecos'
import CarrosselFotos from './CarrosselFotos'
import { BotaoFilaEspera } from './FilaEspera'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'

const formularioInicial = {
  cidade: '',
  check_in: '',
  check_out: '',
  adultos: 1,
  criancas: 0,
  estrelas: '',
}

export default function BuscaHoteis({ account, favoritos, onAlternarFavorito, onInscrever, versaoRemocao, datasIniciais }) {
  const [formulario, setFormulario] = useState({ ...formularioInicial, ...datasIniciais })
  const [resultados, setResultados] = useState([])
  const [erro, setErro] = useState('')
  const [carregando, setCarregando] = useState(false)
  const [pesquisou, setPesquisou] = useState(false)
  const [reservandoId, setReservandoId] = useState(null)
  const [resultadoReserva, setResultadoReserva] = useState(null)
  const [criterios, setCriterios] = useState(null)
  const [cidades, setCidades] = useState([])
  const [checkout, setCheckout] = useState(null)
  const [tarifa, setTarifa] = useState('reembolsavel')
  const [reserva, setReserva] = useState(null)
  const [opcoes, setOpcoes] = useState({ bebes: 0, berco: false, early_checkin: false, late_checkout: false })
  const [servicos, setServicos] = useState([])
  const [quantidades, setQuantidades] = useState({})
  const [erroServicos, setErroServicos] = useState('')
  const [calendarioQuartoId, setCalendarioQuartoId] = useState(null)

  useEffect(() => {
    if (!account) return
    const controller = new AbortController()
    consultarApi('/servicos-adicionais', { signal: controller.signal }).then(setServicos).catch((error) => {
      if (!controller.signal.aborted) setErroServicos(error.message)
    })
    return () => controller.abort()
  }, [account])

  function atualizarOpcao(campo, valor) {
    setOpcoes((atual) => ({ ...atual, [campo]: valor }))
    setCheckout(null)
  }

  useEffect(() => {
    const controller = new AbortController()
    consultarApi('/cidades', { signal: controller.signal }).then(setCidades).catch(() => {})
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!reserva || !emAndamento.includes(reserva.status)) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      consultarApi(`/reservas/${reserva.id}/status`, { signal: controller.signal })
        .then(setReserva)
        .catch((error) => {
          if (!controller.signal.aborted) {
            setReserva((atual) => ({ ...atual, erroConsulta: error.message }))
          }
        })
    }, 3000)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [reserva])
  const [mostrarCadastroHospede, setMostrarCadastroHospede] = useState(false)
  const [dadosHospede, setDadosHospede] = useState({
    cpf: '',
    telefone: '',
  })
  const [salvandoHospede, setSalvandoHospede] = useState(false)
  const [quartoPendente, setQuartoPendente] = useState(null)


  function atualizarCampo(event) {
    const { name, value } = event.target

    setFormulario((anterior) => ({
      ...anterior,
      [name]: value,
    }))
  }

  function buscarHoteis(event) {
    event.preventDefault()
    pesquisar(formulario)
  }

  function usarDatasDoCalendario(checkIn, checkOut) {
    const novos = { ...criterios, check_in: checkIn, check_out: checkOut }
    setFormulario(novos)
    setCalendarioQuartoId(null)
    pesquisar(novos)
  }

  async function pesquisar(dados) {
    setErro('')
    setPesquisou(false)
    setCheckout(null)
    setResultadoReserva(null)

    if (dados.check_out <= dados.check_in) {
      setErro('A data de check-out deve ser posterior ao check-in.')
      return
    }

    if (Number(dados.adultos) + Number(dados.criancas) < 1) {
      setErro('Informe pelo menos um hóspede.')
      return
    }

    const parametros = new URLSearchParams({
      cidade: dados.cidade.trim(),
      check_in: dados.check_in,
      check_out: dados.check_out,
      adultos: dados.adultos,
      criancas: dados.criancas,
      incluir_ocupados: 'true',
    })

    if (dados.estrelas) {
      parametros.set('estrelas', dados.estrelas)
    }

    setCarregando(true)

    try {
      const resposta = await fetch(
        `${API_BASE}/hoteis/busca?${parametros.toString()}`,
      )

      const resultado = await resposta.json()

      if (!resposta.ok) {
        throw new Error(
          typeof resultado.detail === 'string'
            ? resultado.detail
            : 'Não foi possível realizar a pesquisa.',
        )
      }

      setCriterios(dados)
      setResultados(resultado)
      setPesquisou(true)
    } catch (error) {
      setErro(error.message || 'Erro ao conectar com o servidor.')
    } finally {
      setCarregando(false)
    }
  }

  async function cotarQuarto(quarto) {
    if (!account) {
      setResultadoReserva({ quartoId: quarto.id, erro: 'Faça login para reservar.' })
      return
    }

    setResultadoReserva(null)
    setCheckout(null)
    setReservandoId(quarto.id)
    const pedido = {
      quarto_id: quarto.id,
      check_in: criterios.check_in,
      check_out: criterios.check_out,
      adultos: Number(criterios.adultos),
      criancas: Number(criterios.criancas),
      tipo_tarifa: tarifa,
      ...opcoes,
      berco: opcoes.bebes > 0 && opcoes.berco,
      servicos: servicos.filter((servico) => quantidades[servico.id] > 0)
        .map((servico) => ({ servico_id: servico.id, quantidade: quantidades[servico.id] })),
    }
    try {
      const orcamento = await consultarApi('/reservas/orcamento', { method: 'POST', body: pedido })
      setCheckout({ pedido, orcamento, chave: Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('') })
    } catch (error) {
      setResultadoReserva({ quartoId: quarto.id, erro: error.message })
    } finally {
      setReservandoId(null)
    }
  }

  async function enviarReserva() {
    const dados = await consultarApi('/reservas', {
      method: 'POST',
      headers: { 'Idempotency-Key': checkout.chave },
      body: checkout.pedido,
    })
    setReserva(dados)
    setCheckout(null)
    setResultadoReserva(null)
  }

  async function reservarQuarto(quarto) {
    const token = sessionStorage.getItem('reservas_access_token')

    if (!token) {
      setResultadoReserva({
        quartoId: quarto.id,
        erro: 'Faça login para realizar uma reserva.',
      })
      return
    }

    setReservandoId(quarto.id)
    setResultadoReserva(null)

    try {
      const resposta = await fetch(`${API_BASE}/hospedes/me`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })

      if (resposta.status === 404) {
        setQuartoPendente(quarto)
        setMostrarCadastroHospede(true)
        return
      }

      const dados = await resposta.json()

      if (!resposta.ok) {
        throw new Error(
          typeof dados.detail === 'string'
            ? dados.detail
            : 'Não foi possível consultar seu perfil de hóspede.',
        )
      }

      await enviarReserva()
    } catch (error) {
      setResultadoReserva({
        quartoId: quarto.id,
        erro: error.message || 'Erro ao realizar reserva.',
      })
    } finally {
      setReservandoId(null)
    }
  }

  async function salvarPerfilHospede(event) {
    event.preventDefault()

    const token = sessionStorage.getItem('reservas_access_token')

    if (!token) {
      setResultadoReserva({
        quartoId: quartoPendente?.id,
        erro: 'Faça login para cadastrar seu perfil.',
      })
      return
    }

    setSalvandoHospede(true)

    try {
      const resposta = await fetch(`${API_BASE}/hospedes`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          nome: account?.nome,
          cpf: dadosHospede.cpf,
          email: account?.email,
          telefone: dadosHospede.telefone || null,
        }),
      })

      const dados = await resposta.json()

      if (!resposta.ok) {
        throw new Error(
          typeof dados.detail === 'string'
            ? dados.detail
            : 'Não foi possível cadastrar seu perfil.',
        )
      }

      setMostrarCadastroHospede(false)

      if (quartoPendente) {
        setReservandoId(quartoPendente.id)
        await enviarReserva()
        setQuartoPendente(null)
      }
    } catch (error) {
      setResultadoReserva({
        quartoId: quartoPendente?.id,
        erro: error.message || 'Erro ao cadastrar perfil.',
      })
    } finally {
      setSalvandoHospede(false)
      setReservandoId(null)
    }
  }

  return (
    <section id="busca-hoteis" className="mb-5">
      <div className="bg-white rounded shadow-sm p-4">
        <div className="mb-4">
          <p className="text-primary fw-bold text-uppercase small mb-1">
            Encontre sua hospedagem
          </p>
          <h2 className="fw-bold">Buscar hotéis</h2>
          <p className="text-secondary mb-0">
            Informe seu destino e as datas da viagem para consultar
            hotéis e quartos disponíveis.
          </p>
        </div>

        <form onSubmit={buscarHoteis}>
          <div className="row g-3">
            <div className="col-md-4">
              <label htmlFor="busca-cidade" className="form-label">
                Cidade
              </label>
              <select id="busca-cidade" className="form-select" name="cidade"
                value={formulario.cidade} onChange={atualizarCampo} required>
                <option value="">Selecione a cidade</option>
                {cidades.map((cidade) => (
                  <option key={cidade.id} value={cidade.nome}>
                    {cidade.nome}{cidade.uf && ` – ${cidade.uf}`}
                  </option>
                ))}
              </select>
            </div>

            <div className="col-md-4">
              <label htmlFor="busca-checkin" className="form-label">
                Check-in
              </label>
              <input
                id="busca-checkin"
                className="form-control"
                type="date"
                name="check_in"
                value={formulario.check_in}
                onChange={atualizarCampo}
                required
              />
            </div>

            <div className="col-md-4">
              <label htmlFor="busca-checkout" className="form-label">
                Check-out
              </label>
              <input
                id="busca-checkout"
                className="form-control"
                type="date"
                name="check_out"
                value={formulario.check_out}
                onChange={atualizarCampo}
                min={formulario.check_in || undefined}
                required
              />
            </div>

            <div className="col-md-4">
              <label htmlFor="busca-adultos" className="form-label">
                Adultos
              </label>
              <input
                id="busca-adultos"
                className="form-control"
                type="number"
                name="adultos"
                min="1"
                max="10"
                value={formulario.adultos}
                onChange={atualizarCampo}
                required
              />
            </div>

            <div className="col-md-4">
              <label htmlFor="busca-criancas" className="form-label">
                Crianças
              </label>
              <input
                id="busca-criancas"
                className="form-control"
                type="number"
                name="criancas"
                min="0"
                max="9"
                value={formulario.criancas}
                onChange={atualizarCampo}
                required
              />
            </div>

            <div className="col-md-4">
              <label htmlFor="busca-estrelas" className="form-label">
                Classificação
              </label>
              <select
                id="busca-estrelas"
                className="form-select"
                name="estrelas"
                value={formulario.estrelas}
                onChange={atualizarCampo}
              >
                <option value="">Todas as classificações</option>
                {[1, 2, 3, 4, 5].map((quantidade) => (
                  <option key={quantidade} value={quantidade}>
                    {quantidade} {quantidade === 1 ? 'estrela' : 'estrelas'}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {erro && (
            <div className="alert alert-danger mt-3" role="alert">
              {erro}
            </div>
          )}

          <button
            className="btn btn-primary mt-4 px-4"
            type="submit"
            disabled={carregando || Boolean(reservandoId) || mostrarCadastroHospede}
          >
            {carregando ? 'Pesquisando...' : 'Buscar hotéis'}
          </button>
        </form>
      </div>

      {mostrarCadastroHospede && (
        <div className="card shadow-sm mt-4">
          <div className="card-body p-4">
            <h3 className="h5 fw-bold">Complete seu cadastro de hóspede</h3>
            <p className="text-secondary">
              Precisamos dessas informações para concluir sua reserva.
            </p>

            <form onSubmit={salvarPerfilHospede}>
              <div className="row g-3">
                <div className="col-md-6">
                  <label htmlFor="hospede-nome" className="form-label">
                    Nome
                  </label>
                  <input
                    id="hospede-nome"
                    className="form-control"
                    value={account?.nome || ''}
                    readOnly
                  />
                </div>

                <div className="col-md-6">
                  <label htmlFor="hospede-email" className="form-label">
                    E-mail
                  </label>
                  <input
                    id="hospede-email"
                    className="form-control"
                    type="email"
                    value={account?.email || ''}
                    readOnly
                  />
                </div>

                <div className="col-md-6">
                  <label htmlFor="hospede-cpf" className="form-label">
                    CPF
                  </label>
                  <input
                    id="hospede-cpf"
                    className="form-control"
                    value={dadosHospede.cpf}
                    onChange={(event) =>
                      setDadosHospede((anterior) => ({
                        ...anterior,
                        cpf: event.target.value,
                      }))
                    }
                    placeholder="000.000.000-00"
                    minLength={11}
                    maxLength={14}
                    required
                  />
                </div>

                <div className="col-md-6">
                  <label htmlFor="hospede-telefone" className="form-label">
                    Telefone (opcional)
                  </label>
                  <input
                    id="hospede-telefone"
                    className="form-control"
                    type="tel"
                    value={dadosHospede.telefone}
                    onChange={(event) =>
                      setDadosHospede((anterior) => ({
                        ...anterior,
                        telefone: event.target.value,
                      }))
                    }
                    placeholder="(00) 00000-0000"
                    maxLength={20}
                  />
                </div>
              </div>

              {resultadoReserva?.erro &&
                resultadoReserva.quartoId === quartoPendente?.id && (
                  <div className="alert alert-danger mt-3 mb-0" role="alert">
                    {resultadoReserva.erro}
                  </div>
                )}

              <div className="d-flex gap-2 mt-4">
                <button
                  className="btn btn-primary"
                  type="submit"
                  disabled={salvandoHospede}
                >
                  {salvandoHospede
                    ? 'Cadastrando e reservando...'
                    : 'Cadastrar e continuar'}
                </button>

                <button
                  className="btn btn-outline-secondary"
                  type="button"
                  disabled={salvandoHospede}
                  onClick={() => {
                    setMostrarCadastroHospede(false)
                    setQuartoPendente(null)
                    setResultadoReserva(null)
                  }}
                >
                  Cancelar
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {reserva && (
        <div className="alert alert-info mt-3" role="status">
          <strong>{reserva.status === 'confirmada' ? 'Voucher de confirmação' : 'Reserva'} {reserva.id}</strong>
          <p className="mb-0">Status: {reserva.status} · {formatarPreco(reserva.valor_total)}</p>
          {reserva.motivo_recusa && <p className="mb-0">{reserva.motivo_recusa}</p>}
          {reserva.erroConsulta && <p className="mb-0">{reserva.erroConsulta} Tentando novamente.</p>}
        </div>
      )}

      {carregando && (
        <div className="text-center py-5" role="status">
          <div className="spinner-border text-primary" />
          <p className="text-secondary mt-3">
            Consultando hotéis e disponibilidade...
          </p>
        </div>
      )}

      {!carregando && pesquisou && (
        <div className="mt-4">
          <h3 className="h4 mb-3">Resultados da pesquisa</h3>

          {resultados.length > 0 && (
            <label className="form-label mb-3">
              Tarifa
              <select className="form-select" value={tarifa}
                disabled={Boolean(reservandoId) || mostrarCadastroHospede}
                onChange={(event) => { setTarifa(event.target.value); setCheckout(null) }}>
                <option value="reembolsavel">Reembolsável</option>
                <option value="nao_reembolsavel">Não reembolsável</option>
              </select>
            </label>
          )}
          {account && resultados.length > 0 && (
            <fieldset className="border rounded p-3 mb-3" disabled={Boolean(reservandoId) || mostrarCadastroHospede}>
              <legend className="float-none w-auto px-2 fs-6">Opções da estadia</legend>
              <div className="d-flex flex-wrap gap-3 align-items-end">
                <label className="form-label mb-0">
                  Bebês (até 5 anos)
                  <select className="form-select" value={opcoes.bebes}
                    onChange={(event) => atualizarOpcao('bebes', Number(event.target.value))}>
                    {Array.from({ length: 11 }, (_, numero) => <option key={numero}>{numero}</option>)}
                  </select>
                </label>
                {[
                  ['berco', 'Solicitar berço'],
                  ['early_checkin', 'Entrada antecipada'],
                  ['late_checkout', 'Saída tardia'],
                ].map(([campo, label]) => (
                  <label className="form-check" key={campo}>
                    <input type="checkbox" className="form-check-input"
                      checked={campo === 'berco' && !opcoes.bebes ? false : opcoes[campo]}
                      disabled={campo === 'berco' && !opcoes.bebes}
                      onChange={(event) => atualizarOpcao(campo, event.target.checked)} />
                    {label}
                  </label>
                ))}
              </div>
              {erroServicos && <p className="text-danger">Serviços adicionais: {erroServicos}</p>}
              {servicos.length > 0 && (
                <div className="d-flex flex-wrap gap-3 mt-3">
                  {servicos.map((servico) => (
                    <label className="form-label mb-0" key={servico.id}>
                      {servico.nome}
                      <select className="form-select" value={quantidades[servico.id] || 0}
                        onChange={(event) => {
                          setQuantidades((atual) => ({ ...atual, [servico.id]: Number(event.target.value) }))
                          setCheckout(null)
                        }}>
                        {Array.from({ length: 11 }, (_, numero) => <option key={numero}>{numero}</option>)}
                      </select>
                    </label>
                  ))}
                </div>
              )}
            </fieldset>
          )}
          {resultados.length === 0 ? (
            <div className="alert alert-info" role="status">
              Nenhum hotel com quartos disponíveis foi encontrado
              para os critérios informados.
            </div>
          ) : (
            <div className="row g-3">
              {resultados.map((hotel) => (
                <div className="col-12" key={hotel.id}>
                  <article className="card shadow-sm">
                    <CarrosselFotos fotos={hotel.fotos} descricao={hotel.nome} className="card-img-top" />
                    <div className="card-body">
                      <div className="d-flex justify-content-between align-items-start flex-wrap gap-2">
                        <h4 className="card-title fw-bold mb-0">
                          {hotel.nome}
                        </h4>
                        {onAlternarFavorito && (
                          <button
                            type="button"
                            className="btn btn-outline-danger btn-sm"
                            aria-pressed={Boolean(favoritos?.has(hotel.id))}
                            onClick={() => onAlternarFavorito(hotel)}
                          >
                            {favoritos?.has(hotel.id) ? '♥ Favorito' : '♡ Favoritar'}
                          </button>
                        )}
                      </div>

                      <p className="text-secondary mb-2">
                        {hotel.cidade?.nome}
                        {hotel.cidade?.uf
                          ? ` - ${hotel.cidade.uf}`
                          : ''}
                      </p>

                      {hotel.estrelas && (
                        <p className="text-warning mb-2">
                          {'★'.repeat(hotel.estrelas)}
                          <span className="text-secondary ms-2">
                            {hotel.estrelas} estrelas
                          </span>
                        </p>
                      )}

                      <p className="mb-2">
                        {hotel.media_avaliacoes == null
                          ? 'Sem avaliações'
                          : `Avaliação: ${hotel.media_avaliacoes.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}/5`}
                      </p>
                      {hotel.media_avaliacoes != null && <AvaliacoesHotel hotelId={hotel.id} />}

                      {hotel.endereco && (
                        <p className="mb-2">{hotel.endereco}</p>
                      )}

                      {hotel.descricao && (
                        <p className="text-secondary">
                          {hotel.descricao}
                        </p>
                      )}

                      {hotel.comodidades?.length > 0 && (
                        <div className="mb-3">
                          <strong>Comodidades:</strong>
                          <ul className="mb-0">
                            {hotel.comodidades.map((comodidade, index) => (
                              <li key={comodidade.id || index}>
                                {comodidade.nome || comodidade}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <hr />

                      <h5 className="fw-bold">Quartos</h5>
                      {hotel.quartos?.map((quarto) => (
                        <div
                          className="border rounded p-3 mt-2"
                          key={quarto.id}
                        >
                          <CarrosselFotos fotos={quarto.fotos} descricao={`Quarto ${quarto.numero} (${quarto.tipo})`}
                            tamanho="miniatura" className="carrossel-fotos-quarto mb-2" />
                          <div className="d-flex justify-content-between flex-wrap gap-2">
                            <div>
                              <strong>{quarto.tipo}</strong>
                              <p className="text-secondary mb-0">
                                Quarto {quarto.numero} · Capacidade:{' '}
                                {quarto.capacidade} hóspedes no total · até {quarto.max_adultos} adultos e {quarto.max_criancas} crianças
                              </p>
                            </div>

                            <strong className="text-primary">
                              {formatarPreco(quarto.preco_diaria)} / diária
                            </strong>
                          </div>

                          <div className="mt-3">
                            {quarto.disponivel === false ? (
                              <>
                                <span className="text-secondary small me-2">Ocupado no período</span>
                                {account && !account.is_admin ? (
                                  <BotaoFilaEspera
                                    key={`${criterios.check_in}-${criterios.check_out}-${versaoRemocao}`}
                                    quarto={quarto}
                                    criterios={criterios}
                                    onInscrever={onInscrever}
                                  />
                                ) : !account && <span className="small">Entre para receber um aviso.</span>}
                              </>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-success btn-sm"
                                onClick={() => cotarQuarto(quarto)}
                                disabled={Boolean(reservandoId) || mostrarCadastroHospede}
                              >
                                {reservandoId === quarto.id
                                  ? 'Aguarde...'
                                  : 'Consultar preço'}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-outline-secondary btn-sm ms-2"
                              aria-expanded={calendarioQuartoId === quarto.id}
                              onClick={() => setCalendarioQuartoId(
                                (atual) => (atual === quarto.id ? null : quarto.id),
                              )}
                            >
                              {calendarioQuartoId === quarto.id ? 'Fechar calendário' : 'Ver calendário'}
                            </button>
                            {calendarioQuartoId === quarto.id && (
                              <CalendarioPrecos
                                quarto={quarto}
                                dataInicial={criterios?.check_in}
                                onEscolher={usarDatasDoCalendario}
                              />
                            )}

                            {checkout?.pedido.quarto_id === quarto.id && (
                              <div className="border rounded p-3 mt-2">
                                <p className="mb-2">
                                  {checkout.pedido.check_in} a {checkout.pedido.check_out} ·
                                  Total estimado {formatarPreco(checkout.orcamento.valor_total)}
                                </p>
                                <p className="small mb-2">
                                Hospedagem {formatarPreco(checkout.orcamento.detalhamento_preco.subtotal_hospedagem)} ·
                                Desconto {formatarPreco(checkout.orcamento.detalhamento_preco.desconto_nao_reembolsavel)} ·
                                Serviços {formatarPreco(checkout.orcamento.detalhamento_preco.subtotal_servicos)}
                              </p>
                              <button type="button" className="btn btn-primary btn-sm"
                                  disabled={Boolean(reservandoId) || mostrarCadastroHospede}
                                  onClick={() => reservarQuarto(quarto)}>
                                  Confirmar reserva
                                </button>
                              </div>
                            )}
                            {resultadoReserva?.quartoId === quarto.id && (
                              <p className="alert alert-danger mt-2 mb-0" role="alert">
                                {resultadoReserva.erro}
                              </p>
                            )}
                          </div>
                        </div>
                      ))}

                    </div>
                  </article>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
