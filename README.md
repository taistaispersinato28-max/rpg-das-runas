# RPG das Runas

RPG textual Match-3 sem JavaScript no navegador. O projeto gera HTML estático, links e âncoras que podem ser publicados pelo GitHub Pages.

## Publicar

1. Envie todos os arquivos para a raiz de um repositório GitHub.
2. Use a branch `main`.
3. Em **Settings > Pages**, escolha **GitHub Actions** como fonte.
4. O fluxo `.github/workflows/deploy.yml` executa `python gerar.py`, `python verificar.py` e publica `_site`.

## Testar localmente

```bash
python gerar.py
python verificar.py
```

O conteúdo publicado não usa JavaScript, cookies, armazenamento local ou recursos externos.

## Conteúdo

- 50 classes;
- 5.110 batalhas correspondentes às distribuições iniciais legais;
- tabuleiro tutorial 4×4;
- runas A, D, V e M;
- 150 criaturas, 50 chefes e 50 relíquias;
- 15 habilidades e 20 equipamentos por classe;
- mercador demonstrativo por classe;
- música MP3/WAV e cenário GIF/PNG locais.

O tutorial é pré-calculado e mostra um tabuleiro por página. Selecione uma peça e depois uma direção adjacente; trocas inválidas não gastam turno nem causam contra-ataque. Cada estágio tem uma troca vencedora pré-calculada. Depois de carregar 100% de mana, é necessário escolher **USAR GOLPE DE MANA** para vencer. A navegação não conserva moedas, XP, inventário ou progresso entre páginas.

A trilha está disponível na página `musica.html` em um player nativo com repetição contínua. O áudio só começa quando o jogador aciona o controle e para ao navegar para outra página.

A runa `★` continua planejada e não é usada no combate ativo desta edição.
