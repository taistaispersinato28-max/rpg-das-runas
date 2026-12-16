#!/usr/bin/env python3
"""Gerador estático do RPG das Runas."""
from __future__ import annotations

from html import escape
from pathlib import Path
import shutil
import re

import game_data
import game_rules

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "_site"

POINTS_6 = {"Agricultor", "Herbalista", "Coletor", "Pastor", "Comerciante", "Lenhador"}
POINTS_4 = {"Caçador", "Guerreiro", "Escudeiro", "Arqueiro", "Lanceiro", "Espadachim",
            "Duelista", "Guardião", "Cavaleiro", "Bárbaro", "Monge", "Druida", "Vigia", "Paladino"}
POINTS_3 = {"Mago", "Clérigo", "Bardo", "Xamã", "Alquimista", "Ilusionista", "Runista",
            "Oráculo", "Assassino", "Sábio"}


def slug(text: str) -> str:
    text = text.lower()
    for old, new in (("á", "a"), ("à", "a"), ("ã", "a"), ("â", "a"), ("é", "e"),
                     ("ê", "e"), ("í", "i"), ("ó", "o"), ("ô", "o"), ("õ", "o"),
                     ("ú", "u"), ("ç", "c")):
        text = text.replace(old, new)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def class_points(name: str) -> int:
    if name in POINTS_6:
        return 6
    if name in POINTS_4:
        return 4
    if name in POINTS_3:
        return 3
    return 5


def class_skill_name(index: int) -> str:
    name = game_data.CLASSES[index][0]
    roots = {
        "Agricultor": ("Raízes Fortes", "Colheita Vital", "Espinhos Defensivos", "Semente Explosiva"),
        "Marceneiro": ("Estrutura Reforçada", "Armadilha Mecânica", "Madeira Resistente", "Construção Protetora"),
        "Guerreiro": ("Golpe Poderoso", "Defesa de Aço", "Contra-ataque", "Fúria de Batalha"),
        "Mago": ("Explosão Arcana", "Barreira Mística", "Energia Concentrada", "Chama Rúnica"),
        "Caçador": ("Tiro Guarnecido", "Rastro Silencioso", "Flecha de Espinhos", "Emboscada"),
    }
    if name in roots:
        prefix = roots[name]
    else:
        prefix = (
            f"Técnica de {name}",
            f"Preparação de {name}",
            f"Fortaleza de {name}",
            f"Perícia de {name}",
        )
    skill_templates = game_data.SKILL_TEMPLATES
    template = skill_templates[index % len(skill_templates)][0]
    suffix = prefix[index % len(prefix)]
    if index == 0:
        return prefix[0]
    return suffix if index % 3 == 0 else template


def dist_filename(distribution) -> str:
    return "d-" + "-".join(str(x) for x in distribution) + ".html"


def page(title: str, body: str, css: str = "") -> str:
    extra_css = css or """
*{box-sizing:border-box}
body{background:#0d1420;color:#efe7c8;font-family:Georgia,"Times New Roman",serif;margin:0 auto;max-width:760px;padding:12px;line-height:1.35}
a{color:#84d8cb}a:visited{color:#c4a8df}
a:focus,a:hover{color:#fff3a6}table{border-collapse:collapse;width:100%}
th,td{border:1px solid #697386;padding:7px;text-align:center}pre{overflow-wrap:anywhere;white-space:pre-wrap;margin:8px 0}
hr{border:0;border-top:1px solid #697386}.tabuleiro{table-layout:fixed}.tabuleiro td{font-size:1.55em;width:25%;height:54px;padding:2px}
.tabuleiro a{display:block;padding:12px 0;text-decoration:none;font-weight:bold}.essencial{background:#192430;border:1px solid #697386;padding:10px;margin:10px 0}
.menu{display:block;border:1px solid #697386;border-radius:4px;padding:10px;margin:7px 0;text-align:center;font-weight:bold;text-decoration:none}
.direcoes{border:1px solid #697386;padding:8px;margin:8px 0;text-align:center}.direcoes a{display:inline-block;min-width:70px;padding:9px 5px;margin:3px;border:1px solid #697386;text-decoration:none}
@media(max-width:420px){body{padding:8px}.tabuleiro td{height:48px}.tabuleiro a{padding:10px 0}.direcoes a{min-width:62px}}
"""
    return (
        '<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n'
        '<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{escape(title)} — RPG das Runas</title>\n'
        f'<style>{extra_css}</style>\n</head>\n<body>\n'
        f'{body}\n</body>\n</html>\n'
    )


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def reset_site() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    assets = SITE / "assets"
    assets.mkdir()
    for source in (ROOT / "assets").glob("*"):
        shutil.copy2(source, assets / source.name)


