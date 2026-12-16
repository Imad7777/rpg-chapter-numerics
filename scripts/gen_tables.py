# -*- coding: utf-8 -*-
"""rpg-chapter-numerics 配表生成器：读章节 YAML → 数值配表.xlsx(嵌缩略图) + CSV
用法: py gen_tables.py --config chapter.yaml [--out 输出目录]"""
import argparse, csv, io, os, sys
import yaml
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

try:
    from openpyxl.drawing.image import Image as XLImage
    from PIL import Image as PILImage
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["level_rhythm"] = {int(k): v for k, v in cfg["level_rhythm"].items()}
    return cfg

# ---------- 公式（骨架） ----------
def m_hp(f, lv, rarity):
    hp = f["hp_base"] + f["hp_per_lv"] * lv
    if rarity == "精英": hp *= f["elite_hp_mult"]
    elif rarity == "BOSS": hp *= f["boss_hp_mult"]
    return round(hp)

def m_atk(f, lv, rarity):
    atk = f["atk_base"] + f["atk_per_lv"] * lv
    if rarity == "精英": atk *= f["elite_atk_mult"]
    elif rarity == "BOSS": atk *= f["boss_atk_mult"]
    return round(atk)

def resolve_lv(cfg, m):
    lv = m.get("lv")
    if lv is not None: return lv
    lo, hi = cfg["level_rhythm"][int(m["year"])]
    f = cfg["formulas"]["monster"]
    if m["rarity"] == "BOSS" and f["boss_level"] == "cap": return hi
    if m["rarity"] == "精英": return hi
    return lo

# ---------- 角色行 ----------
def protagonist_rows(cfg, line):
    s = cfg["semantics"]
    rows = []
    for lv in range(cfg["protagonist"]["level_cap"] + 1):
        main = line["main_at0"] + line["main_per_lv"] * lv
        sub = line["sub_at0"] + line["sub_per_lv"] * lv
        hp = cfg["protagonist"]["hp"]["base"] + cfg["protagonist"]["hp"]["per_lv"] * lv
        row = [lv, hp]
        for mv in cfg["protagonist"]["moves"]:
            if mv["attr"] == line["main"]:
                row.append(main)
            elif mv["attr"] == line["sub"]:
                row.append(round(sub * cfg["formulas"]["aoe_ratio"]) if mv["target"] == "all" else sub)
            elif mv["attr"] == "both":
                row.append(round((main + sub) / 2 * mv["mult"]))
            else:
                row.append("")
        row += [cfg["protagonist"]["ap_per_cycle"], ""]
        rows.append(row)
    return rows

def PRO_HEAD(cfg, line):
    s = cfg["semantics"]
    head = ["Level", s["hp_name"]]
    head += [mv["name"] for mv in cfg["protagonist"]["moves"]]
    head += [s["ap_name"], "备注"]
    return head

def companion_rows(cfg):
    c = cfg["companion"]; s = cfg["semantics"]
    head = ["Level", s["hp_name"]] + [mv["name"] for mv in c["moves"]] + [s["ap_name"], "备注"]
    stats = {st["attr"]: st for st in c["stats"]}
    rows = []
    for lv in range(c["join_lv"], cfg["protagonist"]["level_cap"] + 1):
        hp = c["hp"]["at_join"] + c["hp"]["per_lv"] * (lv - c["join_lv"])
        vals = {a: st["at_join"] + st["per_lv"] * (lv - c["join_lv"]) for a, st in stats.items()}
        row = [lv, hp]
        for mv in c["moves"]:
            row.append(round(vals[mv["attr"]] * mv["mult"]))
        row += [c["ap_per_cycle"], ""]
        rows.append(row)
    return head, rows

