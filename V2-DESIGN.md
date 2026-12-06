# V2 设计：执行模型重写（P15）

Date: 2026-12-06. Owner: P15 lead. Worktree `/home/abc/gsim-sv-proto-v2`,
branch `v2-design`, base master `3a1f501`（P7 冻结模型 + P8 发布构建）。
本文件是设计，不是实现：产品代码与默认 codegen 未改。轻量脚本与接口骨架在
`bench/v2_*.py`、`gen/v2/`、`tests/v2_smoke.py`。

测量约束：本任务只做只读分析与轻量脚本（单次 200k prefix 级别的编译/运行），
所有计时在 core 12、`flock /home/abc/gsim-probe/build.lock` 下；未跑长基准，
未改 master，未发 PR。

---

## A. 结论摘要

### A.1 目标与现状

| 指标 | 现状 | v2 目标 | 需要的加速 |
|---|---:|---:|---:|
| plain clang `-O3` | 3.889 s（P7），`-flto` 3.784 s（P8） | **≤3.0 s** | **1.26x**（对 LTO） |
| PGO clang +v3 | 2.870 s（P8） | **≤2.5 s** | **1.15x** |
| GSIM | 2.827–2.870 s | — | 目标 = 0.94x / 1.13x GSIM |
| 正确性 | UART/cycles 全等 | bit-identical | 四个 golden 全过 |

plain 目标不是“再挤 3%”，而是把 plain 拉到今天 PGO 的位置。P8 已经证明
编译器选择值 31%（plain 3.78 → PGO 2.87），也就是说 **plain ≤3.0 等价于再找出
一个 P8 级别的杠杆**。

### A.2 三个候选架构的结论（先给结果）

| 候选 | 一句话 | 实测/估算 | 判定 |
|---|---|---|---|
| **V2-A** predicate 提取 + 融合树 | 把重复 `eq(x,const)`/mux 提成共享节点 | 与 P7 fusion 重标定 **b4f4 等价**：A −14.3%，prefix **+0.11%** | **否决**（已测） |
| **V2-B** per-node/20–50 ops + 每组函数 | GSIM 原版粒度 | P9：g48 0.688x、g64 0.864x、g96 0.925x；g192 函数化 0.993x | **否决**（已测） |
| **V2-C** LUT + lazy mux | ≤6 bit cone 编译成表；mux arm 短路 | P12：≤6 bit 支持只覆盖 **0.35%** 静态 op；arm-only 节点 = **6.49% A** | LUT **否决**；lazy-arm **保留** |
| **V2-D** ungated dataflow + 规范化 | 去掉 comb 活动位，保留 sink 门控；case 链折叠、扩展折叠 | 未测；指令数持平，赢在分支/布局；上限估算 5–15% | **唯一值得开写的执行模型候选** |

### A.3 推荐

推荐 **V2-D = “保留 g192 粗组 + 去掉 comb 活动位（ungated）+ 只给副作用 sink
留门控 + 寄存器双缓冲 + 三项规范化”**，但把它当作**两天的 spike**，不是五天
的承诺：

1. **规范化是确定收益**：case 链折叠（新测，见附录 A）与扩展折叠（P14-A）
   减少的是真实 op，不是把 op 从 inline 挪到 field。
2. **ungated 是唯一还没被否定的执行模型假设**：g192 下 A/C = 21,549/24,553 =
   **87.8%**，即活动位只省下 12.2% 的静态 op；而每步要付 1,083 次 field
   compare + 1,770 次 activation OR + 100 word check + 248 bit test，以及
   ~25% 的 `.text`。P1 的镜像实验（加 per-node 门控）代价是 **+80.7% wall**，
   说明这块控制流的真实成本远高于 op 数。
3. **V2-A/B 不再讨论**：它们都已被同 IR、同编译器的直接实验否决；A 的问题
   是共享谓词要广播到 k 个 activity word（实测均值 k≈1.6–2.8），省下的 2-op
   重算换成了 load+广播，正好抵消（P7 b4f4 是这一等价实验）。
