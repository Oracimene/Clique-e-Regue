# 🌱 Clique e Regue

**Clique e Regue** é um jogo educacional no estilo *clicker* sobre o açaí, a palmeira mais famosa do Pará. O jogador planta uma semente, cuida dela até virar um açaizeiro carregado de frutos e, no caminho, aprende como o açaí é plantado, colhido e consumido, além de histórias da cultura paraense.

Projeto desenvolvido para a disciplina **Projeto Integrado II**.

---

## 🎮 Como se joga

1. **Clique na planta** para ela crescer. São 6 estágios: semente, germinação, muda, açaizeiro jovem, açaizeiro adulto e produção de frutos.
2. **Cuide das necessidades.** Água 💧, luz ☀️ e nutrientes 🌱 caem com o tempo e a cada clique. Use **Regar**, **Ajustar luz** e **Adubar** para repor. Com tudo acima de 70%, cada clique vale mais; se alguma zerar, a planta murcha e para de crescer. Exagerar também faz mal!
3. **Colha os frutos.** Quando o açaizeiro começa a dar frutos, ele vai para a **Coleção** e uma nova semente é plantada no vaso. As árvores produzem frutos com o tempo, e cada colheita dá moedas 🪙 e uma curiosidade sobre o açaí.
4. **Melhore o açaizal na Loja** com as moedas das colheitas.
5. **Responda os eventos da várzea.** De tempos em tempos acontece uma chuva, uma maré alta ou a visita de um peconheiro, com uma pergunta sobre o açaí. Acertou? Ganha prêmios. Errou? Aprende com a explicação.
6. **Suba de nível e complete conquistas** para ganhar ainda mais moedas.

Na primeira vez que entra no jogo, o jogador é guiado por um **tutorial**, que pode ser revisto a qualquer momento pelo botão ❔.

---

## ✨ Funcionalidades

| Área | O que tem |
|---|---|
| **Contas** | Cadastro e login; o progresso fica salvo no banco de dados |
| **Crescimento** | 6 estágios com ilustração e descrição educativa de cada fase |
| **Necessidades e cuidados** | Água, luz e nutrientes; 3 ações de cuidado com tempo de recarga |
| **Coleção e colheita** | Árvores que produzem frutos com o tempo; colheita com curiosidades |
| **Loja** | 6 melhorias com até 3 níveis, cada uma com um fato educativo |
| **Progressão** | XP, 8 níveis com nomes da várzea e 10 conquistas com prêmios |
| **Eventos educativos** | 8 eventos com perguntas de múltipla escolha e explicação |
| **Enciclopédia** | Livro com descrição, como plantar, etapas e cultura paraense |
| **Tutorial** | 10 passos guiados, com destaque na tela e passo interativo |

### Melhorias da loja

| Melhoria | Efeito | Você sabia? |
|---|---|---|
| 🟫 Terra preta de índio | +1 de crescimento por clique | Solo fértil criado por povos indígenas da Amazônia |
| 🚿 Irrigação por gotejamento | A planta gasta menos água | Usada nos açaizais de terra firme |
| 🪢 Peconha reforçada | +1 moeda por fruto colhido | O laço que o peconheiro usa para subir na palmeira |
| 🌴 Manejo do açaizal | +1 fruto guardado por árvore | Manejo de mínimo impacto, sem derrubar a floresta |
| 🐝 Caixas de abelhas nativas | Frutos nascem mais rápido | As abelhas polinizam as flores do açaizeiro |
| 🤝 Mutirão da colheita | Colhe todas as árvores de uma vez | Os mutirões de vizinhos no interior do Pará |

---

## 🛠️ Tecnologias

