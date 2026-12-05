import { useEffect, useState } from 'react'

const initialForm = { nome: '', email: '', senha: '', confirmacao: '' }

const TEXTOS = {
  login: {
    titulo: 'Entrar',
    descricao: 'Acesse sua conta de hóspede ou administrador.',
    botao: 'Entrar',
  },
  register: {
    titulo: 'Criar conta',
    descricao: 'Cadastre-se para acessar sua conta.',
    botao: 'Criar conta',
  },
  forgot: {
    titulo: 'Recuperar senha',
    descricao: 'Informe o e-mail da sua conta. Se ele estiver cadastrado, enviaremos um link para criar uma nova senha.',
    botao: 'Enviar link',
  },
  reset: {
    titulo: 'Criar nova senha',
    descricao: 'Escolha a nova senha da sua conta.',
    botao: 'Salvar nova senha',
  },
}

export default function AuthModal({
  mode,
  tokenRedefinicao,
  account,
  error,
  message,
  onClose,
  onLogout,
  onModeChange,
  onSubmit,
}) {
  const [form, setForm] = useState(initialForm)
  const [submitting, setSubmitting] = useState(false)
  const isRegister = mode === 'register'
  const isProfile = mode === 'profile'
  const isForgot = mode === 'forgot'
  const isReset = mode === 'reset'
  const novaSenha = isRegister || isReset
  const textos = TEXTOS[mode] ?? TEXTOS.login

  useEffect(() => {
    setForm(initialForm)
  }, [mode])

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    const accepted = await onSubmit(form, isReset ? tokenRedefinicao : null)
    if (accepted) {
      setForm((previous) => ({ ...previous, senha: '', confirmacao: '' }))
    }
    setSubmitting(false)
  }

  function update(field, value) {
    setForm((previous) => ({ ...previous, [field]: value }))
  }

  return (
    <div
      className="auth-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <section
        className="auth-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-title"
      >
        <button
          className="auth-close"
          type="button"
          onClick={onClose}
          aria-label="Fechar"
        >
          ×
        </button>

        {isProfile ? (
          <>
            <p className="auth-eyebrow">Conta conectada</p>
            <h2 id="auth-title">Seu perfil</h2>
            <p className="auth-profile-name">{account?.nome}</p>
            <p className="text-secondary mb-2">{account?.email}</p>
            <span className="badge text-bg-primary mb-4">
              {account?.is_admin ? 'Administrador' : 'Hóspede'}
            </span>
            <div className="d-flex justify-content-between">
              <button className="btn btn-outline-secondary" type="button" onClick={onClose}>
                Fechar
              </button>
              <button className="btn btn-danger" type="button" onClick={onLogout}>
                Sair da conta
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="auth-eyebrow">Sistema de Reservas</p>
            <h2 id="auth-title">{textos.titulo}</h2>
            <p className="text-secondary mb-4">{textos.descricao}</p>

            {message && <div className="alert alert-success" role="status">{message}</div>}
            {error && <div className="alert alert-danger" role="alert">{error}</div>}

            <form onSubmit={handleSubmit}>
              {isRegister && (
                <div className="mb-3">
                  <label className="form-label" htmlFor="auth-name">Nome</label>
                  <input
                    autoComplete="name"
                    className="form-control"
                    id="auth-name"
                    maxLength={100}
                    minLength={1}
                    onChange={(event) => update('nome', event.target.value)}
                    required
                    value={form.nome}
                  />
                </div>
              )}
              {!isReset && (
                <div className={isForgot ? 'mb-4' : 'mb-3'}>
                  <label className="form-label" htmlFor="auth-email">E-mail</label>
                  <input
                    autoComplete="email"
                    className="form-control"
                    id="auth-email"
                    maxLength={100}
                    onChange={(event) => update('email', event.target.value)}
                    required
                    type="email"
                    value={form.email}
                  />
                </div>
              )}
              {!isForgot && (
                <div className={isReset ? 'mb-3' : 'mb-4'}>
                  <label className="form-label" htmlFor="auth-password">
                    {isReset ? 'Nova senha' : 'Senha'}
                  </label>
                  <input
                    autoComplete={novaSenha ? 'new-password' : 'current-password'}
                    className="form-control"
                    id="auth-password"
                    minLength={novaSenha ? 8 : 1}
                    onChange={(event) => update('senha', event.target.value)}
                    required
                    type="password"
                    value={form.senha}
                  />
                  {novaSenha && (
                    <small className="form-text">
                      Mínimo de 8 caracteres; máximo de 72 bytes em UTF-8.
                    </small>
                  )}
                  {mode === 'login' && (
                    <div className="text-end mt-1">
                      <button
                        className="auth-link small"
                        type="button"
                        onClick={() => onModeChange('forgot')}
                      >
                        Esqueci minha senha
                      </button>
                    </div>
                  )}
                </div>
              )}
              {isReset && (
                <div className="mb-4">
                  <label className="form-label" htmlFor="auth-password-confirm">
                    Confirme a nova senha
                  </label>
                  <input
                    autoComplete="new-password"
                    className="form-control"
                    id="auth-password-confirm"
                    minLength={8}
                    onChange={(event) => update('confirmacao', event.target.value)}
                    required
                    type="password"
                    value={form.confirmacao}
                  />
                </div>
              )}
              <button
                className="btn btn-primary w-100"
                disabled={submitting}
                type="submit"
              >
                {submitting ? 'Aguarde…' : textos.botao}
              </button>
            </form>

            <p className="text-center mt-4 mb-0">
              {isRegister ? 'Já tem conta?' : isForgot || isReset ? 'Lembrou a senha?' : 'Ainda não tem conta?'}{' '}
              <button
                className="auth-link"
                type="button"
                onClick={() => onModeChange(mode === 'login' ? 'register' : 'login')}
              >
                {mode === 'login' ? 'Criar conta' : 'Entrar'}
              </button>
            </p>
          </>
        )}
      </section>
    </div>
  )
}