4. **V2-C 只保留 lazy-arm**：P12 D1-B 已经把任意 cone LUT 杀掉；D1-A 证明
   mux 本身已经是惰性的，真正可省的是 1,177 个 arm-only 物化节点里的
   same-group 单用子集（84 节点 / **1,278 ops/cycle = 6.49% A**）。
5. **诚实结论**：按测量到的 A→wall 弹性（P10 拟合 c_op=0.0167 ns/op；P1 的
   0.17 ns/op 是上界且不可辨识），纯“减 op”只能拿 2–5%；要碰 20% 必须靠
   **分支/代码布局**，也就是 ungated。若 ungated 的 200k 首屏不到 +8%，
   v2 应停止，保留 v1 + P14 规范化增量。

### A.4 预期区间与概率（判断，不是测量）

用当前 plain 3.784 s（LTO）/ PGO 2.870 s 为基线，按三种落地程度给区间。
“弹性”指 A→wall 的实测折扣：P10 拟合 c_op=0.0167 ns/op（A 只解释 ~14% 的
step 时间），P7 b4f4 的 A −14.3% 对应 wall +0.1%，所以纯减 op 按 0.1–0.3 折。

| 情景 | 内容 | plain | PGO | 概率 |
|---|---|---|---:|---:|
| 保守（M2 未过） | 只保留 lazy-arm + ext-fold | 3.35–3.55 | 2.60–2.75 | 40% |
| 基准（M2 +4~8%） | ungated + 规范化 | 3.10–3.30 | 2.42–2.60 | 40% |
| 上限（M2 ≥+8%） | ungated + case 表 + ext-fold + lazy-arm | 2.85–3.05 | 2.25–2.42 | 20% |

- **plain ≤3.0：约 25%**（只有上限情景能碰到，且需要 case 表 L=3 批量成立）。
- **PGO ≤2.5：约 45%**（基准情景的中位数就在 2.5 附近）。
- 规划中位数：plain **3.25 s**、PGO **2.55 s**。

结论：按现有证据，v2 的**合理承诺是 plain ≤3.3 / PGO ≤2.6**；3.0/2.5 是
stretch goal。若主代理要求 3.0/2.5 必须达成，唯一有 ≥25% 概率的路径就是
M2 的 ungated 首屏 ≥+8%，因此 G2 必须先跑。

### A.5 复用与重写量

- **复用（不改语义）**：G1 v1 extractor、EIR builder、`group.py`（g192）、
  `rt/helpers.inc`、`GsimModel` ABI、port 命名、commit/ABI、`bench/p8_ab.py`、
  `bench/p9_screen.py`、全部 golden/UART 校验。
- **必须修**：`gen/eir/opt.py` 的 re-cut 阶段当前**不保语义**（附录 B：F 从
  126,536 掉到 47,414，但 200k banner 第 71 字节就错）。E3 不能直接进流水线。
- **新增（v2 分支，opt-in）**：`gen/v2/{pipeline,codegen}.py`、case 链 lowering、
  extension folding、lazy-arm、ungated emitter、plan artifact。
- **重写量估计**：emitter 约 1,200–1,600 行（v1 是 3,176 行，可复用 tree
  emitter 与 helpers 的大部分）；pass 约 300–500 行；plan/harness 约 300 行。
  不是从零重写，是“v1 emitter 的第二种执行后端”。

---

## B. 候选架构（数据结构与代价）

### B.1 V2-A：predicate 提取 + 融合树

**数据结构**：EIR node 上加 `share` 标记；`eq(x,const)`、case select 的 mux
强制物化为 comb node；组仍 g192（≤35 node / ≤192 op）；字段只放谓词。

**代价模型**：一个被 U 个使用点、跨 G 个组的谓词，当前策略是 inline 重算
（U 次 2–3 op）。共享后是 1 次计算 + 1 次 store + U 次 load + **每个目标
activity word 的 `active_[w] |= mask & (0-_t)`**。P15 census 的 eval-weighted
目标 word 数均值 k≈1.6–2.8（附录 A.2）。

