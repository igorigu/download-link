[PYTHON_BADGE]:https://img.shields.io/badge/python-%233776AB.svg?style=for-the-badge&logo=python&logoColor=white
[FASTAPI_BADGE]:https://img.shields.io/badge/fastapi-%23009688.svg?style=for-the-badge&logo=fastapi&logoColor=white
[PANDAS_BADGE]:https://img.shields.io/badge/pandas-%23150458.svg?style=for-the-badge&logo=pandas&logoColor=white
[ANGULAR_BADGE]:https://img.shields.io/badge/angular-%23DD0031.svg?style=for-the-badge&logo=angular&logoColor=white
[DOCKER_BADGE]:https://img.shields.io/badge/docker-%230db7ed.svg?style=for-the-badge&logo=docker&logoColor=white

<br>

<div align="center">
  <h1 style="font-weight;">YouTube Downloader 🎵</h1>
</div>

![python][PYTHON_BADGE]
![fastapi][FASTAPI_BADGE]
![pandas][PANDAS_BADGE]
![angular][ANGULAR_BADGE]
![docker][DOCKER_BADGE]

<br>

<p align="center">
  <b>Projeto para download de músicas do YouTube em MP3.</b>
</p>

## 🚀 Começando

Este projeto reúne uma API desenvolvida com FastAPI e uma interface em Angular que permitem baixar músicas do YouTube a partir de uma URL fornecida pelo usuário. Além do download individual, é possível baixar várias músicas de uma vez enviando uma planilha e acompanhar relatórios com o histórico de downloads. A aplicação é empacotada com Docker para facilitar a execução em qualquer ambiente.

Funcionalidades:

- **Converter**: baixa a música de um link, mostrando o progresso na tela.
- **Em lote**: recebe uma planilha `.xlsx` ou `.csv` com vários links e entrega todas as músicas num ZIP.
- **Relatórios**: músicas mais baixadas, downloads por dia, taxa de falha, tempo médio de conversão e histórico completo, com exportação em CSV e Excel.

## ⚙️ Tecnologias

- **Back-end**: Python 3.12, FastAPI, yt-dlp, pandas e SQLite
- **Front-end**: Angular 19 com Angular Material
- **Conversão de áudio**: ffmpeg
- **Contêinerização**: Docker

## 🔄 Clonando

Clone o projeto usando HTTPS:
```
https://github.com/igorigu/download-link.git
```

Ou, se preferir usar SSH:
```
git@github.com:igorigu/download-link.git
```

## 🟢 Executando o projeto

Com Docker:
```bash
# 1. Navegue até o diretório do projeto:
cd download-link

# 2. Inicialize o projeto utilizando o docker-compose.yml:
docker compose up --build -d
```

Acesse `http://localhost:8080`. A imagem já vem com o ffmpeg e atualiza o yt-dlp sempre que o container sobe.

Sem Docker (é preciso ter Python 3.12+, Node 20+ e o ffmpeg instalados):
```bash
# 1. Back-end (porta 8080):
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8080

# 2. Front-end (porta 4200), em outro terminal:
cd frontend
npm install
npm start
```

Acesse `http://localhost:4200`. No Linux/Mac, ative o ambiente com `source .venv/bin/activate`. No Windows, o ffmpeg pode ser instalado com `winget install Gyan.FFmpeg`.

Para rodar os testes do back-end:
```bash
cd backend
pytest
```

## ☁️ Deploy no Railway

