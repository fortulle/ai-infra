# 方案 C：MI308X 激进实验栈

> 高风险实验决策稿 | Coordinator 元数据主备、TP+CP、稀疏/FP8、MTP/EAGLE、强化完整性 | 2026-07-13

## 1. 决策摘要

方案 C 不是替代方案 A 的一次性“大爆炸上线”，而是一个以方案 A 为控制组的实验格。它把源文档提出的 Coordinator 主备、TP+CP、稀疏注意力/FP8、MTP/EAGLE 与强化 checksum 全部纳入，但每项拥有独立 feature flag、独立假设、独立 benchmark 和独立回滚。

只有单项实验分别通过后，才允许进入 C-Converged 组合实验。任何单项不通过都不会阻塞方案 A 的生产化，也不允许通过“总体吞吐看起来更高”掩盖局部正确性、尾延迟或资源成本回归。

**推荐定位：** 方案 C 用于研发集群和维护窗口中的高风险探索；在现有两台 GPU 主机条件下，不是生产默认，也不能提供主机级热备。

## 2. C 相对 A 增加了什么

| 实验单元 | 新增能力 | 核心假设 | 最大风险 | 默认状态 |
|---|---|---|---|---|
| C1 Coordinator HA | 同主机 primary/standby，复制 descriptor 元数据 | 进程级故障可缩短恢复而不复制 KV | split-brain、QP/MR 接管、状态滞后 | 关闭 |
| C2 TP+CP Prefill | `TP4×CP2/EP4` 等候选几何 | 超长 Prompt 的序列并行收益大于通信与 reshape 成本 | 单卡权重不 fit、P/D KV 异构转换 | 关闭 |
| C3 Sparse/FP8 Prefill | 原生稀疏注意力或 HiSparse、FP8 kernel | 长 Prompt 计算量和 HBM 峰值下降 | 精度、kernel 支持、长尾不稳定 | 关闭 |
| C4 MTP/EAGLE Decode | Decode speculative pipeline | 长输出 TPOT/goodput 改善覆盖额外 HBM 与校验 | acceptance 低、模型不兼容、调度抖动 | 关闭 |
| C5 强化完整性 | qualification 全量 checksum、生产自适应采样 | 更早暴露 ordering、越界和错配 | 吞噬 CPU/GPU/NIC 带宽 | 关闭 |
| C6 Converged | 通过单项闸门的能力组合 | 收益近似可叠加且故障可归因 | 非线性交互、回滚复杂度激增 | 禁止，直到前置闸门完成 |

方案 A 的请求分类、cache bypass、增量 PD、有界 QP、PD fail-closed 和 L3 fail-open 全部保留，作为 C 的安全底座与对照组。

## 3. 实验拓扑

![方案 C 实验拓扑](topology.png)

图 1. C 在方案 A 之上增加角色 profile、Coordinator 元数据主备和 Decode 推测分支；所有实验仍由独立 cohort 路由。

### 3.1 Gateway 与实验编排

- Gateway 固定保留 `scheme_a_control`，实验 cohort 只接收可回放、可取消、可降级的流量。
- 每个请求写入 `experiment_id`、profile、feature flags、model/cache namespace 与完整配置指纹。
- 不允许同时打开两个未单独通过的变量；C-Converged 之前，每轮只改变一个主变量。
- Admission 继承 A 的短/复用/一次性长分类，并增加 profile capacity、standby lag、reshape queue 与 speculative draft slots。

### 3.2 Prefill 节点 A

- 基线 profile 为 TP8/EP8，与方案 A 完全一致。
- TP+CP 候选 profile 优先评估 `TP4×CP2/EP4`，但前提是权重、workspace、KV arena 与安全余量能在 TP4 下单卡 fit。
- 稀疏/FP8 profile 与 TP+CP 分开测试，先在 TP8 基线上证明正确性和单变量收益。
- Prefill Coordinator primary/standby 只复制控制元数据；KV payload 仍位于原 arena，不做默认双写。

### 3.3 Decode 节点 B

- 基线保持 TP8/EP8，避免把 Decode TPOT 与 Prefill 几何同时改变。
- MTP/EAGLE 仅面向长输出 cohort，独立统计 draft acceptance、verification cost、额外 HBM 与回退率。
- Decode Coordinator 同样采用同主机 primary/standby，但任何 takeover 都必须获取新 epoch。
- 若 Prefill 使用 TP4×CP2 而 Decode 保持 TP8，必须经过独立 KV reshape/staging gate；不能假设 layout 天然兼容。

### 3.4 存储节点