* **Back-end:** Python, [Flask](https://flask.palletsprojects.com/), Flask-SQLAlchemy e Flask-Login
* **Banco de dados:** SQLite (criado automaticamente na primeira execução)
* **Front-end:** HTML, CSS e JavaScript puro, sem frameworks
* **Testes:** pytest

---

## 🚀 Como rodar

Precisa ter o **Python 3.10 ou mais novo** instalado.

### Windows (PowerShell)

```powershell
cd caminho\para\Clique-e-Regue

# Só na primeira vez: cria o ambiente virtual e instala as dependências
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Para jogar
python run.py
```

> Se aparecer o erro "a execução de scripts foi desabilitada", rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` e tente de novo. Se o `python` não for reconhecido, use `py` no lugar.

### Linux e macOS

```bash
cd caminho/para/Clique-e-Regue
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python run.py
```

Depois é só abrir **http://127.0.0.1:5000** no navegador, criar uma conta e clicar em **Jogar**.

O banco de dados fica em `instance/clique_e_regue.db`. Para começar do zero, é só apagar esse arquivo com o servidor desligado.

---

## 🧪 Testes

Com o ambiente virtual ativado:

```bash
pytest
```

São mais de 200 testes automatizados cobrindo as regras do jogo (crescimento, necessidades, colheita, loja, progressão, eventos e tutorial), a API e os casos de erro, como ações inválidas, tentativa de colher ou comprar duas vezes e acesso sem login.

---

## 📁 Estrutura do projeto

```
Clique-e-Regue/
├── app/
│   ├── data/                 Conteúdo do jogo em JSON (fácil de editar)
│   │   ├── plantas.json        estágios, necessidades, cuidados e curiosidades
│   │   ├── melhorias.json      melhorias da loja
│   │   ├── progressao.json     XP, níveis e conquistas
│   │   ├── eventos.json        eventos educativos e perguntas
│   │   └── tutorial.json       passos do tutorial
│   ├── crescimento.py        regras do crescimento da planta
│   ├── necessidades.py       água, luz, nutrientes e cuidados
│   ├── colheita.py           produção de frutos e colheita
│   ├── loja.py               preços e efeitos das melhorias
│   ├── progressao.py         XP, níveis e conquistas
│   ├── eventos.py            eventos educativos
│   ├── tutorial.py           regras do tutorial
│   ├── main.py               páginas e API do jogo
│   ├── auth.py               cadastro, login e logout
│   ├── models.py             tabelas do banco de dados
│   ├── templates/            páginas HTML
│   └── static/               CSS, JavaScript e ilustrações
├── tests/                    testes automatizados
├── run.py                    inicia o servidor
└── requirements.txt          dependências
```

As regras ficam em módulos de **funções puras** (sem Flask nem banco), o que deixa cada regra fácil de testar isoladamente. O `main.py` junta essas regras com o banco de dados e expõe a API que a tela usa.

### Editando o conteúdo educativo

Todo o conteúdo do jogo fica nos arquivos JSON de `app/data/`. Dá para corrigir um texto, trocar uma pergunta ou criar um evento novo **sem mexer no código**. Ao iniciar, o jogo confere se os arquivos estão bem formados e avisa se algo estiver errado (por exemplo, uma pergunta cuja resposta certa não existe nas opções).

---

## 🔌 API

Todas as rotas exigem login. As respostas são em JSON.

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/plantio` | Estado da planta no vaso |
| POST | `/api/plantio/acao` | Clique na planta (`{"acao": "clicar"}`) |
| POST | `/api/plantio/cuidado` | Ação de cuidado (`{"cuidado": "regar"}`) |
| GET | `/api/colecao` | Árvores da coleção e moedas |
| POST | `/api/colecao/<id>/colher` | Colhe uma árvore |
| POST | `/api/colecao/colher-tudo` | Colhe todas as árvores (precisa do Mutirão) |
| GET | `/api/loja` | Melhorias, níveis e preços |
| POST | `/api/loja/<id>/comprar` | Compra o próximo nível de uma melhoria |
| GET | `/api/progresso` | Nível, XP, conquistas e evento aberto |
| POST | `/api/eventos/responder` | Responde o evento (`{"evento": "chuva", "resposta": 1}`) |
| GET | `/api/tutorial` | Passos do tutorial e se ele ainda precisa abrir |
| POST | `/api/tutorial` | Conclui ou pula o tutorial |
| GET | `/api/enciclopedia/<planta>` | Conteúdo da enciclopédia |

---

## 👥 Equipe

* José Joaquim Valdez
* Ícaro Sousa Santos
* Jorge Lobato
* Lucca Nobre
* Pedro Augusto
* Ryan Iketani
* Lucas Mesquita