def ascii_player(index: int, name: str) -> str:
    symbol = game_data.CLASSES[index][4]
    faction = game_data.CLASSES[index][5]
    patterns = (
        f"    O\n   /|\\\\\n   / \\  {symbol}",
        f"    {symbol}\n   /O\\\\\n   /|\\\\\n  _/ \\_",
        f"   /{symbol}\\\\\n    O\n   /|\\\\\n   / \\",
        f"  [{symbol}]\n   /O\\\\\n  <| |>\n   / \\",
        f"    O\n  --|--  {symbol}\n   /|\\\\\n   / \\",
    )
    art = patterns[index % len(patterns)]
    if faction == "M":
        art = f"    {symbol}\n    ^\n   /O\\\\\n   /|\\\\\n   / \\"
    elif faction == "P":
        art = f"  [{symbol}]\n    O\n   /|\\\\\n  / _ \\"
    elif faction == "N":
        art = f"    O\n   /{symbol}\\\\\n   /|\\\\\n  /| |\\\\"
    return f"<pre>{art}\n   {escape(name)}</pre>"


def _gear_mark(index: int) -> str:
    marks = ("#", "+", "◆", "⚙")
    return marks[index % len(marks)]


def ascii_enemy(index: int, name: str) -> str:
    boss = index >= 150
    if boss:
        art = "  /\\\\_/\\\\\n <{oo}> \n  /|##|\\\\\n _/    \\_"
    else:
        variants = (
            "   /\\_/\\\\\n  ( o.o )\n   /| |\\\\\n  /  |  \\\\",
            "  .-~~~-.\\n (  {x}  )\\n  /|\\\\/|\\\\\n  /  \\\\",
            "   /vv\\\\\n  <(  )>\n   /||\\\\\n  /  \\\\",
        )
        art = variants[index % len(variants)].replace("{x}", "O")
    return f"<pre>{art}\n   {escape(name)}</pre>"


def build_index() -> None:
    body = """
<h1 style="text-align:center">RPG DAS RUNAS</h1>
<p style="text-align:center"><img src="assets/acampamento.gif" width="120" height="160" alt="Acampamento à luz da fogueira"></p>
<pre>
       O
      /|\\
      / \\  JORNADA
</pre>
<p><a class="menu" href="classes.html">JOGAR</a></p>
<p><a class="menu" href="configuracoes.html">CONFIGURAÇÕES / MÚSICA</a>
<a class="menu" href="regras.html">REGRAS OFICIAIS</a>
<a class="menu" href="criaturas.html">BESTIÁRIO</a>
<a class="menu" href="reliquias.html">RELÍQUIAS</a>
<a class="menu" href="mercador.html">MERCADOR</a></p>
<p>Um RPG Match-3 sem JavaScript. A interação acontece por páginas e links.</p>
"""
    write(SITE / "index.html", page("RPG das Runas", body))
    shutil.copy2(ROOT / "README.md", SITE / "README.html") if (ROOT / "README.md").exists() else None