- 继续运行 Mooncake Master、Store DRAM 与 NVMe 异步容量层。
- 增加轻量 Epoch Authority，只保存每个 Coordinator domain 的 epoch、lease owner 与 fencing token，不保存 KV。
- Epoch Authority 不进入每个 chunk 的大数据路径，只参与启动、续租和 takeover；不可用时禁止新主提升。
- 存储节点仍不是权威 KV 数据源；L3 故障继续 fail-open。

## 4. 组合原则：实验格而不是功能堆栈

![方案 C 实验闸门](experiment-gates.png)

图 2. 五条实验线从方案 A 控制组独立出发；只有全部产生可解释证据后才允许做组合实验。

每条实验线都必须回答四个问题：

1. 主要改善哪一个指标，TTFT、TPOT、goodput、RTO、HBM 还是数据完整性？
2. 代价落在哪个资源，GPU、HBM、CPU、NIC、NVMe、队列还是工程复杂度？
3. 失败如何自动摘流，是否能用单一 flag 回到方案 A？
4. 结果能否在固定版本、固定 workload 和多次重复中稳定复现？

若无法明确回答，实验不得进入共享环境。

## 5. C1：Coordinator 元数据主备

### 5.1 目标与边界

C1 只缩短 Coordinator **进程级**故障恢复时间，不解决 GPU 主机故障、NIC 故障或整机断电。primary 与 standby 位于同一计算主机，共享同一 rank/arena 可见范围；standby 不复制 KV payload。

复制内容限定为：arena generation、descriptor journal、chunk state、refcount delta、request/generation、QP/MR inventory、completion watermark 与 metric cursor。大块 KV 双写默认禁止。

### 5.2 Epoch 与 fencing

1. primary 启动时向 Epoch Authority 申请 `(domain, epoch, lease_owner, fencing_token)`。
2. 每个 descriptor、WR context 和 completion 都携带 epoch 与 fencing token。
3. standby 只有在确认 primary lease 失效、journal 追平到安全 watermark 后，才能 CAS 提升到新 epoch。
4. 旧 primary 复活后无法续租旧 token，必须关闭 data QP 并进入 follower 状态。
5. Epoch Authority 不可达时禁止 takeover；当前 leader 仅在有效 lease 内继续服务，lease 到期后 fail-stop。

该规则宁可短暂不可用，也不能允许两个 Coordinator 同时写同一 arena 或重复提交 Decode。

### 5.3 QP、MR 与 inflight

- standby 可预打开 HIP IPC handle 和只读 inventory，但 data QP 默认不承载请求。
- takeover 需要重新建立或显式接管 QP/MR；具体能力由目标 NIC/ROCm/Mooncake 版本 qualification 决定。
- 不能安全接管的 inflight WR 全部 ABORTED，并按 request generation 重算。
- “主备切换成功”不等于“请求零损失”；首版目标是缩短进程重启和清理时间，而不是透明恢复所有 inflight KV。

### 5.4 C1 No-Go

- 出现双 leader、旧 epoch completion 被接受或重复 Decode 提交。
- standby lag 无上限，或 journal 复制占用显著热路径带宽。
- takeover 后 MR/QP inventory 与实际资源不一致。
- 故障恢复收益不能覆盖新增 steady-state CPU、内存与复杂度。

## 6. C2：TP+CP Prefill 候选

### 6.1 为什么只在 Prefill 试验

CP 的主要价值在超长上下文 Prefill：把序列维度切分到多个 rank，降低单 rank KV/attention 工作集并并行长序列计算。Decode 每步 token 少，CP 通信可能得不偿失，因此 C2 首先只改变 Prefill。

### 6.2 候选几何

| Profile | Prefill 几何 | Decode 几何 | 适用场景 | 前置条件 |
|---|---|---|---|---|
| A-Control | TP8/EP8 | TP8/EP8 | 全 workload 控制组 | 已通过方案 A |
| C2-P1 | TP4×CP2/EP4 | TP8/EP8 | 超长 Prompt | TP4 单卡权重与 runtime fit；CP kernel 可用 |
| C2-P2 | 运行时支持的其他 8 卡二维几何 | TP8/EP8 | 仅作兼容性扫描 | SGLang/模型明确支持，不自行臆造语义 |

`TP4×CP2` 使用全部 8 卡，但减少 TP/EP degree，并引入 CP collective。它不是在 TP8 上“免费再乘一个 CP2”。若 TP4 下权重、workspace 和 KV 无法 fit，C2 直接终止。

### 6.3 异构 KV 代价

Prefill TP4 与 Decode TP8 会产生 layout、shard 数和 range ownership 差异。必须明确选择：

