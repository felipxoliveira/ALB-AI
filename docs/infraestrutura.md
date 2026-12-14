# Infraestrutura

O projeto roda em uma VPS Rocky Linux com 4 vCPUs, cerca de 8 GB de RAM e 200 GB de armazenamento nominal. O Nginx hospeda o site e o dashboard e encaminha requisições HTTPS aos serviços Python.

## Organização

| Local na VPS | Finalidade |
| --- | --- |
| `/opt/alb-ai/backend/` | Inteligência artificial e integração Alexa |
| `/opt/alb-ai/monitoring/` | Coleta e consulta de métricas |
| `/var/www/alb.ia.br/public_html/` | Site principal |
| `/var/www/dashboard.alb.ia.br/public_html/` | Dashboard |

O backend usa a porta local 8000; o monitoramento, 8001; o Ollama, 11434. Essas portas não precisam estar abertas à internet. Cada aplicação Python tem seu próprio ambiente virtual.

## Serviços

- `alb-ai`: inteligência artificial.
- `alb-monitoring`: API de monitoramento.
- `nginx`: servidor web e proxy reverso.
- `ollama`: modelo de IA local.

O Systemd gerencia os serviços e sua inicialização. Comandos usados na administração:

```bash
sudo systemctl status alb-ai alb-monitoring nginx ollama --no-pager
sudo journalctl -u alb-ai -f
sudo journalctl -u alb-monitoring -f
sudo nginx -t
```

## Segurança

Acesso SSH por chave, firewall, Fail2ban, SELinux e certificados HTTPS. As rotas administrativas e de processos não devem ser publicadas. Não é necessário compartilhar endereços IP, arquivos de configuração privados ou credenciais para documentar o projeto.

## Atualizações

Antes de substituir arquivos, criar um backup fora da pasta pública. Validar a sintaxe Python antes de reiniciar o serviço correspondente. Para alterações no Nginx, executar `sudo nginx -t` antes de recarregar. Arquivos HTML, CSS e JS podem ser atualizados via SFTP sem reiniciar o backend.