def build_auxiliary() -> None:
    write(SITE / "configuracoes.html", page("Configurações", """
<h1>Configurações</h1>
<p><a href="index.html">← Menu principal</a></p>
<h2>Música</h2>
<p>Use o controle do navegador para tocar ou pausar a trilha original.</p>
<p><audio controls preload="none"><source src="assets/tema-rpg.mp3" type="audio/mpeg"><source src="assets/tema-rpg.wav" type="audio/wav">Player de áudio não suportado.</audio></p>
<p><a href="assets/tema-rpg.mp3">Abrir MP3</a> | <a href="assets/tema-rpg.wav">Abrir WAV</a></p>
<p>Sem JavaScript, o som não pode continuar ligado automaticamente entre páginas.</p>
"""))

    write(SITE / "regras.html", page("Regras oficiais", """
<h1>Regras oficiais — RPG das Runas</h1>
<p><a href="index.html">← Menu principal</a> | <a href="classes.html">Escolher classe</a></p>
<h2>1. Criação e atributos</h2>
<p>O nome do personagem é o nome da classe. Distribua todos os pontos iniciais antes de começar. FOR aumenta dano; AGI reduz contra-ataques; VIG aumenta HP e escudo; INT aumenta dano mágico; ESP aumenta cura.</p>
<h2>2. Fórmulas exatas</h2>
<ul>
<li>HP máximo = 12 + (2 × VIG).</li>
<li>Poder da arma inicial = 1 + (FOR-base // 4).</li>
<li>Dano A = 2 + (FOR // 4) + poder da arma.</li>
<li>Escudo D = 2 + (VIG // 3).</li>
<li>Cura H = 2 + (ESP // 3).</li>
<li>Mana M = +34 pontos por trio, limitada a 100%.</li>
<li>Golpe de Mana = dano A + 1 + (INT // 5).</li>
<li>Dano bruto = máximo entre 1 e (ataque inimigo − AGI // 7).</li>
</ul>
<h2>3. Tabuleiro Match-3</h2>
<p>O tabuleiro 4×4 contém A, D, H e M. Selecione uma peça e uma direção adjacente: CIMA, BAIXO, ESQUERDA ou DIREITA. A troca só é válida se criar uma linha horizontal ou vertical com pelo menos três runas iguais. Troca inválida não consome turno nem causa contra-ataque.</p>
<h2>4. Ordem de resolução</h2>
<ol><li>Trocar duas peças vizinhas.</li><li>Verificar combinações horizontais e verticais.</li><li>Aplicar D, H, M e A, nesta ordem.</li><li>Inimigo contra-ataca se continuar vivo.</li><li>Se jogador e inimigo chegam a zero, o jogador perde.</li></ol>
<h2>5. Tutorial e limites</h2>
<p>As seis formações são A, D, H, M, M e M. Ao atingir 100% de mana, o golpe especial pode derrotar o inimigo. Somente Golpe de Mana está ativo nesta edição; habilidades, mercador, inventário e bestiário são catálogos pré-calculados. HTML estático não conserva progresso nem sorteia em tempo real.</p>
"""))


def build_catalogs() -> None:
    body = "<h1>Bestiário</h1><p><a href=\"index.html\">← Menu principal</a></p><h2>Criaturas</h2>"
    for i, name in enumerate(game_data.CREATURES, 1):
        region = game_data.REGIONS[(i - 1) % len(game_data.REGIONS)]
        body += f"<p><b>{i:03}. {escape(name)}</b><br>{ascii_enemy(i, name)}Região: {escape(region)}; ataque ≈ {2 + i % 6}; força de referência.</p>"
    body += "<h2>Chefes</h2>"
    for i, name in enumerate(game_data.BOSSES, 1):
        region = game_data.REGIONS[(i - 1) % len(game_data.REGIONS)]
        body += f"<p><b>{i:02}. {escape(name)}</b><br>{ascii_enemy(151 + i, name)}Região: {escape(region)}; chefe de marco de dificuldade.</p>"
    write(SITE / "criaturas.html", page("Bestiário", body))

    body = "<h1>Relíquias especiais</h1><p><a href=\"index.html\">← Menu principal</a></p><p>Universal: qualquer classe pode possuir uma relíquia equipada.</p>"
    for i, name in enumerate(game_data.RELICS, 1):
        effect = ("reduz em 1 o próximo dano recebido" if i % 6 == 0 else
                  f"aumenta {('FOR','AGI','VIG','INT','ESP')[(i-1)%5]} em 1 ponto")
        body += f"<p><b>{i:02}. {escape(name)}</b><br>Efeito previsto: {effect}.<br>Tipo: universal.</p>"
    write(SITE / "reliquias.html", page("Relíquias", body))