- 在 Prefill 节点 pack 成 Decode TP8 layout 后传输；
- 在 Decode 节点接收 TP4 layout 后本地 reshape；
- 或仅在 P/D 两侧均支持同构二维几何时避免 reshape。

三种路径都要单独测量 bytes moved、kernel time、临时 HBM、同步点和取消成本。C2 的净收益必须在扣除 reshape/staging 后仍成立。

### 6.4 C2 No-Go

- TP4 权重或 runtime budget 无法满足 HBM 安全余量。
- CP collective 与 EP 通信竞争导致 p99 TTFT 或稳定性回归。
- reshape queue 持续增长，或异构 KV 产生任何静默错配。
- 仅在单一极端长度点有收益，生产分布下总体 goodput 下降。

## 7. C3：稀疏注意力与 FP8 Prefill

C3 与 C2 解耦。先在 TP8/EP8 基线上验证，再决定是否与 TP+CP 组合。

### 7.1 验证顺序

1. 固定 dense/现有 FP8 基线，建立 token-level 输出、logit/语义和 tool-call golden corpus。
2. 只打开候选原生 sparse attention 或 HiSparse，比较精度、TTFT、HBM 与 kernel 稳定性。
3. 再测试候选 FP8 attention/KV kernel，确认量化范围、溢出、长上下文误差与 ROCm 支持。
4. 单项通过后才测试 sparse + FP8，最后才与 TP+CP 交叉。

### 7.2 正确性门槛

- JSON、tool call、流式输出、长上下文检索和多轮对话均需与控制组达到批准的非劣标准。
- 不能只看最终字符串；需比较任务成功率、拒答/截断、重复、NaN/Inf 和长上下文位置敏感性。
- kernel fallback 必须显式计数；静默回到 dense 会制造虚假性能结论。

### 7.3 C3 No-Go

- 模型或运行时没有明确支持路径，需要大面积改写 attention 正确性核心。
- p99 kernel latency、OOM 或 fallback 在长上下文压力下不稳定。
- 性能收益依赖放宽正确性门槛或缩小生产上下文范围。

## 8. C4：MTP/EAGLE Decode

MTP/EAGLE 解决的是 Decode speculation，不是一次性长 Prompt 的 Prefill TTFT。它只在 C4 长输出实验中启用。

### 8.1 资源与调度

- 明确 draft head/model、权重格式、tokenizer 与主模型 revision 的兼容关系。
- 为 draft KV、verification workspace 和额外 graph 预留独立 HBM 预算，不侵占活跃会话 KV 安全水位。
- 短输出、低 acceptance 或高尾延迟 cohort 自动退回普通 Decode。
- speculative batch 与普通 batch 分队列，避免一个 profile 的 verification 抖动拖慢所有请求。

### 8.2 指标

报告 acceptance length、accepted tokens/request、draft/verify time、rollback tokens、额外 HBM、TPOT p50/p95/p99、E2E 和相同 SLO 下 goodput。只报理论 token 倍数无效。

### 8.3 C4 No-Go

- 模型没有经过验证的 MTP/EAGLE 权重或 SGLang/ROCm 实现。
- acceptance 不稳定，verification 成本抵消收益。
- 额外 HBM 迫使 KV capacity 或 batch 降低，最终 goodput/尾延迟变差。
- speculative 与普通请求无法独立摘流和回滚。

## 9. C5：完整性强化

### 9.1 三档策略

| 模式 | 校验内容 | 使用阶段 | 代价控制 |
|---|---|---|---|
| Metadata-always | namespace、epoch、generation、range、length、group bitmap | 所有环境 | 固定开启，低开销 |
| Full-qualification | 每 chunk GPU-side checksum + pattern test | qualification、故障排查 | 独立压测，不代表生产默认 |
| Adaptive-production | 风险触发与校准比例采样 | 生产候选 | 按错误、固件变化、温度/链路异常动态提升 |

任何 checksum 失败都将完整 group 置为 POISONED，禁止使用部分 KV。采样策略必须记录未校验 bytes，避免“零错误”只是“零覆盖”。

### 9.2 GPU 可见性

C5 不能用 checksum 替代内存 ordering。READY 仍要求 CQ 与平台验证的 HIP event/fence 语义同时满足；checksum 只增加数据完整性证据。

## 10. C6：组合实验

C6 只组合已经独立通过的能力。推荐组合顺序：

1. A-Control + C5 metadata/full qualification，先稳固观测。
2. A-Control + C1，验证 Coordinator 恢复，不改变模型计算。
3. A-Control + C3，验证 Prefill kernel 单变量。
4. A-Control + C2，验证二维几何与 reshape。
5. A-Control + C4，验证 Decode speculation。
6. 只组合具有不同瓶颈目标且资源预算不冲突的单元。

