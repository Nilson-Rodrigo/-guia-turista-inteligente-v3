# Workflows n8n

Os quatro workflows ficam em `n8n/workflows/` e são exportações JSON importáveis. Todos começam desativados. Não foram importados, ativados nem testados em uma instância n8n nesta entrega.

## Pré-requisitos de rede e segredos

1. O n8n precisa alcançar o backend por uma URL HTTPS acessível entre máquinas. `localhost` ou `127.0.0.1` no n8n remoto aponta para a própria máquina do n8n, não para o computador que executa o backend.
2. No ambiente do n8n, configure as variáveis de `n8n/.env.example`. `BACKEND_URL` deve ser a origem pública do backend, por exemplo `https://api.exemplo.edu.br`, sem `/` final.
3. Configure valores aleatórios e independentes para `SUPPORT_API_KEY`, `DELIVERY_RECEIPT_KEY`, `N8N_WEBHOOK_AUTH_TOKEN` e `N8N_DELIVERY_RECEIPT_SECRET`. Copie as três chaves de API também para `backend/.env`; nunca as configure como variáveis `VITE_*`.
4. Em **Settings → Environments**, permita ao Code node ler apenas as variáveis exigidas pelos workflows. Algumas instalações n8n desabilitam `$env` em expressões/Code nodes; nesse caso, use credenciais/variáveis seguras da própria instalação e adapte as expressões antes de ativar.
5. Restrinja no firewall/proxy os webhooks de entrada. Use HTTPS, não registre corpos contendo destinatários, valide assinaturas de provedores e use credenciais do n8n. Não inclua segredos em exportações JSON.

## Importar, configurar, ativar e testar

Para cada workflow, no n8n:

1. Abra **Workflows → Import from File** e escolha, nesta ordem, `turismo-dlq.json`, `turismo-chatops.json`, `turismo-despachar-roteiro.json` e `turismo-clima.json`.
2. Salve sem ativar. Em cada nó Telegram, selecione uma credencial Telegram criada na própria instância. Não exporte o token.
3. Confirme as variáveis de ambiente e os caminhos de produção mostrados nos nós Webhook. Copie os URLs de produção para `N8N_DLQ_WEBHOOK_URL`, `N8N_DISPATCH_WEBHOOK_URL` e `N8N_CLIMATE_WEBHOOK_URL` em `backend/.env`; reinicie o backend.
4. No workflow de despacho, configure Resend e o remetente verificado ou as credenciais Meta WhatsApp Cloud API. Para WhatsApp, confirme opt-in e política de templates/janela de atendimento da Meta.
5. No workflow ChatOps, configure `TELEGRAM_ALLOWED_CHAT_ID` com o ID autorizado. Teste os quatro comandos: `/status`, `/uptime`, `/telemetria` e `/testardlq`.
6. Revise manualmente as expressões, credenciais e políticas de retenção/log antes de ativar cada fluxo. Ative primeiro DLQ e suporte; em seguida clima e despacho.
7. Teste as rotas do backend e os webhooks com dados de demonstração. Confirme que ausência de configuração aparece como falha/indisponibilidade, nunca como entrega.
8. Teste uma entrega real em endereço/número consentido. O estado só pode virar `entregue` depois de um recibo real validado do provedor.

## Configuração manual por workflow

- **turismo-dlq**: credencial Telegram e `TELEGRAM_CHAT_ID`. A API já envia stack traces sanitizados; valide novamente os alertas e a política de logs.
- **turismo-chatops**: credencial Telegram, IDs autorizados e variáveis `BACKEND_URL`/`SUPPORT_API_KEY`. A lista de Chat IDs deve permanecer restrita.
- **turismo-despachar-roteiro**: credenciais/variáveis Resend ou WhatsApp Cloud API, remetente verificado, opt-in e URL Backend. O nó de recibo falha fechado sem `provider_signature_verified: true`. Configure um fluxo de entrada a partir dos webhooks oficiais do provedor e valide a assinatura segundo a documentação oficial antes de marcar esse campo. O `N8N_DELIVERY_RECEIPT_SECRET` autentica a chamada de entrada ao n8n e `DELIVERY_RECEIPT_KEY` autentica a atualização do backend; nenhum deles, isoladamente, comprova uma entrega.
- **turismo-clima**: `GEMINI_API_KEY`, modelo disponível na conta, acesso ao Open-Meteo e permissão do n8n para chamadas HTTP externas.

Os nós de HTTP Request para provedores não contêm credenciais reais. Respostas `2xx` de envio indicam aceitação/processamento pelo provedor, não confirmação de entrega ao destinatário. A configuração para validar os webhooks/assinaturas reais de Resend e Meta é obrigatória e depende do responsável pela instância; até validá-la, o sistema não deve reportar entrega.