**为什么否决**：这正好是 P7 §5b 的 b4f4 实验——budget 4 / fanout 4 强制把
高扇出 op 提成节点，得到 F 98,092（−22.5%）、fields 5,337（+136）、A 16,524
（−14.3%），但 200k prefix **1.0011x（+0.11%，噪声内）**。P13 的 “−21.9% op
traffic” 上限是真的，但它换不来 wall：省下的都是 2-op 的 eq/mux，付出的是
广播和更长活动链。

**结论**：不单独成立；只有和“取消 activity 广播”（V2-D）组合才可能翻身，
而那种组合下也不需要“共享谓词”，见 B.4。

### B.2 V2-B：per-node / 20–50 ops + 每组函数

**先纠正一个事实**：GSIM 的 `SuperNodeMaxSize` 默认 **35 是 node 数，不是 op
数**（`main.cpp:72`），一个 node 带一棵 assign tree。P13 反推 GSIM Final 是
1,033 个 gating unit / 48,063 node / 5.13 ENode per node ≈ **238 ENode/unit**，
比 v1 g192 的 ~160 op 更粗，不是更细。“GSIM = 20–50 op 小组”是误读。

**P9 的直接证据**（同一 IR、同一 clang、3 轮交错，200k）：

| cap | groups | A ops/cyc | G active/cyc | prefix vs g192 inline |
|---:|---:|---:|---:|---:|
| g192 inline | 795 | 21,549 | 136.5 | 1.0000 |
| g192 每组函数 | 795 | 21,549 | 136.5 | 0.993 |
| g96 每组函数 | 1,670 | 17,771 | 228.1 | 0.925 |
| g64 每组函数 | 2,498 | 14,873 | 290.5 | 0.864 |
| g48 每组函数 | 3,967 | 13,624 | 397.5 | **0.688** |

机制是每组固定开销（word check、bit test、进入/退出、field-change
activation）随组数线性上涨；g48 下 397.5 active groups/cycle 已是 g192 的
2.9x。函数化本身接近中性（g192 −0.7%），所以不是“内联膨胀”。

**结论**：否决。per-node 若还有机会，必须换执行模型（B.4），不是换打包方式。

### B.3 V2-C：LUT + lazy mux

**LUT 部分**：P12 D1-B 实测，按 bit support 计 ≤4/≤6/≤8 的 node 只有
136/194/211 个，≤6 bit 覆盖 **444 ops / 126,536 = 0.35%**；原因是 eq/mux cone
比的是 32/64-bit 值。k=6 表不可达，**否决**。

**lazy mux 部分**：P12 D1-A 实测 mux 已经是 C++ 三目，每次执行只算 1.000 个
arm；但 1,177 个 arm-only 物化节点被 eager 求值，动态浪费 3,661 ops/step =
18.6% A；其中 **same-group + single-use 的 84 个节点 = 1,278 ops/step =
6.49% A** 可以在不改 activity 的前提下内联进 `?:`。这是真实、局部、可测的
收益，保留为 v2 的一项 pass，而不是架构。

### B.4 V2-D（推荐候选）：ungated dataflow + 规范化

**核心观察**：g192 下静态 op C=24,553，动态执行 A=21,549，**87.8% 的静态 op
每拍都执行**。活动位的全部收益只有 12.2% 的 tree op；代价是每拍的
field compare/broadcast 与分支。P1 的 gated 原型（加 per-node 门控）多付
+80.7% wall、+25% `.text`；这是同一枚硬币的反面。

**数据结构**（plan artifact，见 `gen/v2/IR.md`）：

```
groups       保持 g192（795 组 / 100 words），仅用于拓扑顺序与寄存器分配
active_      只为含 fwrite/display 的 sink 组保留（≤6 个 bit）
fields       uint64_t/u128/wide 数组保留；comb 字段只写不比、不广播
regs         双缓冲 cur/nxt 数组（按 width class），step 末交换指针
sinks        mem_write/finish 幂等，可无条件重算；fwrite/display 必须门控
```

**每拍指令账**（g192，按附录 A 的静态/动态计数，单位 ops/cycle）：

| 项 | v1 gated | V2-D ungated |
|---|---:|---:|
| tree ops | 21,549 | 24,553 |
| field 读旧+比较 | 1,083 | 0 |
| field 写 | 1,083 | 5,201 |
| activation OR/neg/and | 1,770×3 ≈ 5,310 | 0（sink 门控 ~50） |
| 组扫描 + bit test | ~470 | 0 |
| reg next 写 | 425 | 2,707 |
| **合计** | **~30.9–34.9k**（随 k） | **~32.5k** |

