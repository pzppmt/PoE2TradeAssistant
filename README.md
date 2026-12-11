# PoE2 Trade Alert

Alerta de itens baratos no trade do Path of Exile 2. **Só avisa — nunca compra nada.**

Cada busca abre a página real do trade2 num navegador embutido e liga o Live Search do
próprio site. O app observa os itens novos, filtra pelo seu preço máximo e avisa com som,
notificação e uma linha na lista. Para comprar, o botão **Abrir** (ou o atalho global)
abre a busca no seu navegador normal.

## Primeiro uso

1. Extraia o zip e abra `PoE2TradeAlert.exe`.
   O Windows pode mostrar "O Windows protegeu o computador": clique em
   **Mais informações → Executar assim mesmo** (o app não tem assinatura paga).
2. **Entrar na conta** → faça login com uma **conta secundária sua**.
   O login fica salvo só no seu computador.
3. Digite a liga exatamente como aparece no site e clique em **Aplicar**.
4. **+ Nova busca** → cole o link da busca do trade2, defina o preço máximo
   (Divine, Exalted ou Chaos) e o som.

## No dia a dia

| O quê | Como funciona |
|---|---|
| Status da busca | verde = ao vivo · amarelo = conectando · laranja = o live caiu e o app está religando · vermelho = faça login |
| Abrir para comprar | botão **Abrir**, clique na notificação ou o atalho global (padrão F9, funciona com o jogo em foco) |
| Cotação | "auto (poe.ninja)" atualiza a cada 30 min; desmarque para digitar a sua |
| Preço máximo | em qualquer moeda; o app converte os anúncios pela cotação. Preço que não dá para converter ainda avisa, marcado com (?) |
| Ofertão | item abaixo de X% do seu máximo vem com ★, linha dourada e som especial |
| Pausar avisos | silencia tudo, mas continua anotando os alertas na lista |
| Histórico | todo alerta vai para `historico.csv` (abre no Excel) |
| Diagnóstico | se os alertas não chegarem, gera um arquivo para mandar ao desenvolvedor |

## Privacidade

Login, configurações e histórico ficam em `%APPDATA%\PoE2TradeAlert`, separados por usuário
do Windows. Nada disso vai junto com o `.exe` nem para o repositório.

## Para desenvolver

- Rodar do código: `instalar_e_rodar.bat`
- Gerar o `.exe` e o zip para distribuir: `gerar_exe.bat`
- No GitHub: criar uma tag `v1.0.0` gera o zip automaticamente em **Releases**.