若两个能力都消耗同一 HBM、NIC 或 scheduler budget，不得假设收益可加。组合实验必须保留每个 feature 的独立 off switch 和完整配置指纹。

## 11. 故障语义与回滚

| 故障 | C 自动行为 | 回到 A 的动作 |
|---|---|---|
| Epoch Authority 不可达 | 禁止新 takeover；lease 到期 leader fail-stop | 关闭 Coordinator HA，重启 A 单写者 |
| standby lag 超阈值 | 标记不可提升，告警，不影响当前 leader | `coord_ha=off` |
| takeover 后资源不一致 | 新 leader 不入池，inflight 重算 | 重启 A Coordinator，保持 PD fail-closed |
| TP+CP/reshape 不健康 | 实验 profile 摘流 | `prefill_profile=tp8_ep8` |
| sparse/FP8 fallback 或错误 | cohort 摘流，namespace 隔离 | `attention_profile=dense_baseline` |
| MTP acceptance/尾延迟恶化 | 停止新 speculative batch | `speculative_decode=off` |
| checksum 带宽过高 | 从 full 降到 calibrated adaptive | metadata-always 保持开启 |
| L3 故障 | 与 A 相同，miss/recompute | `cache_bypass=all` |

任何回滚都必须是配置级、可观测、可审计的；需要回滚多个组件才能止血的 C 组合不得晋级。

## 12. Benchmark 与实验设计

### 12.1 Workload 分层

- Prompt/Output：`256/128`、`2K/256`、`8K/1K`、`32K/256`、`128K/256`、生产 p95/p99，以及业务允许的超长边界。
- 并发：闭环 `1/4/16/64/128` 与开放到达率扫描，覆盖饱和拐点前后。
- 复用：0/25/50/80/100% 前缀复用，区分系统前缀与一次性正文。
- 输出：短输出、长输出与低 speculative acceptance 反例。
- 故障：kill primary/standby、延迟 journal、隔离 Epoch Authority、QP error、partial transfer、checksum corruption、kernel fallback、OOM 水位。

### 12.2 实验纪律

- 固定版本、模型 revision、输入集、随机种子、热身、时长和资源水位。
- A-Control 与单项 C 在同一时间窗口交错运行，避免温度、网络或业务波动偏差。
- 报告 p50/p95/p99、置信区间、SLO goodput、错误率和资源曲线。
- 每个实验至少有一个刻意选择的反例 workload，证明 feature 能自动退出不适用场景。

## 13. Go/No-Go 与晋级

### 13.1 单项 Go

- 正确性达到控制组非劣标准，所有 silent corruption、双主和旧 epoch 接受均为零。
- 主要指标有统计显著净收益，且资源成本在批准预算内。
- p99、OOM、断流和恢复时间没有被平均值掩盖。
- feature off 后可在一个发布动作内回到 A-Control，且回滚演练通过。

### 13.2 组合 Go

- 单项均已 Go，组合配置指纹完整。
- 组合收益可解释，非目标指标没有超预算回归。
- 故障注入能指出责任 feature，不出现多组件联动才能止血。
- 经过完整业务周期和维护窗口演练；仍不直接宣称主机级热备。

### 13.3 直接 No-Go

- Coordinator split-brain、重复 Decode、旧 fencing token 生效。
- TP+CP 的 reshape/staging 隐藏队列持续增长。
- sparse/FP8 或 MTP 依赖静默 fallback 才保持稳定。
- full checksum 被当作生产固定默认，却没有带宽成本数据。
- 同时打开多个未验证变量后才出现“总体提升”。

## 14. 优点与缺点

### 优点

- 覆盖源文档提出的全部激进方向，并用实验格降低错误归因难度。
- Coordinator 元数据主备有机会缩短进程级 RTO，同时避免默认复制大块 KV。
- TP+CP、稀疏/FP8 与 MTP/EAGLE 分别针对长 Prefill、attention 计算和长 Decode，可探索不同瓶颈上限。
- 完整性分档让 GPU ordering、越界和错配更容易在 qualification 阶段暴露。
- 任何未通过能力都能独立回退到方案 A，不阻塞生产候选。

### 缺点

- 工程面和测试矩阵显著扩大，SGLang scheduler、模型 kernel、P/D connector、Mooncake 与运维面同时受影响。
- 同主机 Coordinator 主备不是主机 HA；存储机上的 Epoch Authority 又增加了 takeover 控制依赖。
- TP4×CP2 可能因权重不 fit 直接不可行，且与 Decode TP8 的异构 KV reshape 可能吃掉全部收益。
- sparse/FP8 与 MTP/EAGLE 都依赖模型、权重和 ROCm runtime 的精确支持，不能靠通用配置保证。
- 组合后 HBM、NIC、scheduler 和校验开销会非线性耦合，回滚和现场诊断更困难。

