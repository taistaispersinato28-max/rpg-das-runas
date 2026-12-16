#!/usr/bin/env python3
"""Gerador estático do RPG das Runas."""
from __future__ import annotations

from html import escape
import os
from pathlib import Path
import shutil
import re
import unicodedata
from urllib.parse import urlsplit

import game_data
import game_rules

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "_site"
CSS_TEXT = """
*{box-sizing:border-box}
body{background:#0d1420;color:#efe7c8;font-family:Arial,Tahoma,sans-serif;margin:0 auto;max-width:760px;padding:8px;line-height:1.2}
a{color:#84d8cb}a:visited{color:#c4a8df}a:focus,a:hover{color:#fff3a6;outline:3px solid #fff3a6;outline-offset:1px}
h1{font-size:1.3em;margin:4px 0}h2{font-size:1.05em;margin:4px 0}p{margin:4px 0}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #697386;padding:7px;text-align:center}
pre{font-family:monospace;font-size:11px;line-height:1;white-space:pre;margin:3px 0}hr{border:0;border-top:1px solid #697386}
.tabuleiro{table-layout:fixed}.tabuleiro td{font-size:1.1em;width:25%;height:34px;padding:1px;vertical-align:top}
.tabuleiro input[type=radio]{display:block;width:13px;height:13px;margin:0 auto 1px}
.tabuleiro label{display:block;min-height:18px;line-height:1;cursor:pointer}
.tabuleiro input:focus+label,.tabuleiro input:checked+label{outline:3px solid #fff3a6;background:#30434d}
.direcoes{display:none;border:1px solid #697386;padding:0;margin:1px auto;text-align:center;width:100%}
.tabuleiro input[type=radio]:checked~.direcoes{display:block}
.directions-pad{width:54px;margin:0 auto}
.direction-row{height:27px;line-height:1;white-space:nowrap}
.direction-row a,.direction-row span{display:inline-block;height:27px;padding:4px 0;margin:0;border:1px solid #697386;vertical-align:top;line-height:17px;text-decoration:none}
.direction-row .direction-empty{border:0}
.vertical-row .direction-empty{width:15px}
.vertical-row .direction-control{width:24px}
.horizontal-row .direction-empty{width:8px}
.horizontal-row .direction-control{width:23px}
.direction-disabled{color:#7b8490;background:#202833;border-style:dashed}
.essencial{background:#192430;border:1px solid #697386;font-size:.9em;line-height:1.1;padding:4px;margin:3px 0}
.atores td{width:50%;padding:2px}
.legenda{font-size:.8em;margin:3px 0}
.cenario{width:40px;height:auto;vertical-align:middle}
.feedback{border:1px solid #84d8cb;padding:5px;margin:4px 0}
.feedback-invalid{display:none}
.feedback-invalid:target{display:block}
.menu{display:block;border:1px solid #697386;border-radius:4px;padding:10px;margin:7px 0;text-align:center;font-weight:bold;text-decoration:none}
"""

POINTS_6 = {"Agricultor", "Herbalista", "Coletor", "Pastor", "Comerciante", "Lenhador"}
POINTS_4 = {"Caçador", "Guerreiro", "Escudeiro", "Arqueiro", "Lanceiro", "Espadachim",
            "Duelista", "Guardião", "Cavaleiro", "Bárbaro", "Monge", "Druida", "Vigia", "Paladino"}
POINTS_3 = {"Mago", "Clérigo", "Bardo", "Xamã", "Alquimista", "Ilusionista", "Runista",
            "Oráculo", "Assassino", "Sábio"}
DIRECTION_MARKS = {"up": "^", "down": "v", "left": "&lt;", "right": "&gt;"}
DIRECTION_NAMES = {"up": "cima", "down": "baixo", "left": "esquerda", "right": "direita"}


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


