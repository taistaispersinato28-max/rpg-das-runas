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
- runas A, D, H e M;
- 150 criaturas, 50 chefes e 50 relíquias;
- 15 habilidades e 20 equipamentos por classe;
- mercador demonstrativo por classe;
- música MP3/WAV e cenário GIF/PNG locais.

O tutorial é pré-calculado. Trocas inválidas não gastam turno nem causam contra-ataque; trocas válidas avançam pela formação seguinte. A navegação não conserva moedas, XP, inventário ou progresso entre páginas.
