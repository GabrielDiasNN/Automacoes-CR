// {
//   "name": "whatsapp-core",
//   "version": "2.11.1",
//   "skill": "nodejs-communications",
//   "description": "Motor Global de Mensageria WhatsApp (Soberano) - 100% Parametrizado",
//   "reliability": "Retry-Handshake, Ack-Persistence, Path-Portability, Batch-Mode",
//   "logging": "structured-events (HUB_LOG_STRUCTURED); ver docs/logging-standard.md"
// }
const fs = require('fs');
const path = require('path');
// Indirecao (em vez de destructuring direto de 'whatsapp-web.js') e o unico seam de
// injecao de dependencia deste arquivo: permite que os testes unitarios substituam
// Client/LocalAuth/MessageMedia por dublês sem lancar Puppeteer/Chromium de verdade.
// Producao nunca chama _setWhatsAppWebJsForTests — o modulo real e sempre o default.
let _whatsappWebJs = require('whatsapp-web.js');
function _setWhatsAppWebJsForTests(mockModule) {
    _whatsappWebJs = mockModule;
}
const { resolveAuthPath } = require('./whatsapp-auth-path');
const { maskSensitive } = require('./log-masking');
const {
    sessaoPersistidaAusente: sessaoAusenteEmDisco,
    sessaoPersistidaConfirmada: sessaoConfirmadaEmDisco
} = require('./whatsapp-session-state');

const AUTH_PATH = resolveAuthPath();

// Parametros via CLI
const EXEC_ID = (process.argv[2] || 'manual');
let _execIdAtual = EXEC_ID;

function setExecIdAtual(execId) {
    _execIdAtual = (typeof execId === 'string' && execId.trim()) ? execId.trim() : EXEC_ID;
}
const MODE = (process.argv[3] || 'AUTO').toUpperCase(); // AUTO, VISUAL, LIST_GROUPS, BATCH
const CLIENT_ID = (process.argv[4] || 'default-client');
// Aceita número puro (ex: DDI+DDD+numero) ou chatId completo (numero@c.us / GROUPID@g.us)
const CONTACT_ARG = (process.argv[5] || '');
function resolveCaptionArg(mode, argvCaption, envCaptionFile = process.env.HUB_WA_CAPTION_FILE) {
    if (mode === 'BATCH') { return ''; }
    if (envCaptionFile && fs.existsSync(envCaptionFile)) {
        let raw = fs.readFileSync(envCaptionFile, 'utf8');
        if (raw.charCodeAt(0) === 0xFEFF) { raw = raw.slice(1); }
        if (raw.length > 0) { return raw; }
    }
    return argvCaption || '*Alerta de Automacao*';
}

// BATCH mode: argv[6] = caminho do arquivo de lote (JSON), argv[7] = arquivo de resultado
const ATTACHMENT_PATH = (MODE !== 'BATCH' && process.argv[6]) ? path.resolve(process.argv[6]) : null;
const CAPTION = resolveCaptionArg(MODE, process.argv[7]);
const LOG_FILE = process.argv[8] ? path.resolve(process.argv[8]) : null;
const BATCH_FILE = (MODE === 'BATCH' && process.argv[6]) ? path.resolve(process.argv[6]) : null;
const BATCH_RESULT_FILE = (MODE === 'BATCH' && process.argv[7]) ? path.resolve(process.argv[7]) : null;
const QUOTED_MESSAGE_ID = (typeof process.env.HUB_WA_QUOTED_MESSAGE_ID === 'string' && process.env.HUB_WA_QUOTED_MESSAGE_ID.trim())
    ? process.env.HUB_WA_QUOTED_MESSAGE_ID.trim()
    : null;
const SEND_RESULT_FILE = (typeof process.env.HUB_WA_SEND_RESULT_FILE === 'string' && process.env.HUB_WA_SEND_RESULT_FILE.trim())
    ? path.resolve(process.env.HUB_WA_SEND_RESULT_FILE.trim())
    : null;

const INITIALIZE_MAX_ATTEMPTS = 3;
const INITIALIZE_RETRY_DELAY_MS = 5000;
const INITIALIZE_PROTOCOL_TIMEOUT_MS = 120000; // Timeout apenas para o bootstrap do cliente
// protocolTimeout so cobre chamadas de protocolo CDP individuais — nao cobre a promise
// inteira do bootstrap (client.initialize() ate 'ready'). Um travamento fora do CDP (ex.:
// page.goto/restauracao de sessao presos) fica sem deadline proprio e so e' interrompido
// pelo watchdog externo de max_runtime_minutes do job inteiro (30min em vez de minutos).
// Ocorrido em 06/08/2026 (Receitas Bloqueadas, CRON_1_1786046400_1707): job travado 30min02s
// parado em "Inicializando cliente WhatsApp (bootstrap)...", sem nenhum evento seguinte.
const BOOTSTRAP_DEADLINE_MS = 180000; // Deadline duro do handshake completo (initialize -> ready)
const ACK_WAIT_ATTEMPTS = 90;
const ACK_WAIT_DELAY_MS = 2000;
const ACK_SETTLE_DELAY_MS = 30000;     // 30s de dreno pós-lote antes de destruir o cliente
const AUTH_SETTLE_MS = 30000;          // 30s de dreno pós-'ready' na autenticação: tempo para o
                                       // WhatsApp Web gravar as chaves de sessão no perfil em disco
const MENTION_RESOLVE_TIMEOUT_MS = 15000; // getNumberId() pode travar no protocolo sem lancar erro
// getNumberId() e' uma consulta ao servidor do WhatsApp e falha de forma TRANSITORIA sob
// carga (ProtocolError/timeout do CDP). Sem retry, uma unica falha derruba a mencao daquele
// card: o texto "@numero" sai cru e o WhatsApp o renderiza como telefone autolinkado em vez
// do nome do contato, e o responsavel nao e' notificado. Ocorrido em 13/08/2026 as 22:31
// (CRON_4_1786671000_a3e1, fase IVF-INVERSAO P/FELPAGEM): o mesmo numero resolveu normalmente
// na execucao seguinte, confirmando que a falha era transitoria e nao de configuracao.
const MENTION_RESOLVE_ATTEMPTS = 3;
const MENTION_RESOLVE_RETRY_DELAY_MS = 2000;
// Teto de custo AGREGADO da resolucao de mencoes no processo inteiro. Cada numero que nao
// resolve custa ate 3x15s + 2x2s = 49s, e o lote do OBP-04 pode ter ate 17 cards
// (lib/python/obp_config.py) — num cenario globalmente degradado isso passaria de 13min so'
// resolvendo mencoes, contra os max_runtime_minutes=15 do manifesto. O circuit-breaker do
// lote nao protege: mencao que falha nao marca o card como falho. Estourado o orcamento, os
// numeros ainda nao resolvidos saem como texto — degradacao previsivel, em vez de lote
// interrompido no meio pelo watchdog.
const MENTION_RESOLVE_BUDGET_MS = 120000;
// Modo batch: settle e ACK — mídia (imagem) exige CDN upload antes do ACK, independente do bootstrap
const BATCH_SETTLE_MS_NORMAL = 40000;  // 40s settle pós-ready (igual ao retry — upload de mídia precisa de tempo)
const BATCH_SETTLE_MS_RETRY  = 40000;  // 40s após retry — conexão demonstrou instabilidade
const ACK_WAIT_ATTEMPTS_BATCH_NORMAL = 60; // 60 × 2s = 120s por mensagem (imagens precisam de tempo de CDN)
const ACK_WAIT_ATTEMPTS_BATCH_RETRY  = 75; // 75 × 2s = 150s por mensagem (após retry)
// O whatsapp-web.js 1.34.x pode devolver undefined mesmo depois de o evento
// message_create identificar a mensagem local. O prazo cobre o envio assíncrono
// sem deixar um processo preso indefinidamente quando não há confirmação.
const DISPATCH_EVENT_TIMEOUT_MS = 30000;
// LIST_GROUPS: o whatsapp-web.js 1.34.7 removeu window.Store (usado ate' a 1.34.6 para
// enumerar chats direto). O substituto interno da propria lib — window.WWebJS.getChats(),
// que chama window.require('WAWebCollections').Chat.getModelsArray() — reproduz o mesmo
// TypeError em sessoes autenticadas ha' mais tempo (upstream aberto e sem fix: issues
// wwebjs/whatsapp-web.js #201845 e #5733, "r: r"/"t: t" minificado). Sem alternativa
// limpa de enumeracao instantanea, o modo cai para captura por eventos de protocolo
// (message_create + notificacoes de grupo), que nao passam pelo Store/Collections.
const LIST_GROUPS_COLLECTIONS_TIMEOUT_MS = 5000;
const _listGroupsCaptureParsed = parseInt(process.env.LIST_GROUPS_CAPTURE_MS || '20000', 10);
const LIST_GROUPS_CAPTURE_MS = (Number.isFinite(_listGroupsCaptureParsed) && _listGroupsCaptureParsed > 0)
    ? _listGroupsCaptureParsed
    : 20000;