def build_classes_and_fiches() -> None:
    (SITE / "classes").mkdir(exist_ok=True)
    body = "<h1>Escolha sua classe</h1><p><a href=\"index.html\">← Menu principal</a></p><hr>"
    for index, (name, description, weapon, base, symbol, faction) in enumerate(game_data.CLASSES):
        points = class_points(name)
        name_slug = slug(name)
        body += f"<p><b>{escape(name)}</b> — {escape(description)}<br>{ascii_player(index, name)}Arma: {escape(weapon)} | Pontos iniciais: {points}<br><a href=\"classes/{name_slug}.html\">Selecionar {escape(name)}</a></p>"
    write(SITE / "classes.html", page("Escolha de classe", body))

    battle_count = 0
    for index, (name, description, weapon, base, symbol, faction) in enumerate(game_data.CLASSES):
        name_slug = slug(name)
        points = class_points(name)
        exact = game_rules.exact_allocations(points)
        battle_count += len(exact)
        initial_dist = [0, 0, 0, 0, 0]
        skill_name = class_skill_name(index)
        confirm_body = f"""
<h1>Classe selecionada: {escape(name)}</h1>
<p><a href="../classes.html">← Outra classe</a></p>
{ascii_player(index, name)}
<div class="essencial">
<p><b>{escape(description)}</b></p>
<p><b>Pontos iniciais:</b> {points}<br><b>Equipamento inicial:</b> {escape(weapon)}<br><b>Habilidade inicial:</b> {escape(skill_name)}</p>
</div>
<p><b>A classe está definida para esta aventura.</b><br>Ela não poderá ser trocada depois desta confirmação.</p>
<p><a class="menu" href="../fichas/{name_slug}/d-0-0-0-0-0.html">CONFIRMAR CLASSE</a></p>
"""
        write(SITE / "classes" / f"{name_slug}.html", page(name, confirm_body))

        for dist in game_rules.allocations(points):
            used = sum(dist)
            values = game_rules.calculate_stats(base, dist)
            stats = values["stats"]
            stat_names = ("FOR", "AGI", "VIG", "INT", "ESP")
            dist_body = f"""
<h1>{escape(name)}</h1>
<p><a href="../../classes.html">← Escolher outra classe</a></p>
{ascii_player(index, name)}
<p>{escape(description)}</p>
<div class="essencial">
<p><b>Pontos livres:</b> {points - used} de {points}<br>
<b>Arma:</b> {escape(weapon)} | Poder: {values['weapon_power']}</p>
<table><tr><th>Atributo</th><th>Base</th><th>Total</th><th>Livres</th></tr>
"""
            for i, stat_name in enumerate(stat_names):
                dist_body += f"<tr><td>{stat_name}</td><td>{base[i]}</td><td>{stats[i]}</td><td>"
                targets_plus = list(dist)
                targets_minus = list(dist)
                if used < points:
                    targets_plus[i] += 1
                    dist_body += f"<a href=\"d-{targets_plus[0]}-{targets_plus[1]}-{targets_plus[2]}-{targets_plus[3]}-{targets_plus[4]}.html\">+</a> "
                if dist[i] > 0:
                    targets_minus[i] -= 1
                    dist_body += f"<a href=\"d-{targets_minus[0]}-{targets_minus[1]}-{targets_minus[2]}-{targets_minus[3]}-{targets_minus[4]}.html\">−</a>"
                dist_body += "</td></tr>"
            dist_body += "</table></div>"
            dist_body += f"<p>HP máximo: {values['hp_max']} | Ataque: {values['attack']} | Escudo: {values['shield_power']} | Cura: {values['healing']} | Golpe de Mana: {values['special_damage']}</p>"
            if used == points:
                dist_body += f'<p><b><a href="../../batalhas/{name_slug}/{dist_filename(dist)}">COMEÇAR A AVENTURA</a></b></p>'
            dist_body += f'<p><a href="../../inventarios/{name_slug}.html">Inventário da classe</a> | <a href="../../mercadores/{name_slug}.html">Mercador da classe</a></p>'
            write(SITE / "fichas" / name_slug / dist_filename(dist), page(name, dist_body))

        build_inventory(index)
        build_merchant(index)
        build_battles(index)

    return battle_count