def page(
    title: str,
    body: str,
    css: str = "",
    css_href: str | None = None,
    favicon_href: str = "assets/favicon.svg",
) -> str:
    extra_css = css or CSS_TEXT
    style_tag = f'<link rel="stylesheet" href="{escape(css_href)}">\n' if css_href else f'<style>{extra_css}</style>\n'
    return (
        '<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n'
        '<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{escape(title)} — RPG das Runas</title>\n'
        f'<link rel="icon" href="{escape(favicon_href)}" type="image/svg+xml">\n'
        f'{style_tag}'
        '</head>\n<body>\n'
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
    (assets / "game.css").write_text(CSS_TEXT, encoding="utf-8")
    (assets / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="5" fill="#0d1420"/>'
        '<path d="M16 4 25 12 16 28 7 12Z" fill="none" stroke="#84d8cb" stroke-width="2"/>'
        '<path d="M10 12h12M16 7v16" stroke="#efe7c8" stroke-width="2"/></svg>',
        encoding="utf-8",
    )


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
    marks = ("#", "+", "*", "@")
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


def battle_player_art(index: int) -> str:
    """Return a compact, class-specific ASCII portrait for the dynamic battle."""
    if not 0 <= index < len(game_data.CLASSES):
        raise ValueError("Classe inválida.")
    class_name, weapon_name, marker = (
        game_data.CLASSES[index][0],
        game_data.CLASSES[index][2].casefold(),
        game_data.CLASSES[index][4],
    )
    weapon = weapon_name
    if any(word in weapon for word in ("enxada", "foice", "raiz")):
        prop = "/"
    elif any(word in weapon for word in ("machado", "martelo", "malho", "picareta")):
        prop = "+"
    elif any(word in weapon for word in ("arco", "rapieira", "espada", "adaga", "sabre")):
        prop = "="
    elif any(word in weapon for word in ("lanca", "lança", "tridente")):
        prop = "|"
    elif any(word in weapon for word in ("cajado", "bastao", "bastão", "bastões")):
        prop = "*"
    elif any(word in weapon for word in ("escudo", "maça", "maca")):
        prop = "#"
    elif any(word in weapon for word in ("agulha", "chicote", "leque")):
        prop = "~"
    elif any(word in weapon for word in ("chave", "cinzel", "ferramenta")):
        prop = "T"
    elif any(word in weapon for word in ("alaude", "alaúde", "balanca", "balança", "bússola", "bussola")):
        prop = "Y"
    else:
        prop = "!"
    poses = (
        "  O{p}\n /| [{n}]\n / \\",
        "\\O{p}\n |\\ [{n}]\n / \\",
        " O/{p}\n /| [{n}]\n / \\",
        "\\O/{p}\n  | [{n}]\n / \\",
        " [O]{p}\n <|> [{n}]\n / \\",
        "  O{p}\n _|> [{n}]\n / \\",
        " \\O{p}\n  |\\ [{n}]\n _/ \\",
        "  O{p}\n /|) [{n}]\n / \\",
        "  O{p}\n /|\\ [{n}]\n //\\\\",
        "  O{p}\n /|\\ [{n}]\n /_\\\\",
    )
    featured_poses = {"Agricultor": 0, "Marceneiro": 1, "Guerreiro": 2, "Mago": 3}
    pose_index = featured_poses.get(class_name, index % len(poses))
    return poses[pose_index].format(p=prop, n=f"{marker}{index + 1:02d}")


def battle_enemy_art(index: int, name: str) -> str:
    """Return a compact ASCII portrait chosen from the enemy's catalog name."""
    if not 0 <= index < len(game_data.DYNAMIC_ENCOUNTERS):
        raise ValueError("Inimigo inválido.")
    normalized = unicodedata.normalize("NFKD", name.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    kinds = (
        ("bird", ("ave", "abutre", "corvo", "harpia", "passaro", "pássaro", "grifo", "fenix", "fênix", "roc", "mariposa", "gargula")),
        ("elemental", ("elemental",)),
        ("serpent", ("cobra", "serpe", "serpente", "hidra", "basilisco")),
        ("aquatic", ("peixe", "arraia", "lula", "polvo", "piranha", "caranguejo", "crocodilo", "leviata", "leviatã", "baleia", "caracol", "lesma", "lodo")),
        ("insect", ("besouro", "vespa", "escaravelho", "aranha", "centopeia", "escorpiao", "escorpião", "praga")),
        ("construct", ("golem", "colosso", "automato", "autômato", "boneco", "marionete", "cavaleiro", "guardiao", "guardião", "ferreiro", "titã", "tita", "mimico")),
        ("spirit", ("fantasma", "espectro", "sombra", "vulto", "espectral", "vazio", "oco", "sem rosto", "fada", "mascara")),
        ("plant", ("raiz", "vinha", "arvore", "árvore", "fungo", "druida", "espinho")),
        ("beast", ("rato", "lobo", "hiena", "cao", "cão", "sapo", "rã", "urso", "cervo",
                   "rinoceronte", "touro", "bode", "lagarto", "fera", "minotauro", "troll")),
        ("humanoid", ("orc", "goblin", "caçador", "cacador", "rei", "rainha", "mago", "bruxa", "general", "imperador", "senhor")),
    )
    def fold_ascii(value):
        value = unicodedata.normalize("NFKD", value.casefold())
        return "".join(char for char in value if not unicodedata.combining(char))

    normalized_words = set(re.findall(r"[a-z0-9]+", normalized))
    kind = next(
        (
            candidate for candidate, words in kinds
            if any(
                (fold_ascii(word) in normalized if " " in word
                 else fold_ascii(word) in normalized_words)
                for word in words
            )
        ),
        "beast",
    )
    boss = game_data.DYNAMIC_ENCOUNTERS[index]["is_boss"]
    tag = f"{'B' if boss else 'C'}{index + 1:03d}"
    portraits = {
        "beast": f"  /\\_/\\\n (o.o )\n /|{tag}|\\",
        "bird": f"  /\\_v_/\\\n ( o.o )\n  /{tag}\\",
        "elemental": f"  .-*-.\n ( {tag} )\n  ~*~",
        "serpent": f"   /~~~\\\n  (o   o)\n  /=={tag}=>",
        "aquatic": f"  .-<o>-. \n / (___) \\\n   {tag}",
        "insect": f" \\_\\^/_/\n  (o o)\n /{tag}\\",
        "construct": f"  +----+\n  |O{tag}|\n  /|__|\\",
        "spirit": f"  .----.\n ( o  o )\n  ~{tag}~",
        "plant": f"  /\\|/\\\n ( o_o )\n  /{tag}\\",
        "humanoid": f"   {tag}\n  /(O)\\\n  /|#|\\",
    }
    art = portraits[kind]
    if boss:
        art = "   ^^^\n" + art
    return art


def valid_game_url(value: str) -> str:
    game_url = value.strip()
    if not game_url or any(char.isspace() or ord(char) < 32 for char in game_url) or "\\" in game_url:
        return ""
    try:
        parsed = urlsplit(game_url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return ""
    if (
        parsed.scheme.lower() != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or port == 0
        or len(hostname) > 253
        or not re.fullmatch(r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", hostname)
        or any(not label or label.startswith("-") or label.endswith("-") or len(label) > 63
               for label in hostname.split("."))
    ):
        return ""
    return game_url


def game_entry_links() -> str:
    game_url = valid_game_url(os.environ.get("GAME_URL", ""))
    if not game_url:
        return (
            '<p><a class="menu" href="classes.html">JOGAR (TUTORIAL ESTÁTICO)</a></p>'
            '<p>A campanha dinâmica ainda aguarda publicação ou configuração do endereço.</p>'
        )
    return (
        f'<p><a class="menu" href="{escape(game_url, quote=True)}">'
        'JOGAR (CAMPANHA DINÂMICA)</a></p>'
        '<p><a class="menu" href="classes.html">TUTORIAL ESTÁTICO</a></p>'
    )


def build_index() -> None:
    body = f"""
<h1 style="text-align:center">RPG DAS RUNAS</h1>
<p style="text-align:center"><img src="assets/acampamento.gif" width="120" height="160" alt="Acampamento à luz da fogueira"></p>
<pre>
       O
      /|\\
      / \\  JORNADA
</pre>
{game_entry_links()}
<p><a class="menu" href="configuracoes.html">CONFIGURAÇÕES / MÚSICA</a>
<a class="menu" href="musica.html">OUVIR A TRILHA</a>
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
<p><a href="index.html">Menu principal</a></p>
<h2>Música</h2>
<p>Inicie, pause e ajuste o volume pelos controles nativos. A trilha repete enquanto esta página permanecer aberta.</p>
<p><audio controls loop preload="none" style="width:100%"><source src="assets/tema-rpg.mp3" type="audio/mpeg"><source src="assets/tema-rpg.wav" type="audio/wav">Player indisponível. <a href="assets/tema-rpg.mp3">Abrir arquivo MP3</a>.</audio></p>
<p><a href="index.html">Voltar ao jogo</a></p>
<p>Sem JavaScript, a reprodução para ao navegar para outra página. Não há reprodução automática.</p>
"""))

    write(SITE / "musica.html", page("Música", """
<h1>Trilha do RPG das Runas</h1>
<p><a href="index.html">Menu principal</a> | <a href="classes.html">Voltar à aventura</a></p>
<p>Use o player para iniciar ou pausar a música. A trilha instrumental reinicia automaticamente ao terminar.</p>
<p><audio controls loop preload="none" style="width:100%"><source src="assets/tema-rpg.mp3" type="audio/mpeg"><source src="assets/tema-rpg.wav" type="audio/wav">Player indisponível. <a href="assets/tema-rpg.mp3">Abrir arquivo MP3</a>.</audio></p>
<p>Arquivos locais: <a href="assets/tema-rpg.mp3">MP3</a> e <a href="assets/tema-rpg.wav">WAV alternativo</a>.</p>
<p>A reprodução não começa sozinha e pode parar quando você abrir outra página, pois o jogo é estático e não usa JavaScript.</p>
"""))

    write(SITE / "regras.html", page("Regras oficiais", """
<h1>Regras oficiais — RPG das Runas</h1>
<p><a href="index.html">Menu principal</a> | <a href="classes.html">Escolher classe</a></p>
<h2>1. Criação e atributos</h2>
<p>O nome do personagem é o nome da classe. Distribua todos os pontos iniciais antes de começar. FOR aumenta dano; AGI reduz contra-ataques; VIG aumenta HP e escudo; INT aumenta dano mágico; ESP aumenta cura.</p>
<h2>2. Fórmulas exatas</h2>
<ul>
<li>HP máximo = 12 + (2 x VIG).</li>
<li>Poder da arma inicial = 1 + (FOR-base // 4).</li>
<li>Dano A = 2 + (FOR // 4) + poder da arma.</li>
<li>Escudo D = 2 + (VIG // 3).</li>
<li>Cura V = 2 + (ESP // 3).</li>
<li>Mana M = +34 pontos por trio, limitada a 100%.</li>
<li>Golpe de Mana = dano A + 1 + (INT // 5).</li>
<li>Dano bruto = máximo entre 1 e (ataque inimigo - AGI // 7).</li>
</ul>
<h2>3. Tabuleiro Match-3</h2>
<p>O tabuleiro 4x4 contém A, D, V e M. Selecione uma peça e uma direção adjacente: use ^, v, &lt; ou &gt;. A troca só é válida se criar uma linha horizontal ou vertical com pelo menos três runas iguais. Troca inválida não consome turno nem causa contra-ataque.</p>
<h2>4. Ordem de resolução</h2>
<ol><li>Trocar duas peças vizinhas.</li><li>Verificar combinações horizontais e verticais.</li><li>Aplicar D, V, M e A, nesta ordem.</li><li>Inimigo contra-ataca se continuar vivo.</li><li>Se jogador e inimigo chegam a zero, o jogador perde.</li></ol>
<h2>5. Tutorial e limites</h2>
<p>O tutorial tem seis tabuleiros independentes, um por página: A, D, V, M, M e M. Cada tabuleiro tem uma única troca vencedora preparada; movimentos inválidos retornam ao estado atual sem penalidade. Depois do último trio, Golpe de Mana é uma ação explícita. A runa * está planejada, mas não aparece no combate ativo. Somente Golpe de Mana está ligado ao tutorial; HTML estático não conserva progresso nem sorteia em tempo real.</p>
<h2>6. Conteúdo ativo e catálogos</h2>
<p>Há 150 nomes de criaturas e 50 nomes de chefes no bestiário. Somente o Rato de Cinzas participa do tutorial; os outros 149 monstros e os 50 chefes não têm combate implementado. O Rato não tem ficha individual: seu HP inicial é o dano A mais o dano de Golpe de Mana do personagem; seu ataque é 2 mais o índice da classe módulo 3. Região, defesa e comportamento individuais não estão implementados.</p>
<p>O mercador é uma vitrine demonstrativa com quatro ofertas fixas por classe. Não há encontro aleatório, compra, desconto de moedas ou inventário persistente. As 50 relíquias e 20 qualidades de arma são catálogos; não podem ser equipadas e não alteram a batalha. A arma-base de cada classe, porém, participa do cálculo de dano do tutorial.</p>
<p>Existem 15 modelos genéricos de habilidade e uma lista de níveis de referência; isso não corresponde a 15 habilidades funcionais por classe. No combate tutorial, somente Golpe de Mana é acionável. XP e recompensa da vitória são demonstrativos e não persistem entre páginas.</p>
"""))


def build_catalogs() -> None:
    body = (
        "<h1>Bestiário</h1><p><a href=\"index.html\">Menu principal</a></p>"
        "<p>Este bestiário é um catálogo. Somente o Rato de Cinzas participa do tutorial; "
        "as outras criaturas e todos os chefes ainda não possuem combates implementados.</p>"
        "<h2>Criaturas</h2>"
    )
    for i, name in enumerate(game_data.CREATURES, 1):
        if i == 1:
            status = (
                "Participa do tutorial sem ficha individual: HP inicial = dano A + Golpe de Mana; "
                "ataque = 2 + índice da classe módulo 3. Região, defesa e comportamento não estão implementados."
            )
        else:
            status = "Somente catálogo; ainda não participa de combates."
        body += f"<p><b>{i:03}. {escape(name)}</b><br>{ascii_enemy(i, name)}{status}</p>"
    body += "<h2>Chefes</h2>"
    for i, name in enumerate(game_data.BOSSES, 1):
        body += (
            f"<p><b>{i:02}. {escape(name)}</b><br>{ascii_enemy(151 + i, name)}"
            "Somente catálogo; ainda não pode ser enfrentado.</p>"
        )
    write(SITE / "criaturas.html", page("Bestiário", body))

    body = (
        "<h1>Relíquias especiais</h1><p><a href=\"index.html\">Menu principal</a></p>"
        "<p>Catálogo planejado. Nenhuma relíquia pode ser comprada ou equipada; "
        "seus efeitos não alteram o combate atual.</p>"
    )
    for i, name in enumerate(game_data.RELICS, 1):
        body += f"<p><b>{i:02}. {escape(name)}</b><br>Relíquia cadastrada; efeito ainda não implementado.</p>"
    write(SITE / "reliquias.html", page("Relíquias", body))


def build_classes_and_fiches() -> None:
    (SITE / "classes").mkdir(exist_ok=True)
    body = "<h1>Escolha sua classe</h1><p><a href=\"index.html\">Menu principal</a></p><hr>"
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
<p><a href="../classes.html">Outra classe</a></p>
{ascii_player(index, name)}
<div class="essencial">
<p><b>{escape(description)}</b></p>
<p><b>Pontos iniciais:</b> {points}<br><b>Arma-base:</b> {escape(weapon)}<br>
<b>Habilidade cadastrada:</b> {escape(skill_name)}<br>
<b>Habilidade usada no tutorial:</b> Golpe de Mana</p>
</div>
<p><b>A classe está definida para esta aventura.</b><br>Ela não poderá ser trocada depois desta confirmação.</p>
<p><a class="menu" href="../fichas/{name_slug}/d-0-0-0-0-0.html">CONFIRMAR CLASSE</a></p>
"""
        write(
            SITE / "classes" / f"{name_slug}.html",
            page(name, confirm_body, favicon_href="../assets/favicon.svg"),
        )

        for dist in game_rules.allocations(points):
            used = sum(dist)
            values = game_rules.calculate_stats(base, dist)
            stats = values["stats"]
            stat_names = ("FOR", "AGI", "VIG", "INT", "ESP")
            dist_body = f"""
<h1>{escape(name)}</h1>
<p><a href="../../classes.html">Escolher outra classe</a></p>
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
                    dist_body += f"<a href=\"d-{targets_minus[0]}-{targets_minus[1]}-{targets_minus[2]}-{targets_minus[3]}-{targets_minus[4]}.html\">-</a>"
                dist_body += "</td></tr>"
            dist_body += "</table></div>"
            dist_body += f"<p>HP máximo: {values['hp_max']} | Ataque: {values['attack']} | Escudo: {values['shield_power']} | Cura: {values['healing']} | Golpe de Mana: {values['special_damage']}</p>"
            if used == points:
                dist_body += f'<p><b><a href="../../batalhas/{name_slug}/{dist_filename(dist)}">COMEÇAR A AVENTURA</a></b></p>'
            dist_body += f'<p><a href="../../inventarios/{name_slug}.html">Inventário da classe</a> | <a href="../../mercadores/{name_slug}.html">Mercador da classe</a></p>'
            write(
                SITE / "fichas" / name_slug / dist_filename(dist),
                page(name, dist_body, favicon_href="../../assets/favicon.svg"),
            )

        build_inventory(index)
        build_merchant(index)
        build_battles(index)

    return battle_count


def build_inventory(index: int) -> None:
    name, description, weapon, base, symbol, faction = game_data.CLASSES[index]
    name_slug = slug(name)
    body = f"<h1>Inventário - {escape(name)}</h1><p><a href=\"../fichas/{name_slug}/d-{game_rules.stat_anchor([0,0,0,0,0])[3:] if False else '0-0-0-0-0'}.html\">Voltar à ficha</a></p>"
    body += (
        f"{ascii_player(index, name)}<p>Esta página é um catálogo demonstrativo, não um inventário persistente.</p>"
        f"<h2>Arma-base do tutorial</h2><p><b>{escape(weapon)}</b><br>"
        "O cálculo do tutorial usa o poder da arma-base da classe. Trocar ou equipar itens não está implementado.</p>"
        "<h2>Qualidades de arma cadastradas</h2>"
    )
    for i, quality in enumerate(game_data.WEAPON_QUALITIES, 1):
        item = f"{weapon} {quality}"
        body += f"<p><b>{escape(item)}</b><br>Qualidade cadastrada ({i}/20); não equipável e sem efeito no combate.</p>"
    body += "<h2>Relíquias</h2><p>Nenhuma relíquia equipada. Compra, equipamento e efeitos não estão implementados.</p>"
    write(
        SITE / "inventarios" / f"{name_slug}.html",
        page("Inventário", body, favicon_href="../assets/favicon.svg"),
    )


def build_merchant(index: int) -> None:
    name, description, weapon, base, symbol, faction = game_data.CLASSES[index]
    name_slug = slug(name)
    body = f"<h1>Mercador - {escape(name)}</h1><p><a href=\"../fichas/{name_slug}/d-0-0-0-0-0.html\">Voltar à ficha</a></p><pre>     O\n    /|\\\n    / \\   [ MERCADOR ]</pre><p>Vitrine demonstrativa fixa para esta classe; não é encontro aleatório nem aparece por sorteio após a vitória. As quatro ofertas são pré-geradas. Não há compra, desconto de moedas ou alteração de inventário.</p>"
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
        body += f"<p><b>Oferta {i+1}: {escape(item)}</b><br>{escape(kind)} | Preço ilustrativo: {price} moedas<br>Catálogo; sem transação ou alteração de saldo.</p>"
    write(
        SITE / "mercadores" / f"{name_slug}.html",
        page("Mercador", body, favicon_href="../assets/favicon.svg"),
    )


def build_battles(index: int) -> None:
    name, description, weapon, base, symbol, faction = game_data.CLASSES[index]
    name_slug = slug(name)
    for dist in game_rules.exact_allocations(class_points(name)):
        simulation = game_rules.simulate_tutorial(base, dist, index)
        values = simulation["values"]
        battle_dir = SITE / "batalhas" / name_slug
        initial_file = dist_filename(dist)
        stem = initial_file[:-5]
        stage_files = [initial_file] + [f"{stem}-etapa-{number}.html" for number in range(2, 7)]
        skill_file = f"{stem}-habilidade.html"
        victory_file = f"{stem}-vitoria.html"

        boards = []
        winning_moves = []
        for stage_index, rune in enumerate(game_rules.STAGE_RUNES, 1):
            board, left, right, matched, swapped = game_rules.make_board(rune, index * 100 + stage_index)
            boards.append(board)
            winning_moves.append((left, right, swapped, matched))

        for stage_index, rune in enumerate(game_rules.STAGE_RUNES, 1):
            board = boards[stage_index - 1]
            if stage_index == 1:
                state_before = {
                    "hp": values["hp_max"], "hp_max": values["hp_max"],
                    "shield": 0, "mana": 0, "enemy_hp": simulation["enemy_initial"],
                    "enemy_max": simulation["enemy_initial"],
                }
            else:
                prior = simulation["states"][stage_index - 2]
                state_before = {
                    "hp": prior["hp"], "hp_max": prior["hp_max"], "shield": prior["shield"],
                    "mana": prior["mana"], "enemy_hp": prior["enemy_hp"],
                    "enemy_max": prior["enemy_max"],
                }
            incoming_results = ""
            if stage_index > 1:
                previous_winner = winning_moves[stage_index - 2]
                removed = ", ".join(
                    f"{cell // 4 + 1}:{cell % 4 + 1}" for cell in previous_winner[3]
                )
                incoming_results = (
                    '<p class="feedback"><b>Combinação válida.</b> '
                    f'Runas {game_rules.STAGE_RUNES[stage_index-2]} removidas das casas {removed}. '
                    f'{escape(simulation["states"][stage_index-2]["effect"])} '
                    f'O inimigo causou {simulation["states"][stage_index-2]["enemy_damage"]} '
                    'de dano.</p>'
                )

            body = f"""
<h1>Combate - {escape(name)}</h1>
<p><a href="../../fichas/{name_slug}/{initial_file}">Ficha</a> |
<a href="../../classes.html">Nova partida</a> |
<a href="../../musica.html">Música</a></p>
<div class="essencial">
<b>Rato de Cinzas</b> HP {state_before['enemy_hp']}/{state_before['enemy_max']}<br>
HP {state_before['hp']}/{state_before['hp_max']} |
Escudo {state_before['shield']} | Mana {state_before['mana']}%
</div>
<h2>Tabuleiro atual - {stage_index}/6 - {rune}</h2>
<p>Escolha a peça e a seta.</p>
<p id="result-invalid" class="feedback feedback-invalid" tabindex="-1">
<b>COMBINAÇÃO INVÁLIDA.</b> Nenhuma peça foi movida. Escolha outra peça ou tente outra direção.
</p>
<table class="tabuleiro"><tbody>
"""
            for row in range(4):
                body += "<tr>"
                for col in range(4):
                    pos = row * 4 + col
                    body += f'<td><input type="radio" id="select-{pos}" name="selected-piece" value="{pos}" aria-label="Selecionar runa {board[pos]}, linha {row+1}, coluna {col+1}">'
                    body += f'<label for="select-{pos}">{board[pos]}</label>'
                    direction_links = {}
                    for direction in game_rules.MOVE_DELTAS:
                        neighbor = game_rules.adjacent_position(pos, direction)
                        if neighbor is None:
                            direction_links[direction] = (
                                '<span class="direction-control direction-disabled" '
                                'aria-hidden="true">-</span>'
                            )
                        else:
                            _, groups = game_rules.attempt_move(board, pos, direction)
                            if groups:
                                destination = skill_file if stage_index == 6 else stage_files[stage_index]
                            else:
                                destination = f"{stage_files[stage_index - 1]}#result-invalid"
                            direction_links[direction] = (
                                f'<a class="direction-control" href="{destination}" '
                                f'aria-label="{DIRECTION_NAMES[direction]}">'
                                f'{DIRECTION_MARKS[direction]}</a>'
                            )
                    empty_slot = '<span class="direction-empty" aria-hidden="true"></span>'
                    body += '<div class="direcoes"><div class="directions-pad">'
                    body += (
                        f'<div class="direction-row vertical-row">{empty_slot}'
                        f'{direction_links["up"]}{empty_slot}</div>'
                        f'<div class="direction-row horizontal-row">'
                        f'{direction_links["left"]}{empty_slot}{direction_links["right"]}</div>'
                        f'<div class="direction-row vertical-row">{empty_slot}'
                        f'{direction_links["down"]}{empty_slot}</div>'
                    )
                    body += "</div></div></td>"
                body += "</tr>"
            body += "</tbody></table>"
            body += (
                "<p class=\"legenda\">^ cima | v baixo | &lt; esquerda | &gt; direita</p>"
            )
            body += (
                f"<p><b>Estado deste turno:</b> HP {state_before['hp']}/{state_before['hp_max']} | "
                f"Escudo {state_before['shield']} | Mana {state_before['mana']}% | "
                f"Inimigo {state_before['enemy_hp']}/{state_before['enemy_max']}</p>"
            )
            body += incoming_results
            body += (
                f'<p>Arma: {escape(weapon)} | Dano A: {values["attack"]} | '
                'Habilidade: Golpe de Mana</p>'
            )
            body += (
                f'<table class="atores"><tr><td>{ascii_player(index, name)}</td>'
                f'<td>{ascii_enemy(index, "Rato de Cinzas")}</td></tr></table>'
            )
            body += (
                '<p><img class="cenario" src="../../assets/acampamento.png" width="36" '
                'alt="Acampamento no bosque"> Bosque próximo ao acampamento.</p>'
            )
            write(
                battle_dir / stage_files[stage_index - 1],
                page(
                    f"Combate - {name}", body, css_href="../../assets/game.css",
                    favicon_href="../../assets/favicon.svg",
                ),
            )

        final_removed = ", ".join(
            f"{cell // 4 + 1}:{cell % 4 + 1}" for cell in winning_moves[-1][3]
        )
        final_state = simulation["states"][-1]
        skill_body = f"""
<h1>Habilidade pronta - {escape(name)}</h1>
<p><a href="{stage_files[-1]}">Voltar ao último tabuleiro</a> |
<a href="../../musica.html">Música</a></p>
<div class="essencial">
<b>Mana:</b> {simulation['states'][-1]['mana']}% |
<b>HP:</b> {simulation['hp_after_tutorial']}/{values['hp_max']} |
<b>Escudo:</b> {simulation['shield_after_tutorial']}<br>
<b>Rato de Cinzas:</b> {simulation['states'][-1]['enemy_hp']}/{simulation['enemy_initial']} HP
</div>
<p class="feedback">Combinação válida: runas M removidas das casas {final_removed}. {escape(final_state["effect"])} O inimigo causou {final_state["enemy_damage"]} de dano.</p>
<h2>Golpe de Mana</h2>
<p>A habilidade está carregada. Dano calculado: {simulation['final_damage']}.</p>
<p>Selecione a habilidade para concluir o combate:</p>
<p><a class="menu" href="{victory_file}">USAR GOLPE DE MANA</a></p>
<p>O Rato de Cinzas só é derrotado depois desta ação. A vitória e a recompensa são demonstrativas; o progresso não é salvo.</p>
"""
        write(
            battle_dir / skill_file,
            page(
                f"Habilidade - {name}", skill_body, css_href="../../assets/game.css",
                favicon_href="../../assets/favicon.svg",
            ),
        )

        victory_body = f"""
<h1>Vitória — {escape(name)}</h1>
<p><a href="../../classes.html">Começar nova partida</a> |
<a href="../../mercadores/{name_slug}.html">Mercador demonstrativo</a></p>
{ascii_player(index, name)}
<p><b>Resultado: vitória. Rato de Cinzas derrotado.</b></p>
<div class="essencial">
<p>HP do jogador: {simulation['hp_after_tutorial']}/{values['hp_max']}<br>
HP do inimigo: {simulation['enemy_after_skill']}/{simulation['enemy_initial']}<br>
Golpe de Mana: {simulation['final_damage']} de dano<br>
Recompensa demonstrativa: 20 XP | Nível 2 | 2 pontos de atributo.</p>
</div>
<p>A batalha só chega a esta tela depois da última combinação e do uso explícito da habilidade.</p>
"""
        write(
            battle_dir / victory_file,
            page(
                f"Vitória — {name}", victory_body, css_href="../../assets/game.css",
                favicon_href="../../assets/favicon.svg",
            ),
        )


def build_merchant_index() -> None:
    body = "<h1>Mercador</h1><p><a href=\"index.html\">Menu principal</a></p><p>Escolha a vitrine de uma classe.</p>"
    for name, description, weapon, base, symbol, faction in game_data.CLASSES:
        body += f'<p><a href="mercadores/{slug(name)}.html">{escape(name)}</a></p>'
    write(SITE / "mercador.html", page("Mercador", body))


def main() -> int:
    game_url = valid_game_url(os.environ.get("GAME_URL", ""))
    if game_url:
        print(f"Campanha configurada no host HTTPS: {urlsplit(game_url).hostname}")
    else:
        print("Campanha não configurada ou URL inválida; mantendo o tutorial estático.")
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
        "battle_turn_pages": battle_count * len(game_rules.STAGE_RUNES),
        "battle_state_pages": battle_count * (len(game_rules.STAGE_RUNES) + 2),
        "battle_invalid_feedback_targets": battle_count * len(game_rules.STAGE_RUNES),
    }
    import json
    write(SITE / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"Site gerado em {SITE}: {battle_count} combinações classe/distribuição.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
