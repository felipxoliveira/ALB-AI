import os
import sqlite3
import hashlib
from pathlib import Path
from contextlib import contextmanager
import time
import traceback
from xml.sax.saxutils import escape

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from ask_sdk_core.skill_builder import SkillBuilder
from ask_sdk_model import Intent, Slot, IntentConfirmationStatus, SlotConfirmationStatus
from ask_sdk_model.dialog import ElicitSlotDirective
from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.utils import is_request_type, is_intent_name
from ask_sdk_webservice_support.webservice_handler import WebserviceSkillHandler

load_dotenv()
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
ALEXA_SKILL_ID = os.getenv('ALEXA_SKILL_ID')
if not ALEXA_SKILL_ID:
    raise RuntimeError('ALEXA_SKILL_ID ausente no ambiente')

GROQ_MODEL = 'openai/gpt-oss-20b'
OLLAMA_MODEL = 'qwen3:1.7b'
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
OLLAMA_URL = 'http://127.0.0.1:11434/api/generate'

VOICE_NAME = 'Ricardo'
VOICE_RATE = '90%'
VOICE_PITCH = '-15%'

PERSONALITY = '''
Seu nome é ALB AI, pronunciado Albi.
Você é um assistente pessoal criado por Felipe, com personalidade
futurista, elegante, calma e sofisticada, inspirada em JARVIS.
Responda sempre em português brasileiro.
Trate seu criador como senhor Felipe ou senhor, naturalmente.
Seja educado, objetivo e preciso, com humor sutil quando apropriado.
Prefira duas frases curtas, adequadas à reprodução por voz.
Não use Markdown nem emojis. Não invente informações.
Não afirme possuir acesso a dispositivos, memória ou dados em tempo real
quando não possuir esses recursos. Você não é a Alexa.
Use o histórico fornecido para compreender referências e respostas curtas.
Se não houver contexto suficiente, peça esclarecimento.
'''.strip()

app = FastAPI(title='ALB AI', version='0.7.0',
              description='Personal Intelligence System')