**结论**：指令数是**同一量级**（k 低端 ungated 多 ~5%，k 高端少 ~7%），
所以 V2-D 不是“少算 op”，而是
（a）去掉数据相关的 compare/广播分支；（b）去掉 25–30% 的 `.text` 与 hot
loop 控制流；（c）让全局 CSE/共享在**无广播成本**下重新变得可选。它是否变快
取决于布局/分支，而 P1/P8-C 给出的符号是矛盾的：P1（加控制流）大亏，
P8-C（减 8 个 bit test）小亏。**必须用 M2 首屏决定，不能靠推理。**

**关键安全点**：

- 一次 settle 已经是固定点（P7：step-end live words = 0），所以“全组顺序执行
  一遍”与 v1 的活动传播结果相同，只要组拓扑序不变。
- `mem_write` 的 enable/address/data 是持久 buffer，v1 commit 每拍都应用，
  所以无条件重算不改变语义（幂等）。
- `fwrite`/`display` 不幂等：必须保留它们的组活动位，且只能由“直接输入 field
  变化”触发。实现上只对这些 sink 的直接输入 leaf 保留 compare/广播（数量
  是几十条边，不是 5,201 个 field）。
- `finish` 幂等（bool），可无条件。
- 寄存器必须双缓冲：同拍内后读的组仍要看到旧值。用 `cur`/`nxt` 指针交换，
  避免 2,707 条 commit 拷贝。

**为什么不是“共享谓词 + 融合树”**：ungated 下没有广播，但把一个 2-op 的
inline eq 变成 “1 次 store + U 次 load” 仍然不赚（load 有地址/延迟），所以
V2-D **不**做全局 CSE；它只做**消除**类变换（case 表、扩展折叠、lazy arm）。

---

## C. 推荐方案与决策树

### C.1 推荐组合

```
执行模型：V2-D（g192 + ungated + 双缓冲 reg + sink-only gating）
规范化  ：case 链 table/switch  +  extension folding  +  lazy-arm inlining
编译器  ：plain clang -O3 -flto；PGO clang -O3 -march=x86-64-v3（200k 训练）
```

顺序很重要：M1 先做规范化（即使 ungated 失败也能独立收益），M2 再切
ungated；两者都通过才进 M3。

### C.2 与 P12/P14 的依赖

| 结果 | 对 v2 的影响 |
|---|---|
| P12 D2-A lazy-arm ≥5% prefix | 直接收进 M1；<2% 则放弃 |
| P12 D1-B（已出）≤6 bit LUT 0.35% | LUT 永久关闭 |
| P14-A extension folding 正确且 ≥3% | 收进 M1；若 E3 同类 bug 复发则先修正确性 |
| P14-B “共享 decode 谓词” | **预期 flat/负**（等价 b4f4）。建议 P14 把它改成 “case 链折叠”，否则不要据此决策 |
| P14-C 常量/CSE | 只在 ungated 成立后评估；gated 下不要做 |

### C.3 决策树

```
M1 规范化（200k）
  ├─ 不 bit-identical ──────────────► 停，修语义（E3 前车之鉴）
  ├─ F 降 <10% 或 prefix <+2% ──────► 放弃规范化，只保留 lazy-arm
  └─ 通过 ──► M2 ungated（一个 chunk → 全模型，200k）
                ├─ prefix <+4% ─────► 停 ungated；v2 = v1 + 规范化增量
                ├─ +4~8% ───────────► 进 M3，但目标降级（plain ≤3.2 / PGO ≤2.6）
                └─ ≥+8% ────────────► 进 M3，按 3.0/2.5 目标
M3 全 NPC + image2 + 3 轮 A/B
  ├─ plain <1.15x 或 PGO <1.08x ────► no-go，保留 v1 默认
  └─ 通过 ──► M4 默认决策
```

### C.4 go/no-go 条件（预先注册）

