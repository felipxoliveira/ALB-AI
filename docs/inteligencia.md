# Inteligência artificial, Alexa e memória

A Skill personalizada usa o nome de invocação `sistema albi` em português brasileiro. O backend recebe solicitações assinadas pela Amazon e valida assinatura, horário e identificação da Skill.

## Fluxo de conversa

O `PerguntarIntent` recebe o slot `pergunta` do tipo `AMAZON.SearchQuery`. Foram utilizadas frases de exemplo e preenchimento de slot com `Dialog.ElicitSlot` para facilitar perguntas naturais. O sistema também possui tratamento de confirmações, negações, repetição, ajuda e encerramento.

A Alexa ainda controla o reconhecimento de voz e a duração da sessão. Quando a sessão termina, é necessário abrir a Skill novamente. A memória persistente permite recuperar o contexto, mas não mantém o microfone aberto indefinidamente.

## Modelos

O GPT-OSS 20B é consultado pela API da Groq. O Qwen3 1.7B roda localmente pelo Ollama e foi configurado como contingência. A troca automática ainda precisa de validação completa no ambiente real.

## Memória

O arquivo `memory.sqlite3` guarda interações por conta, com limite de 100 registros e recuperação das últimas seis interações como contexto. Contas compartilhadas podem compartilhar o histórico. O contexto enviado à Groq consome tokens; armazená-lo no SQLite não consome tokens por si só.

## Voz

Atualmente a reprodução usa a Alexa com SSML e a voz Ricardo. A síntese local personalizada é uma melhoria futura.

## Desafios

Uma intenção de exemplo (`HelloWorldIntent`) capturava perguntas indevidamente. A investigação dos logs ajudou a identificar o problema. O modelo de interação e o tratamento de diálogos foram aprimorados para reduzir falhas de reconhecimento.
