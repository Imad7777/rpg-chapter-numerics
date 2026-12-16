# -*- coding: utf-8 -*-
"""rpg-chapter-numerics 平衡模拟器：读章节 YAML → 各年代标准遭遇模拟 + 自动调参
用法: py sim_check.py --config chapter.yaml [--n 1000] [--no-tune]"""
import argparse, random, statistics
import yaml

def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["level_rhythm"] = {int(k): v for k, v in cfg["level_rhythm"].items()}
    return cfg

def dmg(atk, deff, df):
    return max(1, round(atk - deff * df))

def build_player(cfg, line, lv):
    p = cfg["protagonist"]
    return {"name": p["name"], "hp_max": p["hp"]["base"] + p["hp"]["per_lv"] * lv,
            "mp_max": p["ap_per_cycle"], "ult_used": False,
            "attrs": {line["main"]: line["main_at0"] + line["main_per_lv"] * lv,
                      line["sub"]: line["sub_at0"] + line["sub_per_lv"] * lv},
            "moves": p["moves"]}

def build_companion(cfg, lv):
    c = cfg["companion"]
    return {"name": c["name"], "hp_max": c["hp"]["at_join"] + c["hp"]["per_lv"] * (lv - c["join_lv"]),
            "mp_max": c["ap_per_cycle"], "ult_used": False,
            "attrs": {st["attr"]: st["at_join"] + st["per_lv"] * (lv - c["join_lv"]) for st in c["stats"]},
            "moves": c["moves"]}

def build_monsters(cfg, year, rarity, hp_mult=1.0):
    f = cfg["formulas"]["monster"]
    lo, hi = cfg["level_rhythm"][year]
    ms = [m for m in cfg["monsters"] if m["year"] == year and m["rarity"] == rarity]
    out = []
    for m in ms:
        lv = m.get("lv") or hi
        hp = f["hp_base"] + f["hp_per_lv"] * lv
        atk = f["atk_base"] + f["atk_per_lv"] * lv
        if rarity == "精英": hp *= f["elite_hp_mult"]; atk *= f["elite_atk_mult"]
        if rarity == "BOSS": hp *= f["boss_hp_mult"]; atk *= f["boss_atk_mult"]
        out.append({"name": m["name"], "hp": round(hp * hp_mult), "hp_max": round(hp * hp_mult),
                    "atk": round(atk), "atk_attr": m.get("atk", "zhong"), "era": bool(m.get("era"))})
    return out

def def_key(u, atk_attr, s):
    """怪物攻属性 → 我方对应防御属性名（zhong=第一属性, xi=第二属性）"""
    idx = 1 if atk_attr == "xi" else 0
    return s["attrs"][idx]

def act_player(cfg, u, enemies):
    s = cfg["semantics"]; df = cfg["formulas"]["defense_factor"]
    alive = [e for e in enemies if e["hp"] > 0]
    if not alive or u["hp"] <= 0: return
    tgt = max(alive, key=lambda e: e["hp"])
    ult = next((mv for mv in u["moves"] if mv.get("cost") == "ultimate"), None)
    if ult and not u["ult_used"] and tgt["hp"] > tgt["hp_max"] * 0.5:
        u["ult_used"] = True
        if ult.get("true_damage") or ult["attr"] == "both":
            vals = list(u["attrs"].values())
            val = round((vals[0] + vals[1]) / 2 * ult["mult"])
        else:
            val = round(u["attrs"][ult["attr"]] * ult["mult"])
        tgt["hp"] -= val; return
    aoe = next((mv for mv in u["moves"] if mv["target"] == "all" and mv["cost"] != "ultimate"), None)
    if aoe and len(alive) >= 2 and u["mp"] >= aoe["cost"]:
        u["mp"] -= aoe["cost"]
        for e in alive: e["hp"] -= round(u["attrs"][aoe["attr"]] * aoe["mult"])
        return
    singles = [mv for mv in u["moves"] if mv["target"] == "single" and mv["cost"] != "ultimate" and u["mp"] >= mv["cost"]]
    mv = max(singles, key=lambda mv: mv["mult"], default=None)
    low = min(alive, key=lambda e: e["hp"])
    if mv:
        u["mp"] -= mv["cost"]
        low["hp"] -= round(u["attrs"][mv["attr"]] * mv["mult"])
    else:  # 学力耗尽：勉强出手
        low["hp"] -= max(1, round(list(u["attrs"].values())[0] * 0.5))

