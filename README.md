# ALB — Personal Intelligence System

Assistente pessoal de inteligência artificial integrado à Amazon Alexa, com memória de conversas, interface web interativa e monitoramento em tempo real.

**Desenvolvido por Felipe Albino | Projeto pessoal e educacional**

[Site oficial](https://alb.ia.br/) • [Dashboard de monitoramento](https://dashboard.alb.ia.br/)

![Site oficial do ALB](images/01-site-alb.png)

## Sobre o projeto

O ALB nasceu da ideia de criar meu próprio assistente de inteligência artificial e integrá-lo à Alexa, tornando a experiência de conversar com o dispositivo mais personalizada e contextualizada.

O objetivo foi construir uma solução que pudesse responder perguntas, manter o contexto de conversas anteriores e ter uma personalidade própria. O nome oficial é ALB, pronunciado “Albi” para facilitar o reconhecimento pela Alexa.

Desenvolvi o projeto para uso pessoal e fins educacionais, colocando em prática conhecimentos de Linux, configuração de VPS, redes, segurança, integração de APIs, programação e monitoramento de serviços. A proposta não é substituir completamente a Alexa, mas ampliar suas possibilidades por meio de uma Skill personalizada.

![Apresentação do projeto](images/02-projeto.png)

## Como funciona?

1. O usuário abre a Skill dizendo “Alexa, abrir Skill Sistema Albi”.
2. A Alexa reconhece a pergunta e a envia ao servidor do ALB.
3. O sistema recupera parte do histórico de conversas para entender o contexto.
4. A pergunta é enviada ao modelo de inteligência artificial.
5. A resposta é armazenada e devolvida à Alexa, que a reproduz por voz.

```mermaid
flowchart TD
    A[Usuário / Alexa] --> B[Nginx / HTTPS]
    B --> C[ALB / Python e FastAPI]
    C <--> D[SQLite / Memória]
    C --> E[Groq / IA principal]
    C -. Em caso de falha .-> F[Ollama / IA local]
    E --> C
    F --> C
    C --> B
    C --> G[SQLite / Métricas]
    G --> H[API de monitoramento]
    H --> I[Dashboard web]
```

![Integração com a Amazon Alexa](images/06-alexa.png)

## Inteligência híbrida

O ALB utiliza dois mecanismos de inteligência artificial:

| Tecnologia | Função |
| --- | --- |
| Groq — GPT-OSS 20B | Provedor principal, responsável pelas respostas normalmente. |
| Ollama — Qwen3 1.7B | Modelo executado na própria VPS, configurado como alternativa caso a Groq falhe. |

Essa arquitetura foi pensada para reduzir a dependência de um único provedor. A contingência automática está implementada, mas seu teste completo ainda está pendente.

## Memória de conversas

O ALB utiliza SQLite para armazenar perguntas e respostas. Mesmo depois que uma sessão da Alexa é encerrada, ele consegue recuperar informações anteriores.

O sistema mantém até 100 interações por conta e utiliza as últimas seis como contexto para gerar novas respostas. Isso ajuda a controlar o consumo de tokens. A recuperação de informações entre sessões foi testada com sucesso.

![Demonstração da memória do ALB](images/07-memoria.png)

## Site oficial

O site apresenta o projeto, sua arquitetura e as tecnologias utilizadas. Sua identidade visual é composta por um núcleo vermelho de partículas com rotação tridimensional, brilho e reações ao movimento do mouse.

Também possui um mini terminal interativo com comandos informativos sobre o ALB. Esse terminal funciona no navegador e não permite executar comandos reais na VPS.

![Terminal interativo do ALB](images/03-terminal.png)

Acesse: https://alb.ia.br/

## Dashboard de monitoramento

Criei um painel público para acompanhar o funcionamento do ALB e os recursos utilizados pelo servidor.

O painel exibe:

- Consumo diário e mensal de tokens da Groq e do Ollama.
- Quantidade de requisições, latência e taxa de sucesso registrada.
- Utilização de CPU, memória RAM, disco e swap.
- Gráficos de barras e circulares com atualização automática.
- Núcleo 3D interativo ao fundo, seguindo a identidade do site.

Os dados vêm de uma API de monitoramento independente, que coleta informações do Linux e consulta os registros de consumo. O dashboard não faz novas chamadas aos modelos de IA para atualizar seus gráficos.

### Consumo de inteligência artificial

![Consumo de tokens e gráficos](images/04-dashboard-tokens.png)

### Recursos do servidor

![Monitoramento da infraestrutura](images/05-dashboard-infra.png)

Acesse: https://dashboard.alb.ia.br/

## Tecnologias utilizadas

| Tecnologia | Para que serve no projeto |
| --- | --- |
| Rocky Linux | Sistema operacional da VPS. |
| Python e FastAPI | Processamento de perguntas e criação das APIs. |
| Amazon Alexa Skills Kit | Integração com o assistente de voz. |
| Groq e Ollama | Geração de respostas. |
| SQLite | Armazenamento da memória e das métricas. |
| Psutil | Coleta de informações do servidor. |
| Nginx | Hospedagem dos sites e encaminhamento de solicitações. |
| DNS e Let's Encrypt | Acesso pelos domínios e conexão HTTPS. |
| Systemd | Mantém os serviços em execução. |
| SSH, Firewalld, Fail2ban e SELinux | Camadas de proteção do ambiente Linux. |
| HTML, CSS e JavaScript | Interface web e animações. |

## Desenvolvimento e aprendizados

O projeto começou com uma VPS vazia. Durante o desenvolvimento, configurei o acesso SSH, preparei o Linux, instalei os serviços, configurei os domínios e certificados HTTPS, integrei os modelos de IA e desenvolvi as interfaces web.

Um dos principais desafios foi fazer a Alexa encaminhar corretamente perguntas naturais ao ALB. Também implementei memória persistente para que o encerramento de uma sessão não apagasse o contexto das conversas.

Com o dashboard, aprendi a coletar e apresentar métricas reais da infraestrutura e do consumo de IA, mantendo o monitoramento separado do serviço principal.

### Infraestrutura em funcionamento

A captura abaixo apresenta informações do servidor Linux, seus recursos, serviços e verificações de segurança.

![Infraestrutura e serviços Linux](images/08-servicos-linux.png)

## Segurança e privacidade

O painel público disponibiliza métricas de monitoramento, sem acesso ao terminal real, às chaves de API ou ao histórico de conversas. As APIs internas permanecem em portas locais, e o Nginx encaminha somente as rotas autorizadas. O ambiente utiliza HTTPS, autenticação SSH por chave e proteção contra excesso de requisições.

A memória do ALB fica armazenada localmente, mas parte do contexto é enviada à Groq quando ela gera respostas. Não publique arquivos `.env`, bancos de dados, certificados, chaves privadas ou logs completos neste repositório.

## Documentação complementar

- [Infraestrutura e serviços](docs/infraestrutura.md)
- [Inteligência artificial, Alexa e memória](docs/inteligencia.md)
- [Monitoramento e dashboard](docs/monitoramento.md)

## Autor

**Felipe Albino** — Analista de sistemas, graduado em Análise e Desenvolvimento de Sistemas.

[LinkedIn](https://www.linkedin.com/in/felipe-oliveira-curriculo/)

Projeto independente, desenvolvido para aprendizado e uso pessoal, sem vínculo oficial com a Amazon ou os provedores de IA utilizados.