O projeto sobe no [Railway](https://railway.com) como um único container: o back-end serve a API e o site no mesmo endereço. As configurações de build e de verificação de saúde ficam no `railway.json`.

1. No Railway, crie um projeto com **Deploy from GitHub repo** e escolha este repositório.
2. No serviço criado, abra **Settings > Networking** e clique em **Generate Domain** para ter um endereço público.
3. Para não perder o histórico a cada deploy, clique com o botão direito no serviço, escolha **Attach volume** e use `/data` como caminho de montagem.

Não é preciso configurar nenhuma variável: o Railway informa a `PORT` e o restante já vem definido no `Dockerfile`. Depois do deploy, acesse `https://SEU-DOMINIO/api/saude` para conferir a versão do yt-dlp e se o ffmpeg foi encontrado.

### 🍪 Cookies do YouTube

O YouTube costuma bloquear downloads feitos a partir de servidores na nuvem com a mensagem pedindo verificação de que não é um robô. Para contornar, o servidor pode usar os cookies de uma conta do YouTube logada.

<strong>OBS:</strong> Use uma <strong>conta secundária</strong>. O YouTube pode restringir a conta usada para downloads automáticos.

1. Abra uma **janela anônima** no navegador e entre no YouTube com a conta secundária.
2. Nessa mesma janela, acesse `https://www.youtube.com/robots.txt`.
3. Exporte os cookies de `youtube.com` no formato `cookies.txt` (por exemplo, com a extensão *Get cookies.txt LOCALLY*) e **feche a janela anônima** em seguida, sem sair da conta. Assim os cookies não são trocados pelo navegador.
4. Converta o arquivo para base64 e copie o resultado. No PowerShell:
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("cookies.txt")) | Set-Clipboard
   ```
5. No Railway, abra **Variables**, crie a variável `YTDLP_COOKIES`, cole o valor e aplique as mudanças.
6. Acesse `https://SEU-DOMINIO/api/saude` e confira se aparece `"cookies": true`.

Quando os cookies expirarem, o download mostra a mensagem pedindo para exportar novos cookies. Basta repetir os passos acima.

## 📋 Exemplos de Uso no Terminal

**Baixar música pelo Link:**
```bash
curl -X POST -H "Content-Type: application/json" \
-d '{"url": "https://www.youtube.com/watch?v=VIDEO_ID"}' \
http://localhost:8080/api/download
```

**Acompanhar o download** (use o `id` devolvido no passo anterior):
```bash
curl http://localhost:8080/api/download/ID
```

**Baixar em lote a partir de uma planilha:**
```bash
curl -X POST -F "arquivo=@musicas.xlsx" http://localhost:8080/api/lote
```

**Exportar o histórico e o relatório:**
```bash
curl -o historico.csv "http://localhost:8080/api/historico?dias=30&formato=csv"
curl -o relatorio.xlsx "http://localhost:8080/api/relatorio?dias=30&formato=xlsx"
```

<strong>OBS:</strong> As músicas ficam em uma <strong>pasta temporária da aplicação</strong> e são apagadas <strong>10 minutos</strong> depois de prontas. Para salvar no seu computador, utilize o front-end em `http://localhost:8080` ou a rota `GET /api/download/{id}/{arquivo}`.

## ⚙️ Variáveis de ambiente

| Variável | Padrão | Uso |
|---|---|---|
| `PORT` | `8080` | Porta do servidor (Docker) |
| `FILE_TTL_SECONDS` | `600` | Tempo até apagar as músicas já baixadas |
| `FFMPEG_LOCATION` | | Caminho do ffmpeg, se não estiver no PATH |
| `DATA_DIR` | `backend/data` | Pasta do banco com o histórico |
| `DOWNLOAD_WORKERS` | `3` | Downloads individuais ao mesmo tempo |
| `BATCH_WORKERS` | `2` | Downloads do lote ao mesmo tempo |
| `BATCH_MAX_ITEMS` | `50` | Máximo de links por planilha |
| `YTDLP_AUTO_UPDATE` | `1` | Atualiza o yt-dlp quando o container sobe |
| `YTDLP_COOKIES` | | Cookies do YouTube no formato `cookies.txt`, de preferência em base64 |
| `CORS_ORIGINS` | `http://localhost:4200` | Origens liberadas, separadas por vírgula |

## 📄 Documentação

1. Certifique-se de que o projeto está rodando localmente.
2. Navegue até `http://localhost:8080/docs` no seu navegador ou clique aqui segurando CTRL: [Swagger](http://localhost:8080/docs)

## 📫 Contribuição

Para me ajudar a melhorar o projeto:

1. Clone: `git clone https://github.com/igorigu/download-link.git` ou `git clone git@github.com:igorigu/download-link.git`
2. Criando sua própria feature: `git checkout -b feature/NAME`
3. Siga os padrões de commit.
4. Abra um Pull Request explicando o problema resolvido ou a feature implementada. Prints com detalhes são importantes!
