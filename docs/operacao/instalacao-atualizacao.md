# Instalação e Atualização — Buri Tempo

## Pré-requisitos gratuitos

- **Node.js LTS** (testado com `v22.19.0`) e **npm** (`10.9.3`)
- **Python 3.11+** (testado com `3.13.7`) — o backend usa apenas a biblioteca padrão (sem `pip install` obrigatório em runtime)

## Instalação limpa

### Windows PowerShell

```powershell
Set-Location "d:\Projetos Gui\Buri Tempo"
npm ci
npm run build

$env:PYTHONPATH = "src"
python -m buri_tempo migrate
python -m buri_tempo audit doctor
```

### Linux / macOS

```bash
npm ci
npm run build

export PYTHONPATH=src
python -m buri_tempo migrate
python -m buri_tempo audit doctor
```

## Executando no dia a dia

1. **Modo somente PWA (Etapa 01):**
   ```powershell
   npm run preview
   ```
   Abra a URL local exibida (`http://localhost:4173`).

2. **Modo completo com backend local (Etapas 02–09):**
   - Terminal 1 (API local + coleta pontual):
     ```powershell
     $env:PYTHONPATH = "src"
     python -m buri_tempo collect
     python -m buri_tempo serve
     ```
   - Terminal 2 (Frontend com proxy `/api` → `http://127.0.0.1:8000`):
     ```powershell
     npm run dev
     ```

## Instalação como PWA no celular

- **Android (Chrome/Edge):** acesse via `HTTPS` (ou `localhost`), abra o menu do navegador e toque em **Instalar app** / **Adicionar à tela inicial**.
- **iOS (Safari):** acesse via `HTTPS`, toque em **Compartilhar** → **Adicionar à Tela de Início**.
- O uso offline exige ao menos uma carga inicial bem-sucedida para gravar o app shell e a última previsão em IndexedDB.

## Atualização

1. Faça backup do banco local antes de atualizar (veja [backup-restauracao.md](backup-restauracao.md)).
2. Atualize os arquivos do repositório.
3. Reinstale dependências se `package-lock.json` mudou: `npm ci`.
4. Aplique migrações aditivas (idempotentes): `python -m buri_tempo migrate`.
5. Valide: `npm run typecheck`, `npm run lint`, `npm run test`, `npm run build` e `python -m unittest discover -s tests/backend -v`.
6. Execute `python -m buri_tempo audit doctor` para confirmar integridade.
