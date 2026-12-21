# Relatório Final de Auditoria — Buri Tempo (Etapa 10)

Data da auditoria: `2026-12-21`

## 1. Parecer Técnico Global

> **Classificação: `Apto para uso local com restrições explícitas`**

O sistema **Buri Tempo** está funcional, coerente entre as 9 abas da PWA e as migrações `v1`–`v8` do backend Python (`stdlib`, SQLite WAL), com todos os defeitos críticos/médios identificados nas revisões corrigidos. Ele **não** recebe aprovação irrestrita para uso contínuo autônomo em produção móvel porque pontos dependentes de tempo real, infraestrutura externa (HTTPS) e disponibilidade de APIs públicas de terceiros ainda não foram comprovados fora do ambiente local.

## 2. O Que Foi Comprovado por Código, Testes e Execução Real

- **Frontend / PWA (Etapa 01 + integrações 02–09):**
  - Build de produção Vite + Workbox (`dist/sw.js`, `manifest.webmanifest`, `runtimeCaching: []`), `typecheck`, `lint` e **20/20 testes Vitest** aprovados.
  - 9 abas ativas e limpas em `src/App.tsx` (`Previsão atual`, `Histórico e coletor`, `Arquivo meteorológico`, `Estações`, `Precisão`, `IA Local`, `Radar e Satélite`, `Avisos`, `Clima`), seguindo WAI-ARIA (`role="tab"` + `aria-selected`) e com fallback gracioso quando o backend local está desligado.
- **Backend Python stdlib e SQLite WAL (Etapas 02–09):**
  - **55/55 testes automatizados `unittest`** aprovados (Etapas 02 a 09) até a conclusão da Etapa 09, com todos os bugs reais detectados (lease/clock, `WinError 32`, `is_relative_to`, escala Brier `1%`, desempate `estimate_translation_shift`) corrigidos.
  - **Migrações `v1`–`v8`** aplicadas de forma aditiva e idempotente no banco real `data/buri_tempo.db`.
  - **Coleta real Open-Meteo** validada na Etapa 02 (**10/10 produtos** para `buri-sede` e `aracacu` em ~5s), `doctor` operacional e backup SHA-256 gerado.
  - **Dry-run histórico** validado na Etapa 03 (8 chunks planejados sem disparo externo).
- **Segurança, privacidade e rigor científico:**
  - API local ligada em `127.0.0.1:8000`, CORS restrito, `GET` estritamente leitura, erros sanitizados sem stack traces ou caminhos locais.
  - `ALERT_TRANSPORT="dry_run"` e `PUSH_ENABLED=false` fixos por padrão; endpoints push mascarados por `SHA-256`; nenhuma chave privada VAPID no repositório.
  - Zero `pickle` na IA local; artefatos JSON verificados por `SHA-256`; ativação bloqueada sem `authorized: true`, ganho >= 2% e IC 95% bootstrap > 0; suspensão automática após 3 falhas consecutivas.
  - Separação estrita entre `buri-sede` e `aracacu`, entre previsão e reanálise/medição local, entre probabilidade automática e mediana dos 4 modelos, e proteção contra ligar lacunas em gráficos.

## 3. O Que Ainda Exige Validação Externa (Restrições Explícitas)

| Pendência | Impacto | Motivo |
|---|---|---|
| **Janela contínua de 24 h reais** | Operação contínua do coletor | Testes simulam 24 slots acelerados, mas não substituem 24 h reais com agendador do SO (Windows Task Scheduler) ativo. |
| **Web Push real em celulares físicos (iOS/Android)** | Notificações móveis | Requer HTTPS estável na mesma origem, chaves VAPID privadas fora do Git e instalação na Tela de Início (iOS 16.4+). Atualmente apenas `dry_run`. |
| **APIs brutas de radar e estações públicas** | Agora/medições locais automáticas | SP Águas, Cemaden, ANA, IPMet/UNESP e INPE não têm API aberta gratuita confirmada para ingestão automática; mantêm status honesto de catálogo/importação manual. |
| **Acúmulo de medições locais elegíveis** | Verificação, IA local e skill sazonal | Sem volume suficiente de `prospective_live` + observações `valid`, `Precisão`, `IA Local` e `Clima` operam honestamente em `amostra_insuficiente` / `sem_dados`. |
| **Cobertura E2E em navegadores reais e dispositivos físicos** | Experiência visual cross-browser | Não há suíte Playwright E2E executada em Chromium/WebKit nas larguras 360/390/768/1440 px e zoom 200%. |
| **Subconjunto dos 416 IDs de especificação** | Rastreabilidade formal integral | Os testes implementados validam os módulos e invariantes críticos, mas não substituem a execução individualizada de todos os 416 cenários da especificação (`T01`–`E10-60`). |

## 4. Recomendação de Uso

1. **Uso diário imediato (validado):** utilizar o app localmente para acompanhar previsões horárias comparativas de `Buri Sede` e `Aracaçu`, exportar JSON/CSV, manter o coletor local ativo via `python -m buri_tempo collect` / agendador e gerar backups periódicos verificados.
2. **Evolução incremental segura:** acumular semanas/meses de `prospective_live` e importar CSVs oficiais de estações locais antes de tentar habilitar ranking conclusivo, modelos de IA local ou verificação sazonal.
3. **Antes de expor em rede / celular:** configurar proxy reverso HTTPS estável, revisão de firewall/autenticação e validação voluntária de Web Push em dispositivo físico.

Consulte também:
- [arquitetura.md](arquitetura.md)
- [achados.md](achados.md)
- [fontes.md](fontes.md)