# ---------- 说明页 ----------
def notes_block(cfg):
    s, f = cfg["semantics"], cfg["formulas"]
    n = [[f"『{cfg['chapter']['name']}』数值配表（由 rpg-chapter-numerics 生成）"], [""]]
    n += [f"属性：{'/'.join(s['attrs'])}（攻防一体）｜{s['hp_name']}=HP｜{s['ap_name']}=行动点｜{s['currency_name']}=成长货币｜{s['hidden_name']}=隐藏槽"]
    n += [f"防御：受伤 = 怪攻 − 我方对应属性×{f['defense_factor']}（最低1）；『{s['era_label']}』标签无视防御直扣{s['hp_name']}"]
    n += [f"怪物模板：HP={f['monster']['hp_base']}+{f['monster']['hp_per_lv']}Lv 主攻={f['monster']['atk_base']}+{f['monster']['atk_per_lv']}Lv；精英 HP×{f['monster']['elite_hp_mult']} 攻×{f['monster']['elite_atk_mult']}；BOSS HP×{f['monster']['boss_hp_mult']} 攻×{f['monster']['boss_atk_mult']}"]
    n += [f"BOSS等级=当年玩家上限；群体技每{f['aoe_cooldown']}回合一次"]
    n += [f"出场规模：普通{cfg['encounter_scale']['normal']}只、精英{cfg['encounter_scale']['elite']}只、BOSS{cfg['encounter_scale']['boss']}只"]
    if cfg.get("companion"):
        dc = f["dual_compensation"]
        n += [f"双人队补偿（{cfg['companion']['name']} {cfg['companion']['join_year']}年入队）：普通战HP×{dc['normal_hp_mult']}或数量+1；精英×{dc['elite_hp_mult']}；BOSS不再叠加"]
    bi = cfg.get("battle_item")
    if bi:
        n += [f"战斗道具『{bi['name']}』：每场{bi['per_battle']}个，回复{s['hp_name']}{bi['heal']}，血量<40%时使用"]
    n += ["等级节奏：" + " / ".join(f"{y}:{v[0]}-{v[1]}" for y, v in cfg["level_rhythm"].items())]
    if cfg.get("recovery_channels"):
        n += ["恢复渠道：" + "；".join(cfg["recovery_channels"])]
    t = cfg.get("targets")
    if t:
        n += [f"验收线：普通胜率≥{t['normal_win_min']}%｜余血{t['hp_margin'][0]}-{t['hp_margin'][1]}%｜BOSS余血{t['boss_hp_margin'][0]}-{t['boss_hp_margin'][1]}%"]
    if cfg.get("tuning"):
        n += ["自动调参已采纳：" + "；".join(f"{k}={v}" for k, v in cfg["tuning"].items())]
    for note in cfg.get("iteration_notes", []):
        if isinstance(note, list):
            n += [""]
            n += [[str(x)] for x in note]
        else:
            n += [[str(note)]]
    return [r if isinstance(r, list) else [str(r)] for r in n]

