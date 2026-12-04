# Checklist de evidências pós-integração

Não marque itens como concluídos até coletar evidência na instância real. O repositório, por si só, não comprova ativação ou entrega remota.

## Evidências técnicas

- [ ] Captura da versão n8n e dos quatro workflows importados (sem tokens/credenciais visíveis).
- [ ] Captura dos workflows ativos e do URL de produção configurado (ocultar domínio privado quando necessário).
- [ ] Execução de `/status`, `/uptime`, `/telemetria` e `/testardlq` pelo Chat ID autorizado.
- [ ] Rejeição de um Chat ID não autorizado.
- [ ] Evento DLQ recebido no Telegram com UUID e stack trace sanitizado; confirmar que não contém tokens, e-mails, telefones ou payload pessoal.
- [ ] Chamada de clima usando o workflow, com resposta real Open-Meteo/Gemini e idioma informado.
- [ ] Teste de indisponibilidade do workflow climático mostrando fallback Open-Meteo e evento DLQ.
- [ ] Despacho de e-mail para caixa de teste consentida e recibo de entrega validado pelo provedor.
- [ ] Despacho de WhatsApp para número de teste com opt-in e recibo de entrega validado pela API oficial.
- [ ] Evidência de que aceitação HTTP pelo provedor permanece `processando` até chegar confirmação real de entrega.
- [ ] Evidência da URL pública HTTPS do backend acessível a partir do n8n; `localhost` não é suficiente entre máquinas.
- [ ] Logs de execução n8n com destinatários e conteúdo sensível ocultados.

## Demonstração acadêmica

- [ ] Planejar viagem e mostrar rota principal e alternativas, confirmando que os postos ANP seguem a geometria selecionada.
- [ ] Gerar guia Gemini, fazer pergunta complementar e ajustar ritmo, acompanhantes, gastronomia e interesses.
- [ ] Repetir pergunta em português, inglês, espanhol, francês, mandarim, hindi, árabe e russo; verificar nomes próprios e pratos regionais.
- [ ] Desconectar/configurar indisponibilidade da IA e mostrar mensagem amigável sem resposta fictícia.
- [ ] Solicitar envio por e-mail e WhatsApp; mostrar separadamente “solicitação recebida”, “processando” e “entregue” somente com recibo real.
- [ ] Confirmar que a interface pública não exibe métricas, traces, latência ou detalhes internos.
- [ ] Confirmar que mapa, agrupamentos, popups, rolagem e temas claro/escuro continuam operacionais.

## Registro

Para cada item realizado, registrar data/hora, ambiente, responsável, resultado, ID de execução/correlação e localização segura da evidência. Nunca anexar chaves, tokens, dados de destinatários ou capturas com segredos.
