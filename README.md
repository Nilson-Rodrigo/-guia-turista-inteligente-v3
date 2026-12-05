# Guia Turista Inteligente V3 — AT07 Sistema Viajante com n8n

Versão desenvolvida a partir do projeto enviado, com backend FastAPI e frontend React/Vite. Leia este arquivo antes de executar.

## Requisitos

- Python compatível com `backend/requirements.txt` (ambiente testado nesta entrega: Python 3.14).
- Node.js 22.12 ou superior.
- Internet para instalar dependências e consultar mapas e APIs.
- Instância n8n acessível pela rede para ativar os workflows; sua configuração é uma etapa externa.

## 1. Backend — PowerShell na raiz

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
.\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000
```

Se `backend\.venv` ainda não existir, crie o ambiente com Python compatível e instale as dependências. Execute testes Python somente com esse interpretador virtual.

Edite `backend/.env`:

```dotenv
GEMINI_API_KEY=sua_chave
GEMINI_MODEL=gemini-2.5-flash
GOOGLE_CLIENT_ID=seu_cliente.apps.googleusercontent.com
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
SUPPORT_API_KEY=segredo-aleatorio-com-pelo-menos-32-caracteres
DELIVERY_RECEIPT_KEY=segredo-diferente-para-recibos-de-entrega
N8N_WEBHOOK_AUTH_TOKEN=segredo-compartilhado-com-o-n8n
N8N_DLQ_WEBHOOK_URL=
N8N_DISPATCH_WEBHOOK_URL=
N8N_CLIMATE_WEBHOOK_URL=
```

A chave Gemini fica somente no backend. Obtenha-a em https://aistudio.google.com/apikey. Nunca coloque chaves de suporte/webhook no frontend. Se os URLs n8n estiverem vazios, despacho e DLQ são tratados como indisponíveis; o clima continua usando Open-Meteo diretamente como fallback.

API: http://localhost:8000/docs. Saúde e prontidão públicas: `/healthz`, `/readyz`. Telemetria exige `X-Support-Key`.

## 2. Frontend — segundo terminal

```powershell
Set-Location frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

Abra http://localhost:5173. O backend deve continuar aberto no outro terminal.

Para Google, coloque em `frontend/.env` o mesmo Client ID do backend:

```dotenv
VITE_API_URL=http://localhost:8000
VITE_GOOGLE_CLIENT_ID=seu_cliente.apps.googleusercontent.com
```

Crie um cliente OAuth do tipo aplicativo Web no Google Cloud e autorize as origens `http://localhost:5173` e `http://127.0.0.1:5173`. Sem Client ID, use visitante. Sem chave Gemini, o guia informa indisponibilidade; não simula uma resposta de IA.

Reinicie os servidores após editar `.env`.

## Funcionalidades

- Formulário de origem/destino, UF, duração, perfil e parâmetros de combustão/EV.
- Geocodificação por município e estado; consultas concorrentes de clima/rota.
- Leaflet com geometria OSRM e rotas alternativas, quando fornecidas.
- Perfil de elevação Open-Meteo (Copernicus GLO-90) e ajuste didático de consumo.
- Custos, pedágios informados manualmente e rateio por passageiros.
- Projeção de paradas com reserva de 18%, calculadas pela distância acumulada da geometria.
- Gemini conversacional com streaming SSE, histórico recente e personalização de ritmo, acompanhantes, gastronomia e interesses.
- Seleção de português, inglês, espanhol, francês, mandarim, hindi, árabe e russo; idioma propagado por `Accept-Language` e pelo corpo da solicitação.
- Nomes próprios, patrimônios e pratos regionais preservados como dados; fallback amigável quando a IA fica indisponível.
- Catálogo local de destinos/atrativos/gastronomia e marcação de visitas.
- Sugestões pelo GPS para quatro destinos do catálogo acima de 400 km em linha reta.
- Histórico isolado por usuário, exclusão e persistência JSON atômica com file lock.
- Visitante de duas horas e Google; alternância sem perder a conta Google salva.
- Despacho autenticado de roteiro por e-mail/WhatsApp via webhook n8n, com estados distintos para solicitação, processamento e entrega confirmada.
- Tema persistido, status de rede e ErrorBoundary. Métricas, traces e latência não são exibidos na interface pública.