def build_inventory(index: int) -> None:
    name, description, weapon, base, symbol, faction = game_data.CLASSES[index]
    name_slug = slug(name)
    body = f"<h1>Inventário — {escape(name)}</h1><p><a href=\"../fichas/{name_slug}/d-{game_rules.stat_anchor([0,0,0,0,0])[3:] if False else '0-0-0-0-0'}.html\">← Voltar à ficha</a></p>"
    body += f"{ascii_player(index, name)}<h2>Arma inicial</h2><p><b>{escape(weapon)}</b><br>Equipada nesta demonstração.</p><h2>Armas da própria classe</h2>"
    for i, quality in enumerate(game_data.WEAPON_QUALITIES, 1):
        item = f"{weapon} {quality}"
        body += f"<p><b>{escape(item)}</b><br>Nível de qualidade {i}: demonstração de troca. Na batalha pré-gerada continua valendo a arma inicial.</p>"
    body += "<h2>Relíquia especial</h2><p>Nenhuma equipada nesta demonstração. A próxima relíquia substitui a anterior no único espaço especial.</p>"
    write(SITE / "inventarios" / f"{name_slug}.html", page("Inventário", body))


def build_merchant(index: int) -> None:
    name, description, weapon, base, symbol, faction = game_data.CLASSES[index]
    name_slug = slug(name)
    body = f"<h1>Mercador — {escape(name)}</h1><p><a href=\"../fichas/{name_slug}/d-0-0-0-0-0.html\">← Voltar à ficha</a></p><pre>     O\n    /|\\\n    / \\   [ MERCADOR ]</pre><p>Oferta demonstrativa por classe. Nenhuma compra é persistida.</p>"
    for i in range(4):
        if i < 2:
            relic_index = (index * 4 + i) % len(game_data.RELICS)
            item = game_data.RELICS[relic_index]
            kind = "Relíquia universal"
            price = 15 + i * 5
        else:
            class_index = (index + i * 7) % len(game_data.CLASSES)
            other_name = game_data.CLASSES[class_index][0]
            other_weapon = game_data.CLASSES[class_index][2]
            item = other_weapon
            kind = f"Arma da classe {other_name}"
            price = 25 + i * 10
        body += f"<p><b>Oferta {i+1}: {escape(item)}</b><br>{escape(kind)} | Preço: {price} moedas<br>Estado: demonstração, sem alteração de saldo.</p>"
    write(SITE / "mercadores" / f"{name_slug}.html", page("Mercador", body))