# ---------- 主流程 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    cfg = load_cfg(args.config)
    out = args.out or cfg["chapter"].get("output", "./out")
    os.makedirs(out, exist_ok=True)
    s, f = cfg["semantics"], cfg["formulas"]["monster"]

    # 怪物表
    m_head = ["编号", "立绘预览", "MonsterName怪物名", "MonsterType类型", "Rarity层级",
              "Tag_" + s["era_label"], "MonsterLevel", "MonsterHP",
              "MonsterAtk中学攻", "MonsterMag西学攻", "MonsterSkill_1", "MonsterSkill_2",
              "MonsterSpec_0特殊技", "SpawnYear出现年代", "SpawnRoom出现位置",
              "MonsterReward奖励", "备注", "立绘文件"]
    M, art_map = [], {}
    for m in cfg["monsters"]:
        lv = resolve_lv(cfg, m)
        hp = m_hp(f, lv, m["rarity"]); atk = m_atk(f, lv, m["rarity"])
        a = atk if m["atk"] in ("zhong", "both") else 0
        g = atk if m["atk"] in ("xi", "both") else 0
        skills = (m.get("skills") or []) + ["无"] * 2
        row = [m["no"], "", m["name"], m["type"], m["rarity"], "是" if m.get("era") else "否",
               lv, hp, a, g, skills[0], skills[1], m.get("spec") or "无",
               m["year"], m["room"], m["reward"], m.get("note", ""), ""]
        art = m.get("art")
        if art:
            art_map[m["no"]] = art
            row[-1] = f"素材立绘: 成品_{art}_900x1600.png"
        M.append(row)

    wb = Workbook()
    ws0 = wb.active; ws0.title = "说明"
    for r in notes_block(cfg): ws0.append(r)
    ws0["A1"].font = Font(bold=True, size=14)

    ws1 = wb.create_sheet("怪物配表")
    ws1.append(m_head)
    for row in M: ws1.append(row)
    widths = [6, 10, 20, 8, 8, 8, 10, 10, 12, 12, 34, 30, 40, 12, 14, 18, 40, 36]
    for i, w in enumerate(widths, 1): ws1.column_dimensions[get_column_letter(i)].width = w
    for c in ws1[1]: c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDE6F0")
    ws1.freeze_panes = "C2"

    # 嵌缩略图
    art_dir = cfg["chapter"].get("art_dir")
    if art_dir and HAS_PIL and art_map:
        n_emb = 0
        for i, row in enumerate(M):
            art = art_map.get(row[0])
            path = os.path.join(art_dir, f"成品_{art}_900x1600.png")
            if not os.path.exists(path): continue
            thumb = PILImage.open(path); thumb.thumbnail((56, 100))
            buf = io.BytesIO(); thumb.save(buf, format="PNG")
            xi = XLImage(buf); xi.width, xi.height = thumb.size
            xi.anchor = f"B{2 + i}"
            ws1.add_image(xi); ws1.row_dimensions[2 + i].height = 78
            n_emb += 1
        print(f"嵌入立绘缩略图 {n_emb} 张")

    # 角色表
    p = cfg["protagonist"]
    lines = p["lines"][:1] if not p.get("choose_focus") else p["lines"]
    for line in lines:
        head = PRO_HEAD(cfg, line)
        rows = protagonist_rows(cfg, line)
        ws2 = wb.create_sheet(f"角色配表_{p['name']}_{line['name']}")
        ws2.append([f"{p['name']}（{line['name']}）"]); ws2.append(head)
        for r in rows: ws2.append(r)
        for idx in (1, 2):
            for c in ws2[idx]: c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDE6F0")
        with open(os.path.join(out, f"角色配表_{p['name']}_{line['name']}.csv"), "w", newline="", encoding="utf-8-sig") as fp:
            w = csv.writer(fp); w.writerow([line["name"]]); w.writerow(head); w.writerows(rows)

    if cfg.get("companion"):
        chead, crows = companion_rows(cfg)
        c = cfg["companion"]
        ws3 = wb.create_sheet(f"角色配表_{c['name']}")
        ws3.append([f"{c['name']}（可组队·{c['join_year']}年 L{c['join_lv']} 入队）"]); ws3.append(chead)
        for r in crows: ws3.append(r)
        for idx in (1, 2):
            for c_ in ws3[idx]: c_.font = Font(bold=True); c_.fill = PatternFill("solid", fgColor="DDE6F0")
        with open(os.path.join(out, f"角色配表_{c['name']}.csv"), "w", newline="", encoding="utf-8-sig") as fp:
            w = csv.writer(fp); w.writerow(chead); w.writerows(crows)

    xlsx = os.path.join(out, "数值配表.xlsx")
    wb.save(xlsx)

    with open(os.path.join(out, "怪物配表.csv"), "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp); w.writerow(m_head); w.writerows(M)

    print("普通", sum(1 for m in M if m[4]=="普通"), "| 精英", sum(1 for m in M if m[4]=="精英"),
          "| BOSS", sum(1 for m in M if m[4]=="BOSS"), "| 总", len(M))
    print("已生成:", xlsx)

if __name__ == "__main__":
    main()