function agoraBR() {
    const d = new Date();
    const p = n => String(n).padStart(2, '0');
    return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

// Padrao de logging estruturado (docs/logging-standard.md). Com HUB_LOG_STRUCTURED=1
// (exportado pelo run.ps1 da automacao ja migrada) cada linha e um evento JSON no
// envelope do schema; sem a env mantem o formato legado [NODE-WA].
const LOG_ESTRUTURADO = ['1', 'true', 'True'].includes((process.env.HUB_LOG_STRUCTURED || '').trim());
const HUB_AUTOMATION = (process.env.HUB_AUTOMATION || '').trim() || 'WhatsApp';
const HUB_TRACE_ID = (process.env.HUB_TRACE_ID || '').trim()
    || `wa-${new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z')}-${Math.floor(Math.random() * 0x10000).toString(16).padStart(4, '0')}`;
const HUB_STEP = (process.env.HUB_STEP || '').trim() || 'dispatch';

function _tsUtc() {
    const d = new Date();
    const p = n => String(n).padStart(2, '0');
    return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}T${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(d.getUTCSeconds())}Z`;
}

function _nivelSchema(nivel) {
    const up = String(nivel || 'INFO').toUpperCase();
    if (up === 'ERROR' || up === 'ERRO') return 'ERRO';
    if (up === 'WARN' || up === 'WARNING') return 'WARN';
    if (up === 'DEBUG') return 'DEBUG';
    return 'INFO';
}

function writeLog(nivel, mensagem) {
    const msgMascarada = maskSensitive(mensagem);
    let linha;
    if (LOG_ESTRUTURADO) {
        linha = JSON.stringify({
            ts: _tsUtc(),
            level: _nivelSchema(nivel),
            component: 'node_whatsapp',
            event: 'log',
            automation: HUB_AUTOMATION,
            exec_id: _execIdAtual,
            trace_id: HUB_TRACE_ID,
            message: msgMascarada,
            step: HUB_STEP
        });
    } else {
        linha = `[${agoraBR()}] [NODE-WA] [${nivel}] [ExecId:${_execIdAtual}] ${msgMascarada}`;
    }
    console.log(linha);
    // No padrao estruturado o stdout e o canal unico: o run.ps1 pai persiste a
    // linha no .jsonl da automacao via Write-HubForwardedLine. Um append proprio
    // aqui gravaria cada evento duas vezes no mesmo arquivo.
    if (LOG_ESTRUTURADO) return;
    if (!LOG_FILE) return;
    try {
        const logDir = path.dirname(LOG_FILE);
        if (!fs.existsSync(logDir)) { fs.mkdirSync(logDir, { recursive: true }); }
        fs.appendFileSync(LOG_FILE, linha + '\r\n', 'utf8');
    } catch (_) { }
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function comTimeout(promise, ms, mensagemTimeout) {
    let timer;
    const timeout = new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(mensagemTimeout)), ms);
    });
    // Se a promise original rejeitar DEPOIS que o timeout ja venceu a corrida,
    // essa rejeicao fica sem .catch (unhandled rejection) e derruba o processo
    // Node inteiro (comportamento padrao a partir do Node 15+). O catch abaixo
    // apenas descarta essa rejeicao tardia — o timeout ja tratou o caso de erro.
    promise.catch(() => {});
    return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

function describeError(error) {
    if (error instanceof Error) {
        const parts = [];
        parts.push(error.name || 'Error');
        parts.push(error.message || '(sem message)');

        if (typeof error.stack === 'string' && error.stack.trim()) {
            const stackPreview = error.stack
                .split('\n')
                .map(line => line.trim())
                .filter(Boolean)
                .slice(1, 4)
                .join(' <- ');
            if (stackPreview) {
                parts.push(`stack=${stackPreview}`);
            }
        }

        const extra = {};
        for (const key of Object.getOwnPropertyNames(error)) {
            if (['name', 'message', 'stack'].includes(key)) {
                continue;
            }
            extra[key] = error[key];
        }

        if (Object.keys(extra).length > 0) {
            try {
                parts.push(`extra=${JSON.stringify(extra)}`);
            } catch (_) {
                parts.push('extra=[nao serializavel]');
            }
        }

        return parts.join(' | ');
    }

    if (error === undefined) {
        return 'erro indefinido/sem payload';
    }

    if (error === null) {
        return 'erro nulo';
    }

    if (typeof error === 'string') {
        return error;
    }

    if (typeof error === 'object') {
        try {
            const json = JSON.stringify(error);
            if (json && json !== '{}') {
                return json;
            }
        } catch (_) {
            // Ignora e cai para String(error)
        }
    }

    try {
        return String(error);
    } catch (_) {
        return 'erro nao serializavel';
    }
}

// Cache por PROCESSO da resolucao numero -> wid. Um lote (modo BATCH) envia varios cards que
// costumam repetir o mesmo responsavel: sem cache, cada card refaz o RPC, multiplicando as
// janelas de timeout.
// So' o wid RESOLVIDO entra no cache. `null` do getNumberId NAO e' resposta definitiva: o
// whatsapp-web.js 1.34.6 (node_modules/whatsapp-web.js/src/Client.js, getNumberId) devolve
// null tanto para numero nao registrado quanto para `QueryExist` vazio/degradado
// (`if (!result || result.wid === undefined) return null`) — e esse caminho nao lanca, entao
// nao passa pelo catch nem tem retry. Cachear null deixaria uma unica consulta degradada
// derrubar a mencao daquele responsavel em todos os cards seguintes do lote.
// Por so' guardar positivos, o cache atravessa a recriacao do cliente nos retries de
// bootstrap sem nada a invalidar: o wid e' identidade do contato, nao estado da sessao, e
// todo numero ainda nao resolvido e' reconsultado contra a sessao nova.
const MENTION_CACHE_TTL_MS = 24 * 60 * 60 * 1000;
const _cacheMencoes = new Map();

// Total ja' gasto tentando resolver numeros ainda sem wid (ver MENTION_RESOLVE_BUDGET_MS).
let _orcamentoMencoesGastoMs = 0;

const MOTIVO_RESOLVIDO = 'resolvido';
const MOTIVO_NAO_REGISTRADO = 'nao_registrado';
const MOTIVO_FALHA_TRANSITORIA = 'falha_transitoria';
const MOTIVO_ORCAMENTO_ESGOTADO = 'orcamento_esgotado';

// Distinguir as causas no log e' o ponto do fix: "nao registrado" manda o operador conferir o
// cadastro do numero; "falha transitoria" manda olhar a estabilidade da sessao. A versao sem
// retry ja' distinguia; conflacionar as duas mandaria investigar o .env de um problema de rede.
function descreverMotivoMencao(motivo) {
    if (motivo === MOTIVO_NAO_REGISTRADO) {
        return `servidor respondeu que o numero nao esta registrado no WhatsApp (getNumberId vazio em ${MENTION_RESOLVE_ATTEMPTS} tentativas)`;
    }
    if (motivo === MOTIVO_ORCAMENTO_ESGOTADO) {
        return `orcamento de resolucao do processo (${MENTION_RESOLVE_BUDGET_MS / 1000}s) esgotado — nem tentou`;
    }
    return `falha transitoria em ${MENTION_RESOLVE_ATTEMPTS} tentativas (instabilidade da sessao, nao e' erro de cadastro)`;
}

function limparCacheMencoes() {
    _cacheMencoes.clear();
}

function _limparCacheMencoesForTests() {
    _cacheMencoes.clear();
    _orcamentoMencoesGastoMs = 0;
}

async function resolverNumeroMencao(client, numero) {
    const entradaCache = _cacheMencoes.get(numero);
    if (entradaCache) {
        if (Date.now() < entradaCache.expiraEm) {
            return { wid: entradaCache.wid, motivo: MOTIVO_RESOLVIDO };
        }
        _cacheMencoes.delete(numero);
    }
    if (_orcamentoMencoesGastoMs >= MENTION_RESOLVE_BUDGET_MS) {
        return { wid: null, motivo: MOTIVO_ORCAMENTO_ESGOTADO };
    }

    const inicio = Date.now();
    let motivo = MOTIVO_FALHA_TRANSITORIA;
    try {
        for (let tentativa = 1; tentativa <= MENTION_RESOLVE_ATTEMPTS; tentativa++) {
            const ultima = (tentativa === MENTION_RESOLVE_ATTEMPTS);
            const sufixo = ultima
                ? ' — mencao ignorada.'
                : ` — nova tentativa em ${MENTION_RESOLVE_RETRY_DELAY_MS}ms.`;
            let wid = null;
            try {
                wid = await comTimeout(
                    client.getNumberId(numero),
                    MENTION_RESOLVE_TIMEOUT_MS,
                    `Timeout (${MENTION_RESOLVE_TIMEOUT_MS}ms) ao resolver ${numero}`
                );
                if (!wid) {
                    motivo = MOTIVO_NAO_REGISTRADO;
                    writeLog(
                        'WARN',
                        `getNumberId devolveu vazio para ${numero} (tentativa ${tentativa}/${MENTION_RESOLVE_ATTEMPTS})` +
                        `${sufixo} Vazio nao distingue numero nao registrado de consulta degradada.`
                    );
                }
            } catch (error) {
                motivo = MOTIVO_FALHA_TRANSITORIA;
                writeLog(
                    'WARN',
                    `Falha ao resolver mencao para ${numero} (tentativa ${tentativa}/${MENTION_RESOLVE_ATTEMPTS})` +
                    `${sufixo} Detalhe: ${describeError(error)}`
                );
            }
            if (wid) {
                _cacheMencoes.set(numero, { wid, expiraEm: Date.now() + MENTION_CACHE_TTL_MS });
                return { wid, motivo: MOTIVO_RESOLVIDO };
            }
            if (!ultima) {
                await sleep(MENTION_RESOLVE_RETRY_DELAY_MS);
            }
        }
        return { wid: null, motivo };
    } finally {
        _orcamentoMencoesGastoMs += Date.now() - inicio;
    }
}

async function resolverMencoes(client, caption) {
    // client.getNumberId() consulta o servidor do WhatsApp para o ID de registro real do
    // numero (wid) — necessario porque o numero discado (com o 9o digito, no padrao
    // brasileiro) nem sempre corresponde ao ID interno que o WhatsApp usa para o contato
    // (conta legada sem o 9, ou identidade LID). Usar o numero discado direto no array de
    // mentions falha silenciosamente: a mensagem sai, mas o WhatsApp renderiza o "@numero"
    // como texto formatado de telefone em vez de uma mencao real que notifica o contato.
    // `waitUntilMsgSent` NAO entra aqui: e' opcao de transporte de sendMessage, sem
    // relacao com mencoes — quem precisa dela (enviarComConfirmacaoDeDispatch) a adiciona.
    const options = { caption };
    if (!caption || typeof caption !== 'string') {
        return options;
    }

    const candidatos = [...new Set([...caption.matchAll(/@(\d+)/g)].map(m => m[1]))];
    if (candidatos.length === 0) {
        return options;
    }

    const mentions = [];
    let captionResolvida = caption;
    for (const numero of candidatos) {
        const { wid, motivo } = await resolverNumeroMencao(client, numero);
        if (!wid) {
            writeLog('WARN', `Numero ${numero} nao resolvido no WhatsApp — mencao ignorada (o "@${numero}" sai como texto). Motivo: ${descreverMotivoMencao(motivo)}.`);
            continue;
        }
        mentions.push(wid._serialized);
        if (typeof wid.user === 'string' && wid.user !== numero) {
            // O ID real difere do numero discado (ex: sem o 9o digito) — ajusta o
            // texto visivel para o "@" bater com o wid mencionado de verdade.
            captionResolvida = captionResolvida.replace(
                new RegExp(`@${numero}\\b`, 'g'),
                `@${wid.user}`
            );
        }
    }

    options.caption = captionResolvida;
    if (mentions.length > 0) {
        options.mentions = mentions;
        writeLog('INFO', `Detectadas ${mentions.length} mencoes resolvidas para o envio: [${mentions.join(', ')}]`);
    }
    return options;
}

function criarCliente() {
    return new _whatsappWebJs.Client({
        authStrategy: new _whatsappWebJs.LocalAuth({ dataPath: AUTH_PATH, clientId: CLIENT_ID }),
        takeoverOnConflict: true,
        puppeteer: {
            headless: (MODE === 'VISUAL') ? false : true,
            protocolTimeout: INITIALIZE_PROTOCOL_TIMEOUT_MS,
            args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--disable-gpu']
        }
    });
}

function cleanProfileForRetry(clientId) {
    limparCacheMencoes();
    // Remove apenas LOCK files — .log são dados de sessão válidos e NÃO devem ser apagados
    const sessionDir = path.join(AUTH_PATH, `session-${clientId}`, 'Default');
    const dirs = [
        'Local Storage/leveldb', 'Session Storage', 'Service Worker/Database',
        'GCM Store', 'shared_proto_db', 'Sync Data/LevelDB',
    ];
    for (const rel of dirs) {
        const dir = path.join(sessionDir, rel.replace(/\//g, path.sep));
        if (!fs.existsSync(dir)) continue;
        try {
            for (const f of fs.readdirSync(dir)) {
                if (f === 'LOCK') {
                    try { fs.unlinkSync(path.join(dir, f)); } catch (_) {}
                }
            }
        } catch (_) {}
    }
    // LOCK raiz do perfil
    const rootLock = path.join(sessionDir, 'LOCK');
    try { if (fs.existsSync(rootLock)) fs.unlinkSync(rootLock); } catch (_) {}
}

// Deteccao de sessao ausente/zerada: contrato unico em whatsapp-session-state.js,
// compartilhado com open-whatsapp-session.js. Antes desta deteccao, o erro
// "Execution context was destroyed" consumia as 3 tentativas de bootstrap e terminava
// em ExitCode 24 (falha generica), escondendo que a causa era reautenticacao pendente.
function sessaoPersistidaAusente(clientId) {
    return sessaoAusenteEmDisco(AUTH_PATH, clientId);
}

// Confirmacao POSITIVA de que as chaves estao gravadas — nao e a negacao da funcao acima.
// Um erro de leitura do perfil (o Chrome ainda segurando handles durante o dreno) devolve
// false nas duas: para abortar isso significa "prossiga", para confirmar significa
// "ainda nao". Encerrar o autenticador sobre uma leitura indeterminada e o que produzia
// sessao "gravada com sucesso" que nao sobrevivia ao processo seguinte.
function sessaoPersistidaConfirmada(clientId) {
    return sessaoConfirmadaEmDisco(AUTH_PATH, clientId);
}

// Apos um LOGOUT o perfil fica inconsistente: o IndexedDB e zerado, mas localStorage,
// service workers e cache seguem apontando para uma sessao que nao existe mais. Nesse
// estado o WhatsApp Web redireciona durante a injecao do whatsapp-web.js e o bootstrap
// morre com "Execution context was destroyed" — inclusive no autenticador VISUAL, o que
// deixava o hub SEM caminho de recuperacao (verificado em 28/07/2026: perfil limpo
// renderiza o QR normalmente; o perfil pos-logout nunca chega la).
// Arquiva (renomeia, nao apaga) o perfil para que o proximo bootstrap parta do zero.
// Cada ciclo logout + reautenticacao deixa uma copia completa do perfil Chrome
// (localStorage, cache, service workers) em disco. Arquivar em vez de apagar e proposital
// — o perfil ainda serve de evidencia —, mas sem expurgo isso cresce indefinidamente com
// material sensivel. Retem os mais recentes; os demais ja nao servem a nenhum diagnostico.
const PERFIS_ARQUIVADOS_RETIDOS = 3;

function expurgarPerfisArquivados(clientId) {
    const prefixo = `session-${clientId}.inconsistente-`;
    let arquivados;
    try {
        arquivados = fs.readdirSync(AUTH_PATH)
            .filter(nome => nome.startsWith(prefixo))
            .sort()              // carimbo YYYYMMDD-HHMMSS: ordem lexicografica = cronologica
            .reverse();
    } catch (error) {
        writeLog('WARN', `Nao foi possivel listar perfis arquivados para expurgo: ${describeError(error)}`);
        return;
    }
    for (const obsoleto of arquivados.slice(PERFIS_ARQUIVADOS_RETIDOS)) {
        const alvo = path.join(AUTH_PATH, obsoleto);
        try {
            fs.rmSync(alvo, { recursive: true, force: true });
            writeLog('INFO', `Perfil arquivado obsoleto removido: ${obsoleto}`);
        } catch (error) {
            writeLog('WARN', `Falha ao remover perfil arquivado '${obsoleto}': ${describeError(error)}`);
        }
    }
}

async function arquivarPerfilInconsistente(clientId) {
    const perfil = path.join(AUTH_PATH, `session-${clientId}`);
    if (!fs.existsSync(perfil)) {
        // Nada a arquivar — o proximo bootstrap ja parte de perfil limpo. Sucesso, nao
        // falha: devolver false aqui aborta o autenticador com uma mensagem enganosa
        // ("feche as janelas do Chrome") para um perfil que sequer existe.
        writeLog('INFO', `Perfil '${clientId}' inexistente — bootstrap seguinte ja parte do zero.`);
        return true;
    }
    const d = new Date();
    const p = n => String(n).padStart(2, '0');
    const carimbo = `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
    const destino = `${perfil}.inconsistente-${carimbo}`;
    // O Chrome que acabou de morrer ainda segura handles do diretorio por alguns
    // instantes: o rename imediato falha com EPERM. Tenta por ate ~10s.
    let ultimoErro = null;
    for (let tentativa = 1; tentativa <= 10; tentativa++) {
        try {
            fs.renameSync(perfil, destino);
            writeLog('WARN', `Perfil inconsistente arquivado em: ${destino} (nada foi apagado).`);
            expurgarPerfisArquivados(clientId);
            return true;
        } catch (error) {
            ultimoErro = error;
            await sleep(1000);
        }
    }
    writeLog('ERROR', `Nao foi possivel arquivar o perfil '${clientId}': ${describeError(ultimoErro)}`);
    return false;
}

function abortarPorSessaoAusente(contexto) {
    writeLog('ERROR',
        `[${contexto}] Sessao do WhatsApp ausente/zerada no perfil '${CLIENT_ID}' ` +
        '(dispositivo desvinculado ou logout). Reautenticacao obrigatoria: execute ' +
        'lib\\Authenticate-WhatsApp.bat (ou lib\\Keep-WhatsApp-Open.ps1) e leia o QR no celular.');
    process.exit(21);
}

function shouldRetryInitialize(error) {
    if (error && error.dispatchTentado) {
        // Erro ocorreu depois que o dispatch da mensagem real ja comecou: retentar
        // criaria um cliente novo e reenviaria a mensagem sem saber se a tentativa
        // anterior chegou a ser entregue. O retry existe para falha de bootstrap
        // (antes do 'ready'), nao para falha durante o envio.
        return false;
    }
    const message = describeError(error);
    if (!/Runtime\.callFunctionOn timed out|Execution context was destroyed|protocol timeout|timed out/i.test(message)) {
        return false;
    }
    // Sem sessao persistida o erro nao e transiente: retentar so gasta tempo e mascara
    // a causa real com um ExitCode generico.
    return !sessaoPersistidaAusente(CLIENT_ID);
}

async function destruirClienteSilenciosamente(client) {
    if (!client) { return; }
    try {
        await client.destroy();
    } catch (_) {
        // Melhor esforço: o processo pode ja ter sido encerrado pelo proprio runtime.
    }
}

async function verificarEstadoConectado(client, contexto) {
    // Apos o evento 'ready', o canal WebSocket pode ainda nao estar estavel para transmitir.
    // getState() CONNECTED confirma que a conexao com os servidores do WhatsApp esta ativa.
    const MAX_ESPERA_MS = 30000;
    const INTERVALO_MS  = 3000;
    let esperado = 0;
    while (esperado < MAX_ESPERA_MS) {
        try {
            const state = await client.getState();
            if (state === 'CONNECTED') {
                writeLog('INFO', `[${contexto}] Estado confirmado: CONNECTED.`);
                return true;
            }
            writeLog('WARN', `[${contexto}] Estado atual: ${state} — aguardando CONNECTED (${esperado / 1000}s / ${MAX_ESPERA_MS / 1000}s)...`);
        } catch (_) {
            writeLog('WARN', `[${contexto}] getState() falhou — aguardando...`);
        }
        await sleep(INTERVALO_MS);
        esperado += INTERVALO_MS;
    }
    writeLog('WARN', `[${contexto}] Estado nao confirmado como CONNECTED em ${MAX_ESPERA_MS / 1000}s — prosseguindo com cautela.`);
    return false;
}

function normalizarCorpoMensagem(valor) {
    if (typeof valor !== 'string') {
        return '';
    }
    // NFC + colapso de espacos internos: o corpo devolvido pelo servidor no
    // message_create pode normalizar acentuacao ou espacamento de forma diferente
    // do texto originalmente enviado — sem isso, uma mensagem fisicamente entregue
    // seria rejeitada por divergencia cosmetica do body.
    return valor.normalize('NFC').replace(/\r\n?/g, '\n').replace(/[ \t]+/g, ' ').trim();
}

function serializarIdMensagem(id) {
    if (!id || typeof id !== 'object') {
        return null;
    }
    if (typeof id._serialized === 'string' && id._serialized) {
        return id._serialized;
    }
    // Na versão instalada do WhatsApp Web, o modelo exposto pelo
    // whatsapp-web.js perde `_serialized`, mas preserva o valor no campo
    // interno `$1` (observado também nos eventos message_create/message_ack).
    if (typeof id.$1 === 'string' && id.$1) {
        return id.$1;
    }
    if (id.fromMe === true && typeof id.remote === 'string' && typeof id.id === 'string') {
        const participante = typeof id.participant === 'string' ? `_${id.participant}` : '';
        return `true_${id.remote}_${id.id}${participante}`;
    }
    return null;
}

// A string serializada de uma mensagem propria em grupo pode vir COM ou SEM o sufixo de
// participante conforme a origem do evento: o `_serialized` que o WhatsApp Web devolve no
// message_ack normalmente nao o traz, enquanto o fallback construido acima (usado quando o
// modelo perde `_serialized`/`$1`) sempre traz. Comparar a string inteira faria o ACK ser
// descartado por divergencia de sufixo; a identidade real da mensagem e' `remote`+`id`.
function chaveIdMensagem(idSerializado) {
    if (typeof idSerializado !== 'string' || !idSerializado) {
        return null;
    }
    const partes = idSerializado.split('_');
    return partes.length >= 3 ? `${partes[1]}_${partes[2]}` : idSerializado;
}

// Ids de mensagem ja adotados por um dispatch neste processo. Guarda ESTRUTURAL contra
// adotar o mesmo message_create duas vezes: substitui a antiga tolerancia de relogio de
// 5s, que nao rejeitava nenhum dos dois casos que existia para cobrir — o warmup ocorre
// ~2s antes do dispatch e a pausa entre fases do lote e' de 3s, ambos DENTRO da janela.
// Sem depender de relogio, tambem e' imune a deriva de timestamp do servidor.
//
// Limpa no inicio de executarEnvioUnico e executarFluxoBatch (permite reuso no daemon de
// longa duracao sem crescimento continuo entre execucoes).
const IDS_DISPATCH_CONSUMIDOS = new Set();

function registrarIdConsumido(idSerializado) {
    if (typeof idSerializado === 'string' && idSerializado) {
        IDS_DISPATCH_CONSUMIDOS.add(idSerializado);
    }
}

function _resetIdsConsumidosForTests() {
    IDS_DISPATCH_CONSUMIDOS.clear();
}

// O WhatsApp Web migrou o enderecamento de chats individuais para LID: uma mensagem
// despachada para "<numero>@c.us" volta no message_create com _getChatId() = "<lid>@lid".
// Comparar so' com o numero discado rejeitava todo dispatch para contato individual —
// e como nesta build sendMessage devolve undefined (o Store.MsgKey perdeu `_serialized`,
// e o whatsapp-web.js 1.34.6 faz `Store.Msg.get(key._serialized)`), message_create e' o
// UNICO caminho de confirmacao. Dai o falso negativo de RB-01 desde 25/08/2026: mensagem
// entregue (ack=3) e execucao encerrada com ExitCode=24.
// Continua fail-closed: aceita apenas os enderecos comprovadamente do MESMO chat
// (o discado e o canonico resolvido por resolverDestinosDoChat), nunca "qualquer @lid".
function normalizarDestinos(destinos) {
    if (destinos instanceof Set) {
        return destinos;
    }
    if (Array.isArray(destinos)) {
        return new Set(destinos.filter(Boolean));
    }
    return destinos ? new Set([destinos]) : new Set();
}

// Resolve o endereco canonico do chat (que pode vir em @lid) alem do numero discado.
// Best-effort: se o Store nao expuser o chat, o conjunto fica so' com o discado e o
// comportamento volta a ser o estrito — falha explicita, nunca falso positivo.
async function resolverDestinosDoChat(client, chatId) {
    const destinos = new Set([chatId]);
    try {
        const canonico = await client.pupPage.evaluate(async (alvo) => {
            const chat = await window.WWebJS.getChat(alvo, { getAsModel: false });
            return chat && chat.id && chat.id._serialized ? chat.id._serialized : null;
        }, chatId);
        if (canonico && canonico !== chatId) {
            destinos.add(canonico);
            // Loga so' o dominio: o identificador completo e' dado do destinatario e o
            // mascaramento de numeros so' acontece na camada PowerShell.
            writeLog('INFO', `Destino canonico do chat difere do numero discado (dominio @${String(canonico).split('@')[1]}) — ambos aceitos na confirmacao de dispatch.`);
        }
    } catch (error) {
        writeLog('WARN', `Nao foi possivel resolver o endereco canonico do chat: ${describeError(error)}. Seguindo apenas com o numero discado.`);
    }
    return destinos;
}

function extrairIdMensagemCriada(msg, chatId, corpoEsperado) {
    const id = serializarIdMensagem(msg && msg.id);
    if (!id) {
        return null;
    }
    const fromMe = msg.fromMe === true || (msg.id && msg.id.fromMe === true);
    if (!fromMe) {
        return null;
    }
    const destino = typeof msg._getChatId === 'function'
        ? msg._getChatId()
        : (typeof msg.to === 'string' ? msg.to : msg.to?._serialized);
    const aceitos = normalizarDestinos(chatId);
    // Fail-closed: se o chat de origem nao pode ser determinado, rejeita em vez de
    // aceitar — aceitar por padrao permitiria que um message_create de OUTRO chat
    // fosse casado como confirmacao do dispatch atual.
    if (aceitos.size > 0 && !aceitos.has(destino)) {
        return null;
    }
    const esperado = normalizarCorpoMensagem(corpoEsperado);
    if (esperado) {
        if (normalizarCorpoMensagem(msg.body) !== esperado) {
            return null;
        }
    } else if (IDS_DISPATCH_CONSUMIDOS.has(id)) {
        // Sem corpo esperado (ex.: midia sem legenda) para desambiguar, fromMe+chatId
        // sozinhos casam tambem com o warmup ou com um message_create atrasado de uma
        // fase anterior do lote. Como cada id ja adotado (inclusive o do warmup) fica
        // registrado, repetir um deles identifica o evento antigo sem consultar relogio.
        return null;
    }
    return id;
}

function observarMensagemCriada(client, destinosAceitos, corpoEsperado) {
    let concluido = false;
    let timer;
    let resolver;
    const promise = new Promise(resolve => { resolver = resolve; });
    const finalizar = (resultado) => {
        if (concluido) return;
        concluido = true;
        clearTimeout(timer);
        client.removeListener('message_create', listener);
        resolver(resultado);
    };
    const listener = msg => {
        const id = extrairIdMensagemCriada(msg, destinosAceitos, corpoEsperado);
        if (id) {
            finalizar({ id, msg });
        }
    };
    client.on('message_create', listener);
    // O timeout so' e' armado por armarTimeout(), chamado depois que o await
    // sendMessage(...) resolver: envio de midia com waitUntilMsgSent pode levar
    // bem mais que DISPATCH_EVENT_TIMEOUT_MS, e armar o timer antes do envio
    // descartava o listener antes do message_create correspondente chegar.
    return {
        promise,
        armarTimeout: () => {
            if (concluido) return;
            timer = setTimeout(() => finalizar(null), DISPATCH_EVENT_TIMEOUT_MS);
        },
        cancelar: () => finalizar(null)
    };
}

// `chatId` e' o endereco de ENVIO (o numero discado); `destinosAceitos` e' o conjunto de
// enderecos que identificam o mesmo chat no message_create (inclui o @lid canonico).
async function enviarComConfirmacaoDeDispatch(client, chatId, content, options, destinosAceitos) {
    const corpoEsperado = typeof content === 'string' ? content : options?.caption;
    const observacao = observarMensagemCriada(client, destinosAceitos || chatId, corpoEsperado);
    try {
        // Aguarda o resultado do servidor antes de seguir. Sem esta opção, o
        // whatsapp-web.js 1.34.x pode resolver sendMessage enquanto a mensagem
        // ainda esta apenas na fila local — o proprio motivo de existir desta
        // funcao (confirmar o dispatch, nao so' o enfileiramento).
        const sentMsg = await client.sendMessage(chatId, content, { ...options, waitUntilMsgSent: true });
        observacao.armarTimeout();
        const retornoId = serializarIdMensagem(sentMsg && sentMsg.id);
        if (retornoId) {
            registrarIdConsumido(retornoId);
            return { sentMsg, msgId: retornoId, origem: 'retorno' };
        }
        const evento = await observacao.promise;
        if (evento) {
            registrarIdConsumido(evento.id);
            writeLog('WARN', `sendMessage retornou sem id; message_create confirmou o dispatch (${evento.id}).`);
            return { sentMsg: evento.msg, msgId: evento.id, origem: 'message_create' };
        }
        return { sentMsg: null, msgId: null, origem: 'nenhuma' };
    } finally {
        observacao.cancelar();
    }
}

// Com `waitUntilMsgSent`, sendMessage so' resolve depois que o servidor aceitou a
// mensagem — que e' exatamente quando o ack=1 e' emitido. O ACK chega, portanto, na
// janela em que `targetMsgId` ainda e' nulo (ele so' e' gravado depois do retorno do
// dispatch). Registrar todo ACK recebido num Set e consultar esse Set ao definir o
// alvo evita descartar sistematicamente o ACK e queimar a janela inteira de espera.
function registrarAckRecebido(state, msgId, ack) {
    const chave = chaveIdMensagem(msgId);
    if (!chave || !(ack >= 1)) {
        return false;
    }
    state.acksRecebidos.add(chave);
    if (state.targetMsgId && chaveIdMensagem(state.targetMsgId) === chave) {
        state.ackConfirmado = true;
        return true;
    }
    return false;
}

function definirTargetMsgId(state, msgId) {
    state.targetMsgId = msgId;
    const chave = chaveIdMensagem(msgId);
    if (chave && state.acksRecebidos.has(chave)) {
        state.ackConfirmado = true;
        return true;
    }
    return false;
}

async function aguardarAck(client, state) {
    if (!state.targetMsgId) {
        // Guarda defensiva: o dispatch sem retorno nem message_create é rejeitado
        // antes desta função. Nunca promover esse caminho a sucesso.
        writeLog('WARN', 'Sem id de mensagem para rastrear ACK — dispatch nao confirmado.');
        return;
    }

    writeLog('INFO', `Mensagem enviada em fila local (${state.targetMsgId}). Aguardando ACK do servidor...`);

    for (let i = 1; i <= ACK_WAIT_ATTEMPTS; i++) {
        if (state.ackConfirmado) {
            writeLog('INFO', 'Confirmacao de recebimento detectada via ACK.');
            return;
        }

        if (client.pupPage) {
            try {
                await client.pupPage.mouse.move(i, i);
            } catch (error) {
                writeLog('WARN', `Keep-alive do browser nao respondeu nesta iteracao: ${describeError(error)}`);
            }
        }

        await sleep(ACK_WAIT_DELAY_MS);
    }

    // ACK ausente nao implica falha de entrega: em producao o WhatsApp Web entrega a
    // mensagem despachada mesmo sem emitir message_ack rastreavel. Reenviar nunca recuperou
    // nada no historico; logamos e prosseguimos para nao derrubar a execucao por falso-negativo.
    writeLog('WARN', 'ACK nao confirmado em 180s — mensagem despachada ao pipeline do WhatsApp; prosseguindo sem reenvio.');
}

const QUOTE_FALLBACK_REGEX = /quoted|getMessageById|quotedMsg|quotedMessageId/i;

function mensagemErroQuote(error) {
    if (error && typeof error === 'object' && typeof error.message === 'string') {
        return error.message;
    }
    return typeof error === 'string' ? error : '';
}

function gravarSendResult(sendResultFile, payload) {
    if (!sendResultFile) { return; }
    try {
        const dir = path.dirname(sendResultFile);
        if (!fs.existsSync(dir)) { fs.mkdirSync(dir, { recursive: true }); }
        fs.writeFileSync(sendResultFile, JSON.stringify(payload, null, 2), 'utf8');
    } catch (err) {
        writeLog('ERROR', `Falha ao gravar arquivo de resultado do envio: ${describeError(err)}`);
    }
}

// Envio de UMA mensagem (texto ou anexo) com cliente ja pronto: resolucao de mencoes,
// dispatch confirmado e espera de ACK. Nao cria nem destroi o cliente: quem chama decide o
// ciclo de vida (executarFluxoComCliente destroi ao fim; o daemon mantem o cliente vivo entre
// envios).
// `estado` (opcional): estado de ACK ja ligado pelo chamador (executarFluxoComCliente). Sem
// ele, o envio liga e remove o proprio ouvinte de message_ack (mesmo padrao de executarFluxoBatch).
async function executarEnvioUnico(client, { contato, anexo, legenda, quotedMessageId = null }, estado = null) {
    _orcamentoMencoesGastoMs = 0;
    IDS_DISPATCH_CONSUMIDOS.clear();
    const state = estado || { targetMsgId: null, ackConfirmado: false, acksRecebidos: new Set(), dispatchIniciado: false };
    const ackListener = estado ? null : (msg, ack) => {
        registrarAckRecebido(state, serializarIdMensagem(msg && msg.id), ack);
    };
    if (ackListener) { client.on('message_ack', ackListener); }
    try {
        const chatId = contato.includes('@')
            ? contato
            : `${contato.replace(/\D/g, '')}@c.us`;

        const destinosAceitos = await resolverDestinosDoChat(client, chatId);
        const opcoesMensagem = await resolverMencoes(client, legenda);
        const quotedId = (typeof quotedMessageId === 'string' && quotedMessageId.trim()) ? quotedMessageId.trim() : null;
        if (quotedId) {
            opcoesMensagem.quotedMessageId = quotedId;
        }
        let conteudoEnvio;
        if (anexo && fs.existsSync(anexo)) {
            writeLog('INFO', `Enviando anexo (${path.basename(anexo)})...`);
            conteudoEnvio = _whatsappWebJs.MessageMedia.fromFilePath(anexo);
        } else {
            writeLog('WARN', 'Anexo ausente ou nao encontrado. Enviando apenas a mensagem de texto.');
            conteudoEnvio = opcoesMensagem.caption;
        }
        // A partir daqui um erro nao pode mais ser tratado como falha de bootstrap:
        // o sendMessage do conteudo real esta prestes a comecar, e um retry cegamente
        // baseado em regex de mensagem duplicaria o envio (ver shouldRetryInitialize).
        state.dispatchIniciado = true;
        let fallbackWithoutQuote = false;
        let dispatch;
        try {
            dispatch = await enviarComConfirmacaoDeDispatch(client, chatId, conteudoEnvio, opcoesMensagem, destinosAceitos);
        } catch (error) {
            if (opcoesMensagem.quotedMessageId && !state.targetMsgId && QUOTE_FALLBACK_REGEX.test(mensagemErroQuote(error))) {
                writeLog('WARN', `Falha ao enviar com quotedMessageId (${opcoesMensagem.quotedMessageId}): ${describeError(error)}. Retentando envio sem citacao.`);
                delete opcoesMensagem.quotedMessageId;
                fallbackWithoutQuote = true;
                dispatch = await enviarComConfirmacaoDeDispatch(client, chatId, conteudoEnvio, opcoesMensagem, destinosAceitos);
            } else {
                throw error;
            }
        }
        // Sem ID não há confirmação de despacho. Não commitamos o state
        // nem declaramos sucesso: o ciclo seguinte deve reavaliar a OB.
        definirTargetMsgId(state, dispatch.msgId);
        if (!state.targetMsgId) {
            throw new Error('WhatsApp não confirmou o despacho da mensagem (sendMessage sem id).');
        }

        await aguardarAck(client, state);
        return { msgId: state.targetMsgId, fallbackWithoutQuote };
    } catch (error) {
        if (state.dispatchIniciado && error && typeof error === 'object') {
            error.dispatchTentado = true;
        }
        throw error;
    } finally {
        if (ackListener) { client.removeListener('message_ack', ackListener); }
    }
}

async function executarFluxoComCliente(client) {
    return new Promise((resolve, reject) => {
        const state = {
            targetMsgId: null,
            ackConfirmado: false,
            acksRecebidos: new Set(),
            finalized: false,
            dispatchIniciado: false,
            entregaConcluida: false
        };
        let bootstrapDeadline;

        const finalizeAndResolve = async () => {
            if (state.finalized) { return; }
            clearTimeout(bootstrapDeadline);
            state.finalized = true;
            await destruirClienteSilenciosamente(client);
            resolve();
        };

        const finalizeAndReject = async (error) => {
            if (state.finalized) { return; }
            clearTimeout(bootstrapDeadline);
            state.finalized = true;
            await destruirClienteSilenciosamente(client);
            reject(error);
        };

        client.on('qr', async () => {
            if (MODE !== 'VISUAL') {
                const error = new Error('Sessao expirada. Reautenticacao necessaria.');
                writeLog('WARN', error.message);
                clearTimeout(bootstrapDeadline);
                state.finalized = true;
                await destruirClienteSilenciosamente(client);
                process.exit(21);
                return;
            }

            clearTimeout(bootstrapDeadline);
            writeLog('INFO', 'QR Code recebido em modo VISUAL. Aguardando autenticacao manual.');
        });

        client.on('loading_screen', (percent, message) => {
            writeLog('INFO', `Bootstrap do browser em andamento: ${percent}% - ${message}`);
        });

        client.on('auth_failure', async (message) => {
            const error = new Error(`Falha de autenticacao/sessao do WhatsApp: ${message}`);
            writeLog('ERROR', error.message);
            await finalizeAndReject(error);
        });

        client.on('disconnected', async (reason) => {
            // finalizeAndResolve tambem destroi o cliente; um 'disconnected' emitido durante
            // essa destruicao encerraria o processo com 21 ("requer reautenticacao") mesmo
            // com a mensagem entregue e ACK confirmado. Fora do fluxo, ja acabou.
            if (state.finalized) { return; }
            if (state.entregaConcluida) {
                // Entrega e send_result.json ja concluidos antes do dreno ACK_SETTLE_DELAY_MS:
                // desconexao/LOGOUT durante esse dreno nao pode abortar com 21 nem rejeitar (24).
                writeLog('WARN', `Desconectado apos entrega concluida: ${reason} — entrega ja garantida.`);
                await finalizeAndResolve();
                return;
            }
            const error = new Error(`Cliente WhatsApp desconectado: ${reason}`);
            writeLog('WARN', error.message);
            if (String(reason).toUpperCase().includes('LOGOUT')) {
                clearTimeout(bootstrapDeadline);
                state.finalized = true;
                await destruirClienteSilenciosamente(client);
                abortarPorSessaoAusente('AUTO');
                return;
            }
            await finalizeAndReject(error);
        });

        client.on('message_ack', (msg, ack) => {
            const msgId = serializarIdMensagem(msg && msg.id);
            if (registrarAckRecebido(state, msgId, ack)) {
                writeLog('INFO', `Evento ACK recebido: ID=${msgId} | Nivel=${ack}`);
            }
        });

        client.on('ready', async () => {
            // BOOTSTRAP_DEADLINE_MS cobre apenas o handshake (initialize -> ready). Sem
            // cancelar aqui, o timer continua correndo sobre o envio + aguardarAck (que
            // sozinho pode levar ate' ACK_WAIT_ATTEMPTS*ACK_WAIT_DELAY_MS=180000ms) e o
            // dreno pos-envio, derrubando o fluxo NO MEIO do envio e causando reenvio da
            // mensagem via retry de processar() mesmo com a entrega ja despachada.
            clearTimeout(bootstrapDeadline);
            try {
                writeLog('INFO', 'Cliente WhatsApp pronto. Iniciando protocolo de envio...');
                await verificarEstadoConectado(client, 'AUTO');
                // O envio em si (resolucao de mencoes, dispatch e ACK) fica em executarEnvioUnico;
                // aqui so' ha o ciclo de vida do bootstrap (ready -> resolve/reject) e o estado de
                // ACK ligado acima, compartilhado com o envio.
                const res = await executarEnvioUnico(
                    client,
                    { contato: CONTACT_ARG, anexo: ATTACHMENT_PATH, legenda: CAPTION, quotedMessageId: QUOTED_MESSAGE_ID },
                    state
                );
                gravarSendResult(SEND_RESULT_FILE, {
                    ok: true,
                    message_id: res && res.msgId ? res.msgId : null,
                    quoted_message_id: QUOTED_MESSAGE_ID || null,
                    fallback_without_quote: Boolean(res && res.fallbackWithoutQuote)
                });
                writeLog('INFO', 'Entrega fisica garantida. Finalizando sessao com seguranca.');
                state.entregaConcluida = true;
                await sleep(ACK_SETTLE_DELAY_MS);
                await finalizeAndResolve();
            } catch (error) {
                writeLog('ERROR', `Erro no protocolo Soberano: ${describeError(error)}`);
                if (state.dispatchIniciado && error && typeof error === 'object') {
                    error.dispatchTentado = true;
                }
                await finalizeAndReject(error);
            }
        });

        writeLog('INFO', `Inicializando cliente WhatsApp (bootstrap) com protocolTimeout=${INITIALIZE_PROTOCOL_TIMEOUT_MS}ms...`);
        if (MODE !== 'VISUAL') {
            bootstrapDeadline = setTimeout(() => {
                finalizeAndReject(new Error(`Bootstrap do WhatsApp sem handshake concluido em ${BOOTSTRAP_DEADLINE_MS}ms (timed out) — client.initialize() travado antes do evento 'ready'.`));
            }, BOOTSTRAP_DEADLINE_MS);
        }
        client.initialize().catch(async (error) => {
            writeLog('ERROR', `Erro na inicializacao do WhatsApp: ${describeError(error)}`);
            await finalizeAndReject(error);
        });
    });
}

async function processar() {
    writeLog('INFO', '=== MOTOR SOBERANO V1.3 (PERSISTENCIA DE ACK) ===');

    if (!CONTACT_ARG) {
        throw new Error('Telefone/chatId de destino ausente.');
    }

    if (!CAPTION) {
        throw new Error('Mensagem vazia.');
    }

    if (MODE !== 'VISUAL' && sessaoPersistidaAusente(CLIENT_ID)) {
        abortarPorSessaoAusente('AUTO');
    }

    for (let attempt = 1; attempt <= INITIALIZE_MAX_ATTEMPTS; attempt++) {
        const client = criarCliente();

        try {
            writeLog('INFO', `Bootstrap do WhatsApp iniciado (tentativa ${attempt}/${INITIALIZE_MAX_ATTEMPTS}).`);
            await executarFluxoComCliente(client);
            return;
        } catch (error) {
            await destruirClienteSilenciosamente(client);

            if (shouldRetryInitialize(error) && attempt < INITIALIZE_MAX_ATTEMPTS) {
                writeLog('WARN', `Falha transiente na inicializacao do WhatsApp: ${describeError(error)}. Retentando em ${INITIALIZE_RETRY_DELAY_MS}ms...`);
                cleanProfileForRetry(CLIENT_ID);
                await sleep(INITIALIZE_RETRY_DELAY_MS);
                continue;
            }

            throw error;
        }
    }
}

async function aguardarAckBatch(client, state, phaseKey, maxAttempts) {
    const timeoutSec = maxAttempts * ACK_WAIT_DELAY_MS / 1000;
    writeLog('INFO', `[BATCH] ${phaseKey}: Aguardando ACK (até ${timeoutSec}s)...`);
    for (let i = 1; i <= maxAttempts; i++) {
        if (state.ackConfirmado) {
            writeLog('INFO', `[BATCH] ${phaseKey}: ACK confirmado.`);
            return true;
        }
        if (client.pupPage) {
            try { await client.pupPage.mouse.move(i, i); } catch (_) {}
        }
        await sleep(ACK_WAIT_DELAY_MS);
    }
    writeLog('WARN', `[BATCH] ${phaseKey}: ACK nao confirmado em ${timeoutSec}s — mensagem esta na fila local do WhatsApp.`);
    return false; // nao bloqueia — mensagem foi enviada para a fila
}

function completarResultadosAbortados(itens, resultadosParciais, motivoFalha = 'DISCONNECTED_ABORT') {
    const registrados = new Map();
    for (const item of (Array.isArray(resultadosParciais) ? resultadosParciais : [])) {
        if (item && item.phase_key) {
            registrados.set(item.phase_key, item);
        }
    }
    const motivo = motivoFalha || 'DISCONNECTED_ABORT';
    return (Array.isArray(itens) ? itens : []).map((item) => {
        if (registrados.has(item.phase_key)) {
            return registrados.get(item.phase_key);
        }
        return {
            phase_key: item.phase_key,
            success: false,
            error: motivo
        };
    });
}

async function executarFluxoBatch(client, itens, chatId, bootstrapAttempt, batchState = null) {
    _orcamentoMencoesGastoMs = 0;
    IDS_DISPATCH_CONSUMIDOS.clear();
    const ackAttempts = bootstrapAttempt > 1 ? ACK_WAIT_ATTEMPTS_BATCH_RETRY : ACK_WAIT_ATTEMPTS_BATCH_NORMAL;
    if (bootstrapAttempt > 1) {
        writeLog('INFO', `[BATCH] Bootstrap precisou de ${bootstrapAttempt} tentativas — usando ACK timeout estendido (${ackAttempts * ACK_WAIT_DELAY_MS / 1000}s/msg).`);
    }
    // Resolvido uma vez por lote: o endereco canonico do chat nao muda entre fases.
    const destinosAceitos = await resolverDestinosDoChat(client, chatId);
    const resultados = (batchState && Array.isArray(batchState.resultados)) ? batchState.resultados : [];
    const MAX_CONSECUTIVE_FAILURES = 2;
    let consecutiveFailures = 0;

    for (const [indice, item] of itens.entries()) {
        const { phase_key, image_path, caption } = item;
        const imgPath = path.resolve(image_path);
        writeLog('INFO', `[BATCH] Enviando fase: ${phase_key}...`);

        let success = false;
        let error = null;

        try {
            if (!fs.existsSync(imgPath)) {
                throw new Error(`Imagem nao encontrada: ${imgPath}`);
            }
            const media = _whatsappWebJs.MessageMedia.fromFilePath(imgPath);
            const opcoesMensagem = await resolverMencoes(client, caption);

            // ACK e apenas telemetria, nunca criterio de sucesso: em producao o WhatsApp
            // entrega a mensagem despachada mesmo sem emitir message_ack rastreavel, e
            // reenviar apos ACK ausente nunca recuperou nada (0 sucessos em dezenas de
            // ocorrencias). O sucesso da fase e decidido pelo dispatch confirmado abaixo —
            // retorno de sendMessage OU o evento message_create (id as vezes recuperado do
            // campo minificado `$1`, ver serializarIdMensagem) — e SEM essa confirmacao a
            // fase e reprovada por excecao, ACK tendo chegado ou nao.
            // `acksRecebidos` e' por fase (criado e descartado junto com o ackListener)
            // para nao vazar id de uma fase para a seguinte.
            const ackState = { targetMsgId: null, ackConfirmado: false, acksRecebidos: new Set() };
            const ackListener = (msg, ack) => {
                registrarAckRecebido(ackState, serializarIdMensagem(msg && msg.id), ack);
            };
            client.on('message_ack', ackListener);

            try {
                if (batchState) {
                    batchState.dispatchIniciado = true;
                }
                const dispatch = await enviarComConfirmacaoDeDispatch(client, chatId, media, opcoesMensagem, destinosAceitos);
                // `waitUntilMsgSent` e' aplicado por enviarComConfirmacaoDeDispatch; quando
                // a versão instalada omite o ID no retorno, message_create fornece a
                // confirmação equivalente.
                const msgId = dispatch.msgId;
                if (!msgId) {
                    throw new Error('WhatsApp não confirmou o despacho da fase (sendMessage sem id).');
                }
                success = true;

                definirTargetMsgId(ackState, msgId);
                writeLog('INFO', `[BATCH] ${phase_key}: Despachado para fila local (${msgId}).`);
                const acked = await aguardarAckBatch(client, ackState, phase_key, ackAttempts);
                if (acked) {
                    writeLog('INFO', `[BATCH] ${phase_key}: Entrega confirmada pelo servidor (ACK).`);
                } else {
                    writeLog('WARN', `[BATCH] ${phase_key}: despachado; ACK nao confirmado na janela — mensagem na fila local do WhatsApp.`);
                }
            } finally {
                client.removeListener('message_ack', ackListener);
            }
        } catch (err) {
            error = err.message || String(err);
            writeLog('ERROR', `[BATCH] ${phase_key}: Falha — ${error}`);
            success = false;
        }

        resultados.push({ phase_key, success, error });

        if (success) {
            consecutiveFailures = 0;
        } else {
            consecutiveFailures++;
            if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
                writeLog('ERROR', `[CIRCUIT-BREAKER] ${consecutiveFailures} falhas consecutivas detectadas. Abortando lote.`);
                const remainingStartIndex = indice + 1;
                for (let i = remainingStartIndex; i < itens.length; i++) {
                    resultados.push({
                        phase_key: itens[i].phase_key,
                        success: false,
                        error: 'CIRCUIT_BREAKER_ABORT'
                    });
                }
                break;
            }
        }

        if (indice < itens.length - 1 && consecutiveFailures < MAX_CONSECUTIVE_FAILURES) {
            await sleep(3000); // pausa entre mensagens na mesma sessão
        }
    }

    return resultados;
}

// Tentativa direta (rapida): mesmo caminho interno que window.WWebJS.getChats() usa hoje
// na 1.34.7. Retorna null (em vez de lancar) quando as colecoes nao aparecem no prazo, para
// o chamador cair no fallback de captura por eventos sem tratar isso como erro fatal.
async function listarGruposViaCollections(client) {
    try {
        await client.pupPage.waitForFunction(
            () => {
                try {
                    return window.require('WAWebCollections').Chat.getModelsArray().length > 0;
                } catch (_) {
                    return false;
                }
            },
            { timeout: LIST_GROUPS_COLLECTIONS_TIMEOUT_MS, polling: 250 }
        );
        return await client.pupPage.evaluate(() => {
            return window.require('WAWebCollections').Chat.getModelsArray()
                .filter(c => c.id && c.id.server === 'g.us')
                .map(c => ({ id: c.id._serialized, name: c.formattedTitle || c.name || '' }));
        });
    } catch (_) {
        return null;
    }
}

// Fallback: descobre grupos por eventos de protocolo (message_create + notificacoes de
// grupo), que chegam independentemente do Store/Collections — o mesmo caminho que ja
// confirma o despacho de sendMessage quando o retorno normal falha (ver aguardarEventoDeDespacho).
// Sem enumeracao instantanea disponivel, a contrapartida e' precisar de atividade real no
// grupo durante a janela de captura; grupos sem nenhuma atividade nao aparecem.
function capturarGruposPorEventos(client, duracaoMs) {
    return new Promise((resolve) => {
        const grupos = new Map();
        const registrar = (id) => {
            if (typeof id !== 'string' || !id.endsWith('@g.us')) { return; }
            if (!grupos.has(id)) { grupos.set(id, { id, name: '' }); }
        };
        const onMessage = (msg) => registrar(msg && msg.id && msg.id.remote);
        const onNotification = (n) => registrar(n && n.chatId);

        client.on('message_create', onMessage);
        client.on('group_join', onNotification);
        client.on('group_leave', onNotification);
        client.on('group_admin_changed', onNotification);
        client.on('group_update', onNotification);

        setTimeout(() => {
            client.removeListener('message_create', onMessage);
            client.removeListener('group_join', onNotification);
            client.removeListener('group_leave', onNotification);
            client.removeListener('group_admin_changed', onNotification);
            client.removeListener('group_update', onNotification);
            resolve(Array.from(grupos.values()));
        }, duracaoMs);
    });
}

// Modo de listagem de grupos: lista todos os grupos disponíveis na sessão e sai
async function executarModoListGroups() {
        // Mesmo guard de AUTO e BATCH: sem sessao em disco o desfecho e 21 de qualquer
        // forma (pelo handler 'qr'), mas so depois de pagar o bootstrap inteiro do Puppeteer.
        if (sessaoPersistidaAusente(CLIENT_ID)) {
            abortarPorSessaoAusente('LIST_GROUPS');
        }
        const client = criarCliente();
        let finalizado = false;
        let bootstrapDeadline = null;
        const encerrar = async (codigo) => {
            if (finalizado) { return; }
            finalizado = true;
            clearTimeout(bootstrapDeadline);
            await destruirClienteSilenciosamente(client);
            process.exit(codigo);
        };
        client.on('qr', async () => {
            if (finalizado) { return; }
            writeLog('WARN', 'QR necessario — use um clientId ja autenticado ou rode em modo VISUAL.');
            await encerrar(21);
        });
        client.on('auth_failure', async (msg) => {
            if (finalizado) { return; }
            writeLog('ERROR', `Falha de autenticacao/sessao em LIST_GROUPS: ${msg}`);
            await encerrar(24);
        });
        client.on('disconnected', async (reason) => {
            if (finalizado) { return; }
            writeLog('WARN', `Cliente WhatsApp desconectado em LIST_GROUPS: ${reason}`);
            if (String(reason).toUpperCase().includes('LOGOUT')) {
                await encerrar(21);
                return;
            }
            await encerrar(24);
        });
        client.on('ready', async () => {
            if (finalizado) { return; }
            clearTimeout(bootstrapDeadline);
            try {
                let groups = await listarGruposViaCollections(client);
                if (!groups) {
                    writeLog('WARN', 'window.require(\'WAWebCollections\') indisponivel ou vazio '
                        + `apos ${LIST_GROUPS_COLLECTIONS_TIMEOUT_MS}ms — capturando grupos por `
                        + `eventos de protocolo por ${LIST_GROUPS_CAPTURE_MS}ms (envie ou gere `
                        + 'qualquer atividade nos grupos que deseja listar).');
                    groups = await capturarGruposPorEventos(client, LIST_GROUPS_CAPTURE_MS);
                }
                if (finalizado) { return; }
                console.log(JSON.stringify(groups, null, 2));
                await encerrar(0);
            } catch (err) {
                writeLog('ERROR', `Erro ao listar grupos: ${describeError(err)}`);
                await encerrar(24);
            }
        });
        bootstrapDeadline = setTimeout(async () => {
            if (finalizado) { return; }
            writeLog('ERROR', `Bootstrap de LIST_GROUPS sem handshake concluido em ${BOOTSTRAP_DEADLINE_MS}ms (timed out).`);
            await encerrar(24);
        }, BOOTSTRAP_DEADLINE_MS);
        client.initialize().catch(async (err) => {
            if (finalizado) { return; }
            writeLog('ERROR', `Erro ao inicializar cliente: ${describeError(err)}`);
            await encerrar(24);
        });
}

async function executarModoBatch() {
    writeLog('INFO', '=== MOTOR SOBERANO V2.1 (MODO BATCH) ===');
    if (!BATCH_FILE || !fs.existsSync(BATCH_FILE)) {
        writeLog('ERROR', `Arquivo de lote nao encontrado: ${BATCH_FILE}`);
        process.exit(24);
    }
    if (!CONTACT_ARG) {
        writeLog('ERROR', 'chatId de destino ausente.');
        process.exit(24);
    }

    let itens;
    try {
        let batchContent = fs.readFileSync(BATCH_FILE, 'utf8');
        if (batchContent.charCodeAt(0) === 0xFEFF) batchContent = batchContent.slice(1); // strip BOM
        itens = JSON.parse(batchContent);
    } catch (e) {
        writeLog('ERROR', `Falha ao ler arquivo de lote: ${e.message}`);
        process.exit(24);
    }

    if (!Array.isArray(itens) || itens.length === 0) {
        writeLog('WARN', 'Lote vazio — nada a enviar.');
        process.exit(0);
    }

    const chatId = CONTACT_ARG.includes('@') ? CONTACT_ARG : `${CONTACT_ARG.replace(/\D/g, '')}@c.us`;

    if (sessaoPersistidaAusente(CLIENT_ID)) {
        abortarPorSessaoAusente('BATCH');
    }

    for (let attempt = 1; attempt <= INITIALIZE_MAX_ATTEMPTS; attempt++) {
        const client = criarCliente();
        // O dreno pos-lote mantem o cliente vivo por 30s DEPOIS de todas as fases terem
        // sido despachadas. Um desvinculo nessa janela matava o processo antes da gravacao
        // do resultado: as fases entregues nao eram registradas e o lote inteiro era
        // reenviado na execucao seguinte (mensagens duplicadas no grupo). Por isso o
        // resultado e gravado assim que executarFluxoBatch retorna, e o handler de
        // 'disconnected' consulta o flag antes de sair com 21.
        let loteConcluido = false;
        let resultadoGravado = false;
        // A corrida (Promise.race) pode assentar via reject (auth_failure, disconnected
        // generico, erro de initialize, deadline) ENQUANTO o handler 'ready' ainda esta no
        // meio do await de executarFluxoBatch — um await em andamento nao e' cancelavel, e
        // o catch externo ja pode ter iniciado a PROXIMA tentativa quando este handler
        // 'ready' orfao finalmente retorna. Sem este flag, gravarResultadoLote(res) dessa
        // tentativa obsoleta sobrescreveria batch_result.json com um resultado que nao e'
        // mais o vigente (a tentativa seguinte pode ja ter gravado o seu proprio).
        let abortadoNestaTentativa = false;
        const batchState = { dispatchIniciado: false, resultados: [] };
        const gravarResultadoLote = (resultados) => {
            if (resultadoGravado) { return; }
            resultadoGravado = true;
            if (!BATCH_RESULT_FILE) { return; }
            try {
                fs.writeFileSync(BATCH_RESULT_FILE, JSON.stringify(resultados, null, 2), 'utf8');
            } catch (err) {
                writeLog('ERROR', `Falha ao gravar arquivo de resultado do lote: ${describeError(err)}`);
            }
        };
        const persistirParcialSeEntregue = (motivo) => {
            if (batchState.resultados.some(r => r && r.success === true)) {
                const parciaisCompletos = completarResultadosAbortados(itens, batchState.resultados, motivo);
                gravarResultadoLote(parciaisCompletos);
                return true;
            }
            return false;
        };
        try {
            writeLog('INFO', `Bootstrap do WhatsApp iniciado (tentativa ${attempt}/${INITIALIZE_MAX_ATTEMPTS}).`);
            writeLog('INFO', `Inicializando cliente WhatsApp (bootstrap) com protocolTimeout=${INITIALIZE_PROTOCOL_TIMEOUT_MS}ms...`);

            let bootstrapDeadline;
            const resultados = await Promise.race([
                new Promise((resolve, reject) => {
                client.on('qr', async () => {
                    if (MODE !== 'VISUAL') {
                        if (abortadoNestaTentativa) { return; }
                        abortadoNestaTentativa = true;
                        clearTimeout(bootstrapDeadline);
                        writeLog('WARN', 'Sessao expirada. Reautenticacao necessaria.');
                        await destruirClienteSilenciosamente(client);
                        process.exit(21);
                    }
                });
                client.on('auth_failure', async (msg) => {
                    abortadoNestaTentativa = true;
                    persistirParcialSeEntregue(`AUTH_FAILURE_ABORT: ${msg}`);
                    const error = new Error(`Falha de autenticacao: ${msg}`);
                    if (batchState.dispatchIniciado) {
                        error.dispatchTentado = true;
                    }
                    await destruirClienteSilenciosamente(client);
                    reject(error);
                });
                client.on('disconnected', async (reason) => {
                    if (loteConcluido) {
                        // Lote ja despachado e resultado ja em disco: o encerramento normal
                        // esta a caminho. Sair com 21 aqui descartaria a entrega e faria o
                        // run.ps1 reenviar tudo na proxima execucao.
                        await destruirClienteSilenciosamente(client);
                        writeLog('WARN', `Desconectado apos o lote concluido: ${reason} — resultado ja gravado.`);
                        return;
                    }
                    abortadoNestaTentativa = true;
                    if (String(reason).toUpperCase().includes('LOGOUT')) {
                        // Desvinculo do dispositivo: nao ha retry possivel — a sessao foi
                        // destruida pelo proprio WhatsApp. Persiste parciais se houver antes de sair.
                        writeLog('ERROR', `Desconectado: ${reason} — dispositivo desvinculado.`);
                        persistirParcialSeEntregue('DISCONNECTED_ABORT');
                        await destruirClienteSilenciosamente(client);
                        abortarPorSessaoAusente('BATCH');
                        return;
                    }
                    persistirParcialSeEntregue('DISCONNECTED_ABORT');
                    const error = new Error(`Desconectado: ${reason}`);
                    if (batchState.dispatchIniciado) {
                        error.dispatchTentado = true;
                    }
                    await destruirClienteSilenciosamente(client);
                    reject(error);
                });
                client.on('loading_screen', (pct, msg) => {
                    writeLog('INFO', `Bootstrap: ${pct}% - ${msg}`);
                });
                client.on('ready', async () => {
                    // Mesmo raciocinio do handler 'ready' de executarFluxoComCliente: o
                    // deadline cobre so' initialize -> ready. Sem cancelar aqui, o settle +
                    // ACK por fase + dreno pos-lote (ate' 190s so' para 1 fase sem ACK) estoura
                    // o deadline de 180s NO MEIO do lote e reenvia TODAS as fases pelo retry.
                    clearTimeout(bootstrapDeadline);
                    if (abortadoNestaTentativa) {
                        await destruirClienteSilenciosamente(client);
                        return;
                    }
                    const settleMs = attempt > 1 ? BATCH_SETTLE_MS_RETRY : BATCH_SETTLE_MS_NORMAL;
                    writeLog('INFO', `Cliente pronto. Aguardando estabilizacao do WhatsApp Web (${settleMs / 1000}s)...`);
                    await sleep(settleMs);
                    if (abortadoNestaTentativa) {
                        await destruirClienteSilenciosamente(client);
                        return;
                    }
                    await verificarEstadoConectado(client, 'BATCH');
                    if (abortadoNestaTentativa) {
                        await destruirClienteSilenciosamente(client);
                        return;
                    }
                    try {
                        writeLog('INFO', `Processando ${itens.length} fases em lote...`);
                        const res = await executarFluxoBatch(client, itens, chatId, attempt, batchState);
                        if (abortadoNestaTentativa) {
                            // A corrida ja foi decidida (rejeitada) enquanto executarFluxoBatch
                            // rodava — outra tentativa pode ja estar em andamento ou ja ter
                            // gravado seu proprio resultado. Descarta em vez de sobrescrever.
                            writeLog('WARN', 'Lote concluido apos a corrida de bootstrap ja ter sido decidida — resultado descartado (nao sobrescreve outra tentativa).');
                            await destruirClienteSilenciosamente(client);
                            return;
                        }
                        gravarResultadoLote(res);
                        loteConcluido = true;
                        writeLog('INFO', `Dreno pos-lote: mantendo cliente ativo por ${ACK_SETTLE_DELAY_MS / 1000}s para uploads pendentes...`);
                        for (let d = 0; d < ACK_SETTLE_DELAY_MS; d += 3000) {
                            await sleep(3000);
                            if (client.pupPage) {
                                try { await client.pupPage.mouse.move(d % 50, d % 50); } catch (_) {}
                            }
                        }
                        await destruirClienteSilenciosamente(client);
                        resolve(res);
                    } catch (err) {
                        if (abortadoNestaTentativa) {
                            await destruirClienteSilenciosamente(client);
                            return;
                        }
                        if (batchState.dispatchIniciado && err && typeof err === 'object') {
                            err.dispatchTentado = true;
                        }
                        persistirParcialSeEntregue(err && err.message ? err.message : String(err));
                        await destruirClienteSilenciosamente(client);
                        reject(err);
                    }
                });
                client.initialize().catch(async (err) => {
                    abortadoNestaTentativa = true;
                    writeLog('ERROR', `Erro na inicializacao: ${describeError(err)}`);
                    await destruirClienteSilenciosamente(client);
                    reject(err);
                });
                }),
                new Promise((_, reject) => {
                    bootstrapDeadline = setTimeout(() => {
                        abortadoNestaTentativa = true;
                        reject(new Error(`Bootstrap do WhatsApp sem handshake concluido em ${BOOTSTRAP_DEADLINE_MS}ms (timed out) — client.initialize() travado antes do evento 'ready'.`));
                    }, BOOTSTRAP_DEADLINE_MS);
                })
            ]).finally(() => clearTimeout(bootstrapDeadline));

            gravarResultadoLote(resultados);
            const falhas = resultados.filter(r => !r.success).length;
            writeLog('INFO', `Lote concluido: ${resultados.length - falhas}/${resultados.length} enviados.`);
            process.exit(falhas > 0 ? 4 : 0);

        } catch (error) {
            await destruirClienteSilenciosamente(client);
            if (shouldRetryInitialize(error) && attempt < INITIALIZE_MAX_ATTEMPTS) {
                writeLog('WARN', `Falha transiente: ${describeError(error)}. Retentando em ${INITIALIZE_RETRY_DELAY_MS}ms...`);
                cleanProfileForRetry(CLIENT_ID);
                await sleep(INITIALIZE_RETRY_DELAY_MS);
                continue;
            }
            writeLog('ERROR', `ENCERRAMENTO POR FALHA: ${describeError(error)}`);
            process.exit(24);
        }
    }
}

// Auth-only: abre Chrome visivel, aguarda QR scan e sai apos ready
async function executarModoVisualAuth() {
    writeLog('INFO', '=== AUTENTICACAO VISUAL (auth-only) ===');

    // Uma unica retentativa, e apenas apos arquivar um perfil comprovadamente
    // inconsistente — nunca um retry cego sobre um perfil que ainda tem sessao.
    const bootstrapAutenticador = (perfilJaArquivado) => new Promise((resolve, reject) => {
        const client = criarCliente();
        client.on('qr', () => {
            writeLog('INFO', 'QR Code recebido. Escaneie com o celular para autenticar.');
        });
        client.on('loading_screen', (pct, msg) => {
            writeLog('INFO', `Carregando: ${pct}% - ${msg}`);
        });
        client.on('authenticated', () => {
            writeLog('INFO', 'Sessao autenticada com sucesso.');
        });
        client.on('ready', async () => {
            // 'ready' NAO significa sessao gravada em disco. O WhatsApp Web ainda esta
            // escrevendo as chaves no IndexedDB/LevelDB do perfil; destruir o cliente
            // no mesmo tick descarta essa gravacao e a proxima execucao volta a pedir QR
            // — foi exatamente o que se observou em 28/07/2026, com duas autenticacoes
            // seguidas "bem-sucedidas" que nao sobreviveram ao processo seguinte.
            writeLog('INFO', `Cliente pronto — sessao '${CLIENT_ID}' ativa.`);
            writeLog('INFO', `Persistindo sessao em disco (${AUTH_SETTLE_MS / 1000}s)... NAO feche esta janela.`);
            for (let decorrido = 0; decorrido < AUTH_SETTLE_MS; decorrido += 3000) {
                await sleep(3000);
                if (client.pupPage) {
                    try { await client.pupPage.mouse.move(decorrido % 50, decorrido % 50); } catch (_) {}
                }
            }
            if (!sessaoPersistidaConfirmada(CLIENT_ID)) {
                writeLog('ERROR', 'Sessao nao confirmada no perfil apos o dreno — nao encerre o processo a forca.');
                await destruirClienteSilenciosamente(client);
                reject(new Error('Sessao autenticada mas nao persistida em disco.'));
                return;
            }
            writeLog('INFO', 'Sessao gravada em disco. Encerrando autenticador.');
            await destruirClienteSilenciosamente(client);
            resolve('READY');
        });
        client.on('auth_failure', async (msg) => {
            writeLog('ERROR', `Falha de autenticacao: ${msg}`);
            await destruirClienteSilenciosamente(client);
            reject(new Error(`auth_failure: ${msg}`));
        });
        client.initialize().catch(async (err) => {
            writeLog('ERROR', `Erro ao inicializar: ${describeError(err)}`);
            await destruirClienteSilenciosamente(client);
            const contextoDestruido = /Execution context was destroyed/i.test(describeError(err));
            if (contextoDestruido && !perfilJaArquivado && sessaoPersistidaAusente(CLIENT_ID)) {
                // Perfil poluido por logout anterior: sem isso o QR nunca renderiza.
                resolve('ARQUIVAR');
                return;
            }
            reject(err);
        });
    });

    try {
        let resultado = await bootstrapAutenticador(false);
        if (resultado === 'ARQUIVAR') {
            writeLog('WARN',
                'Bootstrap falhou com o perfil pos-logout (contexto destruido) e nao ha sessao ' +
                'persistida. Arquivando o perfil e reiniciando do zero para exibir o QR Code...');
            if (!await arquivarPerfilInconsistente(CLIENT_ID)) {
                writeLog('ERROR', 'Feche todas as janelas do Chrome desta sessao e tente novamente.');
                process.exit(24);
            }
            resultado = await bootstrapAutenticador(true);
            if (resultado !== 'READY') {
                writeLog('ERROR', 'Bootstrap falhou mesmo com perfil limpo.');
                process.exit(24);
            }
        }
        process.exit(0);
    } catch (err) {
        writeLog('ERROR', `ENCERRAMENTO POR FALHA: ${describeError(err)}`);
        process.exit(24);
    }
}

async function executarModoAuto() {
    try {
        await processar();
        writeLog('INFO', 'Fluxo concluido com sucesso real.');
        process.exit(0);
    } catch (e) {
        const errorDetails = describeError(e);
        if (errorDetails.includes('No LID for user')) {
            writeLog('WARN', `Contato invalido / No LID: ${errorDetails}. Encerrando graciosamente sem falhar a automacao.`);
            gravarSendResult(SEND_RESULT_FILE, {
                ok: true,
                message_id: null,
                quoted_message_id: QUOTED_MESSAGE_ID || null,
                fallback_without_quote: false,
                skipped_reason: 'no_lid'
            });
            process.exit(0);
        } else {
            writeLog('ERROR', `ENCERRAMENTO POR FALHA: ${errorDetails}`);
            process.exit(24);
        }
    }
}

// Dispatcher: MODE decide qual fluxo roda quando este arquivo e' executado como CLI
// (node WhatsApp-Core.js ...). O guard require.main===module e' o que torna o arquivo
// require()-avel em testes sem disparar bootstrap real de Puppeteer/WhatsApp no import.
function selecionarModo() {
    if (MODE === 'LIST_GROUPS') { return executarModoListGroups; }
    if (MODE === 'BATCH') { return executarModoBatch; }
    if (MODE === 'VISUAL' && !CONTACT_ARG) { return executarModoVisualAuth; }
    return executarModoAuto;
}

if (require.main === module) {
    selecionarModo()();
}

module.exports = {
    agoraBR,
    writeLog,
    sleep,
    comTimeout,
    describeError,
    resolverMencoes,
    resolverNumeroMencao,
    descreverMotivoMencao,
    limparCacheMencoes,
    _limparCacheMencoesForTests,
    criarCliente,
    cleanProfileForRetry,
    sessaoPersistidaAusente,
    sessaoPersistidaConfirmada,
    expurgarPerfisArquivados,
    arquivarPerfilInconsistente,
    abortarPorSessaoAusente,
    shouldRetryInitialize,
    destruirClienteSilenciosamente,
    verificarEstadoConectado,
    aguardarAck,
    serializarIdMensagem,
    chaveIdMensagem,
    registrarAckRecebido,
    definirTargetMsgId,
    registrarIdConsumido,
    _resetIdsConsumidosForTests,
    extrairIdMensagemCriada,
    normalizarDestinos,
    resolverDestinosDoChat,
    executarFluxoComCliente,
    executarEnvioUnico,
    processar,
    aguardarAckBatch,
    completarResultadosAbortados,
    executarFluxoBatch,
    executarModoListGroups,
    LIST_GROUPS_CAPTURE_MS,
    resolveCaptionArg,
    executarModoBatch,
    executarModoVisualAuth,
    executarModoAuto,
    selecionarModo,
    _setWhatsAppWebJsForTests,
    setExecIdAtual,
    // Constantes uteis para asserts diretos em testes (evita duplicar magic numbers)
    INITIALIZE_MAX_ATTEMPTS,
    INITIALIZE_RETRY_DELAY_MS,
    INITIALIZE_PROTOCOL_TIMEOUT_MS,
    BOOTSTRAP_DEADLINE_MS,
    ACK_WAIT_ATTEMPTS,
    ACK_WAIT_DELAY_MS,
    ACK_SETTLE_DELAY_MS,
    AUTH_SETTLE_MS,
    MENTION_RESOLVE_TIMEOUT_MS,
    MENTION_RESOLVE_ATTEMPTS,
    MENTION_RESOLVE_RETRY_DELAY_MS,
    MENTION_RESOLVE_BUDGET_MS,
    MENTION_CACHE_TTL_MS,
    BATCH_SETTLE_MS_NORMAL,
    BATCH_SETTLE_MS_RETRY,
    ACK_WAIT_ATTEMPTS_BATCH_NORMAL,
    ACK_WAIT_ATTEMPTS_BATCH_RETRY,
    PERFIS_ARQUIVADOS_RETIDOS,
    EXEC_ID,
    MODE,
    CLIENT_ID,
    CONTACT_ARG,
    ATTACHMENT_PATH,
    CAPTION,
    LOG_FILE,
    BATCH_FILE,
    BATCH_RESULT_FILE,
    QUOTED_MESSAGE_ID,
    SEND_RESULT_FILE,
    AUTH_PATH
};
