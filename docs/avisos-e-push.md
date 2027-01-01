# Buri Tempo — Avisos e Web Push (Etapa 08)

Por padrão, **`ALERT_TRANSPORT=dry_run`** e **`PUSH_ENABLED=false`**. Nenhum Web Push real é enviado externamente, e nenhum token/endpoint completo ou chave VAPID privada é exposto em logs ou API.

Cada coleta (`collect`) avalia as regras e reúne os avisos novos em uma **notificação local do Windows**. Nada sai do computador. O botão da aba **Avisos** continua apenas simulando: um aviso criado por ele não é notificado depois.

- Regras padrão semeadas: chuva forte, chuva muito intensa, rajada forte, calor elevado, frio acentuado e `climate_bulletin`.
- Avalia somente horários futuros, até 24 h à frente. O boletim climático não é tratado como limiar horário.
- Publicação com mais de 6 h não gera avisos; o ponto é devolvido em `stalePointIds` e a tela informa o motivo.
- O intervalo mínimo de cada regra (`cooldown_minutes`) é respeitado; repetições contam como deduplicadas. Um evento silenciado à noite é entregue na primeira coleta depois do silêncio, se ainda estiver previsto.
- Deduplicação por chave lógica `ponto|regra|hora_utc`.
- Horário de silêncio (`America/Sao_Paulo`, padrão `22:00`–`07:00`) suprime notificações não críticas.
- Web Push em celular requer **HTTPS** quando habilitado em implantação futura.
