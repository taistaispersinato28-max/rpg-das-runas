#!/usr/bin/env python3
"""Verificador estático do RPG das Runas."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import json
import re
import sys

import game_data
import game_rules

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "_site"


class AuditParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = []
        self.scripts = 0
        self.iframes = 0
        self.handlers = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self.scripts += 1
        if tag == "iframe":
            self.iframes += 1
        if "href" in attrs:
            self.links.append(attrs["href"])
        if "id" in attrs:
            self.ids.append(attrs["id"])
        for key in attrs:
            if key.lower().startswith("on"):
                self.handlers.append(key)


def fail(message: str) -> None:
    print(f"FALHA: {message}")
    raise SystemExit(1)


def main() -> int:
    if not SITE.is_dir():
        fail("execute python gerar.py antes de verificar.")

    if len(game_data.CLASSES) != 50:
        fail("devem existir exatamente 50 classes")
    for name in (item[0] for item in game_data.CLASSES):
        slug = name.lower()
        for old, new in (("á", "a"), ("à", "a"), ("ã", "a"), ("â", "a"), ("é", "e"),
                         ("ê", "e"), ("í", "i"), ("ó", "o"), ("ô", "o"), ("õ", "o"),
                         ("ú", "u"), ("ç", "c")):
            slug = slug.replace(old, new)
        slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
        if not (SITE / "classes" / f"{slug}.html").is_file():
            fail(f"página de confirmação ausente para {name}")
    if len(game_data.CREATURES) != 150:
        fail("devem existir exatamente 150 criaturas")
    if len(game_data.BOSSES) != 50:
        fail("devem existir exatamente 50 chefes")
    if len(game_data.RELICS) != 50:
        fail("devem existir exatamente 50 relíquias")
    if len(game_data.SKILL_TEMPLATES) != 15:
        fail("devem existir exatamente 15 habilidades")
    if len(game_data.WEAPON_QUALITIES) != 20:
        fail("devem existir exatamente 20 equipamentos")

    point_sets = []
    POINTS_6 = {"Agricultor", "Herbalista", "Coletor", "Pastor", "Comerciante", "Lenhador"}
    POINTS_4 = {"Caçador", "Guerreiro", "Escudeiro", "Arqueiro", "Lanceiro", "Espadachim",
                "Duelista", "Guardião", "Cavaleiro", "Bárbaro", "Monge", "Druida", "Vigia", "Paladino"}
    POINTS_3 = {"Mago", "Clérigo", "Bardo", "Xamã", "Alquimista", "Ilusionista", "Runista",
                "Oráculo", "Assassino", "Sábio"}

    def class_points(name):
        if name in POINTS_6:
            return 6
        if name in POINTS_4:
            return 4
        if name in POINTS_3:
            return 3
        return 5

    expected_battles = 0
    for index, (name, _, _, base, _, _) in enumerate(game_data.CLASSES):
        allocations = game_rules.exact_allocations(class_points(name))
        expected_battles += len(allocations)
        for dist in allocations:
            result = game_rules.simulate_tutorial(base, dist, index)
            if not (0 <= result["hp_after_tutorial"] <= result["values"]["hp_max"]):
                fail(f"HP inválido em {name} {dist}")
            if not (0 <= result["shield_after_tutorial"]):
                fail(f"escudo negativo em {name} {dist}")
            if result["mana_after_tutorial"] != 100:
                fail(f"mana não chega a 100% em {name} {dist}")
            if result["enemy_after_skill"] != 0:
                fail(f"Golpe de Mana não derrota o inimigo em {name} {dist}")

    if expected_battles != 5110:
        fail(f"esperadas 5110 batalhas, encontradas {expected_battles}")

    for stage in range(1, 7):
        rune = game_rules.STAGE_RUNES[stage - 1]
        for class_index in range(50):
            board, _, _, matched, _ = game_rules.make_board(rune, class_index * 100 + stage)
            if game_rules.match_groups(board):
                fail(f"tabuleiro inicial já tem trio na classe {class_index}, etapa {stage}")
            moves = game_rules.matching_moves(board)
            if len(moves) != 1:
                fail(f"tabuleiro não tem exatamente uma troca válida na classe {class_index}, etapa {stage}")

    html_count = 0
    link_count = 0
    for html_file in SITE.rglob("*.html"):
        html_count += 1
        text = html_file.read_text(encoding="utf-8")
        parser = AuditParser()
        parser.feed(text)
        if parser.scripts or parser.iframes or parser.handlers:
            fail(f"HTML proibido em {html_file.relative_to(SITE)}")
        if re.search(r"javascript\s*:", text, re.I):
            fail(f"link javascript: em {html_file.relative_to(SITE)}")
        if len(parser.ids) != len(set(parser.ids)):
            fail(f"IDs duplicados em {html_file.relative_to(SITE)}")
        for href in parser.links:
            link_count += 1
            if href.startswith(("http://", "https://", "mailto:", "tel:", "javascript:")):
                continue
            if href.startswith("#"):
                if href[1:] not in parser.ids:
                    fail(f"âncora ausente {href} em {html_file.relative_to(SITE)}")
                continue
            target_text = href.split("#", 1)[0]
            if not target_text:
                continue
            target = (html_file.parent / target_text).resolve()
            if not target.exists():
                fail(f"arquivo ausente {href} em {html_file.relative_to(SITE)}")

    media = {
        "assets/acampamento.gif": b"GIF89",
        "assets/acampamento.png": b"\x89PNG",
        "assets/tema-rpg.mp3": b"ID3",
        "assets/tema-rpg.wav": b"RIFF",
    }
    for relative, header in media.items():
        path = SITE / relative
        if not path.is_file() or not path.read_bytes().startswith(header):
            fail(f"mídia ausente ou inválida: {relative}")

    if not (SITE / ".nojekyll").is_file():
        fail("arquivo .nojekyll ausente")
    manifest = json.loads((SITE / "manifest.json").read_text(encoding="utf-8"))
    if manifest["battles"] != 5110:
        fail("manifesto não informa 5110 batalhas")

    print("RESULTADO: APROVADO")
    print(f"Classes: {len(game_data.CLASSES)}")
    print(f"Batalhas: {expected_battles}")
    print(f"Páginas HTML: {html_count}")
    print(f"Links internos auditados: {link_count}")
    print("Nenhum JavaScript, handler de evento, iframe ou link javascript: encontrado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