- **G1（M1）**：200k prefix UART `1d40202d...` 全等；13/13 fixture；F 降
  ≥10%；prefix ≥+2%（3 轮交错，`wall/user≤1.005`）。
- **G2（M2）**：200k bit-identical；prefix ≥+8%（相对 frozen plain）；
  `.text` 不增；RSS ≤ +5%。
- **G3（M3）**：full 513B UART `0a299bbf...` + image2 `9a43e64a...` 全等；
  plain ≥1.15x（≤3.29 s）且 PGO ≥1.08x（≤2.66 s）；`.text`/compile/RSS 记录。
- **G4（M4）**：只有 plain ≤3.0 **且** PGO ≤2.5 才切默认；否则 v1 默认不动。

---

## D. 复用的组件

| 组件 | 处理 | 说明 |
|---|---|---|
| `gen/eir/build.py`（EIR builder） | **不动** | 输入契约不变 |
| `gen/eir/schema.py` / `flatten.py` | **不动** | v2 不新增 EIR 语义 |
| `gen/eir/group.py`（g192） | **不动** | 保留 795 组 / 100 words；V2-D 只用其拓扑序 |
| `gen/eir/codegen.py`（v1） | **不动，作为 fallback** | 默认输出保持逐字节一致 |
| `gen/eir/opt.py`（E3） | **先修再用** | 附录 B：re-cut 阶段不保语义；常量折叠本身几乎不动 F |
| `gen/v2/pipeline.py` | 新增 | normalize/plan/emit 接口 |
| `gen/v2/codegen.py` | 新增 | 第二种执行后端；复用 `rt/helpers.inc`、ABI、port 命名 |
| `rt/helpers.inc` | 不动 | 宽值/有符号 helper 全复用 |
| `bench/npc_main.cpp` | 不动 | ABI 不变 |
| `bench/p8_ab.py` / `bench/p9_screen.py` | 不动 | 3 轮交错 + `wall/user` 校验 |
| 正确性 harness（prefix/full/image2/fixtures） | 不动 | 四个 sha 是硬门槛 |
| P12 `bench/p12_census.py` / `--measure-mux` | 复用 | lazy-arm 的输入 |
| MT 线（`MT-REPORT.md`） | **不复用** | T=2 0.78x，NPC 上是负结果 |

---

## E. 里程碑（5 天，单人）

前提：只在 worktree 改；`gen/v2` 与 `--v2` opt-in；每天结束 commit + STATUS。

### M1（Day 1）：规范化 pass（200k prefix）

- 修 `gen/eir/opt.py` 的 re-cut 语义 bug（用 200k banner 做最小复现；先加
  “optimize 前后 flatten + interp 2000-cycle 等价”测试）。
- 实现 `ext-fold`；实现 `case` 链 census + lowering（先只做 **L≥8 且全常量**
  的 table，附录 A 显示这是 139 条链 / 5.5% A，风险最低）。
- 产出：`bench/results/v2/case.json`、`norm.json`、3 轮 prefix A/B。
- **门**：G1。否则停。

### M2（Day 2）：V2-D 骨架 + 一个 chunk 的 codegen（200k）

- `plan(mode="ungated")`：全组顺序执行、field 只写、sink-only gating、
  双缓冲 reg；先只生成 1 个 chunk（4 words）验证语义与布局。
- 全模型 ungated + 规范化组合，200k 3 轮。
- **门**：G2。若 +4~8%，继续但目标降级；<+4% 停 ungated。

### M3（Day 3–4）：完整 NPC + image2 + 3 轮 A/B

- plain `clang -O3 -std=c++17 -flto` 与 PGO `-march=x86-64-v3`（200k 训练）
  各 3 轮交错；记录 `.text`、compile CPU、RSS、`wall/user`。
- 5 个模型全跑：frozen plain、frozen PGO、v2 plain、v2 PGO、v2+gated 对照。
- **门**：G3。

### M4（Day 5）：默认决策与报告

- 若 G4 满足：切默认（保留 `--no-v2` 回退），写 `V2-REPORT.md` + RELEASE 说明。
- 否则：v2 分支归档，v1 默认不动；把负结果和停止点写进报告。
- 无论结果，输出：每个 pass 的 F/M/fields/groups/`.text`/prefix/full 表。