def build_battles(index: int) -> None:
    name, description, weapon, base, symbol, faction = game_data.CLASSES[index]
    name_slug = slug(name)
    for dist in game_rules.exact_allocations(class_points(name)):
        simulation = game_rules.simulate_tutorial(base, dist, index)
        values = simulation["values"]
        body = f"""
<h1>Combate — {escape(name)}</h1>
<p><a href="../../fichas/{name_slug}/{dist_filename(dist)}">← Ficha</a> | <a href="../../classes.html">Escolher outra classe</a></p>
<div class="essencial">
<table><tr><th>Jogador</th><th>Inimigo</th></tr><tr><td>{escape(name)}<br>{values['hp_max']} HP máximo</td><td>Rato de Cinzas<br>{simulation['enemy_initial']} HP</td></tr></table>
</div>
<table><tr><td>{ascii_player(index, name)}<b>{escape(name)}</b></td><td>{ascii_enemy(index, "Rato de Cinzas")}<b>Rato de Cinzas</b></td></tr></table>
<p><b>Cenário:</b> Bosque próximo ao acampamento.<br><img src="../../assets/acampamento.png" width="120" height="160" alt="Acampamento estático na floresta">
</p>
"""
        enemy_hp = simulation["enemy_initial"]
        hp = values["hp_max"]
        shield = 0
        mana = 0
        for stage_index, rune in enumerate(game_rules.STAGE_RUNES, 1):
            seed = index * 100 + stage_index
            board, left, right, matched, swapped = game_rules.make_board(rune, seed)
            state = simulation["states"][stage_index - 1]
            body += f'<h2 id="stage-{stage_index}">Formação {stage_index} — runa {rune}</h2>'
            body += '<table class="tabuleiro"><tbody>'
            for row in range(4):
                body += "<tr>"
                for col in range(4):
                    pos = row * 4 + col
                    body += f'<td id="p{stage_index}-{pos}"><a href="#s{stage_index}-p{pos}">{board[pos]}</a></td>'
                body += "</tr>"
            body += "</tbody></table>"
            body += f"<p><b>Estado:</b> HP {state['hp']}/{state['hp_max']} | Escudo {state['shield']} | Mana {state['mana']}% | Inimigo {state['enemy_hp']}/{state['enemy_max']}</p>"
            body += f"<p>{escape(state['effect'])} O inimigo causa {state['enemy_damage']} HP (redução por escudo já aplicada).</p>"

            for pos in range(16):
                body += f'<p id="s{stage_index}-p{pos}"><b>Peça selecionada: {board[pos]} na casa {pos+1}</b><br>'
                row, col = divmod(pos, 4)
                dirs = []
                if row > 0:
                    dirs.append(("CIMA", pos - 4))
                if row < 3:
                    dirs.append(("BAIXO", pos + 4))
                if col > 0:
                    dirs.append(("ESQUERDA", pos - 1))
                if col < 3:
                    dirs.append(("DIREITA", pos + 1))
                body += '<span class="direcoes">'
                for direction, neighbor in dirs:
                    valid = (pos, neighbor) in ((left, right), (right, left))
                    if valid:
                        target = f"#stage-{stage_index+1}" if stage_index < 6 else "#golpe-final"
                    else:
                        target = f"#resultado-invalido-{stage_index}"
                    body += f'<a href="{target}">{direction}</a> '
                body += "</span>"
                body += "</p>"
            body += f'<p id="resultado-invalido-{stage_index}"><b>Troca inválida.</b> Não gasta turno; o inimigo não contra-ataca. <a href="#stage-{stage_index}">Voltar ao tabuleiro</a></p>'

            enemy_hp = state["enemy_hp"]
            hp = state["hp"]
            shield = state["shield"]
            mana = state["mana"]

        body += f"""
<h2 id="golpe-final">Golpe de Mana</h2>
<p><b>Dano especial:</b> {simulation['final_damage']} | Mana: 100%</p>
<p>HP final do jogador: {simulation['hp_after_tutorial']} / {values['hp_max']}<br>
HP final do inimigo: {simulation['enemy_after_skill']} / {simulation['enemy_initial']}<br>
Resultado: vitória.</p>
<h2>Nível 2</h2>
<p>Recompensa: 20 XP | Pontos de atributo ganhos: 2 | Habilidade disponível: Golpe de Mana.</p>
<p><a href="../../classes.html">Nova partida</a> | <a href="../../mercadores/{name_slug}.html">Mercador demonstrativo</a></p>
"""
        write(SITE / "batalhas" / name_slug / dist_filename(dist), page(f"Combate — {name}", body))


def build_merchant_index() -> None:
    body = "<h1>Mercador</h1><p><a href=\"index.html\">← Menu principal</a></p><p>Escolha a vitrine de uma classe.</p>"
    for name, description, weapon, base, symbol, faction in game_data.CLASSES:
        body += f'<p><a href="mercadores/{slug(name)}.html">{escape(name)}</a></p>'
    write(SITE / "mercador.html", page("Mercador", body))


def main() -> int:
    reset_site()
    for folder in ("fichas", "batalhas", "inventarios", "mercadores"):
        (SITE / folder).mkdir()
    build_index()
    build_auxiliary()
    build_catalogs()
    battle_count = build_classes_and_fiches()
    build_merchant_index()

    shutil.copy2(ROOT / "REGRAS_OFICIAIS.md", SITE / "REGRAS_OFICIAIS.txt") if (ROOT / "REGRAS_OFICIAIS.md").exists() else None
    shutil.copy2(ROOT / "RELATORIO_TESTES.txt", SITE / "RELATORIO_TESTES.txt") if (ROOT / "RELATORIO_TESTES.txt").exists() else None
    manifest = {
        "title": "RPG das Runas",
        "classes": len(game_data.CLASSES),
        "creatures": len(game_data.CREATURES),
        "bosses": len(game_data.BOSSES),
        "relics": len(game_data.RELICS),
        "skills_per_class": len(game_data.SKILL_TEMPLATES),
        "battles": battle_count,
    }
    import json
    write(SITE / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"Site gerado em {SITE}: {battle_count} batalhas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