## Limites que precisam ser conhecidos na apresentação

- Gemini, n8n, Resend e WhatsApp exigem configuração e validação reais. Testes automatizados usam mocks identificados e não comprovam entrega remota.
- O autocomplete usa um catálogo local de oito destinos, não todos os municípios brasileiros. Outros municípios podem ser digitados e geocodificados.
- As paradas não são postos/eletropostos confirmados; são pontos projetados de autonomia. Confirme a infraestrutura real antes de viajar.
- Pedágios são fornecidos manualmente. Não existe integração com tarifas rodoviárias atualizadas.
- O perfil de relevo utiliza até vinte amostras; o ajuste de consumo é uma regra didática, não um modelo físico validado.
- Sem recibo autenticado do provedor, uma solicitação não é apresentada como entregue.
- WhatsApp exige configuração oficial da Meta, consentimento do destinatário e cumprimento das regras de templates/janela de conversa.
- Workflows n8n são importáveis, começam desativados e dependem de credenciais, variáveis, validação de recibos e URL do backend acessível pela rede.
- Sessões e circuitos são mantidos em memória; execute com um único worker. Reiniciar o backend exige entrar novamente; viagens Google permanecem no arquivo JSON e voltam após novo login. Visitantes recebem uma identidade nova a cada login.
- `X-User-Id` segue o contrato didático da atividade. Para produção, substituir por token de sessão secreto e aplicar controles adicionais.
- O estado `closed` dos circuitos significa que chamadas são permitidas; não constitui uma verificação ativa da disponibilidade.

## Endpoints internos de suporte

Todos exigem `X-Support-Key`, definida somente no backend com pelo menos 32 caracteres aleatórios. Não exponha essa chave ao navegador.

- `GET /api/v1/internal/status`
- `GET /api/v1/internal/uptime`
- `GET /api/v1/internal/telemetria`
- `POST /api/v1/internal/testardlq`
- `POST /api/v1/internal/despachos/{despacho_id}/status`

O caminho legado `/api/v1/telemetria/*` também requer chave. A rota pública `/metrics` foi removida.

## Workflows n8n

Consulte [`n8n/README.md`](./n8n/README.md). Os quatro arquivos JSON ficam em `n8n/workflows/` e precisam ser importados, configurados e ativados pelo responsável pela instância. Um n8n remoto precisa de `BACKEND_URL` HTTPS acessível entre máquinas; `localhost` no servidor n8n não alcança o computador do backend. Nenhum workflow foi ativado ou validado remotamente nesta entrega. A entrega só pode ser confirmada após configurar e validar a assinatura do webhook real do provedor; `DELIVERY_RECEIPT_KEY` apenas autentica n8n → backend.

## Testes e qualidade

Na raiz do repositório, com o ambiente virtual do projeto:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

No frontend:

```powershell
Set-Location frontend
npm test
npm run lint
npm run build
```

Testes de integrações usam mocks identificados e não dependem de n8n ou credenciais reais. Após configurar a instância, preencha o checklist de [`docs/evidencias/README.md`](./docs/evidencias/README.md).

## Divisão para apresentação

1. Frontend: `App.jsx`, `RoteiroForm.jsx`, `MapaRota.jsx`, `services/api.js`, `geolocation.js`, CSS, login e sessão.
2. Backend: `main.py`, `/planejar`, `core/dependencies.py`, concorrência e circuit breakers.
3. Dados: schemas, `custos_service.py`, `postos_service.py`, `altimetria_service.py` e `storage_service.py` (JSON em `backend/static/data/`).
4. Integrações: serviços Gemini/n8n, workflows importáveis e endpoints internos de suporte.

Cada aluno deve estudar e conseguir defender o código que apresenta. Este ZIP não inclui `.venv`, `node_modules`, chaves ou dados pessoais.

## Pendências para validação final

- Importar, configurar, ativar e testar os workflows na instância n8n do professor/colega.
- Configurar e verificar, em ambiente real, credenciais Telegram, Resend/WhatsApp Cloud API e Gemini.
- Confirmar HTTPS/rede do backend a partir do n8n remoto.
- Integrar recibos oficiais de entrega do provedor, validando assinatura/documentação antes de marcar um envio como `entregue`.
- Coletar as evidências listadas em `docs/evidencias/README.md`.