---

## F. 风险与回退

| 风险 | 概率/影响 | 停止条件 | 回退 |
|---|---|---|---|
| ungated 因布局/I-cache 变慢 | 中/高 | M2 prefix <+4% | 保留 gated + 仅规范化 |
| 规范化语义不保（E3 同类） | 中/高 | 任一 UART 字节不同 | 立即停该 pass，不进入计时 |
| case 表 `.rodata` 膨胀（L=3 有 7,905 条） | 中/中 | `.text`+rodata > +8%，或 prefix <+1% | 只保留 L≥8 |
| 双缓冲寄存器多一次指针间接 | 低/中 | M2 RSS >+5% 或 prefix 回退 | 退回 “全量 commit 拷贝” |
| PGO 在新模型上收益缩小 | 中/中 | PGO <1.08x | PGO 目标降级，plain 为主 |
| 5 天做不完 | 中/— | Day 2 结束 M2 未过 | 停，交付设计与负结果 |

**保底**：所有 v2 代码在 `gen/v2/` + `--v2` 开关下，v1 默认输出逐字节不变
（M1 起每天 `cmp` 一次 `model.cpp`/`model.h`）；不合并 master、不改 release
默认；失败时删除分支即可回到 `3a1f501`。

---

## G. 接口骨架（不实现）

已落地（只保证可导入、可 smoke，不产物）：

```
gen/v2/
  README.md      边界与流水线
  IR.md          plan artifact schema + v2 依赖的 EIR 不变量
  __init__.py
  pipeline.py    normalize() / plan() / emit() / run()，均 raise NotImplemented
  codegen.py     CLI：--passes ext-fold,case,lazy-arm --mode ungated，未实现返回 2
tests/v2_smoke.py  校验输入 artifact + 未实现入口显式失败
bench/v2_analysis.py     field/activation/width/CSE census
bench/v2_case_census.py  case 链 census（长度/arm/常量/动态估计）
bench/results/v2/{census,case}.json
```

IR schema 要点（详见 `gen/v2/IR.md`）：

- EIR 文件格式不变；v2 只加**派生 plan**（`gsim-sv-v2-plan`），plan 不参与
  语义校验。
- plan 决定：`mode`（gated/ungated）、`sink_gates`、`reg_buffers`、
  `group_order`、`chunk_groups`、`cases`（table/switch）。
- 代码生成入口只读 plan；plan 可单独 dump，用于 A/B 归因。
- 测试入口：`python3 tests/v2_smoke.py`（接口）；M1 起加
  `tests/v2_equiv.py`（fixtures + 2000-cycle NPC flatten/interp 等价）。

---

## 附录 A：P15 只读补充测量

### A.1 op 宽度与构成（frozen EIR，g192）

| 指标 | 值 |
|---|---:|
| tree ops F | 126,536 |
| 宽度 ≤8 bit 占比 | **91.6%** |
| 宽度 =1 bit 占比 | **52.5%** |
| `eq` 占比 / 其中 1-bit | 23.1% / 23.1% |
| mux | 39,320 |
| eq | 29,248 |
| slice / zext | 17,116 / 12,463 |

v1 的 class-0 field 一律 `uint64_t`，1-bit 值也走 64-bit；GSIM 用自然宽度。
P8-D 已测“只压 field 存储”是负的（−10~20%），但“1-bit 运算用 bool/uint8_t”
没有单独测过，属于 v2 的低风险增量，不单列架构。

### A.2 field/activation tax

| 指标 | 值 |
|---|---:|
| fields（产品口径） | 5,201 |
| field eval/cycle（full） | 1,083 |
| field change/cycle | 147 |
| activation word-OR/step（prefix） | 1,602 + 168 same-word |
| eval-weighted 目标 word 数 k | 1.6–2.8（两口径） |
| 估算 field 开销 | ~8.5–10k ops/cycle（A 的 40–47%） |

这解释了为什么 P7 b4f4（A −14.3%）wall 不动：省下的是 eq/mux 重算，付出的是
新的 field compare 与广播。

### A.3 case 链 census（新，`bench/v2_case_census.py`）