def fight(cfg, players, monsters):
    s = cfg["semantics"]; f = cfg["formulas"]
    df = f["defense_factor"]; cd = f["aoe_cooldown"]
    item = cfg.get("battle_item") or {"per_battle": 0, "heal": 0}
    balls = item["per_battle"]
    for u in players: u["hp"] = u["hp_max"]; u["mp"] = u["mp_max"]; u["ult_used"] = False
    for m in monsters: m["hp"] = m["hp_max"]
    rounds = 0
    while any(m["hp"] > 0 for m in monsters) and players[0]["hp"] > 0 and rounds < 30:
        rounds += 1
        for u in players: act_player(cfg, u, monsters)
        # 道具：血量<40% 回复
        for u in players:
            if balls > 0 and u["hp"] < u["hp_max"] * 0.4 and u["hp"] > 0:
                u["hp"] = min(u["hp_max"], u["hp"] + item["heal"]); balls -= 1
        # 敌方：群体技按冷却，其余单体随机；时局怪伤害无视防御
        for m in monsters:
            if m["hp"] <= 0: continue
            targets = [u for u in players if u["hp"] > 0]
            if not targets: break
            if rounds % cd == 0:  # 群体
                for u in targets:
                    if m["era"]: u["hp"] -= max(1, round(m["atk"] * 0.5))
                    else: u["hp"] -= dmg(m["atk"], u["attrs"].get(def_key(u, m["atk_attr"], s), 0), df)
            else:                 # 单体随机
                u = random.choice(targets)
                if m["era"]: u["hp"] -= max(1, round(m["atk"] * 0.5))
                else: u["hp"] -= dmg(m["atk"], u["attrs"].get(def_key(u, m["atk_attr"], s), 0), df)
        if players[0]["hp"] <= 0:
            return (False, rounds, 0, True)
    win = all(m["hp"] <= 0 for m in monsters) and players[0]["hp"] > 0
    down = len(players) > 1 and players[1]["hp"] <= 0
    return (win, rounds, players[0]["hp"] / players[0]["hp_max"] * 100, down)

def run(cfg, year, rarity, n, line, hp_mult=1.0):
    lo, hi = cfg["level_rhythm"][year]
    players = [build_player(cfg, line, hi)]
    if cfg.get("companion") and year >= cfg["companion"]["join_year"]:
        players.append(build_companion(cfg, max(cfg["companion"]["join_lv"], lo)))
    monsters = build_monsters(cfg, year, rarity, hp_mult)
    if not monsters: return None
    if rarity == "普通":
        monsters = monsters[:2]
        mult = cfg["formulas"]["dual_compensation"]["normal_hp_mult"] if len(players) > 1 else 1.0
    elif rarity == "精英":
        mult = cfg["formulas"]["dual_compensation"]["elite_hp_mult"] if len(players) > 1 else 1.0
    else:
        mult = 1.0  # BOSS 倍率已含双人校准
    for mo in monsters:
        mo["hp"] = mo["hp_max"] = round(mo["hp_max"] * mult)
    res = [fight(cfg, players, monsters) for _ in range(n)]
    w = sum(r[0] for r in res) / n * 100
    done = [r for r in res if r[0]]
    rd = statistics.mean(r[1] for r in done) if done else 0
    hp = statistics.mean(r[2] for r in res)
    dn = sum(r[3] for r in res) / n * 100
    return {"year": year, "rarity": rarity, "win": w, "rounds": rd, "margin": hp, "down": dn}

def tune(cfg, year, rarity, n, line):
    """二分逼近怪物 HP 倍率，使胜率与余血均达标；返回可行倍率或 None"""
    t = cfg["targets"]; lo, hi = 0.3, 3.0; best = None
    for _ in range(10):
        mid = (lo + hi) / 2
        r = run(cfg, year, rarity, max(n, 300), line, hp_mult=mid)
        if r is None: return None
        ok = r["win"] >= t["normal_win_min"] and t["hp_margin"][0] <= r["margin"] <= t["hp_margin"][1]
        if ok: best = mid; lo = mid   # 达标则收紧（提高难度），逼近余血带上沿
        else: hi = mid
    return best

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--no-tune", action="store_true")
    args = ap.parse_args()
    cfg = load_cfg(args.config)
    line = cfg["protagonist"]["lines"][0]
    print(f"『{cfg['chapter']['name']}』平衡模拟（主线：{line['name']}，每场景 {args.n} 场）")
    print("-" * 70)
    sugg = {}
    for year in sorted(cfg["level_rhythm"]):
        for rarity in ("普通", "精英", "BOSS"):
            sc = run(cfg, year, rarity, args.n, line)
            if sc is None: continue
            print(f"{year} {rarity:<3} 胜率{sc['win']:5.1f}%  均回合{sc['rounds']:4.1f}  "
                  f"主角余血{sc['margin']:5.1f}%  同伴倒地{sc['down']:5.1f}%")
            t = cfg["targets"]
            bad = sc["win"] < t["normal_win_min"] or not (t["hp_margin"][0] <= sc["margin"] <= t["hp_margin"][1])
            if bad and not args.no_tune:
                print("       ↑ 未达标（余血超带或胜率不足），自动调参…")
                mult = tune(cfg, year, rarity, 400, line)
                if mult:
                    r2 = run(cfg, year, rarity, args.n, line, hp_mult=mult)
                    sugg[f"{year}_{rarity}"] = round(mult, 2)
                    print(f"       建议 HP×{mult:.2f} → 胜率{r2['win']:.1f}% 余血{r2['margin']:.1f}%")
                else:
                    print("       调参未找到可行倍率（0.3-3.0范围内无法同时满足胜率与余血带）——考虑调整骨架公式或角色曲线")
    print("-" * 70)
    if sugg:
        print("调参建议（写回 config 的 tuning 区后重跑 gen_tables.py）：")
        for k, v in sugg.items(): print(f"  {k}: HP×{v}")
    else:
        print("全部场景达标，无需调参。")

if __name__ == "__main__":
    main()
