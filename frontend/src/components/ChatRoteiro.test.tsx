import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { roteiroFixture } from '../test/fixtures'
import { getTranslations } from '../i18n/language'
import { ChatRoteiro, MAX_HISTORICO } from './ChatRoteiro'

describe('ChatRoteiro', () => {
  it('envia ritmo, acompanhantes, gastronomia e mensagem e exibe resposta preservando patrimônios', async () => {
    const user = userEvent.setup()
    const onSendMessage = vi.fn().mockResolvedValue({
      resposta: 'Manhã no Parque Nacional de Sete Cidades e jantar regional.',
      idioma: 'pt-BR',
      destino: 'Salvador - BA',
      roteiro_personalizado: 'Roteiro atualizado com Parque Nacional de Sete Cidades.',
      patrimonios_preservados: ['Parque Nacional de Sete Cidades'],
      sugestoes_proximos_passos: ['Incluir parada na BR-343'],
    })
    const onSummaryUpdated = vi.fn()

    render(
      <ChatRoteiro
        roteiro={roteiroFixture}
        language="pt-BR"
        onSendMessage={onSendMessage}
        onSummaryUpdated={onSummaryUpdated}
      />,
    )

    await user.selectOptions(screen.getByLabelText(/ritmo de viagem/i), 'tranquilo')
    const compInput = screen.getByLabelText(/acompanhantes/i)
    await user.clear(compInput)
    await user.type(compInput, 'Família com crianças')
    const gastroInput = screen.getByLabelText(/gastronomia/i)
    await user.clear(gastroInput)
    await user.type(gastroInput, 'Frutos do mar e doces regionais')
    await user.type(screen.getByPlaceholderText(/peça ajustes/i), 'Inclua paradas culturais pela manhã')
    await user.click(screen.getByRole('button', { name: /enviar/i }))

    expect(onSendMessage).toHaveBeenCalledWith(
      expect.objectContaining({
        ritmo_viagem: 'tranquilo',
        acompanhantes: 'Família com crianças',
        preferencias_gastronomia: 'Frutos do mar e doces regionais',
        mensagem: 'Inclua paradas culturais pela manhã',
      }),
    )
    expect(await screen.findByText(/Manhã no Parque Nacional de Sete Cidades/i)).toBeInTheDocument()
    expect(screen.getByText('Parque Nacional de Sete Cidades')).toBeInTheDocument()
    expect(onSummaryUpdated).toHaveBeenCalledWith('Roteiro atualizado com Parque Nacional de Sete Cidades.')
  })

  it('exibe mensagem amigável sem detalhes técnicos quando o chat falha', async () => {
    const user = userEvent.setup()
    const onSendMessage = vi.fn().mockRejectedValue(new Error('Internal 500 stack trace'))

    render(
      <ChatRoteiro
        roteiro={roteiroFixture}
        language="pt-BR"
        onSendMessage={onSendMessage}
      />,
    )

    await user.type(screen.getByPlaceholderText(/peça ajustes/i), 'Sugira um café da manhã')
    await user.click(screen.getByRole('button', { name: /enviar/i }))

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).not.toMatch(/500|stack trace/i)
    expect(alert.textContent).toMatch(/tente enviar sua mensagem novamente/i)
  })

  it('avisa quando a IA não respondeu e permite tentar de novo com a mesma mensagem', async () => {
    const user = userEvent.setup()
    const onSendMessage = vi
      .fn()
      .mockResolvedValueOnce({ resposta: 'Roteiro automático.', idioma: 'pt-BR', destino: 'Salvador - BA', fallback_utilizado: true })
      .mockResolvedValueOnce({ resposta: 'Roteiro da IA com trilhas.', idioma: 'pt-BR', destino: 'Salvador - BA' })

    render(<ChatRoteiro roteiro={roteiroFixture} language="pt-BR" onSendMessage={onSendMessage} />)
    await user.type(screen.getByPlaceholderText(/peça ajustes/i), 'Quero trilhas pesadas')
    await user.click(screen.getByRole('button', { name: /enviar/i }))

    expect(await screen.findByText(/não respondeu a tempo/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /tentar de novo com a ia/i }))

    expect(onSendMessage).toHaveBeenLastCalledWith(expect.objectContaining({ mensagem: 'Quero trilhas pesadas' }))
    expect(await screen.findByText('Roteiro da IA com trilhas.')).toBeInTheDocument()
    expect(screen.getAllByText(/não respondeu a tempo/i)).toHaveLength(1)
  })

  it('envia só os turnos recentes no histórico e usa padrões no idioma escolhido', async () => {
    const user = userEvent.setup()
    const onSendMessage = vi.fn().mockResolvedValue({ resposta: 'ok', idioma: 'en', destino: 'Salvador - BA' })

    render(<ChatRoteiro roteiro={roteiroFixture} language="en" onSendMessage={onSendMessage} />)
    expect(screen.getByDisplayValue('Couple')).toBeInTheDocument()

    const campo = screen.getByRole('textbox', { name: getTranslations('en').chatInputPlaceholder })
    for (let i = 1; i <= 8; i += 1) {
      await user.type(campo, `pedido ${i}`)
      await user.keyboard('{Enter}')
      await screen.findAllByText('ok')
    }

    const ultimo = onSendMessage.mock.calls.at(-1)![0] as { historico: unknown[]; acompanhantes: string }
    expect(ultimo.historico).toHaveLength(MAX_HISTORICO)
    expect(ultimo.acompanhantes).toBe('Couple')
  })
})

