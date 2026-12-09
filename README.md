# Pôster do Dia

[![Status](https://img.shields.io/badge/status-funcional-brightgreen)]()
[![Versão](https://img.shields.io/badge/versão-1.0.0-blue)]()
[![Licença](https://img.shields.io/badge/licença-acadêmica-lightgrey)]()

**Instituição:** CEUB

**Curso:** Ciência da Computação

**Disciplina:** Desenvolvimento Web

**Professor(a):** Felippe Pires Ferreira

**Status do projeto:** Funcional (v1.0.0)

---

## Sumário

- [1. Descrição do projeto](#1-descrição-do-projeto)
- [2. Funcionalidades](#2-funcionalidades)
- [3. Tecnologias utilizadas](#3-tecnologias-utilizadas)
- [4. Arquitetura](#4-arquitetura)
- [5. Organização dos diretórios](#5-organização-dos-diretórios)
- [6. Participantes](#6-participantes)
- [7. Licença, referências e contato](#7-licença-referências-e-contato)

---

## 1. Descrição do projeto

Inspirado na popularidade dos jogos diários de adivinhação visual como Flagle e Frame6, o **Pôster do Dia** nasce para oferecer a cinéfilos e jogadores casuais uma plataforma intuitiva para testar seu repertório cinematográfico através da identificação de pôsteres. Ao mesmo tempo, a aplicação resolve a carência de ferramentas centralizadas para curadores e administradores do sistema, disponibilizando uma interface estruturada para catalogar produções, agendar desafios diários e analisar métricas de uso da comunidade.

O objetivo principal do projeto é entregar uma aplicação web completa de adivinhação baseada na revelação fracionada do pôster oficial (1/6 da imagem a cada tentativa, processada no servidor), acompanhada de um painel de gestão de catálogo e de uma API REST pública. Dentre as funcionalidades prioritárias, destacam-se o mecanismo de busca multicritério por filmes (título, gênero, ano e diretor), a integração com a API externa do TMDB para preenchimento automatizado de dados e a geração de relatórios consolidados de desempenho com opções de filtragem e exportação para PDF/impressão.

Academicamente, o desenvolvimento justifica-se pela aplicação prática de uma arquitetura full-stack completa em Django. O escopo abrange a construção de rotas e rotinas de CRUD com validação de dados, a implementação de uma API REST própria documentada em OpenAPI/Swagger no padrão JSON, o gerenciamento de sessão de jogadores e autenticação administrativa no servidor e a aplicação de uma identidade visual coesa, unindo engenharia de software à entrega de um produto funcional e acessível.

### Objetivos

- **Objetivo geral:** Desenvolver uma aplicação web completa de adivinhação de filmes por revelação fracionada de pôster, acompanhada de um sistema de gestão de catálogo e API REST pública.
- **Objetivos específicos:**
  - Implementar o módulo de Cadastro de Informações (CRUD) para gestão de filmes e desafios com validação de campos.
  - Desenvolver mecanismo de Busca Múltipla por critérios como título, gênero, ano e diretor.
  - Criar um módulo de Relatórios Consolidados de partidas e estatísticas com opções de filtro, visualização e exportação/impressão.
  - Construir uma API REST própria documentada, em formato JSON, com rotas, parâmetros, validações e códigos de status HTTP bem definidos.
  - Integrar o sistema ao consumo de API externa (TMDB API v3) para importação automatizada de dados e pôsteres.
  - Definir e aplicar uma identidade visual coesa em todas as telas da aplicação.

### Público-alvo

- **Jogadores / Usuários finais:** Cinéfilos e entusiastas de jogos diários de adivinhação.
- **Administradores / Curadores do sistema:** Responsáveis por cadastrar, alterar, validar e organizar os filmes e os desafios diários da plataforma.
- **Desenvolvedores terceiros:** Consumidores da API REST pública (`/api/v1/`) documentada via OpenAPI/Swagger.

---

## 2. Funcionalidades

| Funcionalidade | Descrição | Status |
| --- | --- | --- |
| Jogo Diário e Modo Aleatório | Adivinhação de filmes em até 6 tentativas com revelação progressiva do pôster (1/6 a 6/6) gerada no servidor (sem vazar o gabarito), histórico de palpites, autocomplete, cronômetro para o próximo desafio e estatísticas do jogador e da comunidade. | Implementada |
| Módulo de Administração do Catálogo e Desafios | Painel administrativo protegido por autenticação para incluir, consultar, alterar e desativar filmes, além de agendar, editar e remover desafios diários com validação de campos e proteção contra conflitos. | Implementada |
| Pesquisa Multicritério de Filmes | Filtros combináveis por título, gênero, ano de lançamento e diretor, com paginação na listagem administrativa e busca com autocomplete na tela do jogo. | Implementada |
| Integração com API Externa (TMDB) | Busca de filmes e importação automatizada de metadados (título, ano, diretor, gêneros, sinopse e pôster) na TMDB API v3, com cache, tratamento de falhas e fallback visual offline. | Implementada |
| Relatório de Desempenho e Indicadores | Consolidação de métricas (partidas concluídas, taxa de vitória, derrotas, média de tentativas, distribuição de 1 a 6 tentativas e filmes mais difíceis) com filtros por período/resultado/filme e exportação para PDF/impressão. | Implementada |
| API REST Pública e Documentação Interativa | Endpoints REST em `/api/v1/` com respostas JSON padronizadas, autenticação Bearer para rotas administrativas e documentação interativa OpenAPI/Swagger em `/api-docs/`. | Implementada |

---

## 3. Tecnologias utilizadas

| Camada | Tecnologia | Versão |
| --- | --- | --- |
| Linguagem | Python | 3.12 |
| Backend | Django + Django REST Framework + drf-spectacular | 5.1.6 / 3.15.2 / 0.28.0 |
| Frontend | Django Templates (HTML/CSS) + JavaScript mínimo (autocomplete e cronômetro) | — |
| Banco de dados | PostgreSQL (Docker) / SQLite (opcional local via `DB_ENGINE=sqlite`) | 16 / 3 |
| Processamento de imagem | Pillow | 11.1.0 |
| Integração externa | TMDB API v3 (`requests`) + `python-dotenv` | 2.32.3 / 1.0.1 |
| Infraestrutura | Docker e Docker Compose | — |
| Prototipação | Figma | — |

---

## 4. Arquitetura

A arquitetura do **Pôster do Dia** foi estruturada em camadas com separação clara de responsabilidades, evitando duplicação de regras de negócio entre a interface web e a API REST:

- **Camada Web (SSR — Django Templates):** `core/views_web.py`, `core/forms.py` e `templates/` servem o jogo e o painel administrativo diretamente pelo servidor. O painel administrativo usa autenticação por sessão do Django (`is_staff`), proteção CSRF nativa e feedback via `django.contrib.messages`. O jogo mantém o identificador e estado de navegação do jogador em `request.session`, usando JavaScript mínimo (`static/js/jogo.js`) apenas para o autocomplete de busca e o cronômetro regressivo.
- **Camada API REST (`/api/v1/`):** `core/views_api.py`, `core/serializers.py`, `core/permissions.py`, `core/pagination.py` e `core/exceptions.py` expõem os recursos em JSON com códigos HTTP semânticos (`200`, `201`, `204`, `400`, `401`, `403`, `404`, `409`, `502`, `503`), autenticação `Bearer` token nas rotas administrativas e documentação OpenAPI em `/api-docs/`.
- **Camada de Serviços (`core/services/`):** concentra a lógica compartilhada entre Web e API:
  - `jogo.py`: autenticação admin, filtragem de filmes, ciclo de partidas diárias/aleatórias, registro atômico de palpites (`transaction.atomic` + `select_for_update`) e estatísticas do jogador.
  - `relatorios.py`: agregação de métricas públicas e relatório administrativo.
  - `poster.py`: carregamento/cache de pôsteres, fallback geométrico offline e mascaramento 2×3 (1/6 a 6/6) com Pillow.
  - `tmdb.py`: cliente HTTP resiliente para a TMDB API v3 com timeout, retry e cache.
- **Camada de Persistência (`core/models.py` e `core/migrations/`):** modelos `Genero`, `Filme`, `DesafioDiario`, `Partida` e `Tentativa` com integridade referencial (`RESTRICT`) e constraints SQL (`UniqueConstraint` e `CheckConstraint`).

### Como executar com Docker (recomendado)

1. *(Opcional)* Copie `.env.example` para `.env` e informe sua chave `TMDB_READ_ACCESS_TOKEN` caso queira importar filmes e pôsteres reais da TMDB:

```bash
cp .env.example .env
```

2. Suba os containers (PostgreSQL 16 + aplicação Django):

```bash
docker compose up --build
```

Na inicialização, o `entrypoint.sh` executa automaticamente `manage.py migrate` e `manage.py seed_data`, criando o administrador padrão, filmes iniciais, desafios agendados (incluindo o de hoje) e partidas históricas de exemplo.

### Como executar localmente (sem Docker)

1. Crie e ative um ambiente virtual e instale as dependências:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Configure o ambiente local (para rodar sem PostgreSQL, defina `DB_ENGINE=sqlite`):

```bash
cp .env.example .env
export DB_ENGINE=sqlite
```

3. Aplique as migrações, popule os dados iniciais e inicie o servidor:

```bash
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

### Variáveis de ambiente (`.env`)

| Variável | Descrição | Padrão |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Chave secreta do Django | `dev-secret-key-troque-em-producao` |
| `DJANGO_DEBUG` | Modo debug (`True` ou `False`) | `True` |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos separados por vírgula | `localhost,127.0.0.1,0.0.0.0` |
| `DB_ENGINE` | Defina `sqlite` para usar SQLite local; vazio usa PostgreSQL | *(vazio — PostgreSQL)* |
| `POSTGRES_DB` / `USER` / `PASSWORD` / `HOST` / `PORT` | Credenciais e endereço do PostgreSQL | `poster_do_dia` / `poster` / `poster` / `db` / `5432` |
| `TMDB_READ_ACCESS_TOKEN` | Token Bearer de leitura da TMDB API v3 (opcional) | *(vazio)* |
| `DJANGO_ADMIN_USER` / `EMAIL` / `PASSWORD` | Credenciais do administrador criado pelo `seed_data` | `admin` / `admin@posterdodia.local` / `admin123` |

### Acessos principais e uso da API

- **Jogo:** `http://localhost:8000/`
- **Painel Administrativo:** `http://localhost:8000/admin-painel/login/` (`admin` / `admin123`)
- **Documentação Swagger (OpenAPI):** `http://localhost:8000/api-docs/`
- **Schema OpenAPI (YAML/JSON):** `http://localhost:8000/api/schema/`
- **Django Admin:** `http://localhost:8000/django-admin/`

Exemplo de autenticação e consumo de rota protegida via API REST:

```bash
# 1. Obter token Bearer de administrador
curl -X POST http://localhost:8000/api/v1/admin/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'

# 2. Consultar relatório consolidado usando o token retornado
curl http://localhost:8000/api/v1/admin/relatorios \
  -H "Authorization: Bearer <SEU_TOKEN>"
```

---

## 5. Organização dos diretórios

```text
.
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
├── manage.py
├── requirements.txt
├── .env.example
├── README.md
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── core/
│   ├── admin.py
│   ├── exceptions.py
│   ├── forms.py
│   ├── models.py
│   ├── pagination.py
│   ├── permissions.py
│   ├── serializers.py
│   ├── urls_api.py
│   ├── urls_web.py
│   ├── views_api.py
│   ├── views_web.py
│   ├── management/
│   │   └── commands/
│   │       └── seed_data.py
│   ├── migrations/
│   │   └── 0001_initial.py
│   └── services/
│       ├── jogo.py
│       ├── poster.py
│       ├── relatorios.py
│       └── tmdb.py
├── templates/
│   ├── base.html
│   ├── jogo.html
│   ├── admin_login.html
│   ├── admin_catalogo.html
│   ├── admin_desafios.html
│   └── admin_relatorios.html
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── jogo.js
└── docs/
    └── modelagem/
        ├── arquitetura/
        ├── banco-de-dados/
        ├── casos-de-uso/
        ├── contrato-inicial-API/
        ├── planejamento/
        ├── plano-integracao-externa/
        ├── prototipo/
        └── visao/
```

| Diretório / arquivo | Função |
| --- | --- |
| `README.md` | Apresentação do projeto, arquitetura, instruções de execução e documentação geral |
| `Dockerfile`, `docker-compose.yml`, `entrypoint.sh` | Empacotamento e orquestração da aplicação Django com PostgreSQL 16 |
| `requirements.txt`, `.env.example` | Dependências Python fixadas e modelo de configuração por ambiente |
| `config/` | Configurações globais do Django, rotas raiz, DRF e OpenAPI (`drf-spectacular`) |
| `core/` | Aplicação principal: modelos, formulários, serializers, views Web (SSR), views da API REST, permissões, paginação e exceções |
| `core/services/` | Regras de negócio compartilhadas (`jogo.py`, `relatorios.py`, `poster.py`, `tmdb.py`) |
| `core/management/commands/seed_data.py` | Comando idempotente de carga inicial (admin, filmes, desafios e partidas) |
| `templates/` e `static/` | Templates HTML do Django, folha de estilos (`style.css`) e script mínimo do jogo (`jogo.js`) |
| `docs/modelagem/` | Artefatos de engenharia e modelagem do projeto (visão, casos de uso, arquitetura, modelo de dados, contrato da API, protótipo e plano de integração externa) |

---

## 6. Participantes

- Diogo Lucas Sobreira de Lucena
- Pedro Heringer

**Professor(a) responsável:** Felippe Pires Ferreira

---

## 7. Licença, referências e contato

**Licença:** Uso exclusivamente acadêmico. Este material destina-se a fins educacionais na disciplina de Desenvolvimento Web do CEUB.