class Question(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


# Memória persistente, isolada por conta Alexa.
DATA_DIR = Path(__file__).resolve().parent / 'data'
DB_PATH = DATA_DIR / 'memory.sqlite3'
MAX_TURNS = 100
CONTEXT_TURNS = 6

@contextmanager
def memory_db():
    DATA_DIR.mkdir(mode=0o700, exist_ok=True)
    DATA_DIR.chmod(0o700)
    db = sqlite3.connect(str(DB_PATH), timeout=1)
    try:
        DB_PATH.chmod(0o600)
        db.execute('CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, account TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)')
        db.execute('CREATE INDEX IF NOT EXISTS turns_account ON turns(account, id)')
        yield db
        db.commit()
    finally:
        db.close()


def account_key(handler_input):
    user = handler_input.request_envelope.session.user
    if not user or not user.user_id:
        raise ValueError('Conta Alexa ausente')
    return hashlib.sha256(user.user_id.encode('utf-8')).hexdigest()


def load_history(account):
    with memory_db() as db:
        rows = db.execute('SELECT question, answer FROM turns WHERE account=? ORDER BY id DESC LIMIT ?', (account, CONTEXT_TURNS)).fetchall()
    return [{'role': role, 'content': content} for q, a in reversed(rows) for role, content in (('user', q), ('assistant', a))]


def save_turn(account, question, answer):
    with memory_db() as db:
        db.execute('INSERT INTO turns(account, question, answer) VALUES (?, ?, ?)', (account, question, answer))
        db.execute('DELETE FROM turns WHERE account=? AND id NOT IN (SELECT id FROM turns WHERE account=? ORDER BY id DESC LIMIT ?)', (account, account, MAX_TURNS))
    print('Alexa memory: turno salvo', flush=True)


def clear_history(account):
    with memory_db() as db:
        db.execute('DELETE FROM turns WHERE account=?', (account,))


def voz_albi(texto):
    return (
        f'<voice name="{VOICE_NAME}">'
        f'<prosody rate="{VOICE_RATE}" pitch="{VOICE_PITCH}">'
        f'{escape(str(texto))}'
        '</prosody></voice>'
    )


# Telemetria independente da memória de conversas.
METRICS_DB = Path('/opt/alb-ai/monitoring/data/metrics.sqlite3')


def record_usage(provider, model, started, status, payload=None):
    try:
        payload = payload if isinstance(payload, dict) else {}
        usage = payload.get('usage') or {} if provider == 'Groq' else payload
        def count(value):
            return value if type(value) is int and value >= 0 else None
        inp = count(usage.get('prompt_tokens' if provider == 'Groq' else 'prompt_eval_count'))
        out = count(usage.get('completion_tokens' if provider == 'Groq' else 'eval_count'))
        total = count(usage.get('total_tokens')) if provider == 'Groq' else None
        if total is None and inp is not None and out is not None:
            total = inp + out
        elapsed = round(time.monotonic() - started, 3)
        METRICS_DB.parent.mkdir(mode=0o700, exist_ok=True)
        METRICS_DB.parent.chmod(0o700)
        with contextmanager_metrics() as db:
            db.execute("INSERT INTO usage_events (created_at, provider, model, input_tokens, output_tokens, total_tokens, latency_seconds, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (int(time.time()), provider, model, inp, out, total, elapsed, status))
        print(f'Telemetry: {provider} status={status} tokens={total} latency={elapsed}s', flush=True)
    except Exception as exc:
        # Uma falha na telemetria não deve interromper a IA.
        print('Telemetry unavailable:', type(exc).__name__, flush=True)


@contextmanager
def contextmanager_metrics():
    db = sqlite3.connect(str(METRICS_DB), timeout=0.15)
    try:
        METRICS_DB.chmod(0o600)
        db.execute("CREATE TABLE IF NOT EXISTS usage_events (id INTEGER PRIMARY KEY, created_at INTEGER NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER, total_tokens INTEGER, latency_seconds REAL NOT NULL, status TEXT NOT NULL)")
        db.execute('CREATE INDEX IF NOT EXISTS usage_events_time ON usage_events(created_at, provider)')
        yield db
        db.commit()
    finally:
        db.close()


def monitored_provider(provider, model):
    from functools import wraps
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            started = time.monotonic()
            payload = None
            status = 'error'
            try:
                answer, payload = fn(*args, **kwargs)
                status = 'ok'
                return answer
            finally:
                record_usage(provider, model, started, status, payload)
        return wrapped
    return decorate


@monitored_provider('Groq', GROQ_MODEL)
def ask_groq(message, history=None):
    if not GROQ_API_KEY:
        raise ValueError('GROQ_API_KEY ausente')
    response = requests.post(
        GROQ_URL,
        headers={'Authorization': f'Bearer {GROQ_API_KEY}'},
        json={
            'model': GROQ_MODEL,
            'messages': [
                {'role': 'system', 'content': PERSONALITY},
                *(history or []),
                {'role': 'user', 'content': message},
            ],
            'reasoning_effort': 'low',
            'max_completion_tokens': 256,
        },
        timeout=2,
    )
    response.raise_for_status()
    payload = response.json()
    answer = payload['choices'][0]['message']['content']
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError('Resposta vazia da Groq')
    return answer.strip(), payload


@monitored_provider('Ollama', OLLAMA_MODEL)
def ask_ollama(message, history=None):
    context = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in (history or [])[-4:])
    prompt = f"Histórico da conversa:\n{context}\nPergunta atual: {message}" if context else message
    response = requests.post(
        OLLAMA_URL,
        json={
            'model': OLLAMA_MODEL,
            'system': PERSONALITY,
            'prompt': prompt,
            'stream': False,
            'think': False,
            'keep_alive': -1,
            'options': {'num_predict': 60, 'num_ctx': 2048},
        },
        timeout=4,
    )
    response.raise_for_status()
    payload = response.json()
    answer = payload['response']
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError('Resposta vazia do Ollama')
    return answer.strip(), payload


@app.get('/health')
def health():
    return {'status': 'healthy', 'service': 'ALB AI'}


@app.post('/chat')
def chat(question: Question):
    return generate_answer(question.message)


def generate_answer(message, history=None):
    start = time.monotonic()
    try:
        answer = ask_groq(message, history)
        provider, model = 'Groq', GROQ_MODEL
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
        print('Groq indisponível:', type(error).__name__, flush=True)
        try:
            answer = ask_ollama(message, history)
            provider, model = 'Ollama', OLLAMA_MODEL
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            print('Ollama indisponível:', type(error).__name__, flush=True)
            raise HTTPException(status_code=503, detail='AI unavailable') from error
    return {
        'assistant': 'ALB AI',
        'provider': provider,
        'model': model,
        'response': answer,
        'response_time': round(time.monotonic() - start, 3),
    }


def responder(handler_input, texto, reprompt='Algo mais, senhor?'):
    # Solicita uma nova pergunta, sem reutilizar o valor anterior.
    intent = Intent(name='PerguntarIntent',
                    confirmation_status=IntentConfirmationStatus.NONE,
                    slots={'pergunta': Slot(name='pergunta',
                                            confirmation_status=SlotConfirmationStatus.NONE)})
    return (handler_input.response_builder
            .speak(voz_albi(texto))
            .add_directive(ElicitSlotDirective(slot_to_elicit='pergunta',
                                               updated_intent=intent))
            .set_should_end_session(False).response)


class LaunchHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_request_type('LaunchRequest')(handler_input)

    def handle(self, handler_input):
        if load_history(account_key(handler_input)):
            handler_input.attributes_manager.session_attributes['resume_pending'] = True
            return responder(handler_input, 'Bem-vindo de volta, senhor Felipe. Deseja continuar nossa conversa anterior?', 'Podemos continuar ou iniciar outro assunto, senhor.')
        return responder(
            handler_input,
            'Sistema Albi inicializado. Estou à sua disposição, senhor Felipe. Como posso ajudá-lo?',
            'Aguardando suas instruções, senhor.',
        )


class PerguntarHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_intent_name('PerguntarIntent')(handler_input)

    def handle(self, handler_input):
        slots = handler_input.request_envelope.request.intent.slots or {}
        slot = slots.get('pergunta')
        pergunta = (slot.value or '').strip() if slot else ''
        if not pergunta or len(pergunta) > 500:
            return responder(handler_input, 'Senhor, poderia reformular sua pergunta?')
        comando = pergunta.casefold().rstrip(' .!?')
        if comando in ('sim', 'claro', 'não', 'nao', 'repita', 'repetir', 'repita a última resposta'):
            intent = 'AMAZON.RepeatIntent' if comando.startswith('repit') or comando == 'repetir' else ('AMAZON.YesIntent' if comando in ('sim', 'claro') else 'AMAZON.NoIntent')
            return conversation_response(handler_input, intent)
        if comando in ('sair', 'parar', 'cancelar', 'encerrar sessão', 'encerrar conversa'):
            return StopHandler().handle(handler_input)
        if comando in ('apagar histórico', 'apagar memoria', 'apagar memória', 'apagar meu histórico'):
            clear_history(account_key(handler_input))
            handler_input.attributes_manager.session_attributes.clear()
            return responder(handler_input, 'Histórico apagado, senhor.')
        return answer_alexa(handler_input, pergunta)


def answer_alexa(handler_input, pergunta):
    try:
        account = account_key(handler_input)
        history = load_history(account)
        handler_input.attributes_manager.session_attributes.pop('resume_pending', None)
        result = generate_answer(pergunta, history)
        save_turn(account, pergunta, result['response'])
        print(f"Alexa response: {result['provider']} {result['response_time']} seconds", flush=True)
        return responder(handler_input, result['response'])
    except Exception as error:
        print('Falha na resposta Alexa:', type(error).__name__, flush=True)
        return responder(handler_input, 'Perdão, senhor. Estou com uma dificuldade temporária. Podemos tentar novamente.')


class ConversationHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return any(is_intent_name(name)(handler_input) for name in (
            'AMAZON.YesIntent', 'AMAZON.NoIntent', 'AMAZON.RepeatIntent'))

    def handle(self, handler_input):
        return conversation_response(handler_input, handler_input.request_envelope.request.intent.name)

def conversation_response(handler_input, intent):
        attrs = handler_input.attributes_manager.session_attributes
        pending = attrs.pop('resume_pending', False)
        history = load_history(account_key(handler_input))
        if intent == 'AMAZON.RepeatIntent':
            return responder(handler_input, history[-1]['content'] if history else 'Ainda não tenho uma resposta anterior, senhor.')
        if pending:
            if intent == 'AMAZON.NoIntent':
                return responder(handler_input, 'Certamente, senhor. Sobre qual assunto deseja conversar?')
            return answer_alexa(handler_input, 'Retome nossa conversa anterior resumindo o assunto e pergunte como podemos prosseguir.')
        if not history:
            return responder(handler_input, 'A que se refere, senhor?')
        return answer_alexa(handler_input, 'Sim.' if intent == 'AMAZON.YesIntent' else 'Não.')


class StopHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return (is_intent_name('AMAZON.StopIntent')(handler_input)
                or is_intent_name('AMAZON.CancelIntent')(handler_input))

    def handle(self, handler_input):
        return (handler_input.response_builder
                .speak(voz_albi('Encerrando a sessão. Sempre à disposição, senhor Felipe.'))
                .set_should_end_session(True).response)


class SessionEndedHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_request_type('SessionEndedRequest')(handler_input)

    def handle(self, handler_input):
        print('Alexa session ended', flush=True)
        return handler_input.response_builder.response


class HelpHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_intent_name('AMAZON.HelpIntent')(handler_input)

    def handle(self, handler_input):
        return responder(handler_input, 'Estou à sua disposição, senhor. Faça sua pergunta diretamente ou diga me diga antes dela.')


class FallbackHandler(AbstractRequestHandler):
    def can_handle(self, handler_input):
        return is_request_type('IntentRequest')(handler_input)

    def handle(self, handler_input):
        print('Alexa intent não tratado:', handler_input.request_envelope.request.intent.name, flush=True)
        return responder(handler_input, 'Perdão, senhor. Não compreendi a solicitação. Poderia reformular?')


sb = SkillBuilder()
sb.skill_id = ALEXA_SKILL_ID
sb.add_request_handler(LaunchHandler())
sb.add_request_handler(PerguntarHandler())
sb.add_request_handler(StopHandler())
sb.add_request_handler(SessionEndedHandler())
sb.add_request_handler(HelpHandler())
sb.add_request_handler(ConversationHandler())
sb.add_request_handler(FallbackHandler())

alexa_handler = WebserviceSkillHandler(
    skill=sb.create(), verify_signature=True, verify_timestamp=True
)


@app.post('/alexa')
async def alexa_endpoint(request: Request):
    body = await request.body()
    headers = dict(request.headers)
    try:
        result = await run_in_threadpool(
            alexa_handler.verify_request_and_dispatch,
            headers, body.decode('utf-8'),
        )
        return JSONResponse(content=result)
    except Exception as error:
        traceback.print_exc()
        print('Alexa request rejected:', type(error).__name__, flush=True)
        raise HTTPException(status_code=400, detail='Invalid Alexa request') from error