## 15. 开发半径

| 工作包 | 主要影响面 | 估算工程量 | 风险 | 独立回滚 |
|---|---|---:|---|---|
| C0 实验编排与基线 | Gateway cohort、配置指纹、replay、指标 | 25–45 人日 | 中 | 保留 A-Control |
| C1 Coordinator HA | journal、standby、Epoch Authority、QP/MR takeover | 70–120 人日 | 极高 | `coord_ha=off` |
| C2 TP+CP 与 reshape | SGLang parallel state、scheduler、KV layout/connector | 90–150 人日 | 极高 | TP8/EP8 profile |
| C3 sparse/FP8 | attention kernel、量化、正确性 corpus、fallback | 50–90 人日 | 高 | dense baseline |
| C4 MTP/EAGLE | 权重、Decode scheduler、draft/verify、HBM admission | 35–70 人日 | 高 | speculative off |
| C5 完整性 | GPU checksum、采样策略、corruption harness | 25–45 人日 | 中 | metadata-only |
| C6 组合与生产资格 | 交叉矩阵、故障注入、容量、手册、升级回滚 | 60–100 人日 | 极高 | 按 feature 分层关闭 |

总体约 **355–620 人日**，现实日历周期约 5–9 个月，需要 AI Infra、ROCm/kernel、网络/RDMA、SGLang runtime、平台运维与模型评测多角色并行。若目标模型或当前 SGLang/ROCm 缺少 TP+CP、sparse 或 MTP 的成熟支持，相关工作包可能升级为上游联合开发，不应继续沿用普通集成估算。

代码影响面预计覆盖 8 个边界：Gateway/experiment orchestrator、SGLang parallel state、Prefill scheduler、Decode scheduler、KV layout/connector、Coordinator journal/HA、Mooncake/Epoch Authority、observability/chaos/evaluation。预计新增或深改约 15k–30k 行工程代码与测试，实际取决于上游可复用程度。

## 16. 何时把 C 的能力带回 A

能力只有同时满足以下条件，才允许成为未来 A 的可选增量：

- 单项在生产 replay 和故障注入中通过，至少跨两个固定版本验证可重复。
- 回滚只依赖自身 feature flag，不要求同步回滚其他实验。
- 运维人员能从指标直接识别其健康状态、容量和失败原因。
- 上游接口稳定，或自研补丁有明确 owner、测试和升级策略。
- 净收益覆盖额外 HBM/NIC/CPU、恢复复杂度和长期维护成本。

最可能先回流的是 C5 的 metadata-always 与经过校准的完整性策略；最晚回流的是 C2 异构 TP+CP 和 C6 组合栈。

## 17. 来源到决策的映射

| 文档建议 | 方案 C 处理 | 安全修正 |
|---|---|---|
| Coordinator active/standby | C1 同主机元数据主备 | Epoch Authority、fencing、禁止默认 KV 复制 |
| TP+CP | C2 独立 Prefill profile | 明确 8 卡二维几何、HBM fit 与异构 KV reshape |
| HiSparse/FP8 | C3 单变量 kernel 实验 | 先 TP8 基线、正确性和 fallback 可观测 |
| MTP/EAGLE | C4 仅 Decode 长输出 | 不作为长 Prompt TTFT 主方案 |
| full CRC32 | C5 qualification 全量 | 生产改为 metadata-always + adaptive sampling |
| CQ + HIP event | 保留为 READY 证据 | 必须在目标 ROCm/NIC 组合 qualification |
| 多项共同解决长推理 | C6 最后组合 | 未单项通过前禁止叠加 |

## 18. 最终执行顺序

1. 先完成方案 A 的生产资格，C 的研发进度不得阻塞 A。
2. C0+C5 先行，建立配置指纹、回放、corruption harness 与 metadata-always 证据。
3. C1 只验证进程级 RTO、fencing 和可回滚，不承诺请求零损失。
4. C3 与 C4 可并行研发，但必须在 Prefill/Decode 独立 cohort 验收。
5. C2 最后启动；HBM fit、运行时支持或异构 KV reshape 任一不满足即终止。
6. C6 仅在单项均 Go 且资源预算不冲突时启动，否则保留 A-Control 加少量晋级能力。

**最终决策：** 当前资源下优先建设方案 A。方案 C 的价值是探索上限和沉淀可回流能力，而不是用复杂度替代尚未完成的基线验证。