| 指标 | 值 |
|---|---:|
| case 链（root 计一次） | **8,188** |
| eq + mux op | **55,608 = 43.9% F** |
| 全常量 arm | 7,831（95.6%） |
| 静态降到 switch 省 | 47,420 = **37.5% F** |
| 静态降到 table 省 | 39,167 = **31.0% F** |
| 动态降到 switch 省 | 3,857 ops/cycle = **17.9% A** |
| 动态降到 table 省 | 2,546 ops/cycle = **11.8% A** |

按链长分解动态收益：L=3 占 **66.7%**（7,905 条，省 2,571 ops/cyc），L=31 占
**20.4%**（79 条，省 786），L=15 占 **10.6%**（60 条，省 410）。
**L≥8 的 139 条链就占 5.5% A**，是风险最低的第一批；L=3 量大但每条只省 ~3 op，
且 7,905 张 4-entry 表会带来 ~250 KB rodata，必须单独 screen。

注意：动态数字用 P1 的 g320 group entries 加权到 g192 链上，只用于排序，不作为
承诺。case 链的 selector 分布不是均匀的，“lazy 链期望比较数 (L+1)/2” 是近似。

### A.4 E3 现状（关键警告）

对 frozen EIR 直接跑 `python3 -m gen.eir.opt`：

| 指标 | before | after |
|---|---:|---:|
| F（tree） | 126,536 | **47,414** |
| M | 9,324 | **5,262** |
| fields（codegen 口径） | 5,201 | **1,886** |
| groups（同 cap） | 795 | **336** |
| `.text`（clang -O3） | 1,071,733 | 771,654 |

表面上这是“GSIM Final 43,715”的等价物，但 **200k prefix 不 bit-identical**：
banner 第 71 字节从 `*` 变成 `X`（`[input *test*]` → `[input XtestX]`）。
把 `--no-inline --no-extract` 打开（只做常量折叠/CSE/DCE）后 **bit-identical**，
但 M/F 几乎不变（M 9,322，F 不变）。也就是说：

- **大降幅来自 re-cut（extract/inline/bound），不是常量折叠**；
- re-cut 当前会把仍有读者的表达式丢掉（inline 后 DCE 的交互），**E3 不能直接用**；
- 因此 “F=47k” 不是 v2 的合法目标；v2 的 M1 必须先修这个 bug，并加
  flatten+interp 等价测试。修复后的真实上限需要重新测。
- 用错误模型测到的 0.4205 s（vs 正确 0.5549 s）没有意义（workload 已变），
  不作为性能证据。

---

## 附录 B：复现命令

```sh
# P15 censuses (read-only)
python3 bench/v2_analysis.py \
  --nodes-csv /home/abc/gsim-sv-proto-p1/bench/results/stage3/p1/full.nodes.csv \
  --out bench/results/v2/census.json
python3 bench/v2_case_census.py \
  --groups-csv /home/abc/gsim-sv-proto-p1/bench/results/stage3/p1/full.groups.csv \
  --out bench/results/v2/case.json

# E3 check (temp only; does not change product artifacts)
python3 -m gen.eir.opt --eir out/eir/npc.eir.json \
  --out /tmp/opencode/v2/npc.opt.eir.json --no-c
python3 -m gen.eir.group --eir /tmp/opencode/v2/npc.opt.eir.json \
  --out /tmp/opencode/v2/opt.groups.g192.json --cap 35 --cap-ops 192
python3 -m gen.eir.codegen --eir /tmp/opencode/v2/npc.opt.eir.json \
  --groups /tmp/opencode/v2/opt.groups.g192.json --cap 192 \
  --out /tmp/opencode/v2/model --dirty-regs --activation=maskor \
  --lazy-pre --commit-changed
clang++ -O3 -std=c++17 -I /tmp/opencode/v2/model \
  /tmp/opencode/v2/model/model.cpp bench/npc_main.cpp -o /tmp/opencode/v2/npc
/tmp/opencode/v2/npc \
  /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin \
  200000 --uart-out /tmp/opencode/v2/uart200k.bin
sha256sum /tmp/opencode/v2/uart200k.bin   # golden 1d40202d...
```
