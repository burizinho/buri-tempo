# Registro de Achados, Correções e Limitações — Buri Tempo

Data da auditoria: `2026-12-21`

Este documento registra com transparência os bugs reais encontrados e corrigidos durante a construção e revisão das Etapas 01–09, bem como as limitações remanescentes conhecidas.

## 1. Achados Corrigidos

| ID | Etapa | Severidade | Arquivo / Local | Descrição do problema | Correção aplicada |
|---|---|---|---|---|---|
| **ACH-01** | 01 | Baixa (UI) | `src/features/forecast/ModelComparison.tsx` | Rótulo `"Mediana"` ficava centralizado estaticamente na barra de divergência min–max, gerando ambiguidade quando a mediana se aproximava de um extremo. | Alinhamento dinâmico do rótulo ao marcador vertical da mediana. |
| **ACH-02** | 01 | Baixa (UI) | `src/components/AppHeader.tsx`, `src/styles/global.css` | Cabeçalho desktop (`1440px`) quebrava em mais de uma linha. | Compactação do layout desktop (`>= 1024px`) para 1 única linha; `.header-meta-strip` restrita a telas menores. |
| **ACH-03** | 01 | Baixa (A11y) | `src/features/forecast/HourlyTimeline.tsx` | `aria-label` das barras interativas gerava ambiguidade em buscas por `"Temperatura"` no modo chuva. | `aria-label` dinâmico por modo (`rain` cita volume/chance; `temperature` cita apenas temperatura). |
| **ACH-04** | 02 | Média (Segurança) | `src/buri_tempo/api.py:332` | Checagem de path traversal em `_handle_static` usava `str(candidate).startswith(str(root))`, vulnerável a diretórios irmãos com mesmo prefixo (ex.: `dist-outro`). | Substituído por `candidate.is_relative_to(root)`. |
| **ACH-05** | 02 | Alta (Lógica) | `src/buri_tempo/storage.py`, `src/buri_tempo/collector.py` | 11 testes falhavam com `lease_lost` / `skipped_locked` porque a validação de expiração do lease comparava `clock` injetado nos testes com `utc_now()` real do sistema. | `save_product_snapshot` passou a receber `now_utc` explícito e o coletor passou a usar consistentemente o `self.clock()` injetado. |
| **ACH-06** | 02 | Média (Testes Windows) | `tests/backend/test_etapa_02.py` | `PermissionError: [WinError 32]` no `tearDown` ao limpar `logs\buri_tempo.log` ainda aberto pelo `FileHandler`. | Fechamento e remoção explícita dos handlers do logger `buri_tempo` antes de `tmpdir.cleanup()`. |
| **ACH-07** | 03 | Baixa (A11y) | `src/features/archive/ArchiveExplorer.tsx:509-513` | Subseções combinavam `role="tab"`, `aria-selected` e `aria-pressed` no mesmo botão (fora do padrão WAI-ARIA). | Removido `aria-pressed` e adicionada regra `.chip[aria-selected='true']` em `src/styles/global.css`. |
| **ACH-08** | 05 | Média (Cálculo) | `src/buri_tempo/verification.py:93` | Heurística `fv / 100.0 if fv > 1.0 else fv` no **Brier Score** tratava **`1%` (`fv == 1.0`)** como **`100%` (`1.0`)**. | Escala explicitada via `probability_unit="%"` (`fv / 100.0` sempre que em `%`), com teste de regressão para `1%` (`Brier = 0.0001`). |
| **ACH-09** | 06 | Baixa (UX) | `src/features/ml/MlPanel.tsx:388-411` | `<select>` de candidato permitia escolher `ridge_residual`/`convex_blend` com `precipitation_probability` ou `logistic_l2` com `temperature_2m`, causando erro `422` evitável. | Filtro dinâmico das opções por `expVariable` com reset para `'auto'`. |
| **ACH-10** | 07 | Média (Lógica) | `src/buri_tempo/remote.py` | Empate na função `estimate_translation_shift` durante validação dos testes da Etapa 07. | Critério de desempate corrigido no backend (51/51 testes aprovados na rodada seguinte). |
| **ACH-11** | 01–09 | Baixa (Consistência) | Testes e migrações aditivas | Verificação de compatibilidade entre migrações sucessivas `v1` → `v8` à medida que novas tabelas foram adicionadas. | Asserções de migração atualizadas e validadas em sequência (`v1`–`v8` aplicadas no banco real `data/buri_tempo.db`). |

## 2. Limitações Remanescentes Conhecidas

1. **Coleta real depende do computador ligado e acesso à internet:** sem sessão contínua ou servidor sempre ligado, o arquivo `prospective_live` acumula lacunas reais.
2. **Amostra insuficiente para verificação conclusiva, IA local e skill sazonal:** o volume real coletado até o momento é insuficiente para ranking estatístico, ativação real de modelos ML (`ml_models` permanecem inelegíveis / sem promoção) e `RPSS` sazonal.
3. **Web Push em celulares físicos exige HTTPS:** o ambiente atual opera localmente em `http://127.0.0.1:8000` com `ALERT_TRANSPORT="dry_run"` e `PUSH_ENABLED=false`.
4. **Acesso automatizado a dados brutos de radar e estações públicas:** SP Águas, Cemaden, ANA HidroWeb e IPMet/UNESP não têm API aberta/numérica confirmada e gratuita integrada para coleta automática em tempo real; o sistema expõe adaptadores/importadores honestos com status explícito.
5. **Matriz de testes completa dos 416 IDs da especificação:** a Etapa 10 original lista `416` cenários (`356` das Etapas 01–09 + `60` novos). A suíte automatizada implementada cobre **20 testes Vitest + 55+ testes `unittest`** (cobrindo os núcleos de lógica, contratos, segurança, regressão e integração), mas não executa ainda todos os 416 IDs individuais nem inclui suíte Playwright E2E/testes em dispositivos móveis físicos.
6. **Contratos de referência e `.env`:** `Buri_Tempo_Comandos_Codex.txt` contém *prompts* para o Codex (diferente do `COMANDOS_BURI_TEMPO.txt` operacional da Etapa 10). Os testes `npm run test:live` e `playwright` não fazem parte do pipeline offline padrão.
