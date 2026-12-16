# rpg-chapter-numerics · RPG 关卡数值工坊

叙事向 RPG 关卡的数值系统工具链：从章节配置（YAML）一键生成怪物/角色配表
（xlsx 内嵌立绘缩略图 + CSV），并用回合制模拟器做平衡验证与自动调参。

适用于「数值养成 × 叙事」类章节游戏：校史游戏、教育向 RPG、关卡化叙事游戏等。

## 核心设计：两层分离

- **固化骨架**（跨章节不变，写在代码里）：攻防一体双属性、伤害折算
  `受伤 = 攻 − 防×0.7`、AoE 七折、三层怪物模板（普通/精英/BOSS）、
  时局标签（无视防御的时代伤害）、双人队补偿、群体技冷却
- **章节语义**（每章填 config）：属性命名、标签语义、年代与等级节奏、
  角色与怪物清单、恢复渠道、道具

**骨架不动，语义全部进 config** —— 新章节复制 `config_template.yaml` 换皮即可复用。

## 快速开始

```bash
pip install pyyaml openpyxl pillow

# 用第一章实例直接跑通
py scripts/gen_tables.py --config examples/chapter1.yaml --out ./out_ch1
py scripts/sim_check.py  --config examples/chapter1.yaml --n 1000
```

- `gen_tables.py` → `数值配表.xlsx`（说明页含全部规则备忘）+ 全套 CSV，
  数值全部由公式程序算出，**禁止手填**
- `sim_check.py` → 每年代标准遭遇（普通/精英/BOSS）各模拟 1000 场，
  报告胜率 / 均回合 / 主角余血 / 同伴倒地率；不达标自动二分调参

## 目录

```
├── SKILL.md               # Agent skill 说明：工作流程 + 设计铁律
├── config_template.yaml   # 带注释的空白模板
├── examples/chapter1.yaml # 第一章完整实例（可直接跑通）
├── scripts/
│   ├── gen_tables.py      # 配表生成器（xlsx 嵌缩略图 + csv）
│   └── sim_check.py       # 平衡模拟器 + 自动调参
└── references/lessons.md  # 迭代记录范例（发现→数据→改→验证全案）
```

## 模拟验收线（可在 config 调）

- 普通遭遇胜率 **≥ 90%**
- 主角平均余血 **40-60%**（防「数值碾压变点格子」）
- BOSS 战压迫感看余血与同伴倒地率

## 设计铁律（踩坑经验，详见 SKILL.md）

1. 同伴弱属性 ×0.7 后不得低于同级怪物攻的 1/3，否则每战必躺
2. BOSS HP 倍率已含队伍规模校准，不再叠加
3. 时代级低谷不加新系统——只用标签让现有防御失效
4. BOSS 等级 = 当年玩家等级上限（面板观感对齐）
5. 每次平衡改动走「发现问题 → 模拟数据 → 改动 → 复验」四段记录

## 背景

本工具链由一个校史叙事 RPG 项目（《穿越浙大》第一章「求是书院」1897-1901）
的数值设计过程提炼而成，第一章实例即为该项目已验证的完整数值。
