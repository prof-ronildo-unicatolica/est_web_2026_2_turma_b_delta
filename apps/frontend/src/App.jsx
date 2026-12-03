
import { useEffect, useState } from 'react'
import AuthModal from './components/AuthModal'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const TOKEN_KEY = 'reservas_access_token'

export default function App() {
  const [hoteis, setHoteis] = useState([])
  const [carregando, setCarregando] = useState(true)
  const [erroApi, setErroApi] = useState('')

  const [account, setAccount] = useState(null)
  const [checkingSession, setCheckingSession] = useState(true)
  const [authMode, setAuthMode] = useState(null)
  const [authError, setAuthError] = useState('')
  const [authMessage, setAuthMessage] = useState('')

  useEffect(() => {
    async function buscarHoteis() {
      try {
        const resposta = await fetch('/api/v1/hoteis')

        if (!resposta.ok) {
          throw new Error('Não foi possível carregar as hospedagens.')
	}
        const dados = await resposta.json()
        setHoteis(dados)
      } catch (erro) {
        console.error('Erro ao buscar hotéis:', erro)
        setErroApi('Não foi possível carregar as hospedagens.')
      } finally {
        setCarregando(false)
      }
    }

    buscarHoteis()
  }, [])
  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY)

    if (!token) {
      setCheckingSession(false)
      return
    }

    fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((response) => {
        if (response.status === 401) {
          sessionStorage.removeItem(TOKEN_KEY)
          return null
        }

        if (!response.ok) {
          throw new Error('Não foi possível verificar a sessão.')
        }

        return response.json()
      })
      .then((profile) => {
        if (profile) setAccount(profile)
      })
      .catch(() => {
        setAccount(null)
      })
      .finally(() => setCheckingSession(false))
  }, [])
  const [destino, setDestino] = useState('')
  const [destinoBusca, setDestinoBusca] = useState('')
  const [mensagemBusca, setMensagemBusca] = useState('')
  const [entrada, setEntrada] = useState('')
  const [saida, setSaida] = useState('')
  const [adultos, setAdultos] = useState(2)
  const [criancas, setCriancas] = useState(0)
  const [quartos, setQuartos] = useState(1)
  const [aceitaAnimais, setAceitaAnimais] = useState(false)
  const [mostrarHospedes, setMostrarHospedes] = useState(false)
  const [hotelSelecionado, setHotelSelecionado] = useState(null)
  const hoteisExibidos = hoteis.map((hotel) => ({
    ...hotel,
    cidade: hotel.cidade?.nome || 'Cidade não informada',
    estado: 'Ceará',
    avaliacao: 0,
    categoria: 'Sem avaliação',
    preco: 0,
    capacidade: 0,
    quartosDisponiveis: 0,
    aceitaAnimais: false,
    imagem: 'https://images.unsplash.com/photo-1566073771259-6a8506099945?w=900',
    descricao: 'Consulte informações sobre esta hospedagem.',
  }))

  const realizarBusca = () => {
  if (entrada && saida && saida <= entrada) {
    setMensagemBusca('A data de check-out deve ser posterior ao check-in.')
    return
  }

  setDestinoBusca(destino)
  setMensagemBusca('')

  document.getElementById('hoteis')?.scrollIntoView({
    behavior: 'smooth',
  })
}

  const hoteisFiltrados = hoteisExibidos.filter((hotel) => {
  const correspondeDestino =
    `${hotel.nome} ${hotel.cidade} ${hotel.estado}`
      .toLowerCase()
      .includes(destinoBusca.toLowerCase())

  // Preços e avaliações ainda não são fornecidos pela API.
  const correspondePreco = true
  const correspondeAvaliacao = true

  const correspondeHospedes = true
  const correspondeQuartos = true
  const correspondeAnimais = true

  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY)
    if (!token) {
      setCheckingSession(false)
      return
    }

    fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((response) => {
        if (response.status === 401) {
          sessionStorage.removeItem(TOKEN_KEY)
          return null
        }
        if (!response.ok) {
          throw new Error('Não foi possível verificar a sessão')
        }
        return response.json()
      })
      .then((profile) => {
        if (profile) setAccount(profile)
      })
      .catch(() => {
        setAccount(null)
      })
      .finally(() => setCheckingSession(false))
  }, [])

  function abrirAutenticacao(mode) {
    setAuthError('')
    setAuthMessage('')
    setAuthMode(mode)
  }

  function sair() {
    sessionStorage.removeItem(TOKEN_KEY)
    setAccount(null)
    setAuthMode(null)
    setAuthError('')
    setAuthMessage('')
  }

  async function enviarAutenticacao(form) {
    setAuthError('')
    setAuthMessage('')
    const isRegister = authMode === 'register'
    try {
      const response = await fetch(
        `${API_BASE}/auth/${isRegister ? 'register' : 'login'}`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(
            isRegister
              ? { nome: form.nome, email: form.email, senha: form.senha }
              : { email: form.email, senha: form.senha },
          ),
        },
      )

      if (isRegister) {
        if (!response.ok) {
          setAuthError(
            'Confira o nome, o e-mail e a senha (mínimo 8 caracteres e até 72 bytes).',
          )
          return false
        }
        const result = await response.json()
        setAuthMessage(result.message)
        setAuthMode('login')
        return true
      }

      if (!response.ok) {
        setAuthError('E-mail ou senha inválidos.')
        return false
      }
      const result = await response.json()
      const profileResponse = await fetch(`${API_BASE}/auth/me`, {
        headers: { Authorization: `Bearer ${result.access_token}` },
      })
      if (!profileResponse.ok) {
        setAuthError('Não foi possível iniciar a sessão. Tente novamente.')
        return false
      }
      const profile = await profileResponse.json()
      sessionStorage.setItem(TOKEN_KEY, result.access_token)
      setAccount(profile)
      setAuthMode(null)
      return true
    } catch {
      setAuthError('Não foi possível conectar ao serviço de autenticação.')
      return false
    }
  }

  return (
    correspondeDestino &&
    correspondePreco &&
    correspondeAvaliacao &&
    correspondeHospedes &&
    correspondeQuartos &&
    correspondeAnimais
  )
})

  return (
    <div className="hotel-app">
      <nav className="hotel-navbar">
        <div className="hotel-container navbar-content">
          <a className="hotel-logo" href="#">
            <span className="logo-icon">H</span>
            hospeda<span>+</span>
          </a>
          <div className="navbar-links">
            <a href="#inicio">Início</a>
            <a href="#hoteis">Hospedagens</a>
            <a href="#sobre">Sobre</a>
          </div>

          <div className="d-flex align-items-center gap-2">
            {account ? (
              <>
                <span className="badge text-bg-secondary">
                  {account.is_admin ? 'Administrador' : 'Hóspede'}
                </span>
                <button
                  className="btn btn-outline-primary btn-sm px-3"
                  type="button"
                  onClick={() => abrirAutenticacao('profile')}
                >
                  Perfil
                </button>
                <button
                  className="btn btn-primary btn-sm px-3"
                  type="button"
                  onClick={sair}
                >
                  Sair
                </button>
              </>
            ) : (
              <>
                <button
                  className="btn btn-outline-primary btn-sm px-3"
                  type="button"
                  onClick={() => abrirAutenticacao('login')}
                  disabled={checkingSession}
                >
                  Entrar
                </button>
                <button
                  className="btn btn-primary btn-sm px-3"
                  type="button"
                  onClick={() => abrirAutenticacao('register')}
                  disabled={checkingSession}
                >
                  Criar conta
                </button>
              </>
            )}
          </div>
        </div>
      </nav>

      <main>
        <section className="hero-section" id="inicio">
          <div className="hero-overlay"></div>

          <div className="hotel-container hero-content">
            <span className="hero-tag">SUA PRÓXIMA VIAGEM COMEÇA AQUI</span>

            <h1>
              Encontre o lugar
              <br />
              perfeito para <span>ficar.</span>
            </h1>

            <p>
              Compare hospedagens, descubra destinos e encontre
              a melhor opção para sua viagem.
            </p>

            <div className="search-panel">
              <div className="search-field destination-field">
                <label htmlFor="destino">DESTINO</label>
                <input
                  id="destino"
                  type="text"
                  placeholder="Para onde você vai?"
                  value={destino}
                  onChange={(e) => setDestino(e.target.value)}
                />
              </div>

              <div className="search-field">
                <label htmlFor="entrada">CHECK-IN</label>
                <input
                  id="entrada"
                  type="date"
                  lang="pt-BR"
                  value={entrada}
                  onChange={(e) => setEntrada(e.target.value)}
                />
              </div>

              <div className="search-field">
                <label htmlFor="saida">CHECK-OUT</label>
                <input
                  id="saida"
                  type="date"
                  lang="pt-BR"
                  value={saida}
                  onChange={(e) => setSaida(e.target.value)}
                  min={entrada || undefined}
                />
              </div>

            <div className="search-field guests-field">
              <label>HÓSPEDES E QUARTOS</label>

              <button
                type="button"
                className="guests-trigger"
                onClick={() => setMostrarHospedes(!mostrarHospedes)}
              >
                {adultos + criancas} {(adultos + criancas) === 1 ? 'hóspede' : 'hóspedes'},{' '}
                {quartos} {quartos === 1 ? 'quarto' : 'quartos'}
                <span>⌄</span>
              </button>

              {mostrarHospedes && (
                <div className="guests-dropdown">
                  {[
                    {
                      nome: 'Adultos',
                      quantidade: adultos,
                      alterar: setAdultos,
                      minimo: 1,
                    },
                    {
                      nome: 'Crianças',
                      quantidade: criancas,
                      alterar: setCriancas,
                      minimo: 0,
                    },
                    {
                      nome: 'Quartos',
                      quantidade: quartos,
                      alterar: setQuartos,
                      minimo: 1,
                    },
                  ].map((item) => (
                    <div className="guest-counter" key={item.nome}>
                      <strong>{item.nome}</strong>

                      <div className="counter-controls">
                        <button
                          type="button"
                          onClick={() =>
                            item.alterar(Math.max(item.minimo, item.quantidade - 1))
                          }
                          disabled={item.quantidade <= item.minimo}
                        >
                          −
                        </button>

                        <span>{item.quantidade}</span>

                        <button
                          type="button"
                          onClick={() => item.alterar(item.quantidade + 1)}
                        >
                          +
                        </button>
                      </div>
                    </div>
                  ))}

                  <div className="pets-option">
                    <div>
                      <strong>Aceita animais</strong>
                      <small>Ver só estadias que aceitam animais</small>
                    </div>

                    <input
                      type="checkbox"
                      checked={aceitaAnimais}
                      onChange={(e) => setAceitaAnimais(e.target.checked)}
                    />
                  </div>

                  <button
                    type="button"
                    className="guests-confirm"
                    onClick={() => setMostrarHospedes(false)}
                  >
                    Confirmar
                  </button>
                </div>
              )}
            </div>

              <button
                className="search-button"
                onClick={realizarBusca}
              >
                Buscar
              </button>
            </div>

              {mensagemBusca && (
                <div
                  className={`search-feedback ${
                    mensagemBusca.includes('posterior') ? 'error' : 'success'
                  }`}
                  role="status"
                >
                  <span className="feedback-icon">
                    {mensagemBusca.includes('posterior') ? '⚠' : '✓'}
                  </span>
                  {mensagemBusca}
                </div>
              )}

          </div>
        </section>

        <section className="hotel-container results-section" id="hoteis">

        <div className="section-heading">
            <div>
              <span className="section-eyebrow">ENCONTRE SUA HOSPEDAGEM</span>
              <h2>Explore hospedagens</h2>
              <p>Compare opções e escolha a melhor para você.</p>
            </div>

            <div className="results-tools">
              <span className="results-count">
                {hoteisFiltrados.length} hospedagens encontradas
              </span>
            </div>
          </div>
          <div className="results-layout">
          <div className="hotel-list">
            {carregando ? (
              <div className="empty-results">
                <h3>Carregando hospedagens...</h3>
                <p>Estamos buscando as melhores opções para você.</p>
              </div>
            ) : erroApi ? (
              <div className="empty-results">
                <h3>Não foi possível carregar as hospedagens</h3>
                <p>{erroApi}</p>
              </div>
            ) : hoteisFiltrados.length > 0 ? (
              hoteisFiltrados.map((hotel) => (
                <article className="hotel-card" key={hotel.id}>
                  <img
                    className="hotel-image"
                    src={hotel.imagem}
                    alt={hotel.nome}
                  />

                  <div className="hotel-information">
                    <span className="hotel-location">
                      {hotel.cidade}, {hotel.estado}
                    </span>

                    <h3>{hotel.nome}</h3>

                    <p>{hotel.descricao}</p>

                    <span className="hotel-rating">
                      Avaliação não informada
                    </span>
                  </div>

                  <div className="hotel-price">
                    <span>Valores</span>
                    <strong>Consulte a hospedagem</strong>
                    <button
                      onClick={() => setHotelSelecionado(hotel)}
                    >
                      Ver hospedagem
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <div className="empty-results">
                <h3>Nenhuma hospedagem encontrada</h3>
                <p>Tente pesquisar outro destino ou alterar os filtros.</p>
              </div>
            )}
          </div>
          </div>
          </section>
          {hotelSelecionado && (
            <div className="hotel-modal-overlay">
              <div className="hotel-modal">
                <button
                  className="hotel-modal-close"
                  onClick={() => setHotelSelecionado(null)}
                  aria-label="Fechar detalhes"
                >
                  ×
                </button>

                <img
                  src={hotelSelecionado.imagem}
                  alt={hotelSelecionado.nome}
                />

                <div className="hotel-modal-content">
                  <span>
                    {hotelSelecionado.cidade}, {hotelSelecionado.estado}
                  </span>

                  <h2>{hotelSelecionado.nome}</h2>

                  <p>{hotelSelecionado.descricao}</p>

                  <p>Avaliação: Não informada</p>

                  <p>Capacidade: Não informada</p>

                  <p>Quartos disponíveis: Não informado</p>

                  <p>Política para animais: Não informada</p>

                  <strong>Consulte os valores da hospedagem.</strong>
                </div>
              </div>
            </div>
          )}
        </main>
      <footer className="hotel-footer" id="sobre">
        <div className="hotel-container">
          <a className="hotel-logo" href="#">
            <span className="logo-icon">H</span>
            hospeda<span>+</span>
          </a>
          <p>Encontre sua próxima hospedagem com mais facilidade.</p>
          <small>Projeto acadêmico · Estágio II · 2026</small>
        </div>
      </footer>

      {authMode && (
        <AuthModal
          mode={authMode}
          account={account}
          error={authError}
          message={authMessage}
          onClose={() => setAuthMode(null)}
          onLogout={sair}
          onModeChange={abrirAutenticacao}
          onSubmit={enviarAutenticacao}
        />
      )}
    </div>
  )
}
